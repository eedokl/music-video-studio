"""ai-video take_check.py and head_turn.py without the GPU: a frozen stretch and a cut are faults, a moving clip is ok,
--strip writes 16 pictures of the part between --from and --to, --head reports a clip without a face as such; and the
rules of head_turn.judge() on made-up readings (long turn, short strong turn, short weak turn, face lost, no face)."""
import json

from common import Test, expect, need, script

TAKE_CHECK = script("ai-video", "take_check.py")
HEAD_TURN = script("ai-video", "head_turn.py")

DRIVER = r'''
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy as np
import head_turn as ht
import media

d = Path(sys.argv[2])
W, H = 320, 180
yy, xx = np.mgrid[0:H, 0:W * 4].astype(np.float32)
tex = (127 + 60 * np.sin(xx / 17) * np.sin(yy / 13) + 50 * np.sin(xx / 51)).astype(np.uint8)
def clip(name, xs, flip=None):
    fs = [np.ascontiguousarray((255 - tex if flip is not None and k >= flip else tex)[:, x:x + W]) for k, x in enumerate(xs)]
    subprocess.run([media.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "24", "-i", "-",
                    "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", str(d / name)], input=b"".join(f.tobytes() for f in fs), check=True)
move = [4 * k for k in range(96)]
clip("moves.mp4", move)
clip("freezes.mp4", [x if not 40 <= k < 60 else move[40] for k, x in enumerate(move)])
clip("cuts.mp4", move, flip=48)

def rows(yaws):
    return [(round(k / 8, 3), y, 0.1 if y is not None else 0.0) for k, y in enumerate(yaws)]
F = [0.0] * 8
cases = {"straight": F + [20.0] * 4 + F, "long": F + [38.0, 40.0, -3.0] + F, "short_strong": F + [54.0] + F,
         "short_weak": F + [40.0] + F, "lost": F + [None] * 3 + F, "blink": F + [None] + F, "late": [None] * 4 + F * 2,
         "nobody": [None] * 20 + [0.0]}
(d / "judge.json").write_text(json.dumps({k: ht.judge(rows(v)) for k, v in cases.items()}))
'''


def run(ctx):
    need("ffmpeg", "face_landmarker")
    ctx.py(DRIVER, deps_from=[HEAD_TURN], name="take_clips.py", args=[str(TAKE_CHECK.parent), str(ctx.dir)])
    j = json.loads((ctx.dir / "judge.json").read_text())
    hits = {k: (len(v["turns"]), len(v["lost"])) for k, v in j.items()}
    expect(hits == {"straight": (0, 0), "long": (1, 0), "short_strong": (1, 0), "short_weak": (0, 0), "lost": (0, 1),
                    "blink": (0, 0), "late": (0, 0), "nobody": (0, 0)}, f"turns / lost stretches: {hits}")
    expect(j["nobody"]["yaw_max"] is None and j["straight"]["yaw_max"] == 20.0, f"largest turn: {j}")
    names = ["moves.mp4", "freezes.mp4", "cuts.mp4"]
    r = ctx.uv(TAKE_CHECK, *[ctx.dir / n for n in names], "--json", ctx.dir / "plain.json", check=False)
    o = {k.replace("\\", "/").split("/")[-1]: v for k, v in json.loads((ctx.dir / "plain.json").read_text()).items()}
    expect(r.returncode == 2, f"faults in the list -> exit code 2, got {r.returncode}")
    expect(o["moves.mp4"]["verdict"] != "FAULT" and "head" not in o["moves.mp4"], f"moving clip: {o['moves.mp4']}")
    expect(any("FREEZE" in x for x in o["freezes.mp4"]["faults"]), f"frozen stretch: {o['freezes.mp4']}")
    expect(any("CUT" in x for x in o["cuts.mp4"]["faults"]), f"cut: {o['cuts.mp4']}")
    ctx.uv(TAKE_CHECK, ctx.dir / "moves.mp4", "--head", "--strip", ctx.dir / "strips", "--from", "1", "--to", "3",
           "--json", ctx.dir / "head.json")
    h = next(iter(json.loads((ctx.dir / "head.json").read_text()).values()))
    expect(h["head"]["notes"] == ["head: no face to follow"] and h["verdict"] == "note", f"--head without a face: {h}")
    s = ctx.dir / "strips" / "moves_strip.jpg"
    expect(s.exists() and s.stat().st_size > 5000, "--strip must write moves_strip.jpg")
    bad = ctx.uv(TAKE_CHECK, ctx.dir / "moves.mp4", "--from", "3", "--to", "1", check=False)
    expect(bad.returncode != 0, "--to before --from must stop")
    ctx.note("freeze and cut found, strip written, head turns judged on 8 made-up courses")


TESTS = [
    Test("take-check", run, about="ai-video take_check.py: freeze and cut as faults, --strip, --head through "
         "head_turn.py (no face in the synthetic clip), and the turn / lost rules on made-up readings"),
]
