"""ai-video video_ref.py / blockout_ref.py / pose_match.py without the GPU: a tiny Blender scene becomes a reference
with one fixed grey scale and coloured limbs, the plan accepts it and refuses the wrong prompt, size, length and an
existing take, and the walk verdict tells follows / swaps / drifts apart (synthetic joints, no detector)."""
import json

from common import Test, expect, need, script, tool

REF = script("ai-video", "video_ref.py")
POSE = script("ai-video", "pose_match.py")

SCENE = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
def box(name, x, y, s=1.0):
    bpy.ops.mesh.primitive_cube_add(size=s, location=(x, y, 0)); o = bpy.context.object; o.name = name; return o
box("near_R", -1, 4); box("near_L", 1, 4); far = box("wall", 0, 12, 8)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.rotation_euler = (1.5707963, 0, 0)
far.location.y = 12; far.keyframe_insert("location", frame=1); far.location.y = 16; far.keyframe_insert("location", frame=3)
sc.frame_start, sc.frame_end, sc.render.fps = 1, 3, 24
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""

ARITH = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import numpy as np
import pose_match as pm
t = np.arange(124)
def body(phase):
    x = np.zeros((124, 33, 2)) + 600
    for (l, r), s in ((pm.PARTS["ankle"], 1), (pm.PARTS["wrist"], -1)):
        x[:, l, 0] += s * 60 * np.sin(phase); x[:, r, 0] -= s * 60 * np.sin(phase)
    return x
base = 2 * np.pi * t / 26
ref = body(base)
out = {"same": pm.compare(body(base) + 5, ref), "swap": pm.compare(body(base + np.pi * (t >= 56)), ref),
       "slow": pm.compare(body(base * .88), ref)}
gone = body(base); gone[:, 27:29] = np.nan
out["gone"] = pm.compare(gone, ref)
print("RES", json.dumps(out))
"""


def pixels(ctx, png):
    raw = ctx.dir / "px.raw"
    ctx.ff("-i", png, "-f", "rawvideo", "-pix_fmt", "rgb24", raw)
    return raw.read_bytes()


def run_blockout(ctx):
    need("blender", "ffmpeg")
    d = ctx.dir
    mk = d / "mk.py"
    mk.write_text(SCENE, encoding="utf-8")
    scene = d / "scene.blend"
    ctx.run([tool("blender"), "-b", "--factory-startup", "--python-exit-code", "1", "--python", mk, "--", scene])
    before = scene.read_bytes()
    out = d / "ref"
    cmd = [tool("blender"), "-b", scene, "--python-exit-code", "1", "--python", script("ai-video", "blockout_ref.py"),
           "--", out, "--size", "128x64", "--right", "_R$", "--left", "_L$"]
    ctx.run(cmd)
    meta = json.loads((out / "depth.json").read_text())
    expect(meta["frames"] == 3 and meta["limbs"] == [1, 1] and 3 < meta["near"] < 4 < meta["far"] <= 12.5, f"{meta}")
    expect(scene.read_bytes() == before, "the scene file must not change")

    def at(png, x, y=32):
        b = pixels(ctx, png)
        i = (y * 128 + x) * 3
        return tuple(b[i:i + 3])
    a, c = out / "f.0000.png", out / "f.0002.png"
    centre = (at(a, 64), at(c, 64))
    expect(centre[0][0] > centre[1][0] > 0 and max(centre[0]) - min(centre[0]) < 3,
           f"the wall is grey and gets darker as it moves away: {centre}")
    left, right = at(a, 30), at(a, 98)
    expect(left[0] > left[2] + 60 and right[2] > right[0] + 60, f"_R red, _L blue: {left} {right}")
    expect(at(a, 30) == at(c, 30), "one scale for the clip: a still object keeps its grey")
    r = ctx.run(cmd, check=False)
    expect(r.returncode != 0, "a folder with frames is not overwritten")
    ctx.note(f"near {meta['near']:.2f} far {meta['far']:.2f}, wall {centre[0][0]} -> {centre[1][0]}, limbs {left} {right}")


def run_plan(ctx):
    need("ffmpeg")
    d = ctx.dir
    ref, short, start = d / "ref.mp4", d / "short.mp4", d / "start.png"
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=6", "-pix_fmt", "yuv420p", ref)
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2", "-pix_fmt", "yuv420p", short)
    ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x64", "-frames:v", "1", start)
    h3 = "subject_definitions:\n<Picture 1> is the opening frame.\n<Video 1> is a grey depth map.\n"

    def go(prompt, engine, *more, src=ref, out="take.mp4", ok=True):
        r = ctx.uv(REF, src, "--start", start, "--prompt", prompt, "-o", d / out, "--engine", engine, "--dry-run",
                   *more, check=ok)
        return json.loads(r.stdout[r.stdout.index("{"):]) if ok else r
    m = go("She dances.", "h3-motion", "--face", start)
    expect(m["frames"] == 124 and "LoraLoaderModelOnly" in m["nodes"], f"{m}")
    a, b, c = go(h3, "h3"), go(h3.replace("<Video 1> is a grey depth map.\n", ""), "h3-control"), go("A walk.", "ltx")
    expect(a["frames"] == b["frames"] == 124 and c["frames"] == 121, f"{a} {b} {c}")
    expect("MiniMaxH3FunControlNetApply" in b["nodes"] and "MiniMaxH3FunControlNetApply" not in a["nodes"], "control node")
    (d / "old.mp4").write_bytes(b"x")
    for what, r in (("h3 without Video 1", go("A walk.", "h3", ok=False)), ("control with Video 1", go(h3, "h3-control", ok=False)),
                    ("motion with sections", go(h3, "h3-motion", ok=False)),
                    ("--face with h3", go(h3, "h3", "--face", start, ok=False)),
                    ("missing face", go("A dance.", "h3-motion", "--face", d / "no.jpg", ok=False)),
                    ("ltx with sections", go(h3, "ltx", ok=False)), ("odd size", go(h3, "h3", "--size", "1280x720", ok=False)),
                    ("short reference", go(h3, "h3", src=short, ok=False)), ("existing take", go(h3, "h3", out="old.mp4", ok=False))):
        expect(r.returncode != 0 and "Traceback" not in r.stdout, f"{what} must stop with a message:\n{r.stdout[-600:]}")
    expect((d / "old.mp4").read_bytes() == b"x", "existing take untouched")
    ctx.note("four engines planned, nine wrong calls refused")


def run_pose(ctx):
    r = ctx.py(ARITH, deps_from=(POSE,), args=(POSE.parent,))
    o = json.loads(next(ln for ln in r.stdout.splitlines() if ln.startswith("RES"))[4:])
    v = {k: x["ankle"]["verdict"] for k, x in o.items()}
    expect(v["same"] == "follows" and v["swap"].startswith("swaps at ") and v["slow"].startswith("drifts from")
           and v["gone"] == "not measurable", f"{v}")
    n = {k: (len(x["strides"]["take"]), len(x["strides"]["reference"])) for k, x in o.items()}
    expect(n["same"][0] == n["same"][1] and n["slow"][0] < n["slow"][1], f"strides {n}")
    expect(abs(o["same"]["px"]["hip"] - 7.1) < .1, f"{o['same']['px']}")
    ctx.note(f"{v}")


TESTS = [
    Test("video-ref-blockout", run_blockout, about="ai-video blockout_ref.py: Blender scene -> depth frames with one "
         "scale, red / blue limbs, scene untouched (CPU)"),
    Test("video-ref-plan", run_plan, about="ai-video video_ref.py: plan of the four engines, wrong prompt / size / "
         "length / existing take refused (no GPU)"),
    Test("video-ref-pose", run_pose, about="ai-video pose_match.py: follows / swaps / drifts on synthetic joints"),
]
