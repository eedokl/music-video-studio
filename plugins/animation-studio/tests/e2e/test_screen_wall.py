"""film-finish screen_wall.py on a drawn wall (3 x 2 dark screens, a block with a mask in front): find sees the screens and
adds the covered one, the clips play in the right screens, light up in order, stay behind the block; an unmasked thing
in front is reported; order "centre" and beats, corners at an angle, wrong input."""
import json

from common import Test, expect, need, script

WALL = script("film-finish", "screen_wall.py")

DRIVER = r'''
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import cv2
import numpy as np
import screen_wall as sw

d = Path(sys.argv[2])
W, H, N = 672, 384, 24
def clip(name, frames):
    h, w = frames[0].shape[:2]
    subprocess.run([sw.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "24", "-i", "-", "-c:v", "libx264",
                    "-crf", "8", "-pix_fmt", "yuv420p", str(d / name)], input=b"".join(f.tobytes() for f in frames), check=True)
wall = np.full((H, W, 3), (40, 70, 110), np.uint8)
wall[::6] = (60, 95, 140)                                        # wood: not even
boxes = [(40 + 210 * c, 30 + 150 * r, 200 + 210 * c, 150 + 150 * r) for r in range(2) for c in range(3)]
for x0, y0, x1, y1 in boxes:
    wall[y0:y1, x0:x1] = (28, 32, 26)
(d / "front").mkdir(exist_ok=True)
frames = []
for k in range(N):
    f, m = wall.copy(), np.zeros((H, W), np.uint8)
    f[220:384, 270:390] = (40, 40, 210)                          # a red figure before screen 4
    m[220:384, 270:390] = 255
    cv2.imwrite(str(d / "front" / f"{k + 1:04d}.png"), m)
    frames.append(f)
clip("wall.mp4", frames)
colours = [(200, 60, 60), (60, 200, 60), (60, 200, 200), (200, 60, 200), (200, 200, 60), (190, 190, 190)]
for i, c in enumerate(colours):
    clip(f"c{i}.mp4", [np.full((90, 160, 3), c, np.uint8)] * (N if i else 10))
b = [list(x) for x in boxes]
base = {"base": "wall.mp4", "seconds": 1, "screens": b, "clips": [{"file": f"c{i}.mp4"} for i in range(6)], "front": "front",
        "on": {"order": "rows", "step": .5, "inside": 0, "seconds": .1}, "look": "flat"}
(d / "wall.json").write_text(json.dumps(base))
(d / "nomask.json").write_text(json.dumps({**base, "front": None}))
(d / "beats.json").write_text(json.dumps({**base, "on": {"order": "columns", "beats": [0, .5]}}))
(d / "angle.json").write_text(json.dumps({**base, "screens": [[40, 30, 200, 50, 200, 140, 40, 150]], "clips": base["clips"][:1], "on": {"lit": True}}))
q = [np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32) for x0, y0, x1, y1 in boxes]
(d / "order.json").write_text(json.dumps({o: sw.groups(q, o) for o in sw.ORDERS}))
'''

PROBE = r'''
import json, sys
import cv2
out = {}
for name, at in json.loads(sys.argv[2]).items():
    c = cv2.VideoCapture(f"{sys.argv[1]}/{name}")
    fs = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        fs.append(f)
    out[name] = {"n": len(fs), "px": [[int(v) for v in fs[k][y, x]] for k, x, y in at]}
print(json.dumps(out))
'''


def run(ctx):
    need("ffmpeg")
    d = ctx.dir
    ctx.py(DRIVER, deps_from=[WALL], name="wall_clips.py", args=[str(WALL.parent), str(d)])
    order = json.loads((d / "order.json").read_text())
    expect(order["rows"] == [[0, 1, 2], [3, 4, 5]] and order["columns"] == [[0, 3], [1, 4], [2, 5]], f"rows / columns: {order}")
    expect(order["centre"][0][0] in (1, 4) and sorted(g[0] for g in order["random"]) == list(range(6)), f"centre / random: {order}")
    ctx.uv(WALL, "find", d / "wall.mp4", "-o", d / "found.json")
    f = json.loads((d / "found.json").read_text())["screens"]
    want = json.loads((d / "wall.json").read_text())["screens"]
    expect(len(f) == 6 and all(abs(a - b) <= 12 for x, y in zip(f, want) for a, b in zip(x, y)), f"found {f}, drawn {want}")
    ctx.uv(WALL, "check", d / "wall.json", "-o", d / "check.jpg")
    r = ctx.uv(WALL, "render", d / "wall.json", "-o", d / "out.mp4", "--sheet", d / "sheet.jpg")
    expect("WARNING" not in r.stdout and "back and forth" in r.stdout, f"no warning, short clip reported: {r.stdout}")
    expect((d / "check.jpg").exists() and (d / "sheet.jpg").exists(), "check picture and sheet")
    w = ctx.uv(WALL, "render", d / "nomask.json", "-o", d / "nomask.mp4").stdout
    expect("screens [4]" in w, f"the figure without a mask must be reported for screen 4: {w}")
    ctx.uv(WALL, "render", d / "angle.json", "-o", d / "angle.mp4")
    look = {"out.mp4": [[6, 120, 90], [20, 120, 240], [6, 120, 240], [20, 330, 280], [20, 290, 200]], "nomask.mp4": [[20, 330, 280]],
            "angle.mp4": [[0, 60, 100], [0, 190, 38]]}
    px = json.loads(ctx.py(PROBE, deps_from=[WALL], name="wall_probe.py", args=[str(d), json.dumps(look)]).stdout.strip().splitlines()[-1])
    o = px["out.mp4"]["px"]
    expect(px["out.mp4"]["n"] == 24, f"24 frames wanted: {px['out.mp4']['n']}")
    expect(o[0][0] > 150 > o[0][2], f"screen 0 shows its blue clip: {o[0]}")
    expect(o[1][0] > 150 and o[1][2] > 150 and max(o[2]) < 80, f"second row: dark at 0.25 s, on at 0.83 s: {o[1:3]}")
    expect(o[3][2] > 170 and o[3][0] < 90, f"the red figure stays in front: {o[3]}")
    expect(o[4][0] > 150 and o[4][1] > 150, f"beside the figure the clip shows: {o[4]}")
    expect(px["nomask.mp4"]["px"][0][0] > 150, "without a mask the clip covers the figure (counter-check)")
    a = px["angle.mp4"]["px"]
    expect(a[0][0] > 150 and a[1][0] < 120, f"slanted screen: inside on, above its edge the wall: {a}")
    short = ctx.uv(WALL, "render", d / "beats.json", "-o", d / "b.mp4", check=False)
    expect(short.returncode != 0 and "2 times for 3 groups" in short.stdout + short.stderr, "too few beats must stop")
    again = ctx.uv(WALL, "render", d / "wall.json", "-o", d / "out.mp4", check=False)
    expect(again.returncode != 0 and "--replace" in again.stdout + again.stderr, "an existing file is not written over")
    ctx.note("6 screens found (1 covered), rows light up in order, figure in front, unmasked figure reported")


TESTS = [
    Test("screen-wall", run, about="film-finish screen_wall.py: find, check and render on a drawn wall with a masked figure "
         "in front; order, beats, slanted screens, warnings (no GPU, no SAM)"),
]
