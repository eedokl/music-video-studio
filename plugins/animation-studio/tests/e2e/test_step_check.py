"""ai-video step_check.py without a model or the GPU: in synthetic clips of a box that drifts with growing speed it
finds the frames that were skipped at irregular places and the stutter of a `fps=24` speed-up, calls an evenly
moving clip and one with a single cut even, and refuses to slow a take down. (The RIFE conversion is not run.)"""
import json

from common import Test, expect, need, script

STEP_CHECK = script("ai-video", "step_check.py")

DRIVER = r'''
import subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy as np
import even_steps as es

d = Path(sys.argv[2])
W, H = 320, 180
rng = np.random.default_rng(7)
yy, xx = np.mgrid[0:H, 0:W * 6].astype(np.float32)               # a wide soft picture the "camera" pans over:
texture = np.zeros((H, W * 6), np.float32)                       # the frame difference grows with the step
for _ in range(10):
    wx, wy, p = rng.uniform(50, 160), rng.uniform(40, 120), rng.uniform(0, 6.28, 2)
    texture += np.sin(xx / wx * 6.28 + p[0]) * np.sin(yy / wy * 6.28 + p[1])
texture = ((texture - texture.min()) / (texture.max() - texture.min()) * 255).astype(np.uint8)
def clip(name, steps, cut_at=None):
    x, frames = 0.0, []
    for k, s in enumerate(steps):
        f = texture[:, int(x):int(x) + W]
        if cut_at is not None and k >= cut_at:
            f = 255 - texture[::-1, int(x) + 3 * W:int(x) + 4 * W]      # another place: a cut
        frames.append(np.ascontiguousarray(f))
        x += s
    subprocess.run([es.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "24",
                    "-i", "-", "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", str(d / name)],
                   input=b"".join(f.tobytes() for f in frames), check=True)
base = [3 + k * 0.05 for k in range(96)]                         # a move that speeds up
clip("even.mp4", base)
clip("skips.mp4", [s * (2 if k in (11, 35, 59, 70, 83) else 1) for k, s in enumerate(base)])
clip("thinned.mp4", [s * (2 if k % 3 == 2 else 1) for k, s in enumerate(base)])
clip("cut.mp4", base, cut_at=48)
'''


def run(ctx):
    need("ffmpeg")
    ctx.py(DRIVER, deps_from=[STEP_CHECK], name="step_clips.py", args=[str(STEP_CHECK.parent), str(ctx.dir)])
    names = ["even.mp4", "skips.mp4", "thinned.mp4", "cut.mp4"]
    r = ctx.uv(STEP_CHECK, *[ctx.dir / n for n in names], "--json", check=False)
    o = json.loads(r.stdout[r.stdout.index("{"):])
    expect(r.returncode == 2, f"uneven takes in the list -> exit code 2, got {r.returncode}")
    expect(o["even.mp4"]["verdict"] == "even" and not o["even.mp4"]["skips"], f"even pan: {o['even.mp4']}")
    expect(o["skips.mp4"]["skips"] == [11, 35, 59, 70, 83] and o["skips.mp4"]["verdict"].startswith("UNEVEN"),
           f"five frames skipped at irregular places: {o['skips.mp4']}")
    t = o["thinned.mp4"]
    expect(t["verdict"].startswith("UNEVEN") and 0.25 <= t["share"] <= 0.4, f"every third step doubled: {t}")
    c = o["cut.mp4"]
    expect(c["verdict"] == "even" and c["cuts"] == [47] and not c["skips"], f"one cut is no skipped frame: {c}")
    slow = ctx.uv(STEP_CHECK, ctx.dir / "even.mp4", "--speed", "0.8", check=False)
    expect(slow.returncode != 0 and "never slowed" in (slow.stdout + slow.stderr), "--speed below 1 must stop")
    ctx.note(f"skips found at {o['skips.mp4']['skips']}, thinned clip {t['share']:.0%} skipped, cut left alone, "
             "slowing down refused")


TESTS = [
    Test("step-check", run, about="ai-video step_check.py: skipped frames at irregular places and the stutter of a "
         "thinned speed-up found in synthetic pans; an even pan and a cut pass (no RIFE run)"),
]
