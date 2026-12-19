"""edge-check (video-review edge_check.py): a synthetic composite - a white screen replaced by dark blue behind a
dark figure, with a 2-px white fringe planted along the figure's arm on a few frames, a real white object (protect
mask) and a big white board (size filter) - must be found on exactly the planted frames by `sheets` and `spots`;
`loupe` writes a raw | old | new picture of the expected size, `strip` writes its sheet."""
import struct

from common import Test, expect, need, read_json, script

EDGE = script("video-review", "edge_check.py")
N = 24
FRINGE = [5, 11, 17]                 # frames with the planted fringe
W, H = 320, 180

MAKE = r'''
import sys
from pathlib import Path
import cv2, numpy as np
d = Path(sys.argv[1]); N = int(sys.argv[2]); fringe = {int(v) for v in sys.argv[3].split(",")}
W, H = 320, 180
for sub in ("raw", "old", "new", "screen", "figure", "note"):
    (d / sub).mkdir(parents=True, exist_ok=True)
for n in range(N):
    fx = 140 + (n % 6)                                   # the figure moves a little
    fig = np.zeros((H, W), np.uint8); fig[50:170, fx:fx + 40] = 255; fig[80:90, fx - 30:fx] = 255   # body + arm
    scr = np.zeros((H, W), np.uint8); scr[20:150, 40:280] = 255
    note = np.zeros((H, W), np.uint8); note[152:158, 60:72] = 255                    # a real small white thing below the screen
    scr_vis = scr & ~fig
    raw = np.full((H, W, 3), 60, np.uint8); raw[scr > 0] = (245, 245, 245)
    raw[fig > 0] = (40, 30, 70)
    new = raw.copy(); new[scr_vis > 0] = (90, 30, 20)                             # screen replaced by dark blue
    new[note > 0] = (250, 250, 250)                                               # the note stays white
    new[152:170, 200:240] = (240, 240, 240); raw[152:170, 200:240] = (240, 240, 240)   # big white board (720 px)
    old = new.copy()
    if n in fringe:                                                              # 2 px white above the arm
        new[78:80, fx - 30:fx] = (235, 235, 235)
    old[78:80, fx - 30:fx] = (235, 235, 235)                                     # the old version had it everywhere
    cv2.imwrite(str(d / "raw" / f"{n:05d}.png"), raw)
    cv2.imwrite(str(d / "old" / f"{n:05d}.png"), old)
    cv2.imwrite(str(d / "new" / f"{n:05d}.png"), new)
    cv2.imwrite(str(d / "screen" / f"{n + 1:04d}.png"), scr_vis)                   # sam3.py naming: 0001.png
    rgba = np.zeros((H, W, 4), np.uint8); rgba[..., :3] = 255; rgba[..., 3] = fig
    cv2.imwrite(str(d / "figure" / f"{n + 1:06d}.png"), rgba)                      # near_masks.py: 000001.png, alpha
    cv2.imwrite(str(d / "note" / f"{n:04d}.png"), note)                           # a 0-based folder
'''


def png_size(path):
    b = path.read_bytes()[:24]
    return struct.unpack(">II", b[16:24])


def run_edge(ctx):
    need("ffmpeg")
    d = ctx.dir
    ctx.py(MAKE, deps_from=[EDGE], name="make_edge.py", args=[d, N, ",".join(map(str, FRINGE))])
    for v in ("raw", "old", "new"):
        ctx.ff("-framerate", "24", "-i", d / v / "%05d.png", "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv444p",
               d / f"{v}.mp4")
    box = "20,10,290,160"
    pre = d / "check" / "edge"
    r = ctx.uv(EDGE, "sheets", d / "new.mp4", "--box", box, "--surface-mask", d / "screen", "--protect", d / "note",
               "-o", pre)
    info = read_json(f"{pre}.json")
    hit = [f["frame"] for f in info["frames"] if f["px"]]
    expect(hit == FRINGE, f"sheets marked frames {hit}, expected {FRINGE}\n{r.stdout[-600:]}")
    expect(len(info["frames"]) == N, f"sheets covered {len(info['frames'])} frames, expected {N}")
    expect(sorted(info["worst"]) == FRINGE, f"worst frames {info['worst']}")
    sheets = sorted((d / "check").glob("edge_*.jpg"))
    expect(len(sheets) == 2, f"{len(sheets)} sheets for {N} frames at 12 per sheet, expected 2")

    # without the protect mask the white note is reported on every frame (the protect mask is what removes it)
    ctx.uv(EDGE, "sheets", d / "new.mp4", "--box", box, "--surface-mask", d / "screen", "--frames", "0:3",
           "-o", d / "check" / "noprot")
    np_ = read_json(d / "check" / "noprot.json")
    expect(all(f["px"] for f in np_["frames"]), "without --protect the white note should count on every frame")
    # without the size filter the big white board (720 px) counts on every frame
    ctx.uv(EDGE, "sheets", d / "new.mp4", "--box", box, "--surface-mask", d / "screen", "--protect", d / "note",
           "--max-blob", "0", "--frames", "0:3", "-o", d / "check" / "noblob")
    nb = read_json(d / "check" / "noblob.json")
    expect(all(f["px"] >= 720 for f in nb["frames"]), "with --max-blob 0 the big white board should count")

    # spots, restricted to the figure band (6-digit alpha masks), with the raw take as reference
    ctx.uv(EDGE, "spots", d / "new.mp4", "--box", box, "--figure", d / "figure", "--protect", d / "note",
           "--raw", d / "raw.mp4", "--masks-out", d / "spotmasks", "-o", d / "spots.json")
    sp = read_json(d / "spots.json")
    got = [f["frame"] for f in sp["frames"]]
    expect(got == FRINGE, f"spots found frames {got}, expected {FRINGE}")
    for f in sp["frames"]:
        big = f["spots"][0]
        expect(big["box"][3] == 2 and 28 <= big["box"][2] <= 31, f"frame {f['frame']}: spot box {big['box']}, "
               "expected the 2 px high, 30 px wide fringe")
    expect(len(list((d / "spotmasks").glob("*.png"))) == len(FRINGE), "one mask PNG per frame with spots")

    # loupe raw | old | new at zoom 4, two frames -> two rows; mask outline from the 1-based 4-digit folder
    out = d / "loupe.png"
    ctx.uv(EDGE, "loupe", d / "raw.mp4", d / "new.mp4", d / "old.mp4", "--frame", "5,6", "--box", "100,60,60,40",
           "--zoom", "4", "--mask", d / "screen", "-o", out)
    expect(png_size(out) == (3 * 60 * 4, 2 * (40 * 4 + 28)), f"loupe size {png_size(out)}, expected "
           f"{(3 * 60 * 4, 2 * (40 * 4 + 28))}")

    ctx.uv(EDGE, "strip", d / "new.mp4", "--box", "100,60,60,40", "--frames", "0:23", "--step", "2", "-o",
           d / "strip")
    expect(png_size_jpg_ok(d / "strip_00.jpg"), "strip_00.jpg missing")
    ctx.note(f"sheets + spots: frames {FRINGE} exactly (protect / size filter / figure band); loupe "
             f"{png_size(out)[0]}x{png_size(out)[1]}")


def png_size_jpg_ok(path):
    return path.exists() and path.stat().st_size > 1000


TESTS = [Test("edge-check", run_edge, about="video-review edge_check.py: sheets / spots find exactly the planted "
              "fringe frames, loupe raw|old|new size, strip")]
