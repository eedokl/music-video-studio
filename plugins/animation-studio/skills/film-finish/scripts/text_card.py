# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""An animated text card for a film ("To be continued", a chapter card): the letters come out of a blur one after
the other and rise a little, then one streak of light runs across the lettering.

The two moves are the lyric engine's text effects `blur` and `shiny` (lyric-music-video, src/textfx.ts), written
again in Pillow so a card needs no browser render. A plain card with a default font looked like a placeholder
beside painted pictures (user's note 2026-12): choose a face that belongs to the film's world - blackletter for a
fantasy story - and let the lettering arrive.

    uv run text_card.py "Fortsetzung folgt" card.mp4 [--seconds 3.8] [--font OLDENGL.TTF] [--px 170]
                        [--bg paper|black|picture.png] [--ink 58,36,8] [--shine 236,190,96|none]
                        [--size 1920x1080] [--fps 25] [--sheet sheet.png]

--font: a file path or a file name looked up in the system font folders; without it the first installed face of a
blackletter -> serif list. Fonts are never downloaded here. The card has a silent sound track (it joins cuts made
of clips with sound). Times: letters from 0.25 s, 0.06 s apart, 0.5 s each; the streak from 1.75 s for 0.9 s -
a card under 3 s cuts the streak short.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402

FONT_DIRS = ["C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/",
             "/System/Library/Fonts/Supplemental/", "/Library/Fonts/"]
FACES = ["OLDENGL.TTF", "UnifrakturCook-Bold.ttf", "constanb.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf",
         "Times New Roman Bold.ttf", "DejaVuSans-Bold.ttf"]


def find_font(name, px):
    names = [name] if name else FACES
    for n in names:
        if Path(n).is_file():
            return ImageFont.truetype(str(n), px)
        for d in FONT_DIRS:
            if Path(d + n).exists():
                return ImageFont.truetype(d + n, px)
    if name:
        raise SystemExit(f"font {name} not found (give a file path, or a file name of an installed font)")
    return ImageFont.load_default(px)


def paper(W, H):
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2))
    rough = np.asarray(Image.fromarray((rng.random((27, 48)) * 255).astype("uint8")).resize((W, H), Image.BICUBIC), float) / 255
    light = (1 - 0.28 * np.clip(r - 0.35, 0, None) ** 1.6) * (0.94 + 0.08 * rough) + rng.normal(0, 0.012, (H, W))
    return Image.fromarray(np.clip(np.array([230, 212, 168])[None, None, :] * light[:, :, None], 0, 255).astype("uint8"), "RGB")


def rgb(s):
    try:
        v = tuple(int(x) for x in s.split(","))
        assert len(v) == 3 and all(0 <= x <= 255 for x in v)
        return v
    except (ValueError, AssertionError):
        raise SystemExit(f"colour {s!r}: give r,g,b (0-255)") from None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("text"); ap.add_argument("out")
    ap.add_argument("--seconds", type=float, default=3.8)
    ap.add_argument("--font"); ap.add_argument("--px", type=int, default=170, help="letter height at 1080 lines")
    ap.add_argument("--bg", default="paper"); ap.add_argument("--ink"); ap.add_argument("--shine", default="236,190,96")
    ap.add_argument("--size", default="1920x1080"); ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--sheet")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    if out.exists():
        raise SystemExit(f"{out} exists - nothing is overwritten, add a version to the name")
    W, H = (int(x) for x in a.size.lower().split("x"))
    k = H / 1080
    if a.bg == "paper":
        bg = paper(W, H)
    elif a.bg == "black":
        bg = Image.new("RGB", (W, H), (0, 0, 0))
    else:
        bg = Image.open(a.bg).convert("RGB").resize((W, H), Image.LANCZOS)
    ink = rgb(a.ink) if a.ink else ((235, 226, 200) if a.bg == "black" else (58, 36, 8))
    shine = None if a.shine == "none" else rgb(a.shine)
    px = round(a.px * k)
    f = find_font(a.font, px)
    while f.getlength(a.text) > W * 0.9 and px > 20:  # a long line shrinks to fit
        px = int(px * 0.94); f = find_font(a.font, px)
    tw = f.getlength(a.text); x0, y0 = (W - tw) / 2, H / 2
    xs = [x0 + f.getlength(a.text[:i]) for i in range(len(a.text))]
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(a.fps),
                            "-i", "-", "-f", "lavfi", "-t", f"{a.seconds}", "-i", "anullsrc=r=48000:cl=stereo", "-shortest",
                            "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(tmp)],
                           stdin=subprocess.PIPE)
    n = int(round(a.seconds * a.fps)); keep = []
    pad = int(px * 1.2)
    for i in range(n):
        t = i / a.fps
        m = Image.new("L", (W, H), 0)
        for j, ch in enumerate(a.text):
            if ch == " ":
                continue
            u = (t - 0.25 - j * 0.06) / 0.5
            if u <= 0:
                continue
            u = min(1.0, u); e = 1 - (1 - u) ** 3
            g = Image.new("L", (W, H), 0)
            ImageDraw.Draw(g).text((xs[j], y0 + 26 * k * (1 - e)), ch, font=f, anchor="lm", fill=int(255 * e))
            if u < 1:                                 # blur only the letter's own box (a full-frame blur per letter is slow)
                box = (max(0, int(xs[j]) - pad // 3), max(0, int(y0) - pad), min(W, int(xs[j]) + pad * 2), min(H, int(y0) + pad))
                cr = g.crop(box).filter(ImageFilter.GaussianBlur(14 * k * (1 - e)))
                g = Image.new("L", (W, H), 0); g.paste(cr, box[:2])
            m = Image.fromarray(np.maximum(np.asarray(m), np.asarray(g)))
        im = bg.copy()
        sh = Image.new("L", (W, H), 0); sh.paste(m.point(lambda v: int(v * 0.35)), (round(3 * k), round(4 * k)))
        im.paste(tuple(c // 2 for c in ink) if a.bg != "black" else (0, 0, 0), mask=sh.filter(ImageFilter.GaussianBlur(4 * k)))
        im.paste(ink, mask=m)
        s = (t - 1.75) / 0.9
        if shine and 0 < s < 1:
            cx = x0 - 200 * k + (tw + 400 * k) * s
            xx = np.arange(W)[None, :] + 0.35 * (np.arange(H)[:, None] - H / 2)
            band = np.clip(1 - np.abs(xx - cx) / (130 * k), 0, 1) ** 2
            im.paste(shine, mask=Image.fromarray((band * np.asarray(m)).astype(np.uint8)))
        enc.stdin.write(im.tobytes())
        if a.sheet and i % max(1, n // 12) == 0 and len(keep) < 12:
            keep.append(im.resize((480, round(480 * H / W))))
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg could not encode the card")
    os.replace(tmp, out)
    if a.sheet and keep:
        sheet = Image.new("RGB", (4 * 480, -(-len(keep) // 4) * keep[0].height))
        for i, im in enumerate(keep):
            sheet.paste(im, (i % 4 * 480, i // 4 * keep[0].height))
        sheet.save(a.sheet)
    print(f"{out}  {n / a.fps:.2f} s, font {Path(getattr(f, 'path', '') or 'default').name} {px} px")
    return 0


if __name__ == "__main__":
    sys.exit(main())
