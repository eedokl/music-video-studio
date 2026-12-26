# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==4.13.0.92", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Promo clips of a finished film for Shorts / Reels / TikTok (9:16) and LinkedIn / feeds (1:1), all from one spec.

    uv run release_clips.py release.json [--only name,name] [--sheet]

Start from the film WITHOUT burned-in text (the lyrics and cards are drawn again, big enough for a phone). Each clip:
a hook at the top (vertical: the first seconds; square: the whole clip, giving way to a card), the sung lines big at
the bottom, the film's cards (quotes, report slips) as PNGs at their film times, an end line ("Full music video: ...")
for the last seconds, the film's own sound with short fades.

Framing ("frame"):
- "face" (default): a 9:16 (or 1:1) window that follows the largest face, found every 3rd frame (OpenCV 4 Haar cascade - OpenCV 5 dropped it, hence the 4.x pin), smoothed
  inside each shot (cuts found from frame differences), outliers > 0.18 picture widths from the shot's median
  dropped (guests, dolls); no face in a shot = centre.
- "full": the whole 16:9 picture across the width on a blurred, darkened copy of itself. Use it when the point of
  the shot is at the picture's edge (a world falling apart behind her) - the face window cut it away.

Spec (paths relative to the spec file; times in film seconds):
{
  "film": "versions/film_no_text.mp4",
  "out_dir": "release",                       (default: the spec's folder)
  "accent": [255, 196, 92],                   (*marked* words of hook / end lines)
  "font": "seguibl.ttf",                      (optional; heavy face for hook / end, lyrics use a semibold face)
  "lyrics": [[6.3, 9.1, "They gave me one little job"], ...]   or a file holding that list
  "cards": [{"from": 18.9, "to": 24.4, "image": "cards/c1.png"}, ...]
  "clips": {
    "one_little_job": {"from": 6.2, "to": 28.5, "hook": ["They gave the AI", "*one little job.*"]},
    "more_time": {"from": 135.5, "to": 144.9, "frame": "full", "end_seconds": 1.2,
                  "source": "takes/s19z.mp4", "source_at": 135.5,     (another file; its frame 0 = film time 135.5)
                  "hook": ["The world fell apart.", "*She didn't let go.*"]},
    "linkedin": {"from": 0, "to": 63.6, "format": "square", "frame": "full",
                 "hook": ["AI agents planned a wedding.", "*Nobody was watching.*"]}
  }
}
Per clip also: "hook_seconds" (vertical, default 3.2), "hook_y" (px of a 1920 frame, default 170 - set it lower when
a head stands high), "end" (lines; default vertical ["Full music video:", "*<film title>*"] with "title" from the
spec, square ["Full video:", "*link in the comments*"]), "end_seconds" (default 2.6), "card_y" (vertical: px of a 1920 frame for the cards, default 150 / 420 under the
hook - set it to about 1000 when close-ups put the eyes where the card would sit; a tall card is lifted to stay above
the sung line).

Output: <out_dir>/short_<name>.mp4 (1080x1920) or square_<name>.mp4 (1080x1080), H.264 CRF 18 + AAC 192k; an
existing file is kept and the new one gets _v2, _v3 ...; --sheet writes a contact sheet beside each clip. Notes are
printed for cards shown under 4 s (too short to read on a phone), a vertical clip over 60 s and a hook longer than
6 words per line.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

import _studio  # noqa: E402
_studio.use()
import release_text as RT  # noqa: E402
from media import contact_sheet, ffmpeg, video_fps, video_size  # noqa: E402

FORMATS = {"vertical": (1080, 1920, "short"), "square": (1080, 1080, "square")}


def frames(src, start, seconds, w, h):
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(src),
                          "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    p.stdout.close()
    p.wait()


def face_track(src, start, seconds, aspect):
    """x centre (0..1 of the picture width) per frame; smoothed per shot, centre where no face was found."""
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    w = 480
    h = round(w / aspect)
    xs, cuts, prev = [], [0], None
    for i, f in enumerate(frames(src, start, seconds, w, h)):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        small = cv2.resize(g, (64, 36)).astype(np.float32)
        if prev is not None and np.abs(small - prev).mean() > 28:
            cuts.append(i)
        prev = small
        x = None
        if i % 3 == 0:
            fs = cascade.detectMultiScale(g, 1.1, 5, minSize=(18, 18))
            if len(fs):
                fx, fy, fw, fh = max(fs, key=lambda r: r[2] * r[3])
                x = (fx + fw / 2) / w
        xs.append(x)
    n = len(xs)
    cuts.append(n)
    out = np.full(n, 0.5)
    for s, e in zip(cuts[:-1], cuts[1:]):
        idx = [i for i in range(s, e) if xs[i] is not None]
        if not idx:
            continue
        vals = np.array([xs[i] for i in idx])
        med = np.median(vals)
        good = [(i, v) for i, v in zip(idx, vals) if abs(v - med) < 0.18]
        ii, vv = zip(*good)
        raw = np.interp(np.arange(s, e), ii, vv)
        k = min(len(raw), 31)
        if k > 2:
            raw = np.convolve(np.pad(raw, k // 2, mode="edge"), np.ones(k) / k, mode="valid")[:len(raw)]
        out[s:e] = raw
    return out


def load_list(v, base):
    if isinstance(v, str):
        return json.loads((base / v).read_text(encoding="utf-8"))
    return v or []


def free_name(folder, stem):
    p = folder / f"{stem}.mp4"
    k = 2
    while p.exists():
        p = folder / f"{stem}_v{k}.mp4"
        k += 1
    return p


class Layers:
    """Lyric lines and cards, rendered once and looked up by film time."""

    def __init__(self, spec, base, width):
        self.lyrics = [(float(a), float(b), str(t)) for a, b, t in load_list(spec.get("lyrics"), base)]
        self.cards = [(float(c["from"]), float(c["to"]), base / c["image"]) for c in load_list(spec.get("cards"), base)]
        self.f_ly = RT.font("semibold", 66)
        self.width = width
        self.cache = {}

    def lyric(self, t):
        for a, b, text in self.lyrics:
            if a <= t < b + 0.15:
                if text not in self.cache:
                    self.cache[text] = RT.lines_image(RT.wrap(text, self.f_ly, 960), self.f_ly, self.width)
                return self.cache[text], min(1.0, (t - a) / 0.12, max(0.0, (b + 0.15 - t) / 0.12))
        return None, 0.0

    def card(self, t):
        for a, b, path in self.cards:
            if a <= t < b:
                if path not in self.cache:
                    im = Image.open(path).convert("RGBA")
                    s = 940 / im.width
                    self.cache[path] = im.resize((940, round(im.height * s)), Image.LANCZOS)
                return self.cache[path], min(1.0, (t - a) / 0.25, (b - t) / 0.25)
        return None, 0.0


def build(name, c, spec, base, out_dir, layers, accent, heavy, sheet):
    fmt = c.get("format", "vertical")
    OW, OH, prefix = FORMATS[fmt]
    a, b = float(c["from"]), float(c["to"])
    src = base / c["source"] if c.get("source") else base / spec["film"]
    at = float(c.get("source_at", 0.0)) if c.get("source") else 0.0
    fps = video_fps(src) or 24
    SW, SH = video_size(src)
    n = int(round((b - a) * fps))
    dur = n / fps
    full = c.get("frame", "face") == "full"
    crop_w = round(SH * OW / OH)
    xs = None if full else face_track(src, a - at, b - a, SW / SH)
    hook = c.get("hook") or []
    hook_s = float(c.get("hook_seconds", 3.2))
    end_s = float(c.get("end_seconds", 2.6))
    end = c.get("end") or (["Full music video:", f"*{spec.get('title', 'link in bio')}*"] if fmt == "vertical"
                           else ["Full video:", "*link in the comments*"])
    for line in hook:
        if len(line.replace("*", "").split()) > 6:
            print(f"  NOTE {name}: hook line '{line}' has more than 6 words - hard to read in the first seconds")
    if fmt == "vertical" and dur > 60:
        print(f"  NOTE {name}: {dur:.1f} s - over 60 s; Shorts take up to 3 min, but short clips are watched to the end")
    for ca, cb, p in layers.cards:
        if ca < b and cb > a and cb - ca < 4.0:
            print(f"  NOTE {name}: card {p.name} stands {cb - ca:.1f} s - under 4 s is too short to read on a phone")
    f_hook = RT.font("heavy", 82 if fmt == "vertical" else 64, heavy)
    f_end = RT.font("heavy", 54, heavy)
    hook_im = RT.lines_image(hook, f_hook, OW, accent) if hook else None
    end_im = RT.lines_image(end, f_end, OW, accent)
    out = free_name(out_dir, f"{prefix}_{name}")
    fade_in = 0.15 if a > 0.05 else 0.0
    af = (f"afade=t=in:d={fade_in}," if fade_in else "") + f"afade=t=out:st={max(0.0, dur - 0.6):.2f}:d=0.6"
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                            "-r", f"{fps:g}", "-i", "-", "-ss", f"{a - at:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
                            "-map", "0:v", "-map", "1:a?", "-af", af, "-c:v", "libx264", "-crf", "18", "-preset",
                            "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                            str(out)], stdin=subprocess.PIPE)
    bh = round(OW * SH / SW)
    y0 = (OH - bh) // 2
    top, bottom = RT.gradient(OW, 560, True), RT.gradient(OW, 700, False)
    for i, f in enumerate(frames(src, a - at, dur, SW, SH)):
        if i >= n:
            break
        t, rel = a + i / fps, i / fps
        if full:
            pic = Image.fromarray(f)
            x0 = (SW - crop_w) // 2
            im = pic.crop((x0, 0, x0 + crop_w, SH)).resize((OW // 4, OH // 4)).filter(ImageFilter.GaussianBlur(9))
            im = im.resize((OW, OH)).point(lambda v: v * (0.55 if fmt == "vertical" else 0.4)).convert("RGBA")
            im.paste(pic.resize((OW, bh), Image.LANCZOS), (0, y0))
        else:
            x0 = int(min(max(0, xs[min(i, len(xs) - 1)] * SW - crop_w / 2), SW - crop_w))
            im = Image.fromarray(f[:, x0:x0 + crop_w]).resize((OW, OH), Image.LANCZOS).convert("RGBA")
        ending = rel >= dur - end_s
        card, al_c = layers.card(t)
        ly, al_l = layers.lyric(t)
        if fmt == "vertical":
            im.alpha_composite(top, (0, 0))
            im.alpha_composite(bottom, (0, OH - 700))
            if hook_im is not None and rel < hook_s:
                im.alpha_composite(RT.with_alpha(hook_im, min(1.0, (hook_s - rel) / 0.3)), (0, int(c.get("hook_y", 170))))
            if card is not None:
                im.alpha_composite(RT.with_alpha(card, al_c), ((OW - card.width) // 2, min(int(c["card_y"]), 1370 - card.height) if "card_y" in c else 150 if rel >= hook_s else 420))
            if ly is not None and not ending:
                im.alpha_composite(RT.with_alpha(ly, al_l), (0, 1390))
            if ending:
                im.alpha_composite(RT.with_alpha(end_im, min(1.0, (rel - (dur - end_s)) / 0.3)), (0, 1420))
        else:
            if not full:                                   # picture fills the square: text on dark bands
                im.alpha_composite(RT.gradient(OW, 300, True), (0, 0))
                im.alpha_composite(RT.gradient(OW, 360, False), (0, OH - 360))
            if card is not None:
                im.alpha_composite(RT.with_alpha(card, al_c), ((OW - card.width) // 2, 24))
            al_h = 1.0 - (al_c if card is not None else 0.0)
            if hook_im is not None and al_h > 0:
                hy = max(0, (y0 - hook_im.height) // 2 + 4) if full else 24
                im.alpha_composite(RT.with_alpha(hook_im, al_h), (0, hy))
            low = end_im if ending else ly
            if low is not None:
                al = min(1.0, (rel - (dur - end_s)) / 0.3) if ending else al_l
                ly_y = y0 + bh + max(0, (OH - y0 - bh - low.height) // 2) if full else OH - low.height - 24
                im.alpha_composite(RT.with_alpha(low, al), (0, ly_y))
        enc.stdin.write(im.convert("RGB").tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit(f"{name}: ffmpeg failed")
    print(f"{out.name}: {OW}x{OH}, {dur:.1f} s, {'full picture' if full else 'face window'}")
    if sheet:
        contact_sheet(out, out.with_name(out.stem + "_sheet.png"), cols=4, rows=2, width=360)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--only", help="clip names, comma separated")
    ap.add_argument("--sheet", action="store_true")
    a = ap.parse_args()
    spec_p = Path(a.spec).resolve()
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    base = spec_p.parent
    out_dir = base / spec.get("out_dir", ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    clips = spec.get("clips") or {}
    names = a.only.split(",") if a.only else list(clips)
    unknown = [x for x in names if x not in clips]
    if unknown:
        sys.exit(f"unknown clips: {unknown}; the spec has {list(clips)}")
    for nm, c in clips.items():
        if c.get("format", "vertical") not in FORMATS or c.get("frame", "face") not in ("face", "full"):
            sys.exit(f"{nm}: format must be vertical|square and frame face|full")
    accent = RT.rgba(spec.get("accent"))
    layers = Layers(spec, base, 1080)
    for nm in names:
        build(nm, clips[nm], spec, base, out_dir, layers, accent, spec.get("font"), a.sheet)


if __name__ == "__main__":
    main()
