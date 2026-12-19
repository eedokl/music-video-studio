"""film-finish surface_replace.py: a white screen behind a moving figure gets new content, a dark monitor gets text.
Synthetic take: a cool white screen above a grey ledge, a dark figure with a bright skin-coloured arm in front (soft
edges = mixed pixels), a white sheet of paper in front of the screen (protected), masks in the plugin's formats
(sam3.py grey 0001.png, near_masks.py RGBA 000001.png), 2 px too fat like real ones.
Checks (screen): no near-white pixel left in the screen around the figure, the figure's inside untouched, the content
visible on the free screen, the protected sheet still white, --frames renders a part, no overwrite without --replace.
Checks (quad): text on the free monitor, none on the arm in front of it."""
from common import Test, expect, ffmpeg, script, video_frames

TOOL = script("film-finish", "surface_replace.py")

MAKE = r'''
import subprocess, sys
from pathlib import Path
import cv2
import numpy as np
ff, d = sys.argv[1], Path(sys.argv[2])
W, H, N = 960, 540, 20
rng = np.random.default_rng(3)
wall = (np.float32([60, 70, 85]) + rng.normal(0, 9, (H, W, 1)).astype(np.float32)).clip(0, 255)
SX0, SY0, SX1, SY1 = 200, 70, 760, 420                 # the screen
SHEET = (640, 300, 700, 370)                           # white paper in front of it
for sub in ("surface", "figure", "matte", "sheet", "occl"):
    (d / sub).mkdir(parents=True, exist_ok=True)

def write(path, a):
    ok, b = cv2.imencode(".png", a); b.tofile(str(path))

def figure(n):
    """alpha of body and arm (soft edges) and the arm alone; the figure walks right, the arm swings up"""
    cx = 330 + 9 * n
    body = np.zeros((H, W), np.float32)
    cv2.ellipse(body, (cx, 430), (70, 190), 0, 0, 360, 1.0, -1)
    cv2.circle(body, (cx, 215), 42, 1.0, -1)
    arm = np.zeros((H, W), np.float32)
    ang = np.radians(-60 + 2 * n)
    x1, y1 = int(cx + 60 + 170 * np.cos(ang)), int(300 + 170 * np.sin(ang))
    cv2.line(arm, (cx + 50, 320), (x1, y1), 1.0, 22)
    cv2.circle(arm, (x1, y1), 17, 1.0, -1)
    body = cv2.GaussianBlur(body, (0, 0), 1.3)
    arm = cv2.GaussianBlur(arm, (0, 0), 1.6)             # motion blur: wider mixed rim
    return np.maximum(body, arm), arm, body

def take(path, frames):
    p = subprocess.Popen([ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "24",
                          "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait()

frames = []
for n in range(N):
    img = wall.copy()
    shade = np.linspace(1.0, 0.93, SY1 - SY0)[:, None, None]
    img[SY0:SY1, SX0:SX1] = np.float32([214, 204, 202]) * shade          # cool white (B > R)
    img[SY1:SY1 + 22, SX0 - 10:SX1 + 10] = 100                          # grey ledge
    x0, y0, x1, y1 = SHEET
    img[y0:y1, x0:x1] = 248
    a, arm, body = figure(n)
    img = img * (1 - body[..., None]) + np.float32([70, 38, 28]) * body[..., None]     # dark dress
    img = img * (1 - arm[..., None]) + np.float32([150, 182, 232]) * arm[..., None]    # bright skin in front
    frames.append(img)
    fat = cv2.dilate((a > 0.5).astype(np.uint8) * 255, np.ones((5, 5), np.uint8))          # 2 px too fat, hard
    scr = np.zeros((H, W), np.uint8); scr[SY0:SY1, SX0:SX1] = 255
    sh = np.zeros((H, W), np.uint8); sh[y0:y1, x0:x1] = 255
    scr[(fat > 0) | (cv2.dilate(sh, np.ones((5, 5), np.uint8)) > 0)] = 0
    write(d / "surface" / f"{n + 1:04d}.png", scr)                           # sam3.py: grey
    write(d / "figure" / f"{n + 1:04d}.png", fat)
    write(d / "sheet" / f"{n + 1:04d}.png", sh)
    rgba = np.zeros((H, W, 4), np.uint8); rgba[..., :3] = 255; rgba[..., 3] = fat    # near_masks.py: RGBA
    write(d / "matte" / f"{n + 1:06d}.png", rgba)
    np.save(d / f"alpha_{n:02d}.npy", a.astype(np.float16))
take(d / "take.mp4", frames)
pic = np.zeros((300, 400, 3), np.uint8); pic[:] = (40, 190, 60); pic[100:200, 150:250] = (60, 60, 200)
write(d / "content.png", pic)

# a dark monitor on a light wall, the arm passes in front of it
mon = []
for n in range(N):
    img = np.float32([150, 160, 170]) + rng.normal(0, 6, (H, W, 1)).astype(np.float32)
    img[100:300, 420:760] = (26, 26, 30)
    arm = np.zeros((H, W), np.float32)
    cv2.line(arm, (300, 420), (520 + 6 * n, 200), 1.0, 30)
    arm = cv2.GaussianBlur(arm, (0, 0), 1.2)
    img = img * (1 - arm[..., None]) + np.float32([150, 182, 232]) * arm[..., None]
    mon.append(img)
    write(d / "occl" / f"{n + 1:04d}.png", cv2.dilate((arm > 0.5).astype(np.uint8) * 255, np.ones((5, 5), np.uint8)))
    np.save(d / f"arm_{n:02d}.npy", arm.astype(np.float16))
take(d / "monitor.mp4", mon)
'''

CHECK = r'''
import subprocess, sys
from pathlib import Path
import cv2
import numpy as np
ff, d, out, first, kind = sys.argv[1], Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
W, H = 960, 540
def frames(p):
    raw = subprocess.run([ff, "-v", "error", "-i", str(p), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)
o, i = frames(out), frames(d / ("take.mp4" if kind == "screen" else "monitor.mp4"))
if kind == "screen":
    white, paste, kept, green, sheet = 0, 0, [], [], []
    for k in range(len(o)):
        n = first + k
        a = np.load(d / f"alpha_{n:02d}.npy").astype(np.float32)
        on = (a > 0.02).astype(np.uint8)
        ring = (cv2.dilate(on, np.ones((25, 25), np.uint8)) > 0)
        scr = np.zeros((H, W), bool); scr[73:417, 203:757] = True
        sh = np.zeros((H, W), np.uint8); sh[300:370, 640:700] = 1
        zone = ring & scr & (a < 0.95) & (cv2.dilate(sh, np.ones((9, 9), np.uint8)) == 0)
        f = o[k]
        nearwhite = (f.min(axis=2) >= 170) & ((f.max(axis=2) - f.min(axis=2)) < 45)
        white += int((nearwhite & zone).sum())
        # what a plain paste into the (too fat) surface mask would leave white: the input outside the mask
        sm = cv2.imdecode(np.fromfile(str(d / "surface" / f"{n + 1:04d}.png"), np.uint8), cv2.IMREAD_GRAYSCALE)
        fi = i[n]
        paste += int(((fi.min(axis=2) >= 170) & ((fi.max(axis=2) - fi.min(axis=2)) < 45) & zone & (sm < 128)).sum())
        core = cv2.erode((a > 0.99).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        kept.append(float(np.abs(o[k] - i[n])[core].mean()))
        free = scr & ~(cv2.dilate(on, np.ones((61, 61), np.uint8)) > 0) & (cv2.dilate(sh, np.ones((41, 41), np.uint8)) == 0)
        g = f[free]
        green.append(float((g[:, 1] - g[:, 2]).mean()))
        sheet.append(float(f[310:360, 650:690].min(axis=2).mean()))
    print("M white_px", white)
    print("M paste_px", paste)
    print("M kept", max(kept))
    print("M green", min(green))
    print("M sheet", min(sheet))
else:
    text, onarm = 0, []
    for k in range(len(o)):
        n = first + k
        arm = np.load(d / f"arm_{n:02d}.npy").astype(np.float32)
        core = cv2.erode((arm > 0.99).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        diff = o[k] - i[n]
        mon = np.zeros((H, W), bool); mon[100:300, 420:760] = True
        text += int(((diff[..., 1] > 60) & mon & ~core).sum())
        onarm.append(float(np.abs(diff)[core & mon].max()) if (core & mon).any() else 0.0)
    print("M text_px", text)
    print("M on_arm", max(onarm))
'''


def metrics(res):
    return {w[1]: float(w[2]) for w in (line.split() for line in res.splitlines()) if len(w) == 3 and w[0] == "M"}


def run_surface(ctx):
    ff = ffmpeg()
    d = ctx.dir
    ctx.py(MAKE, deps_from=[TOOL], name="make.py", args=[ff, d])
    out = d / "screen_v1.mp4"
    ctx.uv(TOOL, "screen", d / "take.mp4", out, "--surface", d / "surface", "--figure", d / "figure",
           "--matte", d / "matte", "--protect", f"{d / 'sheet'}:3", "--content", d / "content.png", "--place", "mask",
           "--sheet", d / "screen_sheet.png")
    expect(video_frames(out) == 20, f"frames: {video_frames(out)}")
    m = metrics(ctx.py(CHECK, deps_from=[TOOL], name="check.py", args=[ff, d, out, 0, "screen"]).stdout)
    expect(m["paste_px"] > 2000, f"the synthetic masks should leave a white seam when pasted plainly: {m}")
    expect(m["white_px"] < 60, f"screen white left around the figure: {m}")
    expect(m["kept"] < 6, f"the figure's inside changed: {m}")
    expect(m["green"] > 60, f"the content is not visible on the free screen: {m}")
    expect(m["sheet"] > 200, f"the protected sheet lost its white: {m}")
    ctx.note(f"screen: {m['white_px']:.0f} white px left in 20 frames (plain paste: {m['paste_px']:.0f}), "
             f"figure diff {m['kept']:.1f}")
    r = ctx.uv(TOOL, "screen", d / "take.mp4", out, "--surface", d / "surface", "--content", d / "content.png",
               "--place", "mask", check=False)
    expect(r.returncode != 0, "an existing output must not be overwritten")
    part = d / "screen_part.mp4"
    ctx.uv(TOOL, "screen", d / "take.mp4", part, "--surface", d / "surface", "--figure", d / "figure",
           "--matte", d / "matte", "--protect", d / "sheet", "--content", d / "content.png", "--place", "mask",
           "--frames", "12:17", "--edge-bottom")
    expect(video_frames(part) == 5, f"--frames 12:17 should give 5 frames, got {video_frames(part)}")
    m2 = metrics(ctx.py(CHECK, deps_from=[TOOL], name="check.py", args=[ff, d, part, 12, "screen"]).stdout)
    expect(m2["white_px"] < 30 and m2["green"] > 60, f"part render with --edge-bottom: {m2}")

    mon = d / "monitor_v1.mp4"
    ctx.uv(TOOL, "quad", d / "monitor.mp4", mon, "--find", "dark", "--track", "blob", "--text", "HELLO|WORLD",
           "--occluder", d / "occl", "--cursor")
    m3 = metrics(ctx.py(CHECK, deps_from=[TOOL], name="check.py", args=[ff, d, mon, 0, "quad"]).stdout)
    expect(m3["text_px"] > 3000, f"no text on the monitor: {m3}")
    expect(m3["on_arm"] < 25, f"text drawn over the arm in front: {m3}")
    ctx.note(f"monitor: {m3['text_px']:.0f} text px, max change on the arm {m3['on_arm']:.0f}")


TESTS = [Test("surface-replace", run_surface,
              about="surface_replace.py: content projected on a white screen behind a figure; text on a monitor")]
