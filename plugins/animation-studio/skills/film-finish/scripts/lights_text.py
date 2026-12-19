# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0", "scikit-image==0.26.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Lettering as a chain of fairy lights over a finished video: glow points along the centre line of the letters,
switched on word by word at given times. A title can stand, or the camera "flies through" it (it grows from a
vanishing point, turns into bokeh and bursts into gold sparks); short texts / digits ("marks") sit above objects and
follow hand keyframes; a small plain note (an AI notice) fades in in a corner.

    uv run lights_text.py take.mp4 spec.json --out take_lights_v1.mp4 [--at SECONDS] [--sheet sheet.png]
                          [--sheet-span 0:4] [--replace]
    uv run lights_text.py still.png spec.json --out t.mp4 --seconds 4 --fps 24        (a still as the picture)
    uv run lights_text.py color:12,16,30 spec.json --out t.mp4 --size 1280x720        (a plain colour, for tests)

spec.json (all sizes and positions are fractions of the picture, so one spec fits every frame size):

    {"seed": 4, "font": "palabi.ttf", "color": [255, 189, 92], "core": [255, 242, 204], "spacing": 0.05,
     "items": [
       {"kind": "title", "at": [0.5, 0.4], "darken": 0.38, "sparks": true, "snow": true,
        "lines": [{"words": ["Advent"], "on": [0.42], "size": 0.28, "y": -0.21},
                  {"text": "bei uns zu Haus", "on": [0.84, 1.05, 1.26, 1.65], "size": 0.14, "y": 0.10}],
        "fly": {"start": 0, "end": 3.75}},
       {"kind": "marks", "size": 0.12, "off": 3.5,
        "marks": [{"text": "1", "on": 0.78, "keys": {"0": [700, 508], "88": [655, 586]}}]},
       {"kind": "note", "text": "Pictures, video and music AI-generated", "corner": "bottom-right", "from": 3.6}]}

Times are seconds of the input clip (with --at S: seconds of the film / song, the clip starts at S). The light is
laid on additively (screen); the picture under a title is darkened a little so that the gold carries. The input's
sound is copied, frame count, size and frame rate stay. CPU only. Nothing is overwritten without --replace.
Every key, the method and the lessons of the film it comes from: references/lights-text.md.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.morphology import skeletonize

import _studio

_studio.use()
from encoding import h264, video_size  # noqa: E402
from media import contact_sheet, duration, ffmpeg, has_audio, video_fps  # noqa: E402
from text_card import find_font  # noqa: E402

TITLE_FACES = ["palabi.ttf", "georgiaz.ttf", "constanz.ttf", "timesbi.ttf", "DejaVuSerif-BoldItalic.ttf",
               "DejaVuSerif-Bold.ttf", "Georgia Bold Italic.ttf", "Times New Roman Bold Italic.ttf", "georgiab.ttf"]
NOTE_FACES = ["segoeui.ttf", "DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "Helvetica.ttc", "LiberationSans-Regular.ttf"]
GOLD = (255 * 1.00, 255 * 0.74, 255 * 0.36)       # the glow
CORE = (255 * 1.00, 255 * 0.95, 255 * 0.80)       # the hot middle of every point
SNOW = np.array([0.75, 0.82, 0.95], np.float32)
REF_PX = 150            # letters are never traced smaller than this (thin strokes lose their centre line)
STILLS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
KEYS = {
    "top": {"seed", "font", "color", "core", "spacing", "items"},
    "title": {"kind", "lines", "at", "fly", "off", "darken", "sparks", "sparks_to", "snow", "grow", "glow", "font",
              "color", "core", "spacing"},
    "line": {"words", "text", "on", "size", "y"},
    "fly": {"start", "end", "vanish"},
    "marks": {"kind", "marks", "size", "lift", "off", "keys_in", "unit", "glow", "font", "color", "core", "spacing"},
    "mark": {"text", "on", "off", "size", "keys"},
    "note": {"kind", "text", "corner", "size", "from", "fade", "opacity", "color", "margin", "font"},
}


def stop(msg):
    print(f"lights_text: {msg}", file=sys.stderr)
    raise SystemExit(2)


def known(d, kind, where):
    if not isinstance(d, dict):
        stop(f"{where}: expected an object")
    bad = sorted(set(d) - KEYS[kind])
    if bad:
        stop(f"{where}: unknown key(s) {', '.join(bad)} - known: {', '.join(sorted(KEYS[kind]))}")


def colour(v, where):
    if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) and 0 <= x <= 255 for x in v)):
        stop(f"{where}: give [r, g, b] with values 0-255")
    return np.array(v, np.float32) / 255


def load_font(name, faces, px, spec_dir):
    """A font file (path, also relative to the spec), a file name of an installed font, else the first installed
    face of the list. Fonts are never downloaded."""
    if name and not Path(name).is_file() and (spec_dir / name).is_file():
        name = str(spec_dir / name)
    for n in ([name] if name else faces):
        try:
            return find_font(n, px)
        except SystemExit:
            if name:
                stop(f"font {name!r} not found - give a font file path in the spec (\"font\"), or the file name of "
                     "an installed font")
    stop("no font found: none of " + ", ".join(faces) + " is installed - give a font file path in the spec (\"font\")")


# ------------------------------------------------------------------ glow points along the letters' centre line
def word_points(word, font, px, spacing):
    """Points on the skeleton of the rendered word, at least `spacing` x letter size apart.
    -> (xy relative to the word's left / the line's top, position in the word 0..1), width of the word"""
    d = ImageDraw.Draw(Image.new("L", (10, 10)))
    width = int(d.textlength(word, font=font))
    pad = int(px * 0.2) + 4
    im = Image.new("L", (width + 2 * pad, int(px * 1.6) + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad, pad), word, font=font, fill=255)
    ys, xs = np.nonzero(skeletonize(np.asarray(im) > 128))
    chosen, gap = [], px * spacing
    for i in np.argsort(xs):
        p = np.array([xs[i], ys[i]], float)
        if all(np.hypot(*(p - q)) >= gap for q in chosen[-60:]):
            chosen.append(p)
    xy = np.array(chosen, np.float32).reshape(-1, 2) - pad
    return xy, xy[:, 0] / max(1, width)


def sprite(radius, hard):
    """A soft point of light: hard = 0 a glow (Gauss), hard = 1 a bokeh disc."""
    r = max(2, int(radius * (3 if hard < 1 else 1.9)))
    y, x = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    d = np.hypot(x, y)
    g = np.exp(-(d / max(0.6, radius)) ** 2)
    disc = np.clip((radius * 1.6 - d) / max(1.0, radius * 0.25), 0, 1) * 0.35
    return g * (1 - hard) + disc * hard


def stamp(light, x, y, sp, rgb):
    H, W = light.shape[:2]
    r = sp.shape[0] // 2
    xi, yi = int(round(x)), int(round(y))
    x0, y0, x1, y1 = xi - r, yi - r, xi + r + 1, yi + r + 1
    if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H:
        return
    a0, b0 = max(0, -x0), max(0, -y0)
    a1, b1 = sp.shape[1] - max(0, x1 - W), sp.shape[0] - max(0, y1 - H)
    light[y0 + b0:y0 + b1, x0 + a0:x0 + a1] += sp[b0:b1, a0:a1, None] * rgb


def ramp(x):
    return float(np.clip(x, 0, 1))


# ------------------------------------------------------------------ items
class Title:
    """Lines of words that switch on one after the other; with "fly" the camera flies through them."""

    def __init__(self, it, top, W, H, rng, spec_dir, where):
        known(it, "title", where)
        k = self.k = H / 1080
        self.W, self.H, self.rng = W, H, rng
        at = it.get("at", [0.5, 0.4])
        fly = it.get("fly")
        if fly is not None:
            known(fly, "fly", where + ".fly")
            if "end" not in fly:
                stop(f"{where}.fly: needs \"end\" (the second the camera has passed the lettering)")
            at = fly.get("vanish", at)
            self.fly = (float(fly.get("start", 0.0)), float(fly["end"]))
            if self.fly[1] <= self.fly[0]:
                stop(f"{where}.fly: end must be after start")
        else:
            self.fly = None
        self.vp = np.array([at[0] * W, at[1] * H])
        self.off = it.get("off")
        self.dark = float(it.get("darken", 0.38))
        self.grow = float(it.get("grow", 0.012))
        self.gold = colour(it.get("color", top.get("color", GOLD)), where + ".color")
        self.core = colour(it.get("core", top.get("core", CORE)), where + ".core")
        self.glow = float(it.get("glow", 10 / 1080)) * H
        spacing = float(it.get("spacing", top.get("spacing", 0.05)))
        lines = it.get("lines")
        if not lines:
            stop(f"{where}: needs \"lines\"")
        xy, t_on = [], []
        y_auto = -sum(float(ln.get("size", 0.28 if i == 0 else 0.14)) for i, ln in enumerate(lines)) * 0.6
        for i, ln in enumerate(lines):
            w_ = f"{where}.lines[{i}]"
            known(ln, "line", w_)
            words = ln.get("words") or str(ln.get("text", "")).split()
            if not words:
                stop(f"{w_}: needs \"words\" or \"text\"")
            on = ln.get("on")
            if isinstance(on, (int, float)):
                on = [on] * len(words)
            if not isinstance(on, list) or len(on) != len(words):
                stop(f"{w_}: \"on\" needs one switch-on time per word ({len(words)} words: {' / '.join(words)})")
            size = float(ln.get("size", 0.28 if i == 0 else 0.14))
            px = max(4, round(size * H))
            y0 = float(ln["y"]) * H if "y" in ln else y_auto * H
            y_auto += size * 1.2
            ref = max(px, REF_PX)
            font = load_font(it.get("font", top.get("font")), TITLE_FACES, round(ref), spec_dir)
            self.font = font
            d = ImageDraw.Draw(Image.new("L", (10, 10)))
            x = -d.textlength(" ".join(words), font=font) / 2
            for w, t in zip(words, on):
                p, pos = word_points(w, font, ref, spacing)
                q = px / ref
                xy.append(np.stack([(x + p[:, 0]) * q, y0 + p[:, 1] * q], axis=1))
                t_on.append(float(t) + 0.22 * pos)
                x += d.textlength(w + " ", font=font)
        self.xy = np.concatenate(xy).astype(np.float32)
        self.t_on = np.concatenate(t_on).astype(np.float32)
        self.first = min(float(t) for ln in lines for t in (ln["on"] if isinstance(ln["on"], list) else [ln["on"]]))
        n = self.n = len(self.xy)
        if n == 0:
            stop(f"{where}: the lettering has no points (empty words?)")
        # the order of these draws is the order of the film this comes from - same seed, same picture
        self.phase = rng.uniform(0, 6.28, n).astype(np.float32)
        self.tempo = rng.uniform(2.0, 5.0, n).astype(np.float32)
        sparks, snow = it.get("sparks", True), it.get("snow", self.fly is not None)
        end = self.fly[1] if self.fly else 0.0
        nf = self.nf = (260 if sparks is True else int(sparks or 0)) if self.fly else 0
        self.f_i = rng.integers(0, n, nf)
        self.f_t0 = rng.uniform(end - 0.9, end - 0.15, nf)
        self.f_life = rng.uniform(1.1, 2.3, nf)
        self.f_drift = rng.normal(0, 1, (nf, 2)) * 60 * k
        to = it.get("sparks_to", [40 / 1080, 190 / 1080])      # where the draught carries them, from the vanishing point
        self.f_to = np.array([to[0] * H, to[1] * H])
        ns = self.ns = 70 if snow is True else int(snow or 0)
        self.s_x, self.s_y0 = rng.uniform(0, W, ns), rng.uniform(-H, H, ns)
        self.s_v, self.s_r = rng.uniform(140, 330, ns) * k, rng.uniform(1.5, 7, ns) * k
        self.s_w = rng.uniform(0, 6.28, ns)
        self.s_sp = [sprite(r, 0.6 if r > 4 * k else 0) for r in self.s_r]
        self.s_far = [r > 4 * k for r in self.s_r]

    def scale(self, t):
        if self.fly is None:
            return 1.0 + self.grow * max(0.0, t - self.first)          # stands, grows hardly noticeably
        u = max(0.0, (t - self.fly[0]) / (self.fly[1] - self.fly[0]))
        return 1.0 / (1 - min(0.985, u ** 3.2))                        # grows with the flight, then past the camera

    def ends(self):
        if self.fly:
            return self.fly[1] + 2.4
        return self.off if self.off is not None else float("inf")

    def draw(self, light, t):
        """Adds this title's light; -> how much the picture is darkened under it (0..1 x "darken")."""
        k, rng, vp = self.k, self.rng, self.vp
        gone = ramp((self.off - t) / 0.5) if self.off is not None else 1.0
        s = self.scale(t)
        if s < 30:
            blur = ramp((s - 1.6) / 5.0)                               # near the camera: bokeh
            seen = ramp((26 - s) / 14) * gone
            sp_halo = sprite(self.glow * s ** 0.8 * (1 + 2.5 * blur), blur)
            sp_core = sprite(0.3 * self.glow * s ** 0.8 * (1 + 3 * blur), blur)
            p = vp + self.xy * s
            age = t - self.t_on
            flicker = np.where((age >= 0) & (age < 0.16), rng.uniform(0.15, 1.4, self.n), 1.0)
            lit = np.where(age < 0, 0.0, 1.0) * flicker * (0.82 + 0.18 * np.sin(self.phase + self.tempo * t)) * seen
            for i in np.nonzero(lit > 0.01)[0]:
                stamp(light, p[i, 0], p[i, 1], sp_halo, self.gold * (0.55 * lit[i]))
                stamp(light, p[i, 0], p[i, 1], sp_core, self.core * (1.25 * lit[i] * (1 - 0.6 * blur)))
        if self.nf:                                                    # sparks leave the lettering with the draught
            sp_f, sp_fh = sprite(3.4 * k, 0), sprite(11.0 * k, 0)
            for j in range(self.nf):
                a = (t - self.f_t0[j]) / self.f_life[j]
                if 0 <= a <= 1:
                    start = vp + self.xy[self.f_i[j]] * min(self.scale(self.f_t0[j]), 3.2)
                    end = vp + self.f_to + self.f_drift[j] * 2.2
                    e = 1 - (1 - a) ** 2
                    pos = start * (1 - e) + end * e + self.f_drift[j] * np.sin(a * 3.14) * np.array([1.0, 0.6])
                    h = (1 - a) ** 1.3 * (0.7 + 0.3 * np.sin(40 * t + j))
                    stamp(light, pos[0], pos[1], sp_fh, self.gold * (0.35 * h))
                    stamp(light, pos[0], pos[1], sp_f, self.core * (1.1 * h))
        if self.ns:                                                    # snowflakes in front, until the fly-through
            out = ramp((self.fly[1] + 0.2 - t) / 0.8) if self.fly else gone
            if out > 0:
                for j in range(self.ns):
                    y = (self.s_y0[j] + self.s_v[j] * t) % (self.H + 40 * k) - 20 * k
                    x = (self.s_x[j] + 30 * k * np.sin(self.s_w[j] + t * 1.3) + (self.s_x[j] - vp[0]) * 0.12 * t) % self.W
                    stamp(light, x, y, self.s_sp[j], SNOW * (0.5 * out * (0.5 if self.s_far[j] else 1)))
        d = ramp((t - self.first + 0.1) / 0.5) * gone
        if self.fly:
            d *= ramp((self.fly[1] - 0.4 - t) / 0.6)
        return self.dark * d


class Marks:
    """Short texts / digits above objects: each follows its keyframes and switches on at its own time."""

    def __init__(self, it, top, W, H, rng, spec_dir, fps, at, where):
        known(it, "marks", where)
        self.k, self.rng, self.fps = H / 1080, rng, fps
        self.gold = colour(it.get("color", top.get("color", GOLD)), where + ".color")
        self.core = colour(it.get("core", top.get("core", CORE)), where + ".core")
        self.lift = float(it.get("lift", 0.6))
        self.glow = it.get("glow")
        spacing = float(it.get("spacing", top.get("spacing", 0.05)))
        unit, keys_in = it.get("unit", "px"), it.get("keys_in", "frames")
        if unit not in ("px", "fraction"):
            stop(f"{where}.unit: \"px\" (pixels of the input picture) or \"fraction\" (0..1 of width / height)")
        if keys_in not in ("frames", "seconds"):
            stop(f"{where}.keys_in: \"frames\" (frame numbers of the input clip, from 0) or \"seconds\"")
        if not it.get("marks"):
            stop(f"{where}: needs \"marks\"")
        font = load_font(it.get("font", top.get("font")), TITLE_FACES, REF_PX + 50, spec_dir)
        self.marks = []
        for i, m in enumerate(it["marks"]):
            w_ = f"{where}.marks[{i}]"
            known(m, "mark", w_)
            if not str(m.get("text", "")).strip() or "on" not in m or not m.get("keys"):
                stop(f"{w_}: needs \"text\", \"on\" (seconds) and \"keys\" ({{frame: [x, y], ...}})")
            keys = m["keys"]
            rows = [(k_, v) for k_, v in keys.items()] if isinstance(keys, dict) else [(r[0], r[1:]) for r in keys]
            try:
                rows = sorted((float(k_), float(v[0]), float(v[1])) for k_, v in rows)
            except (TypeError, ValueError, IndexError):
                stop(f"{w_}.keys: give {{\"frame\": [x, y], ...}} or [[frame, x, y], ...]")
            kf = np.array(rows, np.float64)
            if keys_in == "seconds":
                kf[:, 0] = (kf[:, 0] - at) * fps
            if unit == "fraction":
                kf[:, 1] *= W
                kf[:, 2] *= H
            pts, _ = word_points(str(m["text"]), font, REF_PX + 50, spacing)
            if len(pts) == 0:
                stop(f"{w_}: the text {m['text']!r} has no points")
            pts = pts - pts.mean(axis=0)
            px = max(4, round(float(m.get("size", it.get("size", 0.12))) * H))
            off = m.get("off", it.get("off"))
            self.marks.append(dict(kf=kf, pts=pts * (px / (REF_PX + 50)), px=px, on=float(m["on"]),
                                   off=float("inf") if off is None else float(off)))

    def ends(self):
        return max(m["off"] for m in self.marks)

    def place(self, m, frame):
        kf = m["kf"]
        return np.array([np.interp(frame, kf[:, 0], kf[:, 1]), np.interp(frame, kf[:, 0], kf[:, 2])])

    def draw(self, light, t, frame):
        for m in self.marks:
            age = t - m["on"]
            gone = ramp((m["off"] - t) / 0.35)
            if age < 0 or gone <= 0:
                continue
            px = m["px"]
            pop = 1 + 0.35 * max(0.0, 1 - age / 0.25)                  # a short pop when it switches on
            centre = self.place(m, frame) - np.array([0.0, self.lift * px])
            lit = (self.rng.uniform(0.2, 1.4) if age < 0.14 else 1.0) * gone
            halo = self.glow * light.shape[0] if self.glow else max(3.0 * self.k, px * 0.074)
            sp_halo, sp_core = sprite(halo, 0), sprite(max(1.2 * self.k, halo * 0.35), 0)
            for q in m["pts"] * pop + centre:
                stamp(light, q[0], q[1], sp_halo, self.gold * (0.5 * lit))
                stamp(light, q[0], q[1], sp_core, self.core * (1.2 * lit))
        return 0.0


class Note:
    """A small plain text in a corner (e.g. the AI notice): fades in and stays."""

    def __init__(self, it, top, W, H, spec_dir, where):
        known(it, "note", where)
        if not str(it.get("text", "")).strip():
            stop(f"{where}: needs \"text\"")
        corner = it.get("corner", "bottom-right")
        if corner not in ("bottom-right", "bottom-left", "top-right", "top-left"):
            stop(f"{where}.corner: bottom-right, bottom-left, top-right or top-left")
        px = max(8, round(float(it.get("size", 26 / 1080)) * H))
        font = load_font(it.get("font"), NOTE_FACES, px, spec_dir)
        mx = float(it.get("margin", 0.044)) * H
        my = mx * 0.8
        right, bottom = corner.endswith("right"), corner.startswith("bottom")
        im = Image.new("L", (W, H), 0)
        ImageDraw.Draw(im).text((W - mx if right else mx, H - my if bottom else my), str(it["text"]), font=font,
                                fill=255, anchor=("r" if right else "l") + ("d" if bottom else "a"))
        self.mask = np.asarray(im, np.float32)[..., None] / 255
        self.start, self.fade = float(it.get("from", 0.0)), max(1e-3, float(it.get("fade", 0.8)))
        self.opacity = float(it.get("opacity", 0.62))
        self.rgb = colour(it.get("color", [235, 235, 235]), where + ".color")

    def apply(self, out, t):
        a = ramp((t - self.start) / self.fade)
        if a <= 0:
            return out, False
        return out + self.mask * (self.opacity * a) * (self.rgb - out), True


# ------------------------------------------------------------------ input / output
def frame_rate(v):
    """ffmpeg's rounded "23.98 fps" back to the exact rate."""
    for name, exact in (("23.98", "24000/1001"), ("29.97", "30000/1001"), ("59.94", "60000/1001")):
        if abs(v - float(name)) < 0.006:
            n, d = exact.split("/")
            return exact, int(n) / int(d)
    return f"{v:g}", float(v)


def open_input(a):
    """-> (W, H, fps text, fps, frames iterator, sound source or None)"""
    src = a.video
    if src.startswith("color:") or Path(src).suffix.lower() in STILLS:
        if src.startswith("color:"):
            try:
                rgb = tuple(int(x) for x in src[6:].split(","))
                W, H = (int(x) for x in a.size.lower().split("x"))
                assert len(rgb) == 3
            except (ValueError, AssertionError):
                stop("a plain colour is written color:r,g,b and takes --size WxH")
            im = Image.new("RGB", (W, H), rgb)
        else:
            im = Image.open(src).convert("RGB")
            im = im.crop((0, 0, im.width // 2 * 2, im.height // 2 * 2))
        raw = im.tobytes()
        n = int(round(a.seconds * a.fps))
        return im.width, im.height, f"{a.fps:g}", float(a.fps), (raw for _ in range(n)), None
    if not Path(src).is_file():
        stop(f"{src}: no such file")
    W, H = video_size(src)
    v = video_fps(src)
    if not v:
        stop(f"{src}: no frame rate found")
    txt, fps = frame_rate(v)
    dec = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(src), "-map", "0:v:0", "-fps_mode", "passthrough",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)

    def frames():
        size = W * H * 3
        while True:
            raw = dec.stdout.read(size)
            if len(raw) < size:
                break
            yield raw
        dec.stdout.close()
        dec.wait()
    return W, H, txt, fps, frames(), (src if has_audio(src) else None)


def build(spec, W, H, fps, at, spec_dir):
    known(spec, "top", "spec")
    if not isinstance(spec.get("items"), list) or not spec["items"]:
        stop("spec: needs \"items\": a list of title / marks / note items")
    seed = int(spec.get("seed", 4))
    lights, notes = [], []
    for i, it in enumerate(spec["items"]):
        where = f"items[{i}]"
        kind = it.get("kind") if isinstance(it, dict) else None
        rng = np.random.default_rng(seed + i)
        if kind == "title":
            lights.append(Title(it, spec, W, H, rng, spec_dir, where))
        elif kind == "marks":
            lights.append(Marks(it, spec, W, H, rng, spec_dir, fps, at, where))
        elif kind == "note":
            notes.append(Note(it, spec, W, H, spec_dir, where))
        else:
            stop(f"{where}: \"kind\" must be title, marks or note")
    return lights, notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", help="the video to write on; a still (png / jpg) or color:r,g,b for a plain picture")
    ap.add_argument("spec", help="spec.json: what to write, where and when")
    ap.add_argument("--out", required=True)
    ap.add_argument("--at", type=float, default=0.0, help="film / song second of the clip's first frame, when the "
                    "spec's times are film / song seconds (default 0: clip seconds)")
    ap.add_argument("--sheet", help="contact sheet (4 x 3 frames) of the result")
    ap.add_argument("--sheet-span", help="a:b = only these clip seconds on the sheet (default: the whole clip)")
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--replace", action="store_true", help="overwrite an existing output (otherwise refused)")
    ap.add_argument("--seconds", type=float, default=4.0, help="length, for a still / colour input")
    ap.add_argument("--fps", type=float, default=24, help="frame rate, for a still / colour input")
    ap.add_argument("--size", default="1920x1080", help="frame size, for a colour input")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    if out.exists() and not a.replace:
        stop(f"{out} exists - nothing is overwritten, add a version to the name (or --replace)")
    try:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        stop(f"{a.spec}: {e}")
    W, H, fps_txt, fps, frames, sound = open_input(a)
    lights, notes = build(spec, W, H, fps, a.at, Path(a.spec).resolve().parent)
    for it in lights:                                      # film / song seconds -> clip seconds
        if isinstance(it, Title):
            it.t_on, it.first = it.t_on - a.at, it.first - a.at
            it.fly = (it.fly[0] - a.at, it.fly[1] - a.at) if it.fly else None
            it.f_t0 = it.f_t0 - a.at
            it.off = it.off - a.at if it.off is not None else None
        else:
            for m in it.marks:
                m["on"], m["off"] = m["on"] - a.at, m["off"] - a.at
    for nt in notes:
        nt.start -= a.at
    last = max((it.ends() for it in lights), default=0.0)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", fps_txt, "-i", "-"]
    if sound:
        cmd += ["-i", str(sound), "-map", "0:v", "-map", "1:a", "-c:a", "copy"]
    enc = subprocess.Popen(cmd + [*h264(a.crf), "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    light = np.zeros((H, W, 3), np.float32)
    n = changed = 0
    for raw in frames:
        t = n / fps
        dark, any_light = 0.0, False
        if t <= last:
            light[:] = 0
            for it in lights:
                dark = max(dark, it.draw(light, t) if isinstance(it, Title) else it.draw(light, t, n))
            any_light = bool(light.any())
        note_on = any(t > nt.start for nt in notes)
        if any_light or dark > 0 or note_on:               # untouched frames pass through as they are
            img = np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.float32) / 255
            res = 1 - (1 - img * (1 - dark)) * (1 - np.clip(light, 0, 1)) if (any_light or dark > 0) else img
            for nt in notes:
                res, _ = nt.apply(res, t)
            raw = (np.clip(res, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes()
            changed += 1
        enc.stdin.write(raw)
        n += 1
    enc.stdin.close()
    if enc.wait() != 0 or n == 0:
        tmp.unlink(missing_ok=True)
        stop("ffmpeg could not encode the result" if n else f"{a.video}: no frame could be read")
    os.replace(tmp, out)
    points = sum(it.n for it in lights if isinstance(it, Title))
    marks = sum(len(it.marks) for it in lights if isinstance(it, Marks))
    print(f"{out}  {n} frames {W}x{H} at {fps_txt} fps ({duration(out):.2f} s), {changed} with lettering; "
          f"{points} glow points in titles, {marks} marks, {len(notes)} notes; sound "
          f"{'copied' if sound else 'none'}")
    if a.sheet:
        span = [float(x) for x in a.sheet_span.split(":")] if a.sheet_span else [None, None]
        contact_sheet(out, a.sheet, cols=4, rows=3, width=480, start=span[0], end=span[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
