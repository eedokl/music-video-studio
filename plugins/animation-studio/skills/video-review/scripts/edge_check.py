# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Edge check: find leftovers of a composite over an AI take, frame by frame (replaced screens, keyed figures,
text on moving signs). A surface that was replaced behind a figure leaves fringes at arms and hair, gaps between
the mask and the figure and smeared edges - visible in a few frames only, so EVERY frame is looked at.

  loupe   RAW NEW [OLD] --frame N[,N...] --box x,y,w,h --zoom K [--mask DIR] -o out.png
          side by side (raw | old | new, or raw | new) at an integer zoom (nearest neighbour - every pixel visible);
          several frames are stacked as rows; --mask draws the mask outline (green) into every panel.
          VIDEO@N: that file's frame 0 is film frame N (a re-rendered stretch that starts later).
  sheets  VIDEO --box x,y,w,h [--frames a:b] [--per 12] [--cols 3] [--width 780]
          [--surface-mask DIR] [--near 40] [--protect DIR ...] [--white "v>=140,s<=45"] [--max-blob 600]
          [--figure DIR [--band 6] [--band-rule RULE]] [--raw RAW [--same 40]] -o prefix
          contact sheets of every frame (crop = box) with leftover near-white (or the colour RULE) painted magenta;
          prints per-frame pixel counts and the worst frames -> prefix_00.jpg ..., prefix.json
  spots   VIDEO (the same detection options) [--min 3] [--masks-out DIR] -o spots.json
          frames with spots: boxes, sizes, pixel count per frame; --masks-out writes a mask PNG per such frame
  strip   VIDEO --box x,y,w,h --frames a:b [--step 1] [--cols 6] [--rows 3] [--scale 1] -o prefix
          one region over many frames (frame numbers on the tiles) -> prefix_00.jpg ...

Detection (sheets / spots), per frame:
  candidates = pixels inside --box matching RULE (comma-separated conditions on h, s, v (OpenCV HSV: h 0-179,
               s / v 0-255), r, g, b and rb = r - b, e.g. "v>=140,s<=45,rb<=16" = bright, colourless, not warm)
  minus      the eroded inside of --surface-mask (the new content of the surface may be white), every --protect
             mask (dilated 2 px: real white things - notes, pearls, a bucket), and connected parts larger than
             --max-blob px (big white parts are real objects, not fringes)
  only       within --near px of the surface mask (0 = the whole box); with --figure only in a band of --band px
             around the figure's edge, judged by --band-rule (default: RULE) - grey/pink fringes next to skin need
             a looser rule there; with --raw only pixels that the composite left unchanged (|new - raw| < --same).
Mask folders: files 0001.png (sam3.py: 4 digits, 1-based) or 000001.png (near_masks.py: 6 digits, alpha = mask)
or any numbered PNGs; the LOWEST number in the folder belongs to film frame --mask-start (default 0), so 1-based and
0-based folders both work. DIR@N gives one folder its own start frame (sam3.py --from: mask 0001 = the stretch start).

Usage: uv run edge_check.py sheets film.mp4 --box 980,280,780,410 --surface-mask masks/screen -o check/edge
       uv run edge_check.py loupe raw.mp4 new.mp4 old.mp4 --frame 96 --box 1300,400,120,90 --zoom 5 -o l96.png
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import _studio
_studio.use()
import config  # noqa: E402
from encoding import video_size  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

MAGENTA = (255, 0, 255)
LABEL_H = 28                       # height of the label band above loupe panels


# ------------------------------------------------------------------ frames
def split_at(arg):
    """'path@N' -> (path, N); a plain path -> (path, None)."""
    m = re.fullmatch(r"(.+)@(-?\d+)", str(arg))
    return (m.group(1), int(m.group(2))) if m else (str(arg), None)


def read_frames(path, numbers):
    """Yield (n, BGR frame) for the given 0-based frame numbers (sorted, decoded once, exact by frame count)."""
    numbers = sorted(set(int(n) for n in numbers if n >= 0))
    if not numbers:
        return
    w, h = video_size(path)
    a, b = numbers[0], numbers[-1]
    cmd = [config.need("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf",
           f"select='between(n\\,{a}\\,{b})'", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    want, size = set(numbers), w * h * 3
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        n = a
        while n <= b:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            if n in want:
                yield n, np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
            n += 1
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def frame_count(path):
    r = subprocess.run([config.need("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "null",
                        "-", "-progress", "pipe:1", "-nostats"], capture_output=True, text=True, errors="replace")
    n = re.findall(r"frame=(\d+)", r.stdout)
    return int(n[-1]) if n else 0


def frame_range(spec, path):
    """'a:b' (inclusive; empty side = start / end of the video) -> range."""
    if spec:
        a, _, b = spec.partition(":")
        a = int(a) if a else 0
        if b:
            return range(a, int(b) + 1)
        return range(a, frame_count(path))
    return range(0, frame_count(path))


def parse_box(s, w, h):
    x, y, bw, bh = (int(v) for v in s.split(","))
    x, y = max(0, x), max(0, y)
    return x, y, max(1, min(bw, w - x)), max(1, min(bh, h - y))


# ------------------------------------------------------------------ masks
class MaskDir:
    """Numbered mask PNGs of a folder; the lowest number belongs to film frame `start`."""

    def __init__(self, arg, start=0):
        path, own = split_at(arg)
        self.path = Path(path)
        if not self.path.is_dir():
            raise SystemExit(f"mask folder not found: {self.path}")
        self.files = {int(f.stem): f for f in self.path.iterdir()
                      if f.suffix.lower() in (".png", ".jpg", ".jpeg") and f.stem.isdigit()}
        if not self.files:
            raise SystemExit(f"no numbered masks (0001.png / 000001.png) in {self.path}")
        self.first = min(self.files)
        self.start = own if own is not None else start
        self.missing = 0

    def get(self, n, shape):
        """bool mask of film frame n (resized to shape), None when the folder has no file for it."""
        f = self.files.get(self.first + n - self.start)
        if f is None:
            self.missing += 1
            return None
        m = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
        if m is None:
            return None
        if m.ndim == 3:
            m = m[..., 3] if m.shape[2] == 4 else cv2.cvtColor(m, cv2.COLOR_BGR2GRAY)
        if m.dtype != np.uint8:
            m = (m / max(1, np.iinfo(m.dtype).max) * 255).astype(np.uint8)
        if m.shape[:2] != shape[:2]:
            m = cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
        return m > 127


def disk(r):
    r = max(0, int(r))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


# ------------------------------------------------------------------ colour rule
_COND = re.compile(r"\s*(h|s|v|r|g|b|rb)\s*(>=|<=|>|<|==|=)\s*(-?\d+(?:\.\d+)?)\s*")


def parse_rule(text):
    conds = []
    for part in text.split(","):
        if not part.strip():
            continue
        m = _COND.fullmatch(part)
        if not m:
            raise SystemExit(f"bad rule part '{part}' - use e.g. \"v>=140,s<=45,rb<=16\" (keys h s v r g b rb)")
        conds.append((m.group(1), m.group(2), float(m.group(3))))
    return conds


def apply_rule(img, conds):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    f = img.astype(np.int16)
    ch = {"h": hsv[..., 0], "s": hsv[..., 1], "v": hsv[..., 2], "b": f[..., 0], "g": f[..., 1], "r": f[..., 2]}
    out = np.ones(img.shape[:2], bool)
    for k, op, val in conds:
        a = (f[..., 2] - f[..., 0]) if k == "rb" else ch[k].astype(np.int16)
        out &= {">=": a >= val, "<=": a <= val, ">": a > val, "<": a < val, "==": a == val, "=": a == val}[op]
    return out


# ------------------------------------------------------------------ detection
class Detector:
    def __init__(self, a):
        start = a.mask_start
        self.rule = parse_rule(a.white)
        self.band_rule = parse_rule(a.band_rule) if a.band_rule else self.rule
        self.surface = MaskDir(a.surface_mask, start) if a.surface_mask else None
        self.protect = [MaskDir(p, start) for p in (a.protect or [])]
        self.figure = MaskDir(a.figure, start) if a.figure else None
        self.a = a

    def detect(self, n, img, raw=None):
        """bool mask of leftover pixels in frame n (inside the box only)."""
        a, H, W = self.a, img.shape[0], img.shape[1]
        x, y, w, h = self.box
        inbox = np.zeros((H, W), bool)
        inbox[y:y + h, x:x + w] = True
        if self.figure is not None:
            fig = self.figure.get(n, img.shape)
            if fig is None:
                return np.zeros((H, W), bool)
            f8 = fig.astype(np.uint8)
            band = (cv2.dilate(f8, disk(a.band)) > 0) & ~(cv2.erode(f8, disk(2)) > 0)
            cand = apply_rule(img, self.band_rule) & band
        else:
            cand = apply_rule(img, self.rule)
        cand &= inbox
        if self.surface is not None:
            s = self.surface.get(n, img.shape)
            if s is not None:
                s8 = s.astype(np.uint8)
                cand &= ~(cv2.erode(s8, disk(2)) > 0)
                if a.near > 0:
                    cand &= cv2.dilate(s8, disk(a.near)) > 0
        for p in self.protect:
            m = p.get(n, img.shape)
            if m is not None:
                cand &= ~(cv2.dilate(m.astype(np.uint8), disk(2)) > 0)
        if raw is not None:
            cand &= np.abs(img.astype(np.int16) - raw.astype(np.int16)).max(axis=2) < a.same
        if a.max_blob > 0 and cand.any():
            k, lab, st, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), connectivity=8)
            big = np.flatnonzero(st[:, cv2.CC_STAT_AREA] > a.max_blob)
            big = big[big > 0]
            if big.size:
                cand &= ~np.isin(lab, big)
        return cand

    def run(self, video, frames):
        """Yield (n, frame, mask) for every frame."""
        W, H = video_size(video)
        self.box = parse_box(self.a.box, W, H) if self.a.box else (0, 0, W, H)
        raws = read_frames(self.a.raw, frames) if self.a.raw else None
        for n, img in read_frames(video, frames):
            raw = None
            if raws is not None:
                for rn, r in raws:
                    if rn == n:
                        raw = r
                        break
            yield n, img, self.detect(n, img, raw)


def components(mask, min_px):
    k, lab, st, cen = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    out = [{"px": int(st[i, 4]), "box": [int(st[i, 0]), int(st[i, 1]), int(st[i, 2]), int(st[i, 3])],
            "centre": [round(float(cen[i, 0]), 1), round(float(cen[i, 1]), 1)]} for i in range(1, k) if st[i, 4] >= min_px]
    return sorted(out, key=lambda c: -c["px"])


def text(img, s, org, scale=0.7, colour=(0, 255, 255)):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, colour, 2, cv2.LINE_AA)


def grid(tiles, cols):
    tiles = list(tiles)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    return np.vstack([np.hstack(tiles[r:r + cols]) for r in range(0, len(tiles), cols)])


def print_counts(counts, worst=10):
    hit = [(n, c) for n, c in counts if c]
    print(f"{len(hit)} of {len(counts)} frames with leftovers")
    if hit:
        print("per frame (frame:px): " + " ".join(f"{n}:{c}" for n, c in hit))
        top = sorted(hit, key=lambda t: -t[1])[:worst]
        print("worst frames: " + ", ".join(f"{n} ({c} px)" for n, c in top))


# ------------------------------------------------------------------ commands
def cmd_sheets(a):
    frames = frame_range(a.frames, a.video)
    det = Detector(a)
    pre = Path(a.out)
    pre.parent.mkdir(parents=True, exist_ok=True)
    tiles, counts, rows, sheets = [], [], [], []

    def flush():
        if tiles:
            f = Path(f"{pre}_{len(sheets):02d}.jpg")
            cv2.imwrite(str(f), grid(tiles, a.cols), [cv2.IMWRITE_JPEG_QUALITY, 88])
            sheets.append(str(f))
            tiles.clear()

    for n, img, m in det.run(a.video, frames):
        x, y, w, h = det.box
        px = int(m.sum())
        comps = components(m, a.min)
        counts.append((n, px))
        rows.append({"frame": n, "px": px, "spots": len(comps)})
        shown = img.copy()
        if px:
            shown[cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = MAGENTA
        t = shown[y:y + h, x:x + w]
        s = a.width / w
        t = cv2.resize(t, (a.width, max(1, round(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_NEAREST)
        text(t, f"{n}" + (f"  {px} px" if px else ""), (6, 24), colour=(0, 255, 255) if not px else (255, 0, 255))
        tiles.append(t)
        if len(tiles) == a.per:
            flush()
    flush()
    if not counts:
        raise SystemExit("no frames decoded - check --frames")
    worst = sorted((r for r in rows if r["px"]), key=lambda r: -r["px"])[:10]
    info = {"video": str(a.video), "box": list(det.box), "rule": a.white, "band_rule": a.band_rule,
            "frames": rows, "worst": [r["frame"] for r in worst], "sheets": [Path(s).name for s in sheets],
            "missing_masks": {d.path.name: d.missing for d in [det.surface, det.figure, *det.protect] if d and d.missing}}
    Path(f"{pre}.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print_counts(counts)
    if info["missing_masks"]:
        print(f"NOTE: frames without a mask file: {info['missing_masks']} (check --mask-start / DIR@N)")
    print(f"-> {len(sheets)} sheet(s) {pre}_00.jpg ... ({a.per} frames each) and {pre}.json - LOOK at every sheet")


def cmd_spots(a):
    frames = frame_range(a.frames, a.video)
    det = Detector(a)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    md = Path(a.masks_out) if a.masks_out else None
    if md:
        md.mkdir(parents=True, exist_ok=True)
    res, counts = [], []
    for n, img, m in det.run(a.video, frames):
        comps = components(m, a.min)
        px = sum(c["px"] for c in comps)
        counts.append((n, px))
        if comps:
            res.append({"frame": n, "px": px, "spots": comps[:40]})
            if md:
                keep = np.zeros(m.shape, np.uint8)
                for c in comps:
                    bx, by, bw, bh = c["box"]
                    keep[by:by + bh, bx:bx + bw] |= m[by:by + bh, bx:bx + bw].astype(np.uint8)
                cv2.imwrite(str(md / f"{n:06d}.png"), keep * 255)
    out.write_text(json.dumps({"video": str(a.video), "box": list(det.box), "rule": a.white, "min_px": a.min,
                               "frames": res}, indent=1), encoding="utf-8")
    print_counts(counts)
    print(f"-> {out} ({len(res)} frames with spots)" + (f", masks in {md}" if md else ""))


def cmd_strip(a):
    frames = [n for n in frame_range(a.frames, a.video)][::a.step]
    W, H = video_size(a.video)
    x, y, w, h = parse_box(a.box, W, H)
    pre = Path(a.out)
    pre.parent.mkdir(parents=True, exist_ok=True)
    tiles = []
    for n, img in read_frames(a.video, frames):
        t = img[y:y + h, x:x + w]
        if a.scale != 1:
            t = cv2.resize(t, None, fx=a.scale, fy=a.scale,
                           interpolation=cv2.INTER_AREA if a.scale < 1 else cv2.INTER_NEAREST)
        t = np.ascontiguousarray(t)
        text(t, str(n), (4, 18), 0.5)
        tiles.append(t)
    per = a.cols * a.rows
    k = 0
    for k, i in enumerate(range(0, len(tiles), per)):
        cv2.imwrite(f"{pre}_{k:02d}.jpg", grid(tiles[i:i + per], a.cols), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"-> {(len(tiles) + per - 1) // per} strip sheet(s) {pre}_00.jpg ... ({len(tiles)} frames)")


def cmd_loupe(a):
    vids = [a.raw, a.old, a.new] if a.old else [a.raw, a.new]
    labels = a.labels.split(",") if a.labels else (["raw", "old", "new"] if a.old else ["raw", "new"])
    if len(labels) != len(vids):
        raise SystemExit(f"--labels needs {len(vids)} names")
    frames = [int(f) for f in str(a.frame).split(",")]
    mask = MaskDir(a.mask, a.mask_start) if a.mask else None
    got = {}
    for v in vids:
        path, off = split_at(v)
        off = off or 0
        got[v] = {n + off: img for n, img in read_frames(path, [f - off for f in frames])}
    rows = []
    for f in frames:
        panels = []
        for v, lab in zip(vids, labels):
            img = got[v].get(f)
            if img is None:
                raise SystemExit(f"frame {f} not in {v}")
            H, W = img.shape[:2]
            x, y, w, h = parse_box(a.box, W, H)
            z = a.zoom
            interp = cv2.INTER_NEAREST if z >= 1 else cv2.INTER_AREA
            p = cv2.resize(img[y:y + h, x:x + w], (round(w * z), round(h * z)), interpolation=interp)
            if mask is not None:
                m = mask.get(f, img.shape)
                if m is not None:
                    mz = cv2.resize(m[y:y + h, x:x + w].astype(np.uint8) * 255, (p.shape[1], p.shape[0]),
                                    interpolation=cv2.INTER_NEAREST)
                    cs, _ = cv2.findContours(mz, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
                    cv2.drawContours(p, cs, -1, (0, 255, 0), 1)
            head = np.full((LABEL_H, p.shape[1], 3), 32, np.uint8)
            text(head, f"{lab}  frame {f}", (6, 20), 0.6, (255, 255, 255))
            panels.append(np.vstack([head, p]))
        rows.append(np.hstack(panels))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pic = np.vstack(rows)
    cv2.imwrite(str(out), pic)
    print(f"-> {out} ({pic.shape[1]}x{pic.shape[0]}: {' | '.join(labels)}, zoom {a.zoom:g}, frames {frames})")


# ------------------------------------------------------------------ CLI
def detection_args(p):
    p.add_argument("video")
    p.add_argument("--box", help="x,y,w,h of the region to check (default: whole frame)")
    p.add_argument("--frames", help="a:b inclusive (default: all)")
    p.add_argument("--surface-mask", help="mask folder of the replaced surface (sam3.py / near_masks.py)")
    p.add_argument("--near", type=int, default=40, help="only within this many px of the surface mask (0 = whole box)")
    p.add_argument("--protect", nargs="*", help="mask folders of real white things to leave out")
    p.add_argument("--white", default="v>=140,s<=45", help="colour rule of a leftover (default %(default)s)")
    p.add_argument("--max-blob", type=int, default=600, help="leave out connected parts larger than this (px)")
    p.add_argument("--figure", help="figure mask folder: check only a band around the figure's edge")
    p.add_argument("--band", type=int, default=6, help="band width outside the figure edge (px)")
    p.add_argument("--band-rule", help="colour rule inside the figure band (default: --white)")
    p.add_argument("--raw", help="the raw take: count only pixels the composite left unchanged")
    p.add_argument("--same", type=int, default=40, help="with --raw: max channel difference of 'unchanged'")
    p.add_argument("--mask-start", type=int, default=0, help="film frame of the lowest-numbered mask file")
    p.add_argument("--min", type=int, default=3, help="smallest spot counted (px)")
    p.add_argument("-o", "--out", required=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("loupe", help="raw | [old |] new side by side at a zoom")
    p.add_argument("raw")
    p.add_argument("new")
    p.add_argument("old", nargs="?")
    p.add_argument("--frame", required=True, help="frame number(s), comma-separated -> one row each")
    p.add_argument("--box", required=True, help="x,y,w,h")
    p.add_argument("--zoom", type=float, default=4)
    p.add_argument("--mask", help="mask folder: outline drawn in green")
    p.add_argument("--mask-start", type=int, default=0)
    p.add_argument("--labels", help="panel names, comma-separated (default raw,old,new)")
    p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("sheets", help="contact sheets of every frame, leftovers in magenta")
    detection_args(p)
    p.add_argument("--per", type=int, default=12, help="frames per sheet")
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--width", type=int, default=780, help="tile width (px)")
    p = sub.add_parser("spots", help="spot list as JSON")
    detection_args(p)
    p.add_argument("--masks-out", help="write a mask PNG per frame with spots")
    p = sub.add_parser("strip", help="one region over many frames")
    p.add_argument("video")
    p.add_argument("--box", required=True)
    p.add_argument("--frames", required=True, help="a:b inclusive")
    p.add_argument("--step", type=int, default=1)
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--rows", type=int, default=3)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("-o", "--out", required=True)
    a = ap.parse_args(argv)
    {"loupe": cmd_loupe, "sheets": cmd_sheets, "spots": cmd_spots, "strip": cmd_strip}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
