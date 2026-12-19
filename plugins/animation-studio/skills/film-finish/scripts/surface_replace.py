# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Replace a surface in a finished AI take with own content while the figures stay in front of it: a cinema screen
gets a film or silent-film intertitles, a monitor gets text, a blackboard gets chalk handwriting written on the words.

  uv run surface_replace.py screen take.mp4 out.mp4 --surface masks/screen --figure masks/woman [--matte masks/matte]
                            [--protect masks/pearls:9 ...] [--fast masks/can] (--content film.mp4|pic.png | --cards cards.json)
                            [--edge-bottom] [--place track|still|mask|x,y,x,y,x,y,x,y]
  uv run surface_replace.py quad take.mp4 out.mp4 --find dark|bright|green|hsv:h0,s0,v0,h1,s1,v1
                            (--content film.mp4|pic.png | --text "line|line|line") [--track blob|camera|still]
                            [--start-quad x,y,x,y,x,y,x,y] [--occluder masks/woman ...] [--cursor]
  uv run surface_replace.py chalk take.mp4 out.mp4 --words words.json [--find green] [--track still]
  common: [--frames a:b] [--at SONG_S] [--seed 7] [--crf 14] [--sheet sheet.png] [--tune key=value ...] [--replace]

screen  A surface given by masks per frame (ai-video sam3.py video --out <folder>: 0001.png ..., grey or --alpha;
        near_masks.py --kind matte: 000001.png RGBA, alpha = foreground; both numberings are read, 1 = frame 0, or
        --mask-offset K when the masks start at frame K). The content is PROJECTED onto the surface, not pasted:
        out = in*(1-a) + content * clip(in/white, 0, 1.12) * a, so the screen's own light, shadows and the motion blur
        of everything in front stay. Then the rules that fixed real artefacts: the surface mask is led up to the
        figures (SAM leaves a seam of a few pixels and does not fill small see-throughs), soft-edge un-mixing with the
        matte, a last repair of white leftovers, the fringe rule (1-3 px at a figure that still hold screen white get
        the colour of the figure's inside mixed with the content), arm/hand edge un-mixing (alpha from the colour:
        the pixel lies on the line screen white -> nearest inside colour of skin/dress) and white gaps inside the
        figure mask (fingers, between arm and body). --edge-bottom measures the screen's straight bottom edge per
        frame (a ledge below it gets its own pixels back). --protect = white things in front that must stay (sheet
        music, pearls, a bucket); DIR:N grows that mask by N px. --fast = a fast-moving thing (also protected): the
        screen smeared into its blur counts as screen. The content is placed with a quad: `track` (found by colour in
        frame 0, followed by the wall around it, pulled to its top-left corner), `still` (median quad, camera does not
        move), `mask` (fitted to the surface mask per frame) or four corners by hand.
        --cards cards.json = intertitles of a silent film on the screen (dark card, ornament frame, flicker, grain,
        scratches, unsteady frame); the words appear when they are sung.
quad    A plain bright / dark / green quad (monitor, board, sign) found by colour per frame; the colour test itself
        keeps things in front out, --occluder masks add figures. --track blob (default: followed by the surround,
        snapped to the coloured blob where it is free and rectangular), camera, still. Content: a picture or video
        warped in with perspective, or text lines (--text "a|b", monospace, green glow; --cursor blinks "_").
chalk   Handwriting written stroke by stroke on a board (default: green, still camera) on word times. Every word
        starts at its time and is written letter by letter (<= 0.1 s a letter), each letter along its shape from the
        top left; a fresh stroke flashes, a page that follows is preceded by a sponge wipe (a haze stays).

cards.json / words.json: either pages {"pages": [{"rows": ["Als der Film", "zu sprechen anfing,"], "times": [s per
word]}]} or a list of words [{"word": "Als", "start": 12.3, "page": 0, "row": 0}, ...] ("t" for "start"; without "row"
the words are wrapped to the width; a song_sheet.json with "words" works too). Times are seconds from the take's first
frame, or song seconds when --at gives the song time of that frame.
--frames a:b renders only frames a..b-1 (the output then has b-a frames; tracking still starts at frame 0).
--tune key=value overrides a threshold (list: --tune help). Defaults are the values tuned on a real film (1920x1080).
Never overwrites an output without --replace. Sound of the take is copied (cut to --frames).
Check every frame afterwards on sheets (video-review edge_check.py: magenta sheets / loupe) - see
references/surface-replace.md.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import _studio

_studio.use()
from encoding import h264, video_size  # noqa: E402
from media import ffmpeg, has_audio, video_fps  # noqa: E402

# Thresholds tuned on a real film (cinema screen, 1920x1080, AI take). Override with --tune key=value.
TUNE = {
    "warm": (16.0, "R-B above this = warm (skin, beaks, paper): never screen white"),
    "shrink": (5, "figure masks are 1-2 px too fat: erode by this (px, odd) before counting outside pixels"),
    "soft": (0.8, "blur (sigma px) of the refined surface mask"),
    "grow": (4, "steps (2 px each) the surface mask grows over bright, not warm pixels"),
    "bright_v": (170, "HSV value of screen white"),
    "edge_s": (40, "max saturation of mixed edge pixels right at the mask"),
    "hole_v": (165, "min value of a see-through hole"),
    "hole_max": (12000, "max area (px) of a see-through hole"),
    "hole_spread": (7.0, "max texture (grey std) of a see-through hole"),
    "hole_diff": (22.0, "max difference to the screen brightness nearby of a hole"),
    "wide": (0, "extra growth steps over bright calm pixels up to the frame of the screen"),
    "wide_spread": (8.0, "max texture of those pixels"),
    "white": (220.0, "level of screen white: content * in/white"),
    "gain_max": (1.12, "max brightness gain of the projection"),
    "matte_front": (60, "matte alpha above this = something in front"),
    "head": (0.2, "white gaps inside the figure are filled only below this share of its height (not in the hair)"),
    "unmix_contrast": (45.0, "min colour distance figure-inside to screen white for arm un-mixing"),
    "dark_v": (62, "find=dark: max HSV value of the screen"),
    "not_blue": (9.0, "find=dark: B-R above this is a (blue) figure, not the screen; 0 = off"),
    "cover_dark": (80.0, "find=dark: content fades out above this grey level (a blurred arm in front)"),
    "letter_s": (0.1, "chalk: max seconds per letter"),
}
T = {k: v[0] for k, v in TUNE.items()}
FONT_DIRS = ["C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/",
             "/System/Library/Fonts/Supplemental/", "/Library/Fonts/"]
FACES = {"card": ["georgiab.ttf", "Georgia Bold.ttf", "DejaVuSerif-Bold.ttf", "Times New Roman Bold.ttf"],
         "chalk": ["segoeprb.ttf", "segoepr.ttf", "comicbd.ttf", "DejaVuSans-Bold.ttf"],
         "mono": ["consolab.ttf", "DejaVuSansMono-Bold.ttf", "Courier New Bold.ttf", "courbd.ttf"]}
K = lambda n: np.ones((n, n), np.uint8)                                          # noqa: E731


# ------------------------------------------------------------------ input / output
def font(name, kind, px):
    for n in ([name] if name else FACES[kind]):
        if Path(n).is_file():
            return ImageFont.truetype(str(n), px)
        for d in FONT_DIRS:
            if Path(d + n).exists():
                return ImageFont.truetype(d + n, px)
    if name:
        raise SystemExit(f"font {name} not found (a file path or the file name of an installed font)")
    return ImageFont.load_default(px)


class Frames:
    """Frames of a video as BGR uint8 arrays, one after the other (ffmpeg pipe), optionally scaled."""

    def __init__(self, path, size=None):
        self.w, self.h = size or video_size(path)
        vf = ["-vf", f"scale={self.w}:{self.h}"] if size else []
        self.p = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(path), *vf, "-f", "rawvideo", "-pix_fmt", "bgr24",
                                   "-"], stdout=subprocess.PIPE)
        self.last = None

    def read(self):
        n = self.w * self.h * 3
        raw = self.p.stdout.read(n)
        if len(raw) < n:
            return None
        self.last = np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 3)
        return self.last

    def close(self):
        if self.p.poll() is None:            # stopped early (--frames): no broken-pipe messages from the decoder
            self.p.kill()
        self.p.stdout.close()
        self.p.wait()


def imread(path, flags=cv2.IMREAD_UNCHANGED):
    return cv2.imdecode(np.fromfile(str(path), np.uint8), flags)        # also paths with umlauts on Windows


class Masks:
    """A folder of masks per frame: 0001.png (sam3.py) or 000001.png (near_masks.py), 1 = frame 0 (+ offset).
    Grey (white = the thing) or RGBA (alpha = the thing)."""

    def __init__(self, spec, offset=0, size=None):
        folder, grow = str(spec), 0
        head, sep, tail = folder.rpartition(":")
        if sep and tail.isdigit() and not Path(folder).is_dir():          # DIR:9 = grow by 9 px
            folder, grow = head, int(tail)
        self.dir, self.grow, self.offset, self.size = Path(folder), grow, offset, size
        if not self.dir.is_dir():
            raise SystemExit(f"mask folder not found: {self.dir}")

    def get(self, n):
        k = n - self.offset + 1
        if k < 1:
            return None
        for name in (f"{k:04d}.png", f"{k:06d}.png"):
            p = self.dir / name
            if p.exists():
                m = imread(p)
                if m.ndim == 3:
                    m = m[..., 3] if m.shape[2] == 4 else cv2.cvtColor(m, cv2.COLOR_BGR2GRAY)
                if m.dtype != np.uint8:
                    m = (m / 257).astype(np.uint8)
                if self.size and m.shape[:2] != (self.size[1], self.size[0]):
                    m = cv2.resize(m, self.size, interpolation=cv2.INTER_LINEAR)
                return m
        return None

    def binary(self, n):
        m = self.get(n)
        if m is None:
            return None
        b = (m > 127).astype(np.uint8) * 255
        return cv2.dilate(b, K(self.grow)) if self.grow > 1 else b


# ------------------------------------------------------------------ finding and following a quad
def colour_mask(img, find):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    if find == "bright":
        return cv2.inRange(hsv, (0, 0, 170), (180, 60, 255))
    if find == "green":
        return cv2.inRange(hsv, (68, 40, 12), (102, 255, 190))
    if find.startswith("hsv:"):
        v = [int(x) for x in find[4:].split(",")]
        return cv2.inRange(hsv, tuple(v[:3]), tuple(v[3:]))
    if find != "dark":
        raise SystemExit(f"--find {find}: bright, dark, green or hsv:h0,s0,v0,h1,s1,v1")
    # dark, but not blue: a dark blue dress in front stays in front of a black monitor
    m = cv2.inRange(hsv, (0, 0, 0), (180, 255, int(T["dark_v"])))
    if T["not_blue"] > 0:
        b = img.astype(np.float32)
        blue = (cv2.blur(b[..., 0] - b[..., 2], (7, 7)) > T["not_blue"]).astype(np.uint8) * 255
        m = cv2.bitwise_and(m, cv2.bitwise_not(cv2.dilate(blue, K(5))))
    # small dark islands beside the screen (a dress between a towel) are not part of it: narrow bridges do not count
    # as a connection; tall narrow islands are never a piece of the screen
    opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, K(7))
    n, lab, st, _ = cv2.connectedComponentsWithStats(opened)
    if n > 1:
        big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        drop = np.zeros_like(m)
        for k in range(1, n):
            if k == big or st[k, cv2.CC_STAT_AREA] >= 0.12 * st[big, cv2.CC_STAT_AREA]:
                continue
            if st[k, cv2.CC_STAT_HEIGHT] > 1.2 * st[k, cv2.CC_STAT_WIDTH]:
                drop[lab == k] = 255
        m[cv2.dilate(drop, K(15)) > 0] = 0
    return m


def _line(u, v, tol=2.5, slope=9.0):
    """Robust line v = a*u + b through points of which many may be covered / wrong (RANSAC)."""
    if len(u) < 20:
        return None
    r = np.random.default_rng(1)
    best, bn = None, 0
    for _ in range(300):
        i, j = r.integers(0, len(u), 2)
        if abs(u[i] - u[j]) < 20:
            continue
        a = (v[j] - v[i]) / (u[j] - u[i])
        if abs(a) > slope:
            continue
        b = v[i] - a * u[i]
        n = int((np.abs(a * u + b - v) < tol).sum())
        if n > bn:
            best, bn = (a, b), n
    if best is None or bn < 15:
        return None
    good = np.abs(best[0] * u + best[1] - v) < tol
    a, b = np.polyfit(u[good], v[good], 1)
    return float(a), float(b)


def quad_of(mask, ratio=None):
    """The surface as a quad (top left, top right, bottom right, bottom left) from its four edges: a robust line
    through the outermost pixels of the biggest blob of the mask, covered parts drop out. A right edge outside the
    picture is completed from the last measured aspect ratio. -> (corners or None, ratio)"""
    Hh, Ww = mask.shape[:2]
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, K(7))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None, ratio
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    f = lab == k
    x0, y0, bw, bh = st[k, :4]
    sp = np.arange(x0 + int(bw * 0.06), x0 + int(bw * 0.94))
    ze = np.arange(y0 + int(bh * 0.06), y0 + int(bh * 0.94))
    sp, ze = sp[f[:, sp].any(0)], ze[f[ze].any(1)]
    top = _line(sp.astype(float), f[:, sp].argmax(0).astype(float))
    bottom = _line(sp.astype(float), (Hh - 1 - f[::-1][:, sp].argmax(0)).astype(float))
    left = _line(ze.astype(float), f[ze].argmax(1).astype(float))
    rx = (Ww - 1 - f[ze][:, ::-1].argmax(1)).astype(float)
    right = None if (rx >= Ww - 4).mean() > 0.4 else _line(ze.astype(float), rx)
    if top is None or bottom is None or left is None:
        return None, ratio

    def cross(h, v):          # h: y = a x + b ; v: x = c y + d
        a, b = h
        c, d = v
        y = (a * d + b) / (1 - a * c)
        return np.float32([c * y + d, y])
    tl, bl = cross(top, left), cross(bottom, left)
    if right is not None:
        tr, br = cross(top, right), cross(bottom, right)
        ratio = float((np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / (2 * np.linalg.norm(bl - tl)))
    elif ratio is not None:
        hgt = np.linalg.norm(bl - tl)
        ro = np.float32([1, top[0]]) / np.hypot(1, top[0])
        ru = np.float32([1, bottom[0]]) / np.hypot(1, bottom[0])
        tr, br = tl + ro * ratio * hgt, bl + ru * ratio * hgt
    else:
        return None, ratio
    return np.float32([tl, tr, br, bl]), ratio


def corner_tl(mask):
    """Top-left corner of the surface from its top and left edge (nearly level / nearly upright), else None."""
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, K(7))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    f = lab == k
    x0, y0, bw, bh = st[k, :4]
    sp = np.arange(x0 + int(bw * 0.06), x0 + int(bw * 0.94))
    ze = np.arange(y0 + int(bh * 0.04), y0 + int(bh * 0.7))
    sp, ze = sp[f[:, sp].any(0)], ze[f[ze].any(1)]
    top = _line(sp.astype(float), f[:, sp].argmax(0).astype(float), slope=0.2)
    left = _line(ze.astype(float), f[ze].argmax(1).astype(float), slope=0.1)
    if top is None or left is None:
        return None
    y = (top[0] * left[1] + top[1]) / (1 - top[0] * left[0])
    return np.float32([left[0] * y + left[1], y])


def blob_quad(mask, at):
    """Coloured blob under the point at=(x, y) as a rotated rectangle: (quad, blob area, rectangle area) or None."""
    m = cv2.morphologyEx(mask, cv2.MORPH_OPEN, K(5))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    k = lab[int(np.clip(at[1], 0, m.shape[0] - 1)), int(np.clip(at[0], 0, m.shape[1] - 1))]
    if k == 0:
        return None
    (c, (rw, rh), ang) = cv2.minAreaRect(cv2.findNonZero((lab == k).astype(np.uint8)))
    if rw < rh:
        rw, rh, ang = rh, rw, ang + 90
    a = np.radians((ang + 90) % 180 - 90)
    ux, uy, c = np.float32([np.cos(a), np.sin(a)]), np.float32([-np.sin(a), np.cos(a)]), np.float32(c)
    q = np.float32([c - ux * rw / 2 - uy * rh / 2, c + ux * rw / 2 - uy * rh / 2, c + ux * rw / 2 + uy * rh / 2,
                    c - ux * rw / 2 + uy * rh / 2])
    return q, float(st[k, cv2.CC_STAT_AREA]), rw * rh


def _flow(old, new, field, win, pts=600, dist=7):
    """Similarity transform old -> new from Lucas-Kanade features in `field` (forward-backward checked), or None."""
    p = cv2.goodFeaturesToTrack(old, pts, 0.004, dist, mask=field)
    if p is None or len(p) < 10:
        return None
    p1, s1, _ = cv2.calcOpticalFlowPyrLK(old, new, p, None, winSize=(win, win), maxLevel=3)
    p0, s0, _ = cv2.calcOpticalFlowPyrLK(new, old, p1, None, winSize=(win, win), maxLevel=3)
    good = (s1.ravel() == 1) & (s0.ravel() == 1) & (np.abs(p - p0).reshape(-1, 2).max(1) < 0.5)
    if good.sum() < 10:
        return None
    M, _ = cv2.estimateAffinePartial2D(p[good], p1[good], method=cv2.RANSAC, ransacReprojThreshold=1.5)
    return M


def track(path, how, find, end, start_quad=None):
    """Quad of every frame 0..end-1.
    still   one quad (median of the measurements on every 4th frame of the whole take): fixed camera.
    camera  measured in frame 0, then the wall around the surface followed frame by frame (features above and beside
            it, the empty surface left out), drift pulled to the measured top-left corner.
    blob    followed by its surround; where the coloured blob is free and rectangular the quad is set onto it
            (a figure in front: the following holds)."""
    src = Frames(path)
    if how == "still":
        qs, n = [], 0
        while (b := src.read()) is not None:
            if n % 4 == 0:
                q = quad_of(colour_mask(b, find))[0]
                if q is not None:
                    qs.append(q)
            n += 1
        src.close()
        if start_quad is not None:
            return [start_quad] * end
        if not qs:
            raise SystemExit(f"no {find} surface found in any frame - give --start-quad or another --find")
        return [np.median(np.stack(qs), axis=0).astype(np.float32)] * end
    first = src.read()
    q = start_quad if start_quad is not None else quad_of(colour_mask(first, find))[0]
    if q is None:
        raise SystemExit(f"no {find} surface found in frame 0 - give --start-quad x,y,x,y,x,y,x,y")
    q = np.float32(q)
    out, old = [q.copy()], cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    Hh, Ww = old.shape
    while len(out) < end and (b := src.read()) is not None:
        new = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        x0, y0, x1, y1 = q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()
        bw, bh = x1 - x0, y1 - y0
        field = np.zeros_like(old)
        if how == "camera":
            field[int(max(0, y0 - 0.45 * bh)):int(max(1, y0 + 0.5 * bh)), int(max(0, x0 - 0.3 * bw)):int(min(Ww, x1 + 0.3 * bw))] = 255
            field[int(max(0, y0 + 0.06 * bh)):int(y0 + 0.5 * bh), int(max(0, x0 + 0.05 * bw)):int(max(1, x1 - 0.05 * bw))] = 0
            M = _flow(old, new, field, 27)
        else:
            field[int(max(0, y0 - 0.8 * bh)):int(min(Hh, y1 + 0.9 * bh)), int(max(0, x0 - 0.6 * bw)):int(min(Ww, x1 + 0.6 * bw))] = 255
            M = _flow(old, new, field, 25, pts=500, dist=6)
        if M is not None:
            q = cv2.transform(q.reshape(-1, 1, 2), M).reshape(4, 2)
        cm = colour_mask(b, find)
        if how == "camera":
            e = corner_tl(cm)
            if e is not None and np.abs(e - q[0]).max() < 40:
                q = q + (e - q[0]) * 0.5
        else:
            f = blob_quad(cm, q.mean(0))
            if f is not None:
                fq, fa, rect = f
                own = cv2.contourArea(q.astype(np.float32))
                if fa / max(rect, 1) > 0.9 and 0.8 < rect / max(own, 1) < 1.25 and np.abs(fq - q).max() < 0.25 * bw:
                    q = q + (fq - q) * 0.6
        out.append(q.copy())
        old = new
    src.close()
    while len(out) < end:
        out.append(out[-1])
    return out


# ------------------------------------------------------------------ pages of words (cards, chalk)
def load_pages(path, at):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(d, dict) and "pages" in d:
        d = d["pages"]
    elif isinstance(d, dict) and "words" in d:
        d = d["words"]
    if not isinstance(d, list) or not d:
        raise SystemExit(f"{path}: expected {{\"pages\": [...]}} or a list of words")
    pages = []
    if "rows" in d[0]:
        for i, p in enumerate(d):
            rows = [r.split() for r in p["rows"]]
            times = [float(t) - at for t in p["times"]]
            if len(times) != sum(len(r) for r in rows):
                raise SystemExit(f"{path}: page {i} has {sum(len(r) for r in rows)} words but {len(times)} times")
            pages.append({"rows": rows, "times": times})
        return pages
    by = {}
    for w in d:
        t = w.get("start", w.get("t"))
        if t is None or "word" not in w:
            raise SystemExit(f"{path}: every word needs \"word\" and \"start\" (or \"t\"): {w}")
        by.setdefault(int(w.get("page", 0)), []).append((float(t) - at, int(w.get("row", -1)), w["word"]))
    for k in sorted(by):
        ws = sorted(by[k])
        if all(r >= 0 for _, r, _ in ws):
            rows = [[x for _, r, x in ws if r == rr] for rr in sorted({r for _, r, _ in ws})]
        else:
            rows = None                                              # wrapped to the width at layout
        pages.append({"rows": rows, "words": [x for _, _, x in ws], "times": [t for t, _, _ in ws]})
    return pages


def layout(page, kind, cw, ch, fontname):
    """(font, rows of words, top y, row step) - card: serif bold up to 80 % of the width; chalk: script up to 90 %."""
    gr, wide, step, top = (round(ch * 0.115), 0.8, 1.3, 0.085) if kind == "card" else (round(ch * 0.2), 0.9, 1.45, 0.2)
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    rows = page["rows"]
    if rows is None:
        f, rows, cur = font(fontname, kind, gr), [], []
        for w in page["words"]:
            if cur and d.textlength(" ".join(cur + [w]), font=f) > cw * wide:
                rows.append(cur)
                cur = []
            cur.append(w)
        rows.append(cur)
        page["rows"] = rows
    f = font(fontname, kind, gr)
    while gr > 8 and max(d.textlength(" ".join(r), font=f) for r in rows) > cw * wide:
        gr -= 2
        f = font(fontname, kind, gr)
    return f, rows, ch * top, gr * step


def card_text(page, shown, cw, ch, fontname):
    """Lettering of an intertitle with the first `shown` words, 0..1."""
    f, rows, y, step = layout(page, "card", cw, ch, fontname)
    im = Image.new("L", (cw, ch), 0)
    d = ImageDraw.Draw(im)
    n = 0
    for r in rows:
        x = (cw - d.textlength(" ".join(r), font=f)) / 2
        for w in r:
            if n < shown:
                d.text((x, y), w, font=f, fill=255)
            x += d.textlength(w + " ", font=f)
            n += 1
        y += step
    return np.asarray(im, np.float32) / 255


def card_blank(cw, ch):
    """Empty silent-film intertitle: nearly black, lighter in the middle, ornament frame. -> (ground, frame 0..1)"""
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    r = np.hypot((xx - cw / 2) / (cw / 2), (yy - ch / 2) / (ch / 2))
    ground = 30 - 16 * np.clip(r, 0, 1.3) ** 2
    im = Image.new("L", (cw, ch), 0)
    d = ImageDraw.Draw(im)
    a, b = round(cw * 0.035), round(cw * 0.05)
    d.rectangle((a, a, cw - a, ch - a), outline=210, width=max(2, cw // 300))
    d.rectangle((b, b, cw - b, ch - b), outline=150, width=max(1, cw // 600))
    for ex, ey in ((b, b), (cw - b, b), (cw - b, ch - b), (b, ch - b)):
        s = round(cw * 0.03)
        d.ellipse((ex - s, ey - s, ex + s, ey + s), outline=190, width=max(2, cw // 400))
        d.ellipse((ex - s // 3, ey - s // 3, ex + s // 3, ey + s // 3), fill=200)
    return ground, np.asarray(im, np.float32) / 255


def _stroke_order(m):
    """Order in which a letter is written: path along the shape from the start at the top left, 0..1 per pixel.
    Separate parts (i dot, umlaut dots) come afterwards, left to right."""
    n, lab = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    total = float(m.sum())
    parts = sorted(range(1, n), key=lambda k: (-(lab == k).sum() if (lab == k).sum() > 0.25 * total else 0,
                                                np.nonzero(lab == k)[1].min()))
    out, pos = np.full(m.shape, np.inf, np.float32), 0.0
    for k in parts:
        ys, xs = np.nonzero(lab == k)
        i0 = int(np.argmin(xs + ys))
        dist = np.full(m.shape, -1, np.int32)
        dist[ys[i0], xs[i0]] = 0
        ring = [(ys[i0], xs[i0])]
        while ring:
            nxt = []
            for y, x in ring:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < m.shape[0] and 0 <= xx < m.shape[1] and lab[yy, xx] == k and dist[yy, xx] < 0:
                            dist[yy, xx] = dist[y, x] + 1
                            nxt.append((yy, xx))
            ring = nxt
        share = len(ys) / total
        out[ys, xs] = pos + dist[ys, xs] / max(1, dist.max()) * share
        pos += share
    return out


def chalk_plan(page, cw, ch, fontname, seed):
    """Chalk lettering of a page -> (lettering 0..1, time map: second at which each pixel is written).
    Every word is written from its time letter by letter and is done before the next one starts."""
    f, rows, y, step = layout(page, "chalk", cw, ch, fontname)
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    times = page["times"]
    full, when = np.zeros((ch, cw), np.float32), np.full((ch, cw), np.inf, np.float32)
    n = 0
    for r in rows:
        x = (cw - d.textlength(" ".join(r), font=f)) / 2
        for w in r:
            t0 = times[n]
            air = (times[n + 1] - t0) * 0.92 if n + 1 < len(times) else 9.0
            dur = min(air, T["letter_s"] * len(w))
            for i, c in enumerate(w):
                im = Image.new("L", (cw, ch), 0)
                ImageDraw.Draw(im).text((x + d.textlength(w[:i], font=f), y), c, font=f, fill=255)
                b = np.asarray(im, np.float32) / 255
                m = b > 0.25
                if m.any():
                    ys, xs = np.nonzero(m)
                    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
                    tt = t0 + (i + _stroke_order(m[y0:y1, x0:x1])) / len(w) * dur
                    when[y0:y1, x0:x1] = np.minimum(when[y0:y1, x0:x1], tt)
                full = np.maximum(full, b)
            x += d.textlength(w + " ", font=f)
            n += 1
        y += step
    # spread the times onto the soft rim of the letters (nearest written point)
    known = np.isfinite(when)
    zmax = np.where(known, when, -1e9)
    for _ in range(4):
        zmax = np.where(known, when, cv2.dilate(zmax, K(3)))
        known = zmax > -1e8
        when = np.where(known, zmax, np.inf).astype(np.float32)
    grain = cv2.GaussianBlur(np.random.default_rng(seed).random((ch, cw)).astype(np.float32), (0, 0), 0.8)
    full = np.clip(cv2.GaussianBlur(full, (0, 0), 0.8) * (0.55 + 0.9 * grain), 0, 1)     # chalk: grainy, not opaque
    return full, when


def active_page(pages, t):
    """Index of the page whose first word has started (the latest one), else None."""
    k = None
    for i, p in enumerate(pages):
        if t >= p["times"][0] - 0.05:
            k = i
    return k


# ------------------------------------------------------------------ screen: the tuned compositing
def refine_surface(img, ms, protect, fast, figure, front):
    """Lead the surface mask up to the figures: SAM leaves a seam of a few pixels around everything in front and does
    not fill small see-throughs (chair backs, between arm and body).
    - seam: the mask grows a few pixels over everything bright and not warm (skin and beaks stay).
    - see-throughs: small, calm islands as bright as the screen nearby inside its hull are added."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    bf = img.astype(np.float32)
    warm = cv2.dilate((cv2.blur(bf[..., 2] - bf[..., 0], (3, 3)) > T["warm"]).astype(np.uint8) * 255, K(3))
    bright = cv2.bitwise_and(cv2.inRange(hsv, (0, 0, int(T["bright_v"])), (180, 70, 255)), cv2.bitwise_not(warm))
    m = (ms > 127).astype(np.uint8) * 255
    k5 = K(5)
    edge = cv2.inRange(hsv, (0, 0, 195), (180, int(T["edge_s"]), 255))    # mixed pixels screen/skin right at the edge
    for j in range(int(T["grow"])):
        m = cv2.bitwise_or(m, cv2.bitwise_and(cv2.dilate(m, k5), cv2.bitwise_or(bright, edge) if j < 2 else bright))
    pts = cv2.findNonZero(m)
    if pts is not None:
        hull = np.zeros_like(m)
        cv2.fillConvexPoly(hull, cv2.convexHull(pts), 255)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        spread = np.sqrt(np.maximum(cv2.blur(g * g, (7, 7)) - cv2.blur(g, (7, 7)) ** 2, 0))
        # screen brightness nearby (mean over the sure mask): a see-through is as bright as the screen beside it,
        # bare metal (a tin can) is not
        mf = (m > 0).astype(np.float32)
        wgt = cv2.blur(mf, (81, 81))
        near = cv2.blur(g * mf, (81, 81)) / np.maximum(wgt, 1e-4)
        cand = cv2.bitwise_and(cv2.inRange(hsv, (0, 0, int(T["hole_v"])), (180, 34, 255)),
                               cv2.bitwise_and(hull, cv2.bitwise_not(warm)))
        cand[(wgt < 0.04) | (np.abs(g - near) > T["hole_diff"])] = 0
        cand = cv2.bitwise_and(cand, cv2.bitwise_not(protect))
        cand = cv2.bitwise_and(cand, cv2.bitwise_not(m))
        n, lab, st, _ = cv2.connectedComponentsWithStats(cand)
        add = np.zeros_like(m)
        for k in range(1, n):
            a = st[k, cv2.CC_STAT_AREA]
            if 12 <= a <= T["hole_max"]:
                f = lab == k
                if np.median(spread[f]) < T["hole_spread"] and np.median(hsv[..., 1][f]) <= 26:
                    add[f] = 255
                elif a <= 4000 and np.median(hsv[..., 2][f]) >= 195 and np.median(hsv[..., 1][f]) <= 26:
                    add[f] = 255              # narrow wedges (between arm and body, between chair legs): screen bright
        m = cv2.bitwise_or(m, add)
        for _ in range(2):
            m = cv2.bitwise_or(m, cv2.bitwise_and(cv2.dilate(m, k5), cv2.bitwise_or(bright, edge)))
        further = cv2.bitwise_and(cv2.bitwise_and(bright, (spread < T["wide_spread"]).astype(np.uint8) * 255),
                                  cv2.bitwise_not(protect))
        for _ in range(int(T["wide"])):           # up to the frame of the screen, never over the protected things
            new = cv2.bitwise_or(m, cv2.bitwise_and(cv2.dilate(m, k5), further))
            if cv2.countNonZero(new) == cv2.countNonZero(m):
                break
            m = new
        for _ in range(2):
            m = cv2.bitwise_or(m, cv2.bitwise_and(cv2.dilate(m, k5), cv2.bitwise_and(bright, cv2.bitwise_not(protect))))
    if fast is not None and cv2.countNonZero(fast):
        # around a fast thing the screen is smeared into its blur: close to it every bright, not warm pixel counts
        # as screen, even at half the brightness
        zone = cv2.bitwise_and(cv2.dilate(fast, K(41)), cv2.dilate(m, K(15)))
        fringe = cv2.bitwise_and(cv2.inRange(hsv, (0, 0, 150), (180, 60, 255)), cv2.bitwise_not(warm))
        m = cv2.bitwise_or(m, cv2.bitwise_and(cv2.bitwise_and(zone, fringe), cv2.bitwise_not(fast)))
    if figure is not None and cv2.countNonZero(figure):
        # light seam around the figure: close to it every not dark, not warm mixed pixel still counts as screen
        zone = cv2.bitwise_and(cv2.dilate(figure, K(9)), cv2.dilate(m, K(7)))
        seam = cv2.bitwise_and(cv2.inRange(hsv, (0, 0, 95), (180, 60, 255)), cv2.bitwise_not(warm))
        m = cv2.bitwise_or(m, cv2.bitwise_and(zone, seam))
        # also the warm mixed pixels (skin/screen) right outside the (too fat) figure mask
        outside = cv2.bitwise_and(cv2.bitwise_and(zone, cv2.bitwise_not(cv2.erode(figure, K(int(T["shrink"]))))),
                                  cv2.inRange(hsv, (0, 0, 95), (180, 255, 255)))
        m = cv2.bitwise_or(m, outside)
    if front is not None and cv2.countNonZero(front):
        # light seam around everything else in front (chairs, a desk): close to the matte pale pixels count too
        nearf = cv2.dilate(front, K(9))
        pale = cv2.bitwise_and(cv2.inRange(hsv, (0, 0, 150), (180, 45, 255)), cv2.bitwise_not(warm))
        for _ in range(2):
            m = cv2.bitwise_or(m, cv2.bitwise_and(cv2.bitwise_and(cv2.dilate(m, k5), nearf), pale))
    return cv2.bitwise_and(m, cv2.bitwise_not(cv2.erode(protect, K(5))))


def _median_nearest(a, size=15):
    pad = size // 2
    return np.median(np.lib.stride_tricks.sliding_window_view(np.pad(a, pad, mode="edge"), size), axis=1)


def bottom_edge(state, komb, xs, hsr, roh, frei, prot5, mr):
    """The screen ends at a straight edge above a grey ledge (white ~200, ledge ~100). The edge is laid per frame as a
    line through the lowest screen points (covered columns drop out upwards), refined on the raw picture, slightly
    smoothed over time. Above it every free screen-bright pixel becomes content, below it the ledge gets its raw
    picture back. -> (band to add to the gap mask, ledge pixels to restore)"""
    hh, ww = komb.shape
    rows, cols = np.arange(hh)[:, None], np.arange(ww)
    has = komb.any(axis=0)
    low = np.where(has, hh - 1 - np.argmax(komb[::-1], axis=0), -1).astype(np.float64)
    yv = low[xs]
    keep = np.ones(len(xs), bool)
    for _ in range(8):
        kk, dd = np.polyfit(xs[keep], yv[keep], 1)
        keep = yv - (kk * xs + dd) > -3
    lin = kk * cols + dd
    # refine on the raw picture: per column the last row still as bright as the screen above it (the mask edge often
    # lies a few pixels deep in the ledge)
    vv = hsr[..., 2].astype(np.float32)
    ref = sum(vv[np.clip(np.round(lin - d0).astype(int), 0, hh - 1), cols] for d0 in range(8, 14)) / 6
    cnt = np.zeros(ww, np.float32)
    for d0 in range(-12, 9):
        cnt += vv[np.clip(np.round(lin + d0).astype(int), 0, hh - 1), cols] >= ref - 18
    ux = np.flatnonzero((cnt > 3) & (cnt < 21) & (ref >= 150) & (cols >= xs.min()) & (cols <= xs.max()))
    if len(ux) > 40:
        uy = np.round(lin[ux]) - 12 + cnt[ux] - 1
        keep = np.ones(len(ux), bool)
        for _ in range(8):
            kk2, dd2 = np.polyfit(ux[keep], uy[keep], 1)
            keep = np.abs(uy - (kk2 * ux + dd2)) < 3
        if keep.sum() > 30:
            # not quite straight (lens): the edge measured per column, smoothed, gaps along the line
            ok = np.abs(uy - (kk2 * ux + dd2)) < 8
            gx, gy = ux[ok], _median_nearest(uy[ok])
            lin = np.interp(cols, gx, gy - (kk2 * gx + dd2)) + kk2 * cols + dd2
    prev = state.get("lin")
    if prev is not None and np.abs(prev - lin).max() < 12:
        lin = 0.5 * lin + 0.5 * prev
    state["lin"] = lin
    inx = (cols >= xs.min() - 4) & (cols <= xs.max() + 4)
    light = (hsr[..., 2] >= 150) & (hsr[..., 1] <= 50) & (roh[..., 2] - roh[..., 0] <= 30)
    above = (rows <= lin[None, :] + 0.5) & (rows >= lin[None, :] - 40) & inx[None, :]
    band = above & light & frei & prot5
    # right above the edge (15 px) also what the matte still just counts as figure, when it is as bright as the
    # screen above it (rests beside a bow and feet)
    ref2 = sum(vv[np.clip(np.round(lin - d0).astype(int), 0, hh - 1), cols] for d0 in range(16, 22)) / 6
    close = (rows <= lin[None, :] + 0.5) & (rows >= lin[None, :] - 15) & inx[None, :]
    band |= close & light & (mr < 240) & (vv >= ref2[None, :] - 15) & prot5
    under = (rows > lin[None, :] + 0.5) & (rows <= lin[None, :] + 14) & inx[None, :]
    ledge = under & ((vv < ref[None, :] - 18) | (vv < 150))       # ledge = clearly darker than the screen above
    return band, ledge


def screen_frame(img, ms, figure, protect, fast, matte, content, state, edge_bottom=False, arm_unmix=True):
    """One frame of the screen mode. content = the picture for the screen in frame coordinates (BGR float).
    -> (result float, stats dict)"""
    st = {}
    W = T["white"]
    gmax = T["gain_max"]
    front = None if matte is None else (matte > T["matte_front"]).astype(np.uint8) * 255
    mh = refine_surface(img, ms, protect, fast, figure, front)
    fl = cv2.GaussianBlur(mh.astype(np.float32) / 255, (0, 0), T["soft"])
    hs = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    bf = img.astype(np.float32)
    # mixed pixels right at the mask (half screen white, half figure): the brighter, the more content instead of white
    ring = (cv2.dilate(mh, K(5)) > 0) & (mh == 0) & (protect == 0)
    fl[ring] = np.maximum(fl, np.clip((hs[..., 2].astype(np.float32) - 110) / 90, 0, 1) * 0.85)[ring]
    # narrow screen gap between two things: bright and colourless, up to 3 px from the mask
    gap = (cv2.dilate(mh, K(7)) > 0) & (mh == 0) & (protect == 0) & \
          (hs[..., 2] >= 170) & (hs[..., 1] <= 40) & (bf[..., 2] - bf[..., 0] <= T["warm"])
    fl[gap] = 1.0
    soft = None
    if matte is not None:
        mt = cv2.erode(matte, K(3)).astype(np.float32) / 255
        zone = cv2.bitwise_and(cv2.dilate((mt > 0.05).astype(np.uint8) * 255, K(7)), cv2.dilate(mh, K(5))) > 0
        fl[zone] = np.maximum(1 - mt, mh.astype(np.float32) / 255)[zone]
        core = cv2.erode(mh, K(9)) > 0
        if core.any():
            soft = (zone, np.median(img[core], axis=0).astype(np.float32))    # edge zone and this frame's screen white
    f = bf.copy()
    roh = bf
    al = fl[..., None]
    # projected, not pasted: the content replaces the screen white in proportion to its brightness, so edges and
    # motion blur of everything in front stay clean, without a white seam
    f = f * (1 - al) + content * np.clip(f / W, 0, gmax) * al
    if soft is not None:
        # at the soft edge of the figure the screen white is in the pixel in part: take it out, put content in
        zw, ws = soft
        ent = np.clip(roh - al * ws, 0, 255) + content * (ws / W) * al
        f[zw] = np.minimum(f, ent)[zw]
    p2 = cv2.findNonZero(mh)
    if p2 is None:
        return f, st
    # last repair, frame by frame: what is still screen white (bright and colourless in the result AND in the raw
    # picture), near the screen, outside the figures (matte) and the protected white things, is a gap left over
    hu = np.zeros_like(mh)
    cv2.fillConvexPoly(hu, cv2.convexHull(p2), 255)
    near = (cv2.dilate(mh, K(61)) > 0) & (cv2.dilate(hu, K(31)) > 0)
    hse = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    white_raw = (hs[..., 2] >= 140) & (hs[..., 1] <= 45) & (roh[..., 2] - roh[..., 0] <= T["warm"])
    white_res = (hse[..., 2] >= 120) & (hse[..., 1] <= 50)
    frei = (matte < 128) if matte is not None else np.ones_like(near)
    prot5 = cv2.dilate(protect, K(5)) == 0
    rs = (near & white_raw & white_res & frei & prot5).astype(np.uint8)
    rs = cv2.dilate(rs, K(3)) & white_raw.astype(np.uint8)
    ledge = None
    if edge_bottom:
        komb = ((mh > 0) | (rs > 0)) & near
        xs = np.flatnonzero(komb.any(axis=0))
        if len(xs) > 50:
            band, ledge = bottom_edge(state, komb, xs, hs, roh, frei, prot5,
                                      matte if matte is not None else np.zeros_like(mh))
            rs = rs | band.astype(np.uint8)
    a2 = cv2.GaussianBlur(rs.astype(np.float32), (0, 0), 0.7)[..., None]
    film = content * np.clip(roh / W, 0, gmax)
    f = f * (1 - a2) + film * a2
    if ledge is not None:
        f[ledge] = roh[ledge]
    st["gap_px"] = int(rs.sum())
    # fringe rule: one or two pixels at the figure's edge that still hold screen white are pulled to the colour of the
    # figure's inside (half mixed with the content behind). (a) on the figure side the outer 2-3 px brighter than
    # the inside next to them; (b) half projected pixels (5-98 % content) through which the rest of the white shows.
    alg = np.maximum(al[..., 0], a2[..., 0])
    if ledge is not None:
        alg[ledge] = 0
    fig = (~(alg > 0.5)) & near
    dist = cv2.distanceTransform(fig.astype(np.uint8), cv2.DIST_L2, 5)
    inn = (fig & (dist >= 3)).astype(np.float32)
    nen = cv2.GaussianBlur(inn, (0, 0), 4)
    icol = cv2.GaussianBlur(f * inn[..., None], (0, 0), 4) / np.maximum(nen, 1e-3)[..., None]
    icol = np.where((nen > 0.02)[..., None], icol, film)
    lum, ilum = f.mean(axis=2), icol.mean(axis=2)
    sat = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV)[..., 1]
    aa = np.where(fig, 0.5, alg)[..., None]
    target = aa * film + (1 - aa) * icol
    sa = fig & (dist <= 3) & (lum > ilum + 12)
    sb = (alg > 0.05) & (alg < 0.98) & near & (lum > target.mean(axis=2) + 12)
    seam = (sa | sb) & prot5 & (sat <= 80)
    if ledge is not None:
        seam &= ~ledge
    if seam.any():
        f[seam] = np.minimum(f, target)[seam]
    st["fringe_px"] = int(seam.sum())
    if figure is None or not arm_unmix:
        return f, st
    # arm and hand edge: mask and matte are 1-2 px too fat and hard, mixed pixels of skin/dress and screen white stay
    # whitish-pink or go missing (a staircase). Per pixel in the edge band the figure share alpha comes from the
    # colour (the pixel lies on the line screen white -> nearest inside colour) and the white is replaced by content.
    frd = (figure > 0).astype(np.uint8)
    lwm = (ms > 127).astype(np.uint8)
    pro7 = cv2.dilate(protect, K(7)) == 0
    band = (cv2.dilate(frd, K(11)) > 0) & (cv2.erode(frd, K(5)) == 0)
    band &= (cv2.dilate(lwm, K(15)) > 0) & pro7
    if not band.any():
        return f, st
    wm = ((lwm > 0) & (cv2.dilate(frd, K(15)) == 0) & (cv2.dilate(protect, K(9)) == 0)).astype(np.float32)
    nw = cv2.GaussianBlur(wm, (0, 0), 20)
    Bc = cv2.GaussianBlur(roh * wm[..., None], (0, 0), 20) / np.maximum(nw, 1e-3)[..., None]
    gl = np.median(roh[wm > 0], axis=0) if (wm > 0).any() else np.float32([220, 220, 220])
    Bc = np.where((nw > 0.02)[..., None], Bc, gl)
    i1 = (cv2.erode(frd, K(7)) > 0).astype(np.float32)
    i2 = (cv2.erode(frd, K(3)) > 0).astype(np.float32)
    n1, n2 = cv2.GaussianBlur(i1, (0, 0), 3.5), cv2.GaussianBlur(i2, (0, 0), 3.5)
    F1 = cv2.GaussianBlur(roh * i1[..., None], (0, 0), 3.5) / np.maximum(n1, 1e-3)[..., None]
    F2 = cv2.GaussianBlur(roh * i2[..., None], (0, 0), 3.5) / np.maximum(n2, 1e-3)[..., None]
    Fc = np.where((n1 > 0.05)[..., None], F1, F2)
    dFB = Fc - Bc
    d2 = (dFB ** 2).sum(axis=2)
    alp_r = ((roh - Bc) * dFB).sum(axis=2) / np.maximum(d2, 1.0)
    alp = np.clip(alp_r, 0, 1)
    res = np.abs(roh - (alp[..., None] * Fc + (1 - alp[..., None]) * Bc)).max(axis=2)
    c2 = T["unmix_contrast"] ** 2
    ok = band & (n2 > 0.01) & (d2 > c2) & (res < 30) & (alp < 0.97)
    if ok.any():
        flm = content * np.clip(Bc / W, 0, gmax)
        f[ok] = np.clip(alp[..., None] * Fc + (1 - alp[..., None]) * flm, 0, 255)[ok]
    st["unmixed_px"] = int(ok.sum())
    # what the mask holds as figure and is clearly skin/dress by colour is not swallowed: the dark 1-3 px strip at
    # the arm gets its raw picture back, but never brighter than the inside next to it (white shines through blur)
    pure = band & (frd > 0) & (n2 > 0.01) & (d2 > c2) & (alp_r >= 0.9) & (res < 70)
    f[pure] = np.minimum(roh, Fc * 1.06 + 4)[pure]
    # gaps inside the figure mask (narrow screen strips between arm and dress, fingers): pure white, below the head,
    # near the free screen, not protected -> content, soft at the edge
    yy0, yy1 = np.flatnonzero(frd.any(axis=1))[[0, -1]]
    below = (np.arange(frd.shape[0]) > yy0 + T["head"] * (yy1 - yy0))[:, None]
    mn = roh.min(axis=2)
    wz = (mn >= 195) & ((roh[..., 2] - roh[..., 0]) <= 40)
    core = wz & below & (cv2.dilate(lwm, K(41)) > 0) & pro7 & (cv2.dilate(frd, K(9)) > 0)
    if core.any():
        wz2 = (mn >= 150) & ((roh[..., 2] - roh[..., 0]) <= 45)
        la = cv2.dilate(core.astype(np.uint8), K(3)) & wz2.astype(np.uint8) & pro7.astype(np.uint8)
        la = cv2.GaussianBlur(la.astype(np.float32), (0, 0), 0.6)[..., None]
        f = f * (1 - la) + content * np.clip(roh / W, 0, gmax) * la
        st["figure_gap_px"] = int(la[..., 0].astype(bool).sum())
    return f, st


# ------------------------------------------------------------------ main
def parse_quad(s):
    v = [float(x) for x in s.split(",")]
    if len(v) != 8:
        raise SystemExit(f"a quad is 8 numbers x,y (top left, top right, bottom right, bottom left): {s}")
    return np.float32(v).reshape(4, 2)


def rgb2bgr(s):
    v = [float(x) for x in s.split(",")]
    if len(v) != 3:
        raise SystemExit(f"colour {s!r}: give r,g,b")
    return np.float32(v[::-1])


def card_size(q, cw):
    return cw, max(16, round(cw * (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) /
                                (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3]))))


class Content:
    """A picture or video for the surface, scaled to the card size; video frames follow the take's frames
    (frame n of the take shows content frame n - offset, the last frame is held)."""

    def __init__(self, path, cw, ch, offset=0):
        self.cw, self.ch, self.offset, self.pos = cw, ch, offset, -1
        p = Path(path)
        if not p.exists():
            raise SystemExit(f"content not found: {p}")
        self.pic = None
        if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
            im = imread(p, cv2.IMREAD_COLOR)
            self.pic = cv2.resize(im, (cw, ch), interpolation=cv2.INTER_AREA).astype(np.float32)
        else:
            self.vid = Frames(p, (cw, ch))

    def at(self, n):
        if self.pic is not None:
            return self.pic
        k = max(0, n - self.offset)
        while self.pos < k:
            if self.vid.read() is None:
                break
            self.pos += 1
        return self.vid.last.astype(np.float32)


def old_film(k, rng):
    """Flicker, grain, scratches, an unsteady frame and a little blur on a (grey or colour) card."""
    k = k * (0.9 + 0.1 * rng.random())
    k = k + rng.normal(0, 5, k.shape).astype(np.float32)
    for _ in range(rng.integers(0, 3)):
        x = int(rng.integers(0, k.shape[1]))
        k[:, x:x + 2] += rng.uniform(25, 70)
    jx, jy = rng.normal(0, 1.2, 2)
    k = cv2.warpAffine(k, np.float32([[1, 0, jx], [0, 1, jy]]), (k.shape[1], k.shape[0]), borderMode=cv2.BORDER_REPLICATE)
    return cv2.GaussianBlur(k, (0, 0), 1.0)


def sheet(pairs, out):
    """Top row input, bottom row result, frames spread over the render."""
    cols = []
    for n, a, b in pairs:
        w = 640
        h = round(a.shape[0] * w / a.shape[1])
        a, b = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA), cv2.resize(b, (w, h), interpolation=cv2.INTER_AREA)
        cv2.putText(a, f"in {n}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.putText(b, f"out {n}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cols.append(np.vstack([a, b]))
    ok, buf = cv2.imencode(".png", np.hstack(cols))
    buf.tofile(str(out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n", 2)[2],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["screen", "quad", "chalk"])
    ap.add_argument("input", nargs="?")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--frames", help="a:b = only frames a..b-1 (0-based)")
    ap.add_argument("--replace", action="store_true", help="write over an existing output")
    ap.add_argument("--at", type=float, default=0.0, help="song second of the take's first frame (times in song s)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--sheet", help="PNG: input above result for a few frames of the render")
    ap.add_argument("--tune", action="append", default=[], help="key=value (--tune help lists them)")
    ap.add_argument("--mask-offset", type=int, default=0, help="the masks start at this frame (sam3.py --from)")
    ap.add_argument("--find", help="colour of the surface: bright (default screen/quad), dark, green (chalk), "
                    "hsv:h0,s0,v0,h1,s1,v1 (OpenCV HSV, H 0-180)")
    ap.add_argument("--start-quad", help="x,y,x,y,x,y,x,y: the quad in frame 0 (or the fixed quad with --track still)")
    ap.add_argument("--place", default="track", help="screen: track | still | mask | x,y,x,y,x,y,x,y")
    ap.add_argument("--track", choices=["blob", "camera", "still"], help="quad / chalk: how the quad is followed")
    ap.add_argument("--surface", help="screen: mask folder of the free surface (sam3.py)")
    ap.add_argument("--figure", help="screen: mask folder of the main figure in front (arm/hand rules)")
    ap.add_argument("--matte", help="screen: matte folder (near_masks.py --kind matte; alpha = in front)")
    ap.add_argument("--protect", action="append", default=[], help="mask folder of a white thing in front that stays "
                    "(DIR or DIR:grow_px); repeatable")
    ap.add_argument("--fast", action="append", default=[], help="screen: mask folder of a fast-moving thing (protected)")
    ap.add_argument("--occluder", action="append", default=[], help="quad / chalk: mask folder of a figure in front")
    ap.add_argument("--content", help="picture or video for the surface")
    ap.add_argument("--content-offset", type=int, default=0, help="take frame at which the content video starts")
    ap.add_argument("--cards", help="screen: cards.json - silent-film intertitles on word times")
    ap.add_argument("--words", help="chalk: words.json")
    ap.add_argument("--text", help="quad: text lines, '|' between lines")
    ap.add_argument("--cursor", action="store_true", help="quad --text: a blinking '_' after the last line")
    ap.add_argument("--font", help="font file or installed font name")
    ap.add_argument("--ink", help="r,g,b of text / chalk (default monitor 190,255,170, chalk 232,236,228)")
    ap.add_argument("--tint", help="r,g,b multipliers of the screen content (default cards 1,0.96,0.88, video 1,1,1)")
    ap.add_argument("--old-film", choices=["auto", "on", "off"], default="auto",
                    help="flicker/grain/scratches on the screen content (auto: cards on, video off)")
    ap.add_argument("--edge-bottom", action="store_true", help="screen: measure the straight bottom edge per frame")
    ap.add_argument("--no-arm-unmix", action="store_true", help="screen: skip the arm/hand edge un-mixing")
    ap.add_argument("--card-width", type=int, default=1200, help="width of the content canvas in px")
    a = ap.parse_args(argv)
    for kv in a.tune:
        if kv == "help":
            print("\n".join(f"{k:15s} {v[0]!s:>8}  {v[1]}" for k, v in TUNE.items()))
            return 0
        k, _, v = kv.partition("=")
        if k not in TUNE:
            raise SystemExit(f"--tune {k}: unknown (--tune help)")
        T[k] = type(TUNE[k][0])(float(v)) if isinstance(TUNE[k][0], int) else float(v)
    if not a.input or not a.output:
        ap.error("input and output are required")
    inp, out = Path(a.input), Path(a.output)
    if not inp.exists():
        raise SystemExit(f"not found: {inp}")
    if out.exists() and not a.replace:
        raise SystemExit(f"{out} exists - give --replace to write over it (or another name, e.g. _v2)")
    if out.resolve() == inp.resolve():
        raise SystemExit("output must not be the input")
    W, H = video_size(inp)
    fps = video_fps(inp) or 24.0
    total = None
    f0, f1 = 0, None
    if a.frames:
        x, _, y = a.frames.partition(":")
        f0, f1 = int(x or 0), (int(y) if y else None)
    if f1 is None:
        r = subprocess.run([ffmpeg(), "-v", "error", "-i", str(inp), "-map", "0:v:0", "-c", "copy", "-f", "null", "-",
                            "-progress", "pipe:1", "-nostats"], capture_output=True, text=True, errors="replace")
        total = int((re.findall(r"frame=(\d+)", r.stdout) or ["0"])[-1])
        f1 = total
    if f1 <= f0:
        raise SystemExit(f"--frames {a.frames}: empty range")
    mode = a.mode
    find = a.find or {"screen": "bright", "quad": "bright", "chalk": "green"}[mode]
    start_quad = parse_quad(a.start_quad) if a.start_quad else None
    size = (W, H)
    occl = [Masks(d, a.mask_offset, size) for d in a.occluder]

    # where the content sits
    if mode == "screen":
        if not a.surface:
            raise SystemExit("screen needs --surface <mask folder>")
        if not (a.content or a.cards):
            raise SystemExit("screen needs --content <picture|video> or --cards cards.json")
        surf = Masks(a.surface, a.mask_offset, size)
        figm = Masks(a.figure, a.mask_offset, size) if a.figure else None
        matm = Masks(a.matte, a.mask_offset, size) if a.matte else None
        prot = [Masks(d, a.mask_offset, size) for d in a.protect]
        fast = [Masks(d, a.mask_offset, size) for d in a.fast]
        place = a.place
        if "," in place:
            quads = [parse_quad(place)] * f1
        elif place in ("track", "still"):
            quads = track(inp, "camera" if place == "track" else "still", find, f1, start_quad)
        elif place == "mask":
            quads = None
        else:
            raise SystemExit(f"--place {place}: track, still, mask or x,y,x,y,x,y,x,y")
    else:
        how = a.track or ("still" if mode == "chalk" else "blob")
        quads = track(inp, how, find, f1, start_quad)

    def mask_quad(n, prev, ratio):
        m = surf.binary(n)
        q, ratio = (None, ratio) if m is None else quad_of(m, ratio)
        if q is None:
            return prev, ratio
        if prev is not None and np.abs(q - prev).max() < 12:
            q = 0.5 * q + 0.5 * prev
        return q.astype(np.float32), ratio

    q0 = quads[0] if quads is not None else None
    ratio = None
    if q0 is None:
        for n in range(f1):
            q0, ratio = mask_quad(n, None, ratio)
            if q0 is not None:
                break
        if q0 is None:
            raise SystemExit("the surface masks hold no quad - give --place x,y,x,y,x,y,x,y")
    cw, ch = card_size(q0, a.card_width)
    srcq = np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]])
    print(f"{mode}: {inp.name} {W}x{H} {fps:g} fps, frames {f0}..{f1 - 1}, quad {q0.astype(int).tolist()}, "
          f"canvas {cw}x{ch}", flush=True)

    pages = None
    if a.cards or a.words:
        pages = load_pages(a.cards or a.words, a.at)
    content = Content(a.content, cw, ch, a.content_offset) if a.content else None
    if mode == "screen":
        tint = rgb2bgr(a.tint) if a.tint else (np.float32([0.88, 0.96, 1.0]) if content is None else np.float32([1, 1, 1]))
        oldf = a.old_film == "on" or (a.old_film == "auto" and content is None)
        if content is None:
            ground, frame_art = card_blank(cw, ch)
    ink = rgb2bgr(a.ink) if a.ink else (np.float32([170, 255, 190]) if mode == "quad" else np.float32([228, 236, 232]))
    lines = a.text.split("|") if a.text else None
    if mode == "quad" and not (content or lines):
        raise SystemExit("quad needs --content <picture|video> or --text \"line|line\"")
    if mode == "chalk" and not pages:
        raise SystemExit("chalk needs --words words.json")

    tmp = out.with_name(out.stem + "_tmp" + out.suffix)
    cmd = [ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps:g}",
           "-i", "-"]
    if has_audio(inp):
        cmd += ["-ss", f"{f0 / fps:.4f}", "-t", f"{(f1 - f0) / fps:.4f}", "-i", str(inp), "-map", "0:v", "-map", "1:a",
                "-c:a", "aac", "-b:a", "192k"]
    enc = subprocess.Popen([*cmd, *h264(a.crf), "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    src = Frames(inp)
    cache, state, stats = {}, {}, {}
    no_mask, done = 0, 0
    want_sheet = set(np.linspace(f0, f1 - 1, min(4, f1 - f0)).round().astype(int).tolist()) if a.sheet else set()
    pairs = []
    qprev = None
    n = -1
    try:
        while True:
            img = src.read()
            n += 1
            if img is None or n >= f1:
                break
            if quads is None:
                qprev, ratio = mask_quad(n, qprev, ratio)
                q = qprev if qprev is not None else q0
            else:
                q = quads[n]
            if n < f0:
                continue
            t = n / fps
            M = cv2.getPerspectiveTransform(srcq, np.float32(q))
            f = img.astype(np.float32)
            if mode == "screen":
                ms = surf.get(n)
                if ms is None:
                    no_mask += 1
                else:
                    rng = np.random.default_rng([a.seed, n])
                    if content is None:
                        k = active_page(pages, t)
                        shown = 0 if k is None else sum(1 for w in pages[k]["times"] if w <= t + 0.04)
                        if (k, shown) not in cache:
                            cache[(k, shown)] = (card_text(pages[k], shown, cw, ch, a.font) if k is not None
                                                 else np.zeros((ch, cw), np.float32))
                        card = ground + 200 * frame_art * 0.8 + 225 * cache[(k, shown)]
                        if oldf:
                            card = old_film(card, rng)
                        card = np.dstack([card] * 3)
                    else:
                        card = content.at(n).copy()
                        if oldf:
                            card = old_film(card, rng)
                    cont = cv2.warpPerspective(card, M, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
                    cont = np.clip(cont * tint, 0, 255)
                    protect = np.zeros((H, W), np.uint8)
                    fastm = None
                    for pm in prot + fast:
                        b = pm.binary(n)
                        if b is not None:
                            protect = cv2.bitwise_or(protect, b)
                    for pm in fast:
                        b = pm.binary(n)
                        if b is not None:
                            fastm = b if fastm is None else cv2.bitwise_or(fastm, b)
                    fig = figm.binary(n) if figm else None
                    mat = matm.get(n) if matm else None
                    f, s = screen_frame(img, ms, fig, protect, fastm, mat, cont, state, a.edge_bottom,
                                        not a.no_arm_unmix)
                    for kk, v in s.items():
                        stats[kk] = stats.get(kk, 0) + v
                    stats["frames_fixed"] = stats.get("frames_fixed", 0) + 1
            else:
                innen = cv2.warpPerspective(np.ones((ch, cw), np.float32), M, (W, H))
                fl = cv2.GaussianBlur(cv2.erode(colour_mask(img, find), K(3)).astype(np.float32) / 255, (0, 0), 1.6) * innen
                free = np.ones((H, W), np.float32)
                for om in occl:
                    b = om.binary(n)
                    if b is not None:
                        free *= 1 - cv2.GaussianBlur(cv2.dilate(b, K(7)).astype(np.float32) / 255, (0, 0), 1.2)
                if find == "dark":     # the brighter the spot, the less content: a blurred arm in front covers it
                    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), 1.5).astype(np.float32)
                    free *= np.clip((T["cover_dark"] - g) / 30, 0, 1)
                if mode == "quad" and content is not None:
                    cont = cv2.warpPerspective(content.at(n), M, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
                    al = (fl * free)[..., None]
                    f = f * (1 - al) + cont * al
                elif mode == "quad":
                    blink = int(t * 2) % 2 if a.cursor else 0
                    if ("mono", blink) not in cache:
                        im = Image.new("L", (cw, ch), 0)
                        d = ImageDraw.Draw(im)
                        fo = font(a.font, "mono", round(ch * 0.15))
                        for i, z in enumerate(lines):
                            d.text((cw * 0.045, ch * 0.11 + i * ch * 0.22), z + (" _" if blink and i == len(lines) - 1 else ""),
                                   font=fo, fill=255)
                        txt = np.asarray(im, np.float32) / 255
                        cache[("mono", blink)] = np.clip(txt + cv2.GaussianBlur(txt, (0, 0), 6) * 0.5, 0, 1)
                    tw = cv2.warpPerspective(cache[("mono", blink)], M, (W, H), flags=cv2.INTER_AREA)
                    al = (tw * fl * free)[..., None]
                    f = f * (1 - al) + ink * al
                else:
                    k = active_page(pages, t)
                    if k is not None:
                        if k not in cache:
                            cache[k] = chalk_plan(pages[k], cw, ch, a.font, a.seed + k)
                        full, when = cache[k]
                        txt = full * np.clip((t - when) / 0.05, 0, 1)               # written where the chalk has been
                        tip = np.exp(-0.5 * ((t - when) / 0.045) ** 2) * (when <= t)    # fresh stroke: brighter, dust
                        txt = np.clip(txt * (1 + 0.5 * tip) + cv2.GaussianBlur((tip * full).astype(np.float32), (0, 0), 5) * 0.5, 0, 1)
                        if k > 0:                                                  # the page before was wiped: haze
                            if ("wipe", k - 1) not in cache:
                                if k - 1 not in cache:
                                    cache[k - 1] = chalk_plan(pages[k - 1], cw, ch, a.font, a.seed + k - 1)
                                cache[("wipe", k - 1)] = cv2.GaussianBlur(cache[k - 1][0], (0, 0), 14) * 0.22
                            txt = np.clip(txt + cache[("wipe", k - 1)], 0, 1)
                        if k + 1 < len(pages):                                     # sponge before the next page, from the left
                            u = (t - (pages[k + 1]["times"][0] - 0.5)) / 0.42
                            if u > 0:
                                if ("wipe", k) not in cache:
                                    cache[("wipe", k)] = cv2.GaussianBlur(full, (0, 0), 14) * 0.22
                                edge = np.clip((np.arange(cw, dtype=np.float32)[None, :] - u * cw * 1.15) / (cw * 0.12) + 1, 0, 1)
                                txt = txt * edge + cache[("wipe", k)] * (1 - edge)
                        tw = cv2.warpPerspective(txt.astype(np.float32), M, (W, H), flags=cv2.INTER_AREA)
                        al = (tw * fl * free * 0.9)[..., None]
                        f = f * (1 - al) + ink * al
                        stats["chalk_frames"] = stats.get("chalk_frames", 0) + 1
            res = np.clip(f, 0, 255).astype(np.uint8)
            enc.stdin.write(res.tobytes())
            done += 1
            if n in want_sheet:
                pairs.append((n, img.copy(), res))
            if done % 24 == 0:
                print(f"  frame {n}", flush=True)
    finally:
        src.close()
        enc.stdin.close()
        enc.wait()
    if enc.returncode != 0 or done == 0:
        tmp.unlink(missing_ok=True)
        raise SystemExit("encoding failed" if done else "no frame rendered (range beyond the take?)")
    os.replace(tmp, out)
    if pairs:
        sheet(pairs, a.sheet)
    print(f"-> {out}: {done} frames ({f0}..{f0 + done - 1})", flush=True)
    if mode == "screen":
        print(f"screen fixed in {stats.get('frames_fixed', 0)} frames; frames without a surface mask (copied): {no_mask}; "
              f"pixels: left-over gaps {stats.get('gap_px', 0)}, fringe {stats.get('fringe_px', 0)}, arm un-mixed "
              f"{stats.get('unmixed_px', 0)}, gaps inside the figure {stats.get('figure_gap_px', 0)}")
        if no_mask:
            print(f"WARNING: {no_mask} frames had no mask in {surf.dir} (numbering 0001.png / 000001.png = frame "
                  f"{a.mask_offset}; --mask-offset)")
    elif mode == "chalk":
        print(f"chalk written in {stats.get('chalk_frames', 0)} frames")
    print("check every frame on sheets before using it (video-review edge_check.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
