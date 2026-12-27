# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A wall of screens: finished clips play in every empty screen of a take, they switch on one after another (or on the
beat), and whoever sits or stands in front of the wall stays in front.

  uv run screen_wall.py find take.mp4 -o wall.json [--at S]          find the empty screens, write a wall.json to fill in
  uv run screen_wall.py check wall.json -o check.jpg [--at S]        numbered screens, front figure tinted - look at it
  uv run screen_wall.py render wall.json -o wall.mp4 [--sheet s.jpg] [--crf 14] [--replace]

Why composite: a video model asked for a wall of fifteen different pictures invents fifteen strangers. Render the wall
with EMPTY, evenly dark screens and a standing camera, then put real takes into it: every face stays the one it was.

wall.json (paths relative to the file; pixels are those of the base take):
  "base"      the take (or a picture) with the empty screens
  "start", "seconds"   the part of the base that is used (default: all of it; a picture needs "seconds")
  "size"      [w, h] of the result (default: the size of the base)
  "screens"   one entry per screen: [x0, y0, x1, y1] or, seen at an angle, four corners [x,y, x,y, x,y, x,y]
              (top left, top right, bottom right, bottom left)
  "clips"     what plays: {"file", "start": s, "crop": [x, y, width], "pingpong": s, "gain": 1.2}. "crop" in pixels of
              that clip (height follows the screen; default: the middle, as large as possible). Clip k goes to screen
              k; "screen": n names it; with fewer clips than screens they repeat. A clip that is too short runs back
              and forth (reported); "pingpong" asks for that with a length of its own. No take is ever slowed down.
  "on"        when the screens light up, seconds of the result:
              {"order": "rows"|"columns"|"one-by-one"|"centre"|"random"|"together", "at": 0, "step": 0.22,
               "inside": 0.02, "beats": [..], "seconds": 0.17, "seed": 7}
              step = from group to group, inside = from screen to screen in a group; "beats" gives the time of each
              group instead. "times": [one per screen] overrides everything. "lit": true = on from the first frame.
  "front"     mask folder(s) of what is in front (ai-video sam3.py video <base> "woman, armchair" --out <folder>:
              0001.png = frame 0 of the take; name EVERYTHING that covers a screen, render warns about the rest); "front_offset": K when the masks begin at frame K. Fine hair outside the mask is
              taken from the picture: what is brighter than the empty screen, close to the mask, counts as front
              ("hair": px, default 14 at 1344, 0 = off).
  "look"      "tube" (rounded glass, scan lines, dark corners, gloss) or "flat", or an object with single values:
              gain, saturation, lift, round, corners, lines, gloss, flicker, glow
The camera must stand still: a move of more than 2 px between the first and last frame is reported. The result has no
sound and is already cut to its place - in the film's clip list it has no lead-in.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

import _studio

_studio.use()
from encoding import h264  # noqa: E402
from media import ffmpeg  # noqa: E402

LOOKS = {"tube": dict(gain=1.45, saturation=.88, lift=8, round=1, corners=.42, lines=.07, gloss=14, flicker=.035, glow=.20),
         "flat": dict(gain=1.1, saturation=1, lift=3, round=0, corners=.06, lines=0, gloss=4, flicker=0, glow=.15)}
PICTURES = {".png", ".jpg", ".jpeg", ".webp"}
ORDERS = ("rows", "columns", "one-by-one", "centre", "random", "together")


# ------------------------------------------------------------------ reading
def imread(path, flags=cv2.IMREAD_COLOR):
    im = cv2.imdecode(np.fromfile(str(path), np.uint8), flags) if Path(path).is_file() else None
    if im is None:
        sys.exit(f"cannot read {path}")
    return im


def imwrite(path, im):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(Path(path).suffix or ".jpg", im)[1].tofile(str(path))


def info(path):
    c = cv2.VideoCapture(str(path))
    if not c.isOpened():
        sys.exit(f"cannot read {path}")
    r = c.get(cv2.CAP_PROP_FPS) or 24.0, int(c.get(cv2.CAP_PROP_FRAME_COUNT)), int(c.get(3)), int(c.get(4))
    c.release()
    return r


def read(path, first, count, change=lambda f: f):
    """`count` frames from frame `first` on, each passed through `change` (so only what is needed stays in memory)."""
    c, out, i = cv2.VideoCapture(str(path)), [], 0
    while len(out) < count:
        if i < first:
            if not c.grab():
                break
        else:
            ok, f = c.read()
            if not ok:
                break
            out.append(change(f))
        i += 1
    c.release()
    return out


class Masks:
    """Mask folders of the front figures: number in the file name, 1 = the first frame of the take (minus offset)."""

    def __init__(self, folders, offset=0):
        self.sets, self.offset = [], offset
        for d in folders:
            files = {int(p.stem): p for p in Path(d).glob("*.png") if p.stem.isdigit()}
            if not files:
                sys.exit(f"no numbered masks in {d}")
            self.sets.append(files)

    def get(self, frame, w, h):
        out = np.zeros((h, w), np.float32)
        for files in self.sets:
            p = files.get(frame - self.offset + 1)
            if p is None:
                sys.exit(f"mask missing for frame {frame} of the take (front_offset {self.offset})")
            m = imread(p, cv2.IMREAD_UNCHANGED)
            m = m[..., 3] if m.ndim == 3 and m.shape[2] == 4 else m if m.ndim == 2 else m[..., 0]
            out = np.maximum(out, cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255)
        return out


# ------------------------------------------------------------------ the wall
class Wall:
    def __init__(self, path):
        self.dir = Path(path).resolve().parent
        d = self.d = json.loads(Path(path).read_text(encoding="utf-8"))
        self.base = self.file(d["base"])
        self.still = self.base.suffix.lower() in PICTURES
        if self.still:
            if "seconds" not in d:
                sys.exit('a picture as base needs "seconds"')
            self.bh, self.bw = imread(self.base).shape[:2]
            self.fps, total = float(d.get("fps", 24)), 10 ** 9
        else:
            self.fps, total, self.bw, self.bh = info(self.base)
        self.first = round(d.get("start", 0) * self.fps)
        self.n = round(d["seconds"] * self.fps) if "seconds" in d else total - self.first
        if self.n < 1 or self.first + self.n > total:
            sys.exit(f"the base has {total / self.fps:.2f} s, wanted {self.first / self.fps:.2f} + {self.n / self.fps:.2f} s")
        self.w, self.h = d.get("size", [self.bw, self.bh])
        if self.w % 2 or self.h % 2:
            sys.exit('"size" must be even')
        self.k = np.array([self.w / self.bw, self.h / self.bh])
        self.quads = []
        for i, s in enumerate(d["screens"]):
            if len(s) == 4:
                x0, y0, x1, y1 = s
                s = [x0, y0, x1, y0, x1, y1, x0, y1]
            if len(s) != 8:
                sys.exit(f"screen {i}: 4 numbers (box) or 8 (corners)")
            q = np.array(s, np.float32).reshape(4, 2) * self.k
            if cv2.contourArea(q.astype(np.float32), True) <= 0:
                sys.exit(f"screen {i}: corners must go top left, top right, bottom right, bottom left")
            self.quads.append(q.astype(np.float32))
        look = d.get("look", "tube")
        base = LOOKS[look] if isinstance(look, str) else {**LOOKS[look.get("like", "tube")], **{k: v for k, v in look.items() if k != "like"}}
        if set(base) - set(LOOKS["tube"]):
            sys.exit(f"unknown look values: {sorted(set(base) - set(LOOKS['tube']))}")
        self.look = base
        front = d.get("front") or []
        self.masks = Masks([self.file(f) for f in ([front] if isinstance(front, str) else front)], d.get("front_offset", 0)) if front else None
        self.hair = d.get("hair", 14) * self.w / 1344
        self.times = on_times(self.quads, d.get("on", {}))

    def file(self, name):
        p = Path(name)
        p = p if p.is_absolute() else self.dir / p
        if not p.exists():
            sys.exit(f"missing: {p}")
        return p

    def frames(self, numbers=None):
        """The base, frame by frame in the size of the result (numbers = only these, for check)."""
        size = (self.w, self.h)
        fit = lambda f: cv2.resize(f, size, interpolation=cv2.INTER_CUBIC if self.w >= self.bw else cv2.INTER_AREA)
        if self.still:
            f = fit(imread(self.base))
            for i in (range(self.n) if numbers is None else numbers):
                yield i, f
            return
        c, i, last = cv2.VideoCapture(str(self.base)), 0, self.first + (self.n if numbers is None else max(numbers) + 1)
        while i < last:
            k = i - self.first
            if k < 0 or (numbers is not None and k not in numbers):
                if not c.grab():
                    break
            else:
                ok, f = c.read()
                if not ok:
                    sys.exit(f"the base ends at frame {i}")
                yield k, fit(f)
            i += 1
        c.release()


def groups(quads, order, seed=7):
    """The screens in the order they light up: a list of groups. Rows and columns come from the places."""
    mid = np.array([q.mean(0) for q in quads])
    size = np.array([[np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[3] - q[0])] for q in quads])
    n = len(quads)

    def bands(axis):
        out = []
        for i in np.argsort(mid[:, axis], kind="stable"):
            if out and abs(mid[i, axis] - np.mean(mid[out[-1], axis])) < 0.5 * np.median(size[:, axis]):
                out[-1].append(int(i))
            else:
                out.append([int(i)])
        return [sorted(b, key=lambda i: mid[i, 1 - axis]) for b in out]

    if order == "together":
        return [list(range(n))]
    if order in ("rows", "columns"):
        return bands(1 if order == "rows" else 0)
    if order == "one-by-one":
        return [[i] for row in bands(1) for i in row]
    if order == "centre":
        far = np.linalg.norm((mid - mid.mean(0)) / size.mean(0), axis=1)
        return [[int(i)] for i in np.argsort(far, kind="stable")]
    if order == "random":
        return [[int(i)] for i in np.random.default_rng(seed).permutation(n)]
    sys.exit(f"on.order: one of {', '.join(ORDERS)}")


def on_times(quads, on):
    if on.get("lit"):
        return [-10.0] * len(quads)
    if "times" in on:
        if len(on["times"]) != len(quads):
            sys.exit(f"on.times has {len(on['times'])} values for {len(quads)} screens")
        return [float(t) for t in on["times"]]
    gs, beats = groups(quads, on.get("order", "rows"), on.get("seed", 7)), on.get("beats")
    if beats is not None and len(beats) < len(gs):
        sys.exit(f"on.beats has {len(beats)} times for {len(gs)} groups of screens")
    t = [0.0] * len(quads)
    for g, ids in enumerate(gs):
        for k, i in enumerate(ids):
            t[i] = (beats[g] if beats is not None else on.get("at", 0) + g * on.get("step", .22)) + k * on.get("inside", .02)
    return t


def back_and_forth(t, length):
    """Second inside a clip of `length` s at second t of the wall."""
    return length - abs(length - t % (2 * length)) if length > 0 else 0.0


class Screen:
    """One screen: its clip, already cropped and scaled, and its shape in the picture."""

    def __init__(self, wall, i, quad, clip, say):
        look, self.i, self.on = wall.look, i, wall.times[i]
        self.w = max(8, round(max(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3]))))
        self.h = max(8, round(max(np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1]))))
        p = wall.file(clip["file"])
        start, need = float(clip.get("start", 0)), wall.n / wall.fps
        if p.suffix.lower() in PICTURES:
            im = imread(p)
            H, W = im.shape[:2]
            self.fps = 24.0
        else:
            self.fps, total, W, H = info(p)
            im = None
        cw = clip.get("crop", [0, 0, 0])[2] or min(W, H * self.w / self.h)
        ch = cw * self.h / self.w
        if cw > W + 1 or ch > H + 1:
            sys.exit(f"screen {i}: crop {cw:.0f} x {ch:.0f} is larger than {p.name} ({W} x {H})")
        x, y = clip["crop"][:2] if "crop" in clip else ((W - cw) / 2, (H - ch) / 2)
        x, y = int(np.clip(x, 0, max(0, W - cw))), int(np.clip(y, 0, max(0, H - ch)))
        cw, ch = min(W - x, round(cw)), min(H - y, round(ch))
        small = lambda f: cv2.resize(f[y:y + ch, x:x + cw], (self.w, self.h), interpolation=cv2.INTER_AREA if cw > self.w else cv2.INTER_CUBIC)
        if im is not None:
            self.pics, self.len = [small(im)], 0.0
        else:
            left = total / self.fps - start
            if left <= 0:
                sys.exit(f"screen {i}: {p.name} has only {total / self.fps:.2f} s, start {start}")
            want = clip.get("pingpong", need)
            self.pics = read(p, round(start * self.fps), round(min(want, left) * self.fps) + 1, small)
            self.len = (len(self.pics) - 1) / self.fps
            if "pingpong" not in clip and self.len < need - 1.5 / self.fps:
                say(f"screen {i}: {p.name} gives {self.len:.2f} s of {need:.2f} s - it runs back and forth")
        self.gain = look["gain"] * clip.get("gain", 1)
        # the shape and the light on the glass, in the screen's own flat picture
        u, v = np.meshgrid(np.linspace(-1, 1, self.w), np.linspace(-1, 1, self.h))
        if look["round"]:
            shape = np.clip((.93 - (np.abs(u) ** 7 + np.abs(v) ** 7)) / .09, 0, 1)
        else:
            edge = np.minimum((1 - np.abs(u)) * self.w / 2, (1 - np.abs(v)) * self.h / 2)
            shape = np.clip(edge, 0, 1)
        self.light = ((1 - look["corners"] * (u ** 2 + v ** 2) / 1.6)
                      * (1 - look["lines"] + look["lines"] * np.sin(np.arange(self.h) * np.pi * 2 / 3))[:, None]).astype(np.float32)[..., None]
        self.gloss = (np.clip(1 - ((u + .55) ** 2 + (v + .62) ** 2) * 3.2, 0, 1) * look["gloss"]).astype(np.float32)[..., None]
        # place: a box on whole pixels is copied, anything else is warped
        x0, y0 = np.floor(quad.min(0)).astype(int) - 1
        x1, y1 = np.ceil(quad.max(0)).astype(int) + 2
        self.box = (max(0, x0), max(0, y0), min(wall.w, x1), min(wall.h, y1))
        bx, by = self.box[0], self.box[1]
        src = np.array([[0, 0], [self.w - 1, 0], [self.w - 1, self.h - 1], [0, self.h - 1]], np.float32)
        dst = quad - np.array([bx, by], np.float32) - np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
        self.M = cv2.getPerspectiveTransform(src, dst.astype(np.float32))
        self.size = (self.box[2] - self.box[0], self.box[3] - self.box[1])
        self.mask = np.clip(cv2.warpPerspective(shape.astype(np.float32), self.M, self.size, flags=cv2.INTER_LINEAR), 0, 1)
        self.quad = quad

    def picture(self, t, look, opening):
        q = t - self.on
        if q < 0:
            return None
        f = self.pics[min(round(back_and_forth(t, self.len) * self.fps), len(self.pics) - 1)].astype(np.float32)
        g = f.mean(2, keepdims=True)
        f = (g + (f - g) * look["saturation"]) * self.gain + look["lift"]
        if q < opening:                                  # switching on: a bright bar opens from the middle
            o = max(.03, q / opening)
            f = np.where((np.abs(np.linspace(-1, 1, self.h)) < o)[:, None, None], f * .5 + 150 * (1 - o) + 40, 6)
        f = f * (1 + look["flicker"] * np.sin(t * 61 + self.i * 1.7)) * self.light + self.gloss
        return cv2.warpPerspective(f, self.M, self.size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def front_alpha(picture, mask, screens, hair):
    """What is in front, 0..1: the mask, and near its edge everything clearly brighter or redder than the empty
    screen behind it (single hairs, fur)."""
    solid = cv2.GaussianBlur(mask, (0, 0), 1.2)
    if hair < 1:
        return solid
    r = int(round(hair))
    near = cv2.dilate((mask > .5).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    out = solid.copy()
    for s in screens:
        x0, y0, x1, y1 = s.box
        n = near[y0:y1, x0:x1].astype(bool) & (s.mask > .5)
        if not n.any():
            continue
        p = picture[y0:y1, x0:x1].astype(np.float32)
        empty = (s.mask > .9) & ~near[y0:y1, x0:x1].astype(bool)
        if empty.sum() < 200:
            continue                                     # almost covered: nothing to compare with
        d = (p - np.median(p[empty], axis=0)).max(2)
        noise = float(np.percentile(d[empty], 98))
        a = np.clip((d - noise - 6) / 40, 0, 1) * n
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], cv2.GaussianBlur(a, (0, 0), .7))
    return out


def uncovered(wall, screens, k, b):
    """Screens with something solid in front that no mask holds (a chair back, a lamp): the clip would run across it."""
    front = front_alpha(b, wall.masks.get(wall.first + k, wall.w, wall.h), screens, wall.hair) if wall.masks else np.zeros((wall.h, wall.w), np.float32)
    seen = []
    for s in screens:
        x0, y0, x1, y1 = s.box
        inside = cv2.erode((s.mask > .9).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        free = inside & (cv2.dilate(front[y0:y1, x0:x1], np.ones((7, 7), np.uint8)) < .1)
        if free.sum() >= 200:
            p = b[y0:y1, x0:x1].astype(np.float32)
            seen.append((s.i, inside, free, p, np.median(p[free], axis=0)))
    if not seen:
        return []
    usual, out = np.median([q[4] for q in seen], axis=0), []
    for i, inside, free, p, own in seen:                 # a screen that is mostly covered is compared with the others
        far = np.abs(p - (own if free.sum() > .5 * inside.sum() else usual)).max(2)
        spot = cv2.morphologyEx((free & (far > 30)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        if spot.sum() > .004 * inside.sum():
            out.append(i)
    return out


def compose(wall, screens, k, b):
    t, look, opening = k / wall.fps, wall.look, wall.d.get("on", {}).get("seconds", .17)
    b = b.astype(np.float32)
    L, M = np.zeros((wall.h, wall.w, 3), np.float32), np.zeros((wall.h, wall.w), np.float32)
    for s in screens:
        f = s.picture(t, look, opening)
        if f is None:
            continue
        x0, y0, x1, y1 = s.box
        m = s.mask[..., None]
        L[y0:y1, x0:x1] = L[y0:y1, x0:x1] * (1 - m) + np.clip(f, 0, 255) * m
        M[y0:y1, x0:x1] = np.maximum(M[y0:y1, x0:x1], s.mask)
    light = L                                            # premultiplied: L already carries the mask
    if wall.masks:
        keep = 1 - front_alpha(b, wall.masks.get(wall.first + k, wall.w, wall.h), screens, wall.hair)
        light, M = L * keep[..., None], M * keep
    out = b * (1 - M[..., None]) + light
    if look["glow"]:                                     # the screens light up their surroundings a little
        g = cv2.GaussianBlur(cv2.resize(light, (wall.w // 8, wall.h // 8), interpolation=cv2.INTER_AREA), (0, 0), 7 * wall.w / 1920)
        out += cv2.resize(g, (wall.w, wall.h)) * look["glow"] * (1 - M[..., None])
    return np.clip(out, 0, 255).astype(np.uint8)


def build(wall, say=print):
    clips = wall.d.get("clips") or []
    if not clips:
        sys.exit('"clips" is empty - which takes play in the screens?')
    n, given = len(wall.quads), {}
    for k, c in enumerate(clips):
        i = c.get("screen", k)
        if not 0 <= i < n:
            sys.exit(f"clip {k}: there is no screen {i} (0-{n - 1})")
        if i in given:
            sys.exit(f"screen {i} has two clips")
        given[i] = c
    free = [i for i in range(n) if i not in given]
    if free:
        say(f"{len(clips)} clips for {n} screens: screens {free} repeat them")
        for j, i in enumerate(free):
            given[i] = clips[j % len(clips)]
    return [Screen(wall, i, q, given[i], say) for i, q in enumerate(wall.quads)]


def camera_move(wall):
    """Pixels the picture moves between the first and the last frame, or None for a picture."""
    if wall.still or wall.n < 2:
        return None
    a, b = (cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32) for _, f in wall.frames([0, wall.n - 1]))
    if wall.masks:                                       # the figure may move, the wall may not
        m = np.maximum(wall.masks.get(wall.first, wall.w, wall.h), wall.masks.get(wall.first + wall.n - 1, wall.w, wall.h)) > .1
        a[m] = b[m] = 0
    (x, y), _ = cv2.phaseCorrelate(a, b, cv2.createHanningWindow((wall.w, wall.h), cv2.CV_32F))
    return float(np.hypot(x, y))


# ------------------------------------------------------------------ finding the screens
def find_screens(im, grow=.04):
    """Empty screens = even, equally large, four-cornered areas. Covered ones are added where a grid demands them."""
    H, W = im.shape[:2]
    g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), 1.5 * W / 1344)
    edge = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    best = []
    for limit in (6, 10, 16, 24):
        calm = cv2.erode((edge < limit).astype(np.uint8), np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(calm)
        found = [st[i, :4] for i in range(1, n) if st[i, 2] > W * .03 and st[i, 3] > H * .03 and st[i, 2] < W * .6
                 and st[i, 4] > .82 * st[i, 2] * st[i, 3]]
        for f in found:                                  # the largest set of areas of about the same size
            same = [q for q in found if abs(q[2] / f[2] - 1) < .18 and abs(q[3] / f[3] - 1) < .18]
            if len(same) > len(best):
                best = same
    if not best:
        return [], 0
    boxes = np.array([[x - 1, y - 1, x + w + 1, y + h + 1] for x, y, w, h in best], float)
    seen = len(boxes)
    quads = [np.array([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]) for b in boxes]
    rows, cols = groups(quads, "rows"), groups(quads, "columns")
    out = []
    for r in rows:
        for c in cols:
            hit = set(r) & set(c)
            if hit:
                out.append(boxes[hit.pop()])
            elif len(rows) * len(cols) <= 2 * seen:
                out.append([np.median(boxes[c, 0]), np.median(boxes[r, 1]), np.median(boxes[c, 2]), np.median(boxes[r, 3])])
    out = np.array(out, float)                           # the calm area ends before the rim of the glass
    d = np.stack([out[:, 2] - out[:, 0], out[:, 3] - out[:, 1]], 1) * grow
    out = np.concatenate([out[:, :2] - d, out[:, 2:] + d], 1)
    return [[int(round(v)) for v in b] for b in out], seen


def numbered(im, quads, times=None):
    im = im.copy()
    for i, q in enumerate(quads):
        cv2.polylines(im, [np.round(q).astype(np.int32)], True, (0, 255, 255), 2, cv2.LINE_AA)
        x, y = q.mean(0).astype(int)
        text = str(i) + (f"  {times[i]:.2f}s" if times and times[i] >= 0 else "")
        cv2.putText(im, text, (x - 9 * len(text), y), 0, .8 * im.shape[1] / 1344, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(im, text, (x - 9 * len(text), y), 0, .8 * im.shape[1] / 1344, (0, 255, 255), 2, cv2.LINE_AA)
    return im


def fresh(path, replace):
    if Path(path).exists() and not replace:
        sys.exit(f"{path} exists - --replace to write over it")
    Path(path).parent.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ commands
def cmd_find(a):
    fresh(a.out, a.replace)
    if Path(a.input).suffix.lower() in PICTURES:
        im = imread(a.input)
    else:
        fps, _, _, _ = info(a.input)
        im = (read(a.input, round(a.at * fps), 1) or sys.exit("no frame at --at"))[0]
    boxes, seen = find_screens(im, a.grow)
    if not boxes:
        sys.exit("no even, equally large screens found - write the corners into wall.json by hand (check shows them)")
    out = Path(a.out)
    try:
        base = Path(os.path.relpath(Path(a.input).resolve(), out.resolve().parent)).as_posix()
    except ValueError:                                   # another drive
        base = Path(a.input).resolve().as_posix()
    d = {"base": base, "start": 0, "screens": boxes, "clips": [], "on": {"order": "rows", "at": 0, "step": .22}, "look": "tube"}
    text = json.dumps(d, indent=1)
    for b in boxes:
        text = text.replace(json.dumps(b, indent=1).replace("\n", "\n  "), json.dumps(b))
    out.write_text(text, encoding="utf-8")
    pic = out.with_name(out.stem + "_find.jpg")
    imwrite(pic, numbered(im, [np.array([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]], np.float32) for b in boxes]))
    print(f"{len(boxes)} screens ({seen} seen, {len(boxes) - seen} added from the grid) -> {out}\nlook at {pic}, correct the numbers, fill in \"clips\"")


def cmd_check(a):
    w = Wall(a.wall)
    k = min(w.n - 1, max(0, round(a.at * w.fps)))
    im = next(w.frames([k]))[1]
    if w.masks:
        m = front_alpha(im, w.masks.get(w.first + k, w.w, w.h), build(w), w.hair)[..., None] if w.d.get("clips") else \
            w.masks.get(w.first + k, w.w, w.h)[..., None]
        im = (im * (1 - .55 * m) + np.array([255, 0, 255]) * .55 * m).astype(np.uint8)
    imwrite(a.out, numbered(im, w.quads, w.times))
    print(f"{len(w.quads)} screens, second {k / w.fps:.2f} -> {a.out}")


def cmd_render(a):
    fresh(a.out, a.replace)
    w = Wall(a.wall)
    screens = build(w)
    move = camera_move(w)
    if move is not None and move > 2:
        print(f"WARNING: the camera moves {move:.1f} px in the base - the screens stand still, the clips will slide")
    odd = sorted({i for k, b in w.frames(sorted({0, w.n // 2, w.n - 1})) for i in uncovered(w, screens, k, b)})
    if odd:
        print(f"WARNING: something stands in front of screens {odd} that no mask holds (or the screen is not empty, or its corners reach over the frame) - "
              "add it to the sam3.py text, e.g. \"woman, armchair\", and look at the sheet")
    late = [i for i, t in enumerate(w.times) if t > w.n / w.fps]
    if late:
        print(f"WARNING: screens {late} light up after the end")
    tmp = Path(a.out).with_name(Path(a.out).stem + ".part.mp4")
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w.w}x{w.h}", "-r", f"{w.fps:.6g}",
                          "-i", "-", *h264(a.crf), "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    keep, tiles = {round(v) for v in np.linspace(0, w.n - 1, 6)}, []
    for k, b in w.frames():
        o = compose(w, screens, k, b)
        p.stdin.write(o.tobytes())
        if k in keep:
            tiles.append(cv2.resize(o, (640, round(640 * w.h / w.w))))
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    tmp.replace(a.out)
    if a.sheet:
        tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 3)
        imwrite(a.sheet, np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]))
    print(f"{a.out}: {w.n} frames, {w.n / w.fps:.2f} s, {len(screens)} screens")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("input")
    f.add_argument("--grow", type=float, default=.04, help="widen the found areas to the rim, share of width / height")
    c = sub.add_parser("check")
    r = sub.add_parser("render")
    for p in (c, r):
        p.add_argument("wall")
    for p in (f, c):
        p.add_argument("--at", type=float, default=0.0, help="second (find: of the take, check: of the result)")
    r.add_argument("--sheet", help="also write six frames as one picture")
    r.add_argument("--crf", type=int, default=14)
    for p in (f, c, r):
        p.add_argument("-o", "--out", required=True)
    for p in (f, r):
        p.add_argument("--replace", action="store_true", help="write over an existing file")
    a = ap.parse_args()
    {"find": cmd_find, "check": cmd_check, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    main()
