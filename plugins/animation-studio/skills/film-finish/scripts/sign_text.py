# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==4.13.0.92", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Paint text onto a blank sign / board that a figure carries in a take - in perspective, while the board moves,
tilts, falls and leaves the picture. For AI takes where the model could not write the sign (it never can).

    uv run sign_text.py take.mp4 out.mp4 --text KEINE --text KUNST
          [--seed x,y | --box x0,y0,x1,y1] [--start N] [--hsv-lo 9,95,36 --hsv-hi 19,205,180]
          [--mode corners|rect|turn] [--font segoeprb.ttf] [--px 205] [--fill 0.8] [--ink 230,220,196]
          [--opacity 0.85] [--grain 0.28] [--strike 0] [--smear] [--frames a:b] [--matte masks/ --matte-offset 0]
          [--check] [--mess a:b] [--sheet sheet.png] [--replace]

How it works (from "Schrei den Regen", 2026-12, three signs in four shots):
1. Find the board in every frame by its colour (HSV range, default = a weathered wood brown; --box learns the range
   from a box on the start frame). Starting at --start, the tracker walks forward and backward and takes the colour
   patch that joins the previous one (near its centre, similar area; a patch running out of the picture may shrink).
   Plank joints are closed (morphological close), claws and strings that are not wood stay in front of the text.
2. --mode corners (default): four corners per frame (convex hull simplified to four points); their order (top-left,
   top-right, bottom-right, bottom-left) is handed on from frame to frame, so the text turns with a falling board
   instead of flipping. A corner on the picture edge is only where the board is cut by the frame: it is rebuilt from
   the other three as a parallelogram plus the offset of the nearest frame in which it was seen. A corner that lies
   more than --outlier px (at 1080 lines) off the line between its neighbouring good frames (gap <= 8 frames) is a
   mis-detection (motion blur) and is interpolated. Then light smoothing.
   --mode rect: an upright rectangle (tilt < 12 deg), very calm: width and aspect smoothed hard; when feathers or claws
   are measured with the board, the edge that fits the neighbours counts; when the board runs out at the bottom and
   the tracker jumps, the path is extrapolated. --mode turn: a rotated rectangle per frame (a sign hanging on a string),
   ends where the board reaches the bottom edge.
3. The text is set on a flat canvas (--font, auto size or --px on an 800 px wide canvas) and warped onto the board,
   only over board pixels (eroded, soft); its colour follows the light on the wood (ink x (0.45 + 1.6 x grey)), so
   grain and joints show through; --grain adds an uneven brush. A matte folder (--matte: PNGs of ai-video sam3.py
   --alpha / near_masks.py, white with alpha = the occluder, or grey masks; file k = take frame --matte-offset + k)
   takes the text away under hands or claws. When the tracking ends before the take does, the text fades over 6
   frames.
Always look at the WHOLE path of the sign (--sheet, --check): a corner leaving the frame once made the text jump for
four frames - references/sign-text.md.
--check draws the tracked board (yellow) and the frame number instead of text. --mess a:b prints the corners of those
frames (raw, deviation from the neighbours, what was rebuilt). --frames a:b (0-based, both included) writes the text
only there; the rest of the take stays untouched. The take's sound is copied. Nothing is overwritten without
--replace.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

import _studio

_studio.use("ai-video")
from cvio import imread, video_capture  # noqa: E402
from encoding import h264  # noqa: E402
from media import contact_sheet, ffmpeg, has_audio  # noqa: E402
from text_card import find_font  # noqa: E402

WOOD_LO, WOOD_HI = (9, 95, 36), (19, 205, 180)          # weathered brown board of the reference film (OpenCV HSV)
SIGN_FACES = ["segoeprb.ttf", "segoepr.ttf", "comicbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
CW = 800                                                # width of the flat text canvas
EDGE = 3                                                # px: a corner this close to the frame edge is cut by it


# ------------------------------------------------------------------ small helpers
def odd(v):
    return max(3, int(round(v)) | 1)


def triple(s, what):
    try:
        v = tuple(int(x) for x in s.split(","))
        assert len(v) == 3
        return v
    except (ValueError, AssertionError):
        raise SystemExit(f"{what} {s!r}: give three numbers a,b,c") from None


def span(s, n):
    """'a:b' -> (a, b) inclusive, open ends allowed."""
    if not s:
        return 0, n - 1
    a, _, b = s.partition(":")
    return (int(a) if a else 0), (int(b) if b else n - 1)


def glatt(v, med, sigma, ends="edge"):
    """Median against outliers, then Gaussian. ends "edge": padded with the end values (calm ends); "line": the
    Gaussian part is padded by continuing the motion (point reflection), so a board that is still accelerating at the
    end of the take (falling out of the picture) is not held back."""
    v = np.asarray(v, np.float64)
    if med > 1 and len(v):
        r = med // 2
        vp = np.pad(v, r, mode="edge")
        v = np.array([np.median(vp[i:i + med]) for i in range(len(v))])
    if sigma > 0 and len(v):
        r = int(3 * sigma) + 1
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
        vp = np.pad(v, r, mode="reflect", reflect_type="odd") if ends == "line" and len(v) > r else np.pad(v, r, mode="edge")
        v = np.convolve(vp, k / k.sum(), mode="valid")
    return v


def run_of(ok):
    """Longest run of true values -> (first, last)."""
    best, start = (0, -1), None
    for i, w in enumerate(list(ok) + [False]):
        if w and start is None:
            start = i
        elif not w and start is not None:
            if i - start > best[1] - best[0] + 1:
                best = (start, i - 1)
            start = None
    return best


# ------------------------------------------------------------------ finding the board
class Finder:
    def __init__(self, lo, hi, H):
        self.lo, self.hi, self.k = lo, hi, H / 1080
        self.open = np.ones((odd(5 * self.k),) * 2, np.uint8)
        self.close = np.ones((odd(17 * self.k),) * 2, np.uint8)
        self.min_area = max(60, 400 * self.k ** 2)

    def wood(self, bgr):
        m = cv2.inRange(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV), self.lo, self.hi)
        return cv2.morphologyEx(m, cv2.MORPH_OPEN, self.open)

    def patch(self, m, centre, area):
        """The wood patch that joins the previous one -> (minAreaRect, closed patch mask, centre, area) or None.
        centre None: the largest patch."""
        n, lab, st, cen = cv2.connectedComponentsWithStats(m)
        best, bw = None, 1e18
        for c in range(1, n):
            a = st[c, cv2.CC_STAT_AREA]
            if a < self.min_area:
                continue
            if centre is None:
                if -a < bw:
                    best, bw = c, -a
                continue
            dist = np.linalg.norm(cen[c] - centre)
            g = 0 if area is None else abs(np.log(a / area))
            out = st[c, cv2.CC_STAT_TOP] + st[c, cv2.CC_STAT_HEIGHT] >= m.shape[0] - 2   # runs out at the bottom: may shrink
            if (dist < 40 * self.k + 0.6 * np.sqrt(area or 20000 * self.k ** 2) and g < (1.5 if out else 0.6)
                    and dist + (20 if out else 120) * g < bw):
                best, bw = c, dist + 120 * g
        if best is None:
            return None
        f = cv2.morphologyEx((lab == best).astype(np.uint8), cv2.MORPH_CLOSE, self.close) > 0    # close plank joints
        return cv2.minAreaRect(cv2.findNonZero(f.astype(np.uint8))), f, np.float32(cen[best]), float(st[best, cv2.CC_STAT_AREA])


class Patch:
    """A found board: patch[0] = rotated rectangle, patch[1] = the closed patch mask (kept as bits)."""
    def __init__(self, rect, mask):
        self.rect, self.shape, self.bits = rect, mask.shape, np.packbits(mask)

    def __getitem__(self, k):
        if k == 0:
            return self.rect
        return np.unpackbits(self.bits, count=self.shape[0] * self.shape[1]).reshape(self.shape).astype(bool)


def learn_range(bgr, box):
    """HSV range of the board from a box on the start frame (10-90 % of the box, widened; much further down in
    brightness: plank joints and shadows are darker wood, and joints outside the range split the board into planks)."""
    x0, y0, x1, y1 = box
    hsv = cv2.cvtColor(bgr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float64)
    lo, hi = np.percentile(hsv, 10, axis=0), np.percentile(hsv, 90, axis=0)
    lo, hi = lo - (3, 25, 70), hi + (3, 25, 25)
    return (tuple(int(max(0, v)) for v in lo), tuple(int(min(m, v)) for v, m in zip(hi, (179, 255, 255))))


# ------------------------------------------------------------------ paths
def extent(f):
    """Board without appendages (claws, legs, strings): only rows and columns nearly as wide as the board."""
    zs = f.sum(1)
    y0, y1 = run_of(zs >= 0.7 * np.percentile(zs[zs > 0], 85))
    ss = f[y0:y1 + 1].sum(0)
    x0, x1 = run_of(ss >= 0.6 * (y1 - y0 + 1))
    return x0, x1, y0, y1


def path_rect(found, H, k):
    """Upright board: calm path; width and aspect smoothed hard, centre lightly. -> {frame: (cx, cy, w, h, angle, n)},
    n = -1 for extrapolated frames."""
    idx = [i for i, f in enumerate(found) if f is not None]
    m = np.array([extent(found[i][1]) for i in idx], np.float64)
    rest, low = [], 0
    for j in range(1, len(idx)):           # board runs out at the bottom, the tracker jumps to something else: extrapolate
        low = low + 1 if m[j - 1, 3] >= H - EDGE else 0
        if low >= 3 and (m[j, 3] < H - EDGE or m[j, 2] < m[j - 1, 2] - 25 * k
                         or abs(m[j, 1] - m[j, 0] - (m[j - 1, 1] - m[j - 1, 0])) > 30 * k):
            rest, idx, m = idx[j:], idx[:j], m[:j]
            break
    x0, x1, y0, y1 = m.T
    w = glatt(x1 - x0 + 1, 7, 3.0)
    free = y1 < H - EDGE
    asp = (y1 - y0 + 1) / w
    vm = np.array([np.median(asp[max(0, i - 15):i + 16][free[max(0, i - 15):i + 16]])
                   if free[max(0, i - 15):i + 16].any() else np.nan for i in range(len(idx))])
    ok0 = ~np.isnan(vm)
    if not ok0.any():
        vm, ok0 = asp.copy(), np.ones(len(idx), bool)
    vm = glatt(np.interp(np.arange(len(idx)), np.flatnonzero(ok0), vm[ok0]), 1, 6.0)
    h = w * vm
    good = free & (np.abs((y1 - y0 + 1) / h - 1) < 0.1)
    cy = (y0 + y1) / 2
    if good.any():
        want = np.interp(np.arange(len(idx)), np.flatnonzero(good), cy[good])
        for i in np.flatnonzero(~good):            # height wrong: the edge that fits the neighbours counts
            cand = [y0[i] + h[i] / 2] + ([y1[i] - h[i] / 2] if free[i] else [])
            c = min(cand, key=lambda v: abs(v - want[i]))
            cy[i] = c if abs(c - want[i]) < 0.35 * h[i] or not good[i:].any() else want[i]
    cx = glatt((x0 + x1) / 2, 3, 0.8)
    cy = glatt(cy, 3, 0.8)
    ang = []
    for i in idx:
        (_, (rw, rh), a) = found[i][0]
        a = a + 90 if rw < rh else a
        a = (a + 90) % 180 - 90
        ang.append(a if abs(a) < 12 else np.nan)
    ang = np.array(ang)
    ga = ~np.isnan(ang)
    ang = glatt(np.interp(np.arange(len(idx)), np.flatnonzero(ga), ang[ga]), 7, 3.0) if ga.any() else np.zeros(len(idx))
    out = {i: (cx[j], cy[j], w[j], h[j], ang[j], int(good.sum())) for j, i in enumerate(idx)}
    if rest:                                # go on evenly: top edge, centre and width at the pace of the last frames
        top = cy - h / 2
        n = min(6, len(idx) - 1)
        if n > 0:
            vx, vo, vw = (cx[-1] - cx[-1 - n]) / n, (top[-1] - top[-1 - n]) / n, (w[-1] - w[-1 - n]) / n
            for j, i in enumerate(rest, 1):
                wj = w[-1] + vw * j
                hj = wj * vm[-1]
                out[i] = (cx[-1] + vx * j, top[-1] + vo * j + hj / 2, wj, hj, ang[-1], -1)
    return out


def path_turn(found, H):
    """Board turning on a string: rotated rectangle per frame, smoothed; ends where it reaches the bottom edge."""
    idx, vals = [], []
    for i, f in enumerate(found):
        if f is None:
            continue
        (cx, cy), (w, h), a = f[0]
        while a > 45:
            a, w, h = a - 90, h, w
        while a <= -45:
            a, w, h = a + 90, h, w
        ys = np.nonzero(f[1].any(1))[0]
        if idx and ys.max() >= H - EDGE:
            break
        idx.append(i)
        vals.append((cx, cy, w, h, a))
    v = np.array(vals, np.float64)
    cx, cy = glatt(v[:, 0], 3, 0.8), glatt(v[:, 1], 3, 0.8)
    w, h, a = glatt(v[:, 2], 7, 3.0), glatt(v[:, 3], 7, 3.0), glatt(v[:, 4], 5, 2.0)
    return {i: (cx[j], cy[j], w[j], h[j], a[j], len(idx)) for j, i in enumerate(idx)}


def quad(f):
    """Four corners of the board patch (hull simplified to four points), else its rotated rectangle."""
    h = cv2.convexHull(cv2.findNonZero(f.astype(np.uint8)))
    u = cv2.arcLength(h, True)
    for e in np.linspace(0.02, 0.12, 21):
        q = cv2.approxPolyDP(h, e * u, True)
        if len(q) == 4:
            return q.reshape(4, 2).astype(np.float32)
    return cv2.boxPoints(cv2.minAreaRect(h)).astype(np.float32)


def path_corners(found, start, W, H, outlier, mess=None):
    """Board that tilts and falls: four corners per frame (TL, TR, BR, BL), order handed on from the start frame.
    -> ({frame: corners 4x2}, report dict)."""
    n = len(found)
    E = {}
    q = quad(found[start][1])
    q = q[np.argsort(q[:, 1])]
    top, bot = q[:2][np.argsort(q[:2, 0])], q[2:][np.argsort(q[2:, 0])]
    E[start] = np.float32([top[0], top[1], bot[1], bot[0]])
    for step in (1, -1):
        i = start + step
        while 0 <= i < n and found[i] is not None:
            q, prev = quad(found[i][1]), E[i - step]
            cand = [np.roll(qq, r, 0) for qq in (q, q[::-1]) for r in range(4)]
            E[i] = min(cand, key=lambda c: float(np.linalg.norm(c - prev, axis=1).sum()))
            i += step
    idx = sorted(E)
    v = np.array([E[i].ravel() for i in idx], np.float64)
    raw = v.copy()

    def cut(p):
        return p[0] < EDGE or p[1] < EDGE or p[0] >= W - EDGE or p[1] >= H - EDGE

    # A corner on the frame edge is only where the frame cuts the board: rebuild it from the other three
    # (parallelogram) plus the offset of the nearest frame in which it was seen (earlier first, else later).
    rebuilt, blind = set(), set()
    for e in range(4):
        pv, opp, nx = (e - 1) % 4, (e + 2) % 4, (e + 1) % 4
        qs = [v[j].reshape(4, 2) for j in range(len(v))]
        seen = [not cut(q[e]) for q in qs]
        offs = [q[e] - (q[pv] + q[nx] - q[opp]) if s else None for q, s in zip(qs, seen)]
        later = [None] * len(v)
        nxt = None
        for j in range(len(v) - 1, -1, -1):
            nxt = offs[j] if offs[j] is not None else nxt
            later[j] = nxt
        last = None
        for j, q in enumerate(qs):
            if seen[j]:
                last = offs[j]
                continue
            if any(cut(q[o]) for o in (pv, opp, nx)):
                blind.add(idx[j])                # two corners outside: nothing to rebuild from
                continue
            off = last if last is not None else (later[j] if later[j] is not None else np.zeros(2))
            q[e] = q[pv] + q[nx] - q[opp] + off
            rebuilt.add(idx[j])
    # Outliers (blurred board in a fall: corners found wrong for a frame or two) -> interpolated from good neighbours.
    good = np.ones(len(v), bool)
    for _ in range(12):
        g = np.flatnonzero(good)
        new = False
        for a, m, b in zip(g[:-2], g[1:-1], g[2:]):
            w = (m - a) / (b - a)
            want = v[a] * (1 - w) + v[b] * w
            if np.abs(v[m] - want).max() > outlier and b - a <= 8:
                good[m] = False
                new = True
                break
        if not new:
            break
    if not good.all():
        g = np.flatnonzero(good)
        for c in range(8):
            v[:, c] = np.interp(np.arange(len(v)), g, v[g, c])
    for c in range(8):
        v[:, c] = glatt(v[:, c], 3, 1.0, ends="line")
    if mess:
        a0, a1 = mess
        for j in range(len(v)):
            if a0 <= idx[j] <= a1:
                dev = float(np.abs(raw[j] - (raw[j - 1] + raw[j + 1]) / 2).max()) if 0 < j < len(v) - 1 else 0.0
                tag = ("edge-rebuilt " if idx[j] in rebuilt else "") + ("outlier " if not good[j] else "") + \
                      ("TWO-OUT " if idx[j] in blind else "")
                print(f"  {idx[j]:4d} raw {np.round(raw[j]).astype(int).tolist()} dev {dev:5.1f}  "
                      f"-> {np.round(v[j]).astype(int).tolist()} {tag}")
    rep = {"rebuilt": sorted(rebuilt), "outliers": [idx[j] for j in np.flatnonzero(~good)], "blind": sorted(blind)}
    return {i: v[j].reshape(4, 2).astype(np.float32) for j, i in enumerate(idx)}, rep


# ------------------------------------------------------------------ the lettering
def lettering(lines, strike, ch, font, px, fill, grain):
    """Text as opacity (0..1) on the flat CW x ch canvas, centred; px None = as large as fits `fill` of the canvas."""
    def setfont(p):
        try:
            return find_font(font, p) if font else next(f for f in (try_font(n, p) for n in SIGN_FACES) if f)
        except StopIteration:
            return find_font(None, p)
    if px is None:
        px = int(ch)
        while px > 8:
            f = setfont(px)
            wid = max(ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), z, font=f)[2] for z in lines)
            if wid <= fill * CW and px * 1.12 * len(lines) <= fill * ch:
                break
            px = int(px * 0.95)
    f = setfont(px)
    im = Image.new("L", (CW, ch), 0)
    d = ImageDraw.Draw(im)
    st = px * 1.12
    y0 = (ch - st * len(lines)) / 2
    for i, z in enumerate(lines):
        b = d.textbbox((0, 0), z, font=f)
        x, y = (CW - (b[2] - b[0])) / 2 - b[0], y0 + i * st - b[1]
        d.text((x, y), z, font=f, fill=255)
        if i in strike:                                   # struck out by hand: two restless strokes
            ym = y0 + i * st + (b[3] - b[1]) * 0.55
            s = px / 150
            d.line((x + b[0] - 30 * s, ym + 14 * s, x + b[2] + 30 * s, ym - 16 * s), fill=255, width=int(20 * s))
            d.line((x + b[0] - 18 * s, ym - 10 * s, x + b[2] + 22 * s, ym + 18 * s), fill=255, width=int(14 * s))
    a = np.asarray(im, np.float32) / 255
    if grain > 0:                                         # brush: unevenly opaque
        rng = np.random.default_rng(3)
        g = cv2.GaussianBlur(rng.random((ch, CW)).astype(np.float32), (0, 0), 5)
        g = (g - g.min()) / max(1e-6, g.max() - g.min())
        a = a * (1 - grain + grain * g)
    return a, px, Path(getattr(f, "path", "") or "default").name


def try_font(name, px):
    try:
        return find_font(name, px)
    except SystemExit:
        return None


# ------------------------------------------------------------------ main
def frames_of(path):
    cap = video_capture(path)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {path}")
    while True:
        ok, b = cap.read()
        if not ok:
            break
        yield b
    cap.release()


def mattes(folder, offset):
    files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() == ".png")
    if not files:
        raise SystemExit(f"--matte {folder}: no PNG files")
    return {offset + k: f for k, f in enumerate(files)}


def matte_alpha(path, W, H):
    m = imread(path, cv2.IMREAD_UNCHANGED)
    if m is None:
        return None
    a = m[..., 3] if m.ndim == 3 and m.shape[2] == 4 else (cv2.cvtColor(m, cv2.COLOR_BGR2GRAY) if m.ndim == 3 else m)
    if a.shape != (H, W):
        a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return a.astype(np.float32) / (65535 if a.dtype == np.uint16 else 255)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("take")
    ap.add_argument("out")
    ap.add_argument("--text", action="append", required=True, help="one line of the sign (repeat for more lines)")
    ap.add_argument("--seed", help="x,y: the board's centre on the start frame (default: the largest board-coloured patch)")
    ap.add_argument("--box", help="x0,y0,x1,y1: a box on the board on the start frame (seed + colour range)")
    ap.add_argument("--start", type=int, help="start frame of the tracking (default: first of --frames, else 0)")
    ap.add_argument("--hsv-lo", help="h,s,v lower bound of the board colour (OpenCV HSV, h 0-179)")
    ap.add_argument("--hsv-hi", help="h,s,v upper bound")
    ap.add_argument("--mode", choices=["corners", "rect", "turn"], default="corners")
    ap.add_argument("--outlier", type=float, default=14.0, help="corners mode: px (at 1080 lines) off the neighbours = mis-detection")
    ap.add_argument("--min-width", type=float, default=70, help="rect/turn: no text on a board narrower than this (px at 1080 lines)")
    ap.add_argument("--font", help="font file path or installed file name (default: a handwriting face)")
    ap.add_argument("--px", type=int, help="letter size on the 800 px wide canvas (default: as large as fits)")
    ap.add_argument("--fill", type=float, default=0.8, help="auto size: share of the board the text block may fill")
    ap.add_argument("--ink", default="230,220,196", help="r,g,b of the paint (lit by the light on the board)")
    ap.add_argument("--opacity", type=float, default=0.85)
    ap.add_argument("--grain", type=float, default=0.0, help="uneven brush, 0..1 (0.28 = a dry brush)")
    ap.add_argument("--strike", default="", help="line numbers (0-based, comma separated) struck out by hand")
    ap.add_argument("--smear", action="store_true", help="smear the text along the board's motion (fast swings)")
    ap.add_argument("--frames", help="a:b - write the text only on these frames (0-based, both included)")
    ap.add_argument("--matte", help="folder of occluder mattes (sam3.py --alpha / near_masks.py PNGs)")
    ap.add_argument("--matte-offset", type=int, default=0, help="take frame of the first matte file")
    ap.add_argument("--check", action="store_true", help="draw the tracked board instead of the text")
    ap.add_argument("--mess", help="a:b - print the corners / path of these frames")
    ap.add_argument("--sheet", help="contact sheet PNG of the frames with text")
    ap.add_argument("--replace", action="store_true", help="overwrite an existing output")
    a = ap.parse_args(argv)

    out = Path(a.out).resolve()
    if out.exists() and not a.replace:
        raise SystemExit(f"{out} exists - nothing is overwritten (add a version to the name or --replace)")
    if Path(a.take).resolve() == out:
        raise SystemExit("output and take are the same file")
    lines = [z for t in a.text for z in t.split("\\n")]
    strike = {int(s) for s in a.strike.split(",") if s.strip()}

    # pass 1: board colour per frame (packed bits - a 1080p take of 7 s holds ~50 MB, not 1.2 GB of frames)
    cap = video_capture(a.take)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    cap.release()
    f0 = int(a.frames.partition(":")[0] or 0) if a.frames else 0
    start = a.start if a.start is not None else f0
    lo, hi = WOOD_LO, WOOD_HI
    if a.hsv_lo:
        lo = triple(a.hsv_lo, "--hsv-lo")
    if a.hsv_hi:
        hi = triple(a.hsv_hi, "--hsv-hi")
    box = [int(v) for v in a.box.split(",")] if a.box else None
    if box and not (a.hsv_lo or a.hsv_hi):
        pic = next((b for j, b in enumerate(frames_of(a.take)) if j == start), None)
        if pic is None:
            raise SystemExit(f"--start {start} is past the end of the take")
        lo, hi = learn_range(pic, box)
        print(f"board colour from the box: HSV {lo} .. {hi}")
    finder, masks, H, W = None, [], 0, 0
    for b in frames_of(a.take):
        if finder is None:
            H, W = b.shape[:2]
            finder = Finder(lo, hi, H)
        masks.append(np.packbits(finder.wood(b) > 0))
    total = len(masks)
    if not total:
        raise SystemExit(f"{a.take}: no frames")
    k = H / 1080
    f0, f1 = span(a.frames, total)
    if not 0 <= start < total:
        raise SystemExit(f"--start {start} outside the take (0..{total - 1})")

    def wood(i):
        return np.unpackbits(masks[i], count=H * W).reshape(H, W).astype(np.uint8) * 255

    if a.seed:
        centre = np.float32([float(v) for v in a.seed.split(",")])
    elif box:
        centre = np.float32([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2])
    else:
        centre = None
    found = [None] * total
    for step in (1, -1):
        c, area = centre, None
        i = start
        while 0 <= i < total:
            r = finder.patch(wood(i), c, area)
            if r is None:
                break
            found[i] = Patch(r[0], r[1])
            c, area = r[2], r[3]
            i += step
    if found[start] is None:
        raise SystemExit(f"no board of that colour at frame {start} (HSV {lo}..{hi}) - try --box or --hsv-lo/--hsv-hi, "
                         "and look at the start frame")
    n_found = sum(f is not None for f in found)
    mess = span(a.mess, total) if a.mess else None

    # paths
    corners = None
    rep = {}
    if a.mode == "corners":
        corners, rep = path_corners(found, start, W, H, a.outlier * k, mess)

        def side(q):
            return ((np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2,
                    (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2)
        path = {i: (0, 0, *side(q), 0, len(corners)) for i, q in corners.items()}
        calm = [i for i in sorted(path) if i not in rep["rebuilt"] and i not in rep["blind"]] or sorted(path)
        ch = int(CW * np.median([path[i][3] / path[i][2] for i in calm]))
    else:
        path = path_turn(found, H) if a.mode == "turn" else path_rect(found, H, k)
        ch = int(CW * np.median([p[3] / p[2] for p in path.values()]))
        if mess:
            for i in sorted(path):
                if mess[0] <= i <= mess[1]:
                    cx, cy, rw, rh, ang, nn = path[i]
                    print(f"  {i:4d} centre {cx:7.1f},{cy:7.1f} size {rw:6.1f}x{rh:6.1f} angle {ang:5.1f}"
                          + ("  extrapolated" if nn < 0 else ""))
    ch = max(40, ch)
    mask, px, face = lettering(lines, strike, ch, a.font, a.px, a.fill, a.grain)
    ink = np.float32(triple(a.ink, "--ink")[::-1])
    mat = mattes(a.matte, a.matte_offset) if a.matte else {}
    first_t, last_t = min(path), max(path)

    # pass 2: draw
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    sound = has_audio(a.take)
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps}",
           "-i", "-"] + (["-i", str(a.take), "-map", "0:v", "-map", "1:a", "-c:a", "copy"] if sound else []) + \
          [*h264(crf=14), "-pix_fmt", "yuv420p", str(tmp)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n_text, written, prev_q, step_max, prev_c = 0, [], None, (0.0, -1), None
    full = np.float32([[0, 0], [CW, 0], [CW, ch], [0, ch]])
    for i, b in enumerate(frames_of(a.take)):
        if i in path:
            cx, cy, rw, rh, ang, nn = path[i]
            if corners is not None:
                q = corners[i]
            else:
                r = np.radians(ang)
                ux, uy, mc = np.float32([np.cos(r), np.sin(r)]), np.float32([-np.sin(r), np.cos(r)]), np.float32([cx, cy])
                q = np.float32([mc - ux * rw / 2 - uy * rh / 2, mc + ux * rw / 2 - uy * rh / 2,
                                mc + ux * rw / 2 + uy * rh / 2, mc - ux * rw / 2 + uy * rh / 2])
            if prev_q is not None and i - 1 in path:
                d = float(np.linalg.norm(q - prev_q, axis=1).max())
                if d > step_max[0]:
                    step_max = (d, i)
            prev_q = q
            cen = q.mean(0)
            vel = np.zeros(2, np.float32) if prev_c is None else cen - prev_c
            prev_c = cen
            if a.check:
                cv2.polylines(b, [np.int32(q)], True, (0, 255, 255), 2)
                cv2.circle(b, tuple(int(v) for v in q[0]), 5, (0, 0, 255), -1)       # top-left corner of the text
                cv2.putText(b, str(i), (int(cen[0]), int(cen[1])), cv2.FONT_HERSHEY_SIMPLEX, 1.0 * max(k, 0.5),
                            (0, 255, 255), 2)
            elif f0 <= i <= f1 and (corners is not None or rw >= a.min_width * k):
                n_text += 1
                written.append(i)
                fl = found[i][1] if nn >= 0 else finder.wood(b) > 0                  # extrapolated: all wood in the quad
                M = cv2.getPerspectiveTransform(full, q)
                al = cv2.warpPerspective(mask, M, (W, H), flags=cv2.INTER_AREA)
                al = cv2.GaussianBlur(al, (0, 0), 0.5 + rw * 0.006)
                sp = float(np.linalg.norm(vel))
                if a.smear and sp > 2:                    # smear along the motion, like the board itself
                    L = int(min(41, sp * 0.8)) | 1
                    kern = np.zeros((L, L), np.float32)
                    dv = vel / sp
                    for t in np.linspace(-1, 1, L * 2):
                        kern[int(round(L // 2 + dv[1] * t * (L // 2))), int(round(L // 2 + dv[0] * t * (L // 2)))] = 1
                    al = cv2.filter2D(al, -1, kern / kern.sum())
                inner = cv2.GaussianBlur(cv2.erode(fl.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32),
                                         (0, 0), 1.5)
                fade = 1.0
                if last_t < total - 1:
                    fade = min(fade, (last_t - i) / 6)    # tracking ends before the cut: the text fades out
                if first_t > 0:
                    fade = min(fade, (i - first_t) / 6)
                fade = max(0.0, min(1.0, fade))
                al = al * inner * a.opacity * fade
                if i in mat:
                    m = matte_alpha(mat[i], W, H)
                    if m is not None:
                        al = al * (1 - m)
                al = al[..., None]
                grey = cv2.GaussianBlur(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (0, 0), 2).astype(np.float32)[..., None] / 255
                colour = np.clip(ink * (0.45 + 1.6 * grey), 0, 255)                 # paint follows the light on the wood
                b = np.clip(b.astype(np.float32) * (1 - al) + colour * al, 0, 255).astype(np.uint8)
        enc.stdin.write(np.ascontiguousarray(b).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        tmp.unlink(missing_ok=True)
        raise SystemExit("ffmpeg could not encode the result")
    os.replace(tmp, out)
    print(f"{out.name}: {total} frames, board found in {n_found} (from frame {start}), path {first_t}-{last_t}, "
          f"text on {n_text}" + (f" ({written[0]}-{written[-1]})" if written else "")
          + f", {face} {px} px, mode {a.mode}")
    if rep:
        print(f"  corners rebuilt at the frame edge: {rep['rebuilt'] or 'none'}")
        print(f"  outlier corners replaced: {rep['outliers'] or 'none'}")
        if rep["blind"]:
            print(f"  WARNING two corners outside the picture (not rebuilt, text may squeeze): {rep['blind']}")
    print(f"  largest corner step between frames: {step_max[0]:.1f} px at frame {step_max[1]} - look at it")
    if a.sheet and (written or a.check):
        s0, s1 = (written[0], written[-1]) if written else (first_t, last_t)
        contact_sheet(out, a.sheet, cols=6, rows=4, width=480, start=s0 / fps, end=(s1 + 1) / fps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
