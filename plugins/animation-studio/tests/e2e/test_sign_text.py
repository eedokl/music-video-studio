"""film-finish sign_text.py: text painted onto a moving board in a take.
Synthetic take (made here with numpy): a brown board with plank joints moves, turns and falls on a busy background
until its lower right corner is outside the picture; a grey "claw" covers part of its top edge for a while; a second
brown patch stands still far away. Checks: text on every frame, text pixels only inside the board, the lettering
does not jump on the board (frame-to-frame overlap in board coordinates, centroid in board coordinates), also while
a corner is outside the picture; a matte folder takes the text away; the sound is copied; no overwrite."""
import json

from common import Test, expect, ffmpeg, need, script

SIGN = script("film-finish", "sign_text.py")
W, H, N, FPS = 640, 360, 48, 24
BW, BH = 200, 130

MAKE = r'''
import json, subprocess, sys
import cv2
import numpy as np
ff, out, truth = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, N, BW, BH = 640, 360, 48, 200, 130
rng = np.random.default_rng(5)
bg = np.zeros((H, W, 3), np.uint8)
pal = [(200, 80, 40), (60, 160, 60), (150, 60, 150), (120, 120, 120), (40, 200, 220), (220, 200, 180), (90, 40, 30)]
for _ in range(260):                                     # busy background, no brown
    x, y, w, h = rng.integers(0, W), rng.integers(0, H), rng.integers(10, 60), rng.integers(10, 60)
    bg[y:y + h, x:x + w] = pal[rng.integers(len(pal))]
bg = np.clip(bg.astype(np.int16) + rng.integers(-12, 12, (H, W, 3)), 0, 255).astype(np.uint8)
bg[30:80, 40:110] = (50, 95, 150)                        # a still brown patch far from the board (BGR)
# the board in its own coordinates: brown wood with grain and two dark plank joints
yy, xx = np.mgrid[0:BH, 0:BW]
grain = 0.88 + 0.12 * np.sin(xx / 3.0 + 2 * np.sin(yy / 17.0))
board = (np.float32([50, 95, 150]) * grain[..., None]).astype(np.uint8)
for j in (BH // 3, 2 * BH // 3):
    board[j - 1:j + 1] = (20, 38, 60)
src = np.float32([[0, 0], [BW, 0], [BW, BH], [0, BH]])
p = subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "24", "-i", "-",
                      "-f", "lavfi", "-t", "2", "-i", "sine=f=440:r=48000", "-map", "0:v", "-map", "1:a", "-shortest",
                      "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", out], stdin=subprocess.PIPE)
T = []
for i in range(N):
    t = i / (N - 1)                                      # carried to the right, then falls and turns (-6 -> 20 deg)
    cx, cy, ang = 200 + 180 * t, 150 + 175 * t ** 2, -6 + 26 * t ** 1.5   # lower right corner out from frame 40 on
    r = np.radians(ang)
    R = np.float32([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
    q = (src - (BW / 2, BH / 2)) @ R.T + (cx, cy)
    M = cv2.getPerspectiveTransform(src, np.float32(q))
    f = bg.copy()
    warped = cv2.warpPerspective(board, M, (W, H), flags=cv2.INTER_LINEAR)
    m = cv2.warpPerspective(np.ones((BH, BW), np.float32), M, (W, H), flags=cv2.INTER_LINEAR)[..., None]
    f = (f * (1 - m) + warped * m).astype(np.uint8)
    if 10 <= i <= 20:                                    # a grey claw over the top edge of the board
        c = (q[0] + q[1]) / 2
        cv2.circle(f, (int(c[0]), int(c[1]) + 4), 14, (110, 110, 110), -1)
    p.stdin.write(f.tobytes())
    T.append(q.tolist())
p.stdin.close(); p.wait()
json.dump(T, open(truth, "w"))
'''

MATTE = r'''
import sys
from pathlib import Path
import numpy as np
from PIL import Image
d = Path(sys.argv[1]); d.mkdir(exist_ok=True)
for k in range(4):                                       # white + alpha (sam3.py --alpha format), left of x = 300
    a = np.zeros((360, 640), np.uint8); a[:, :300] = 255
    im = Image.new("RGBA", (640, 360), (255, 255, 255, 0)); im.putalpha(Image.fromarray(a)); im.save(d / f"{k + 1:04d}.png")
'''

CHECK = r'''
import json, subprocess, sys
import cv2
import numpy as np
ff, take, out, truth = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
W, H, BW, BH = 640, 360, 200, 130
T = [np.float32(q) for q in json.load(open(truth))]
dec = lambda f: np.frombuffer(subprocess.run([ff, "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                             capture_output=True).stdout, np.uint8).reshape(-1, H, W, 3).astype(np.int16)
a, b = dec(take), dec(out)
print("M frames", len(b))
text = np.abs(b - a).sum(axis=3) > 60
src = np.float32([[0, 0], [BW, 0], [BW, BH], [0, BH]])
inside, count, board, vis, out_frames = [], [], [], [], []
for i, q in enumerate(T):
    poly = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(poly, np.int32(np.round(q)), 1)
    poly = cv2.dilate(poly, np.ones((9, 9), np.uint8))   # 4 px: the soft edge of the paint
    n = int(text[i].sum())
    count.append(n)
    inside.append(float((text[i] & (poly > 0)).sum() / max(1, n)))
    M = cv2.getPerspectiveTransform(q, src)
    board.append(cv2.dilate((cv2.warpPerspective(text[i].astype(np.float32), M, (BW, BH)) > 0.5).astype(np.uint8),
                            np.ones((3, 3), np.uint8)) > 0)  # 1 px: stroke edges alias at 360 lines
    vis.append(cv2.warpPerspective(np.ones((H, W), np.float32), M, (BW, BH), borderValue=0) > 0.99)
    if q[:, 1].max() > H or q[:, 0].max() > W:
        out_frames.append(i)
print("M min_count", min(count))
print("M min_inside", min(inside))
ious, shifts = [], []
for i in range(1, len(T)):
    both = vis[i] & vis[i - 1]
    if 10 <= i <= 21:                                    # the claw covers part of the text: compare outside it
        both[:30] = False
    s, t = board[i] & both, board[i - 1] & both
    ious.append((float((s & t).sum() / max(1, (s | t).sum())), i))
    c1, c0 = np.argwhere(s).mean(0), np.argwhere(t).mean(0)
    shifts.append((float(np.linalg.norm(c1 - c0)), i))
print("M min_iou", min(ious)[0], min(ious)[1])
drift = []                                               # the lettering against frame 0: no creeping squeeze either
for i in range(1, len(T)):
    both = vis[i] & vis[0]
    both[:30] = False
    s = board[i] & both
    drift.append((float(np.linalg.norm(np.argwhere(s).mean(0) - np.argwhere(board[0] & both).mean(0))), i))
print("M max_drift", max(drift)[0], max(drift)[1])
print("M max_shift", max(shifts)[0], max(shifts)[1])
oi = [v for v, i in ious if i in out_frames]
print("M out_frames", len(out_frames))
print("M out_min_iou", min(oi) if oi else -1)
print("M out_min_count", min(count[i] for i in out_frames) if out_frames else -1)
# the claw (grey circle at the top edge, frames 10-20) stays in front of the text
claw = []
for i in range(10, 21):
    c = (T[i][0] + T[i][1]) / 2
    yy, xx = np.mgrid[0:H, 0:W]
    claw.append(int((text[i] & ((xx - c[0]) ** 2 + (yy - c[1] - 4) ** 2 < 10 ** 2)).sum()))
print("M claw_text", max(claw))
'''


def measures(text):
    m = {}
    for line in text.splitlines():
        w = line.split()
        if len(w) >= 3 and w[0] == "M":
            m[w[1]] = float(w[2])
    return m


def run_sign(ctx):
    need("ffmpeg")
    take, truth = ctx.dir / "take.mp4", ctx.dir / "truth.json"
    ctx.py(MAKE, deps_from=[SIGN], name="sign_make.py", args=[ffmpeg(), take, truth])
    out = ctx.dir / "signed_v1.mp4"
    r = ctx.uv(SIGN, take, out, "--text", "KEINE", "--text", "KUNST", "--seed", "200,150", "--px", "150",
               "--grain", "0.2", "--mess", "40:47", "--sheet", ctx.dir / "sheet.png").stdout
    expect("rebuilt at the frame edge: [" in r, f"no corner was rebuilt at the frame edge:\n{r}")
    m = measures(ctx.py(CHECK, deps_from=[SIGN], name="sign_check.py", args=[ffmpeg(), take, out, truth]).stdout)
    expect(m.get("frames") == N, f"frames: {m}")
    expect(m["min_count"] > 400, f"a frame without text: {m}")
    expect(m["min_inside"] > 0.98, f"text outside the board: {m}")
    expect(m["out_frames"] >= 5, f"the synthetic board should leave the picture for some frames: {m}")
    expect(m["min_iou"] > 0.8, f"the lettering jumps on the board: {m}")
    expect(m["max_drift"] < 2.0, f"the lettering creeps on the board: {m}")
    expect(m["max_shift"] < 1.5, f"the lettering's centre moves on the board: {m}")
    expect(m["out_min_iou"] > 0.8 and m["out_min_count"] > 400, f"wrong while a corner is outside: {m}")
    expect(m["claw_text"] < 15, f"text painted over the claw: {m}")
    expect((ctx.dir / "sheet.png").exists(), "no contact sheet")
    probe = ctx.run([ffmpeg(), "-hide_banner", "-i", out], check=False).stdout
    expect("Audio:" in probe, "the take's sound was dropped")
    ctx.note(f"inside {m['min_inside']:.3f}, overlap >= {m['min_iou']:.2f}, shift <= {m['max_shift']:.1f} px, "
             f"drift <= {m['max_drift']:.1f} px, "
             f"{int(m['out_frames'])} frames with a corner outside")

    # a matte (white + alpha, frames 5-8) takes the text away left of x = 300
    mdir = ctx.dir / "matte"
    ctx.py(MATTE, deps_from=[SIGN], name="sign_matte.py", args=[mdir])
    out2 = ctx.dir / "signed_matte.mp4"
    ctx.uv(SIGN, take, out2, "--text", "KEINE", "--text", "KUNST", "--seed", "200,150", "--px", "150",
           "--matte", mdir, "--matte-offset", "5", "--frames", "0:12")
    res = ctx.py(r'''
import subprocess, sys
import numpy as np
ff, a, b = sys.argv[1:4]
dec = lambda f: np.frombuffer(subprocess.run([ff, "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                              capture_output=True).stdout, np.uint8).reshape(-1, 360, 640, 3).astype(np.int16)
x, y = dec(a), dec(b)
t = np.abs(y - x).sum(axis=3) > 60
print("M left_masked", int(t[5:9, :, :296].sum()))
print("M left_free", int(t[2:5, :, :296].sum()))
print("M after_range", int(t[13:].sum()))
''', deps_from=[SIGN], name="sign_matte_check.py", args=[ffmpeg(), take, out2]).stdout
    mm = measures(res)
    expect(mm["left_masked"] < 20 and mm["left_free"] > 300, f"the matte should take the text away: {mm}")
    expect(mm["after_range"] < 50, f"--frames 0:12 should leave the rest untouched: {mm}")

    r = ctx.uv(SIGN, take, out, "--text", "X", check=False)
    expect(r.returncode != 0, "an existing output must not be overwritten")


TESTS = [Test("sign-text", run_sign, about="sign_text.py: text on a moving, falling board (corner outside, claw, matte)")]
