# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Quote slips: a sourced quote on a themed card swings in on two ropes from above the frame, settles in a top
corner, and is pulled up again - drawn in 2.5D perspective (the card swings towards the camera and away from it).

    uv run quote_slips.py slips.json --over film.mp4 -o film_quotes.mp4 [--from S --to S] [--sheet sheet.png]
    uv run quote_slips.py slips.json -o quotes.mov  [--size 1920x1080 --fps 24 --from S --to S]   (ProRes 4444 alpha)
    uv run quote_slips.py slips.json -o quotes.webm ...                                           (VP9 with alpha)
    uv run quote_slips.py slips.json -o frames/     ...                    (PNG sequence frames/f.0000.png = --from)
    uv run quote_slips.py slips.json --sheet sheet.png [--over film.mp4]          (preview only: 4 moments per slip)

slips.json:
  {"slips": [{"quote": "„Die Lesesucht ist ein ... Übel …“", "source": "J. G. Hoche, ..., 1794",
              "start": 11.6, "end": 17.4, "style": "book", "side": "l",
              "margin": 37, "y": 57, "width": 470, "swing": 42, "header": "Von der Lesesucht."}],
   "notice": {"text": "This video was made with AI.", "start": 170.0}}
  style   book (torn-out old book page, blackletter initial) | photo (old print on card, the quote as handwritten
          caption; "image": a picture file, or "frame" = the film's frame at the slip's start, else a grey plate) |
          poster (old cinema bill, two faded inks) | display (pocket calculator with an LCD) | newspaper (clipping
          with torn edges; "header" = headline, "subhead") | slip (plain paper slip, handwriting) | sign (wooden
          board with painted lettering, one board line per "\n" of the quote; no source - for a title)
  side    l | r: the corner it settles in - the side where the singer is NOT in that shot (check on the cut)
  margin, y, width: px at 1080 lines (scaled with the output height): distance from the side edge (37), top of
          the card at rest (57), widest text line (470 - narrow, so it covers nobody); swing: degrees of the first
          swing towards the camera (42; sign 52); header: book running head / poster band / newspaper headline /
          calculator label; "font": a font file for the quote (else the style's own face list)
  notice  optional line at the bottom that fades in (1.2 s) and stays to "end" or the end - e.g. the AI notice
Times are seconds of the film (the overlay's frame 0 is --from). The slip drops in for 0.75 s while swinging,
the swing dies out, the last 0.5 s it is pulled up with a small jerk. Fonts are looked up in the system font
folders (never downloaded); a missing face falls back to the next one in the style's list. Nothing is overwritten
without --replace.
"""
import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

import _studio

_studio.use()
from encoding import h264, video_size  # noqa: E402
from media import duration, ffmpeg, video_fps  # noqa: E402
from text_card import FONT_DIRS  # noqa: E402

S = 1080 / 756          # design unit -> px; the card sizes below were designed for a 1344x756 frame
T_IN, T_OUT = 0.75, 0.5                 # seconds to drop in / to pull up
SWING, PERIOD, DAMP = 42.0, 1.25, 0.85  # degrees of the first swing (towards the camera), s per swing, decay
EYE = 1100              # distance of the imagined camera (design units): smaller = stronger perspective
ROPE = (132, 106, 70, 255)
ROPE_EDGE = (28, 22, 16, 170)
STYLES = ("book", "photo", "poster", "display", "newspaper", "slip", "sign")
FACES = {
    "hand": ["segoeprb.ttf", "comicbd.ttf", "DejaVuSans-Bold.ttf"],
    "italic": ["georgiai.ttf", "timesi.ttf", "DejaVuSerif-Italic.ttf"],
    "serif": ["times.ttf", "georgia.ttf", "DejaVuSerif.ttf"],
    "serif_bold": ["timesbd.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf"],
    "serif_bold_italic": ["timesbi.ttf", "georgiaz.ttf", "DejaVuSerif-BoldItalic.ttf"],
    "blackletter": ["OLDENGL.TTF", "UnifrakturCook-Bold.ttf", "timesbd.ttf", "DejaVuSerif-Bold.ttf"],
    "poster": ["PLAYBILL.TTF", "impact.ttf", "DejaVuSans-Bold.ttf"],
    "lcd": ["OCRAEXT.TTF", "consolab.ttf", "DejaVuSansMono-Bold.ttf"],
    "label": ["arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "mono": ["consolab.ttf", "lucon.ttf", "DejaVuSansMono-Bold.ttf"],
}
_FONTS = {}


def m(v):
    return round(v * S)


def find_face(names):
    """First existing font file of a list (file paths or names in the system font folders), else None."""
    for n in names:
        if n and Path(n).is_file():
            return str(n)
        for d in FONT_DIRS + [os.path.expandvars("%LOCALAPPDATA%/Microsoft/Windows/Fonts/")]:
            if n and Path(d + n).exists():
                return d + n
    return None


def font(role, px, override=None):
    """Font of a role (FACES) at px; `override` (a file path / name) comes first. Never downloads."""
    key = (role, px, override)
    if key not in _FONTS:
        f = find_face(([override] if override else []) + FACES.get(role, [role]))
        _FONTS[key] = ImageFont.truetype(f, max(6, px)) if f else ImageFont.load_default(max(6, px))
    return _FONTS[key]


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def wrap(text, f, width):
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    lines, z = [], ""
    for w in text.split():
        if z and d.textlength(z + " " + w, font=f) > width:
            lines.append(z)
            z = w
        else:
            z = (z + " " + w).strip()
    return lines + [z] if z else lines


def flat(text):
    return " ".join(text.replace("\n", " ").split())


# ---------------------------------------------------------------- card surfaces
def mottle(w, h, seed):
    """Blotchy grey 0..255 (coarse and fine noise mixed) as float array."""
    r = np.random.default_rng(seed)
    coarse = Image.fromarray((r.random((max(2, h // 40), max(2, w // 40))) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    fine = Image.fromarray((r.random((max(2, h // 3), max(2, w // 3))) * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
    return np.asarray(Image.blend(coarse, fine, 0.35), np.float32)


def age(card, strength=26, seed=3, edge=0.5):
    """Make a paper surface (RGBA) blotchy and darker towards its edges, a little yellower in the blue."""
    a = np.asarray(card).astype(np.float32)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    e = np.minimum(np.minimum(xx, yy), np.minimum(w - 1 - xx, h - 1 - yy)) / (0.12 * min(w, h))
    k = (mottle(w, h, seed) - 128) / 128 * strength - (1 - np.minimum(1.0, e)) ** 2 * 60 * edge
    a[..., 0] += k
    a[..., 1] += k
    a[..., 2] += k * 1.25
    out = np.clip(a, 0, 255).astype(np.uint8)
    out[..., 3] = np.asarray(card)[..., 3]
    return Image.fromarray(out, "RGBA")


def finish(card, shadow=True):
    """Card on its frame: drop shadow and two eyelets at the top -> (image, eyelets)."""
    bw, bh = card.size
    z = Image.new("RGBA", (bw + m(14), bh + m(14)), (0, 0, 0, 0))
    d = ImageDraw.Draw(z)
    if shadow:
        d.rectangle((m(10), m(10), bw + m(10), bh + m(10)), fill=(0, 0, 0, 50))
    z.alpha_composite(card, (m(4), m(4)))
    eyes = [(m(4) + m(22), m(4) + m(13)), (m(4) + bw - m(22), m(4) + m(13))]
    for ox, oy in eyes:
        d.ellipse((ox - m(5), oy - m(5), ox + m(5), oy + m(5)), fill=(60, 48, 34, 235))
        d.ellipse((ox - m(2), oy - m(2), ox + m(2), oy + m(2)), fill=ROPE)
    return z, eyes


def unquote(text):
    return flat(text).strip("„“”\"' ")


def card_book(s, width):
    """A page torn out of an old book: yellowed, running head, blackletter initial in red."""
    f, fi = font("serif_bold", m(20), s.get("font")), font("blackletter", m(58))
    fk, fq = font("blackletter", m(19)), font("italic", m(14))
    text = unquote(s["quote"])
    init, rest = text[0], text[1:].lstrip()
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    iw = d0.textlength(init, font=fi) + m(8)
    lines, z = [], ""                                     # the first two lines beside the initial are narrower
    for w in rest.split():
        lim = width - (iw if len(lines) < 2 else 0)
        if z and d0.textlength(z + " " + w, font=f) > lim:
            lines.append(z)
            z = w
        else:
            z = (z + " " + w).strip()
    lines.append(z)
    src = wrap(s.get("source", ""), fq, width)
    lh, top = m(27), m(62)
    bw, bh = width + m(56), top + max(len(lines), 2) * lh + m(18) + len(src) * m(18) + m(22)
    k = age(Image.new("RGBA", (bw, bh), (232, 214, 172, 255)), 22, 11)
    d = ImageDraw.Draw(k)
    ink = (44, 32, 22, 255)
    head = s.get("header", "")
    if head:
        d.text(((bw - d.textlength(head, font=fk)) / 2, m(26)), head, font=fk, fill=ink)
    d.line((m(28), m(54), bw - m(28), m(54)), fill=ink, width=max(1, m(1)))
    d.line((m(28), m(57), bw - m(28), m(57)), fill=ink[:3] + (150,), width=1)
    d.text((m(28), top - m(6)), init, font=fi, fill=(120, 28, 20, 255))
    for i, zl in enumerate(lines):
        d.text((m(28) + (iw if i < 2 else 0), top + i * lh), zl, font=f, fill=ink)
    y = top + max(len(lines), 2) * lh + m(12)
    d.line((bw * 0.35, y, bw * 0.65, y), fill=ink[:3] + (170,), width=1)
    for i, zl in enumerate(src):
        d.text(((bw - d.textlength(zl, font=fq)) / 2, y + m(6) + i * m(18)), zl, font=fq, fill=ink)
    return finish(k)


def card_photo(s, width, picture=None):
    """An old print on card: a sepia photo, the quote as a handwritten caption under it."""
    f, fq = font("hand", m(19), s.get("font")), font("italic", m(14))
    text = wrap(flat(s["quote"]), f, width)
    src = wrap(s.get("source", ""), fq, width)
    fw, fh, top = width, round(width * 0.6), m(30)
    bw, bh = width + m(44), top + fh + m(14) + len(text) * m(27) + m(6) + len(src) * m(18) + m(18)
    k = age(Image.new("RGBA", (bw, bh), (226, 212, 184, 255)), 16, 5, edge=0.35)
    if picture is not None:
        pic = ImageOps.fit(picture.convert("L"), (fw, fh), Image.LANCZOS)
    else:
        pic = Image.new("L", (fw, fh), 110)
    pic = ImageOps.autocontrast(pic, cutoff=1)
    sepia = ImageOps.colorize(pic, (46, 30, 18), (236, 216, 176), mid=(150, 112, 74)).convert("RGBA")
    vig = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(vig).ellipse((-fw * 0.18, -fh * 0.25, fw * 1.18, fh * 1.25), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(fw * 0.09))
    sepia = age(Image.composite(sepia, Image.new("RGBA", (fw, fh), (52, 34, 20, 255)), vig), 14, 9, edge=0.2)
    k.alpha_composite(sepia, (m(22), top))
    d = ImageDraw.Draw(k)
    d.rectangle((m(22), top, m(22) + fw, top + fh), outline=(90, 66, 44, 255), width=max(1, m(1)))
    y = top + fh + m(10)
    for i, zl in enumerate(text):
        d.text((m(22), y + i * m(27)), zl, font=f, fill=(48, 34, 30, 255))
    y += len(text) * m(27) + m(6)
    for i, zl in enumerate(src):
        d.text((m(22), y + i * m(18)), zl, font=fq, fill=(70, 52, 40, 255))
    return finish(k)


def card_poster(s, width):
    """An old cinema bill: portrait, two faded printing inks, poster lettering."""
    red, black = (150, 40, 30, 255), (36, 28, 24, 255)
    fk, f, fq = font("poster", m(46)), font("poster", m(38), s.get("font")), font("italic", m(13))
    width = round(width * 236 / 330)                      # a bill is narrower than the other cards
    text = wrap(unquote(s["quote"]).replace("… ", "").strip(" …").upper(), f, width)
    src = wrap(s.get("source", ""), fq, width)
    band = m(64)
    bw = width + m(48)
    bh = m(22) + band + m(18) + len(text) * m(38) + m(22) + len(src) * m(17) + m(22)
    k = age(Image.new("RGBA", (bw, bh), (228, 206, 150, 255)), 24, 21)
    d = ImageDraw.Draw(k)
    d.rectangle((m(8), m(8), bw - m(8), bh - m(8)), outline=black, width=m(3))
    d.rectangle((m(14), m(14), bw - m(14), bh - m(14)), outline=red, width=max(1, m(1)))
    d.rectangle((m(18), m(26), bw - m(18), m(26) + band), fill=red)
    head = s.get("header", "")
    if head:
        d.text(((bw - d.textlength(head, font=fk)) / 2, m(26) + (band - m(46)) / 2 - m(2)), head, font=fk,
               fill=(236, 218, 170, 255))
    for sx in (m(30), bw - m(30)):                        # stars in the band
        cy, pts = m(26) + band / 2, []
        for i in range(10):
            r, w = (m(9) if i % 2 == 0 else m(4)), -math.pi / 2 + i * math.pi / 5
            pts.append((sx + r * math.cos(w), cy + r * math.sin(w)))
        d.polygon(pts, fill=(236, 218, 170, 255))
    y = m(26) + band + m(14)
    for i, zl in enumerate(text):
        d.text(((bw - d.textlength(zl, font=f)) / 2, y + i * m(38)), zl, font=f, fill=black if i % 2 == 0 else red)
    y += len(text) * m(38) + m(8)
    d.line((m(30), y, bw - m(30), y), fill=black, width=m(2))
    for i, zl in enumerate(src):
        d.text(((bw - d.textlength(zl, font=fq)) / 2, y + m(7) + i * m(17)), zl, font=fq, fill=black)
    return finish(k)


def card_display(s, width):
    """A 1970s/80s pocket calculator: case, solar cell, grey-green LCD with dark letters, one row of keys."""
    f, fq, fm = font("lcd", m(21), s.get("font")), font("lcd", m(12)), font("label", m(11))
    width = round(width * 292 / 330)
    text = wrap(flat(s["quote"]).upper().replace("„", '"').replace("“", '"'), f, width)
    src = wrap(s.get("source", "").upper(), fq, width)
    lh = m(16) + len(text) * m(28) + m(8) + len(src) * m(16) + m(12)
    top = m(54)
    bw, bh = width + m(56), top + lh + m(62)
    k = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(k)
    d.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=m(12), fill=(58, 54, 50, 255), outline=(26, 24, 22, 255), width=m(2))
    d.rounded_rectangle((m(4), m(4), bw - m(5), m(12)), radius=m(4), fill=(82, 78, 72, 255))    # edge light
    if s.get("header"):
        d.text((m(44), m(30)), s["header"], font=fm, fill=(214, 206, 190, 255))
    d.rectangle((bw - m(120), m(28), bw - m(22), m(44)), fill=(40, 22, 30, 255), outline=(20, 16, 14, 255))  # solar
    for i in range(1, 5):
        x = bw - m(120) + i * m(98) / 5
        d.line((x, m(28), x, m(44)), fill=(86, 52, 60, 255), width=1)
    lcd = (m(20), top, bw - m(20), top + lh)
    d.rectangle(lcd, fill=(150, 166, 132, 255), outline=(22, 22, 20, 255), width=m(3))
    d.rectangle((lcd[0] + m(3), lcd[1] + m(3), lcd[2] - m(3), lcd[1] + m(9)), fill=(128, 144, 112, 255))
    dark = (30, 40, 30, 255)
    y = top + m(14)
    for i, zl in enumerate(text):
        d.text((m(32), y + i * m(28) + m(2)), zl, font=f, fill=(120, 136, 104, 255))           # segment shadow
        d.text((m(30), y + i * m(28)), zl, font=f, fill=dark)
    y += len(text) * m(28) + m(8)
    for i, zl in enumerate(src):
        d.text((m(30), y + i * m(16)), zl, font=fq, fill=dark)
    ty = top + lh + m(16)
    colours = [(196, 80, 40, 255)] + [(206, 198, 180, 255)] * 4 + [(70, 96, 150, 255)]
    tw = (bw - m(40) - 5 * m(8)) / 6
    for i, c in enumerate(colours):
        x = m(20) + i * (tw + m(8))
        d.rounded_rectangle((x, ty + m(3), x + tw, ty + m(31)), radius=m(4), fill=(24, 22, 20, 255))
        d.rounded_rectangle((x, ty, x + tw, ty + m(27)), radius=m(4), fill=c)
        ch = ["C", "7", "8", "9", "÷", "="][i]
        d.text((x + (tw - d.textlength(ch, font=fm)) / 2, ty + m(7)), ch, font=fm,
               fill=(30, 26, 22, 255) if 0 < i < 5 else (250, 246, 236, 255))
    return finish(k)


def card_newspaper(s, width):
    """A newspaper clipping: torn right and bottom edge, headline, justified column, yellowed paper."""
    fu, f, fq = font("serif_bold_italic", m(15)), font("serif", m(19), s.get("font")), font("italic", m(13))
    width = round(width * 290 / 330)
    head, sub = s.get("header", ""), s.get("subhead", "")
    text = wrap(flat(s["quote"]), f, width)
    src = wrap(s.get("source", ""), fq, width)
    top = m(30)
    hh = (m(36) if head else 0) + (m(24) if sub else 0)
    bw = width + m(44)
    bh = top + hh + m(10) + len(text) * m(24) + m(10) + len(src) * m(16) + m(40)
    k = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    r = random.Random(4)
    pts, yy = [(0, 0), (bw, 0)], 0
    while yy < bh - m(14):
        pts.append((bw - r.uniform(0, m(5)), yy))
        yy += m(9)
    xx = bw
    while xx > 0:
        pts.append((xx, bh - m(4) - r.uniform(0, m(12))))
        xx -= m(10)
    pts.append((0, bh - m(10)))
    ImageDraw.Draw(k).polygon(pts, fill=(222, 210, 180, 255))
    k = age(k, 18, 31, edge=0.3)
    d = ImageDraw.Draw(k)
    ink = (30, 28, 26, 255)
    d.line((m(18), top - m(6), bw - m(18), top - m(6)), fill=ink, width=m(2))
    if head:
        size = 30
        fs = font("serif_bold", m(size))
        while d.textlength(head, font=fs) > width and size > 12:
            size -= 1
            fs = font("serif_bold", m(size))
        d.text(((bw - d.textlength(head, font=fs)) / 2, top), head, font=fs, fill=ink)
    if sub:
        d.text(((bw - d.textlength(sub, font=fu)) / 2, top + (m(36) if head else 0)), sub, font=fu, fill=ink)
    y = top + hh
    if hh:
        d.line((m(18), y, bw - m(18), y), fill=ink, width=1)
    y += m(8)
    for i, zl in enumerate(text):
        words = zl.split()
        if i < len(text) - 1 and len(words) > 1 and (width - d.textlength(zl, font=f)) / (len(words) - 1) < m(14):
            free = width - sum(d.textlength(w, font=f) for w in words)            # justified
            x = m(22)
            for w in words:
                d.text((x, y + i * m(24)), w, font=f, fill=ink)
                x += d.textlength(w, font=f) + free / (len(words) - 1)
        else:
            d.text((m(22), y + i * m(24)), zl, font=f, fill=ink)
    y += len(text) * m(24) + m(8)
    for i, zl in enumerate(src):
        d.text((m(22), y + i * m(16)), zl, font=fq, fill=ink)
    return finish(k, shadow=False)


def card_slip(s, width):
    """A plain paper slip, the quote in handwriting, the source in italics."""
    f, fq = font("hand", m(21), s.get("font")), font("italic", m(15))
    quote = "\n".join(wrap(flat(s["quote"]), f, width))
    src = "\n".join(wrap(s.get("source", ""), fq, width))
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    b = d0.multiline_textbbox((0, 0), quote, font=f, spacing=m(3))
    q = d0.multiline_textbbox((0, 0), src or " ", font=fq, spacing=m(2))
    top = m(26)
    bw = max(b[2], q[2]) + m(40)
    bh = top + b[3] + m(12) + q[3] + m(16)
    z = Image.new("RGBA", (bw + m(14), bh + m(14)), (0, 0, 0, 0))
    d = ImageDraw.Draw(z)
    d.rectangle((m(10), m(10), bw + m(10), bh + m(10)), fill=(0, 0, 0, 40))
    d.rectangle((m(4), m(4), bw + m(4), bh + m(4)), fill=(244, 236, 214, 222))            # slightly see-through
    eyes = [(m(4) + m(22), m(4) + m(13)), (m(4) + bw - m(22), m(4) + m(13))]
    for ox, oy in eyes:
        d.ellipse((ox - m(5), oy - m(5), ox + m(5), oy + m(5)), fill=(60, 48, 34, 230))
        d.ellipse((ox - m(2), oy - m(2), ox + m(2), oy + m(2)), fill=ROPE)
    d.multiline_text((m(24), m(4) + top), quote, font=f, fill=(32, 36, 58, 255), spacing=m(3))
    if src:
        d.multiline_text((m(24), m(4) + top + b[3] + m(12)), src, font=fq, fill=(46, 36, 28, 255), spacing=m(2))
    return z, eyes


def card_sign(s, width):
    """A wet wooden sign of three boards, the lettering painted on in cream (it tears at the joints, sits thinner in
    the grain and is darker where the wood is wet) - for a title."""
    lines = [x.strip().upper() for x in s["quote"].split("\n") if x.strip()] or [" "]
    bw = round(width * 420 / 330)
    sizes = [66 if (len(lines) == 3 and i == 1) else 60 for i in range(len(lines))]
    bh = max(m(120), sum(m(g) for g in sizes) + m(4) * (len(lines) - 1) + m(70))
    pad = m(22)
    z = Image.new("RGBA", (bw + 2 * pad, bh + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", z.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((pad + m(7), pad + m(9), pad + bw + m(7), pad + bh + m(9)), fill=(0, 0, 0, 130))
    z.alpha_composite(sh.filter(ImageFilter.GaussianBlur(m(6))))
    rnd = random.Random(11)
    np_rng = np.random.default_rng(11)

    def noise(w, h, sigma):
        return Image.fromarray(np.clip(128 + np_rng.normal(0, sigma, (h, w)), 0, 255).astype(np.uint8), "L")

    def contrast(im, k):
        return im.point(lambda v: max(0, min(255, int(128 + (v - 128) * k))))
    grain = noise(max(8, bw // 60), bh, 38).resize((bw, bh), Image.BICUBIC).filter(ImageFilter.GaussianBlur(m(0.6)))
    fine = noise(max(8, bw // 12), bh * 2, 22).resize((bw, bh), Image.BICUBIC)
    wood = Image.composite(Image.new("RGB", (bw, bh), (150, 98, 52)), Image.new("RGB", (bw, bh), (72, 42, 20)), contrast(grain, 2.2))
    wood = Image.composite(wood, Image.new("RGB", (bw, bh), (58, 34, 16)), contrast(fine, 2.0).point(lambda v: 255 - max(0, 110 - v)))
    wet = Image.new("L", (bw, bh), 0)
    dn = ImageDraw.Draw(wet)
    for _ in range(9):
        x, br, ln = rnd.uniform(0.04, 0.96) * bw, rnd.uniform(0.02, 0.07) * bw, rnd.uniform(0.35, 1.0) * bh
        dn.rectangle((x - br, 0, x + br, ln), fill=rnd.randint(70, 130))
    wet = wet.filter(ImageFilter.GaussianBlur(m(9)))
    wood = Image.composite(Image.new("RGB", (bw, bh), (44, 26, 12)), wood, wet)
    d = ImageDraw.Draw(wood)
    joints = Image.new("L", (bw, bh), 255)                 # where paint can hold: not in the joints
    for k in (1, 2):
        y = round(bh * k / 3 + rnd.uniform(-0.01, 0.01) * bh)
        ImageDraw.Draw(joints).line((0, y + m(0.6), bw, y + m(0.6)), fill=0, width=m(4.2))
        d.line((0, y, bw, y), fill=(38, 24, 14), width=m(2))
        d.line((0, y + m(2), bw, y + m(2)), fill=(176, 130, 84), width=max(1, m(0.7)))
    edge = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(edge).rectangle((m(5), m(5), bw - m(5), bh - m(5)), fill=255)
    wood = Image.composite(wood, Image.new("RGB", (bw, bh), (46, 30, 18)), edge.filter(ImageFilter.GaussianBlur(m(7))))
    z.paste(wood, (pad, pad))
    d = ImageDraw.Draw(z)
    for nx in (m(14), bw - m(14)):                         # nails
        for k in range(3):
            ny = bh * (k + 0.5) / 3
            d.ellipse((pad + nx - m(3), pad + ny - m(3), pad + nx + m(3), pad + ny + m(3)), fill=(34, 30, 28, 255))
            d.ellipse((pad + nx - m(1.5), pad + ny - m(2), pad + nx, pad + ny - m(0.5)), fill=(120, 116, 110, 255))
    lettering = Image.new("L", z.size, 0)
    ds = ImageDraw.Draw(lettering)
    fits = []
    for line, g in zip(lines, sizes):                      # each line shrinks to the board
        f = font("hand", m(g), s.get("font"))
        while ds.textlength(line, font=f) > bw - m(40) and g > 14:
            g -= 2
            f = font("hand", m(g), s.get("font"))
        fits.append((line, g, f))
    total = sum(m(g) for _, g, _ in fits) + m(4) * (len(fits) - 1)
    y = pad + (bh - total) / 2 - m(4)
    for line, g, f in fits:
        b = ds.textbbox((0, 0), line, font=f)
        ds.text((pad + (bw - (b[2] - b[0])) / 2 - b[0], y - b[1] + (m(g) - (b[3] - b[1])) / 2), line, font=f, fill=255)
        y += m(g) + m(4)
    lettering = lettering.filter(ImageFilter.GaussianBlur(m(0.8)))
    brush = noise(z.size[0], z.size[1], 60).filter(ImageFilter.GaussianBlur(m(3))).point(
        lambda v: max(150, min(255, 222 + int((v - 128) * 1.6))))
    cover = Image.composite(brush, Image.new("L", z.size, 0), lettering)

    def full(im, empty):
        g = Image.new("L", z.size, empty)
        g.paste(im, (pad, pad))
        return g
    hold = ImageChops.multiply(full(joints.filter(ImageFilter.GaussianBlur(m(0.5))), 255),
                               full(contrast(fine, 2.0).point(lambda v: 255 if v > 118 else max(70, 255 - (118 - v) * 5)), 255))
    hold = ImageChops.multiply(hold, full(contrast(grain, 1.6).point(lambda v: 205 + v * 50 // 255), 255))
    paint = Image.composite(Image.new("RGB", z.size, (150, 132, 104)), Image.new("RGB", z.size, (238, 228, 202)),
                            full(wet, 0)).convert("RGBA")
    paint.putalpha(ImageChops.multiply(Image.composite(cover, Image.new("L", z.size, 0), lettering), hold))
    z.alpha_composite(paint)
    eyes = [(pad + m(46), pad + m(10)), (pad + bw - m(46), pad + m(10))]
    for ox, oy in eyes:
        ImageDraw.Draw(z).ellipse((ox - m(5), oy - m(5), ox + m(5), oy + m(5)), fill=(30, 22, 14, 255))
    return z, eyes


def build_card(s, picture=None):
    style = s.get("style", "slip")
    width = round(s.get("width", 470) * S * 756 / 1080)
    if style == "photo":
        return card_photo(s, width, picture)
    return {"book": card_book, "poster": card_poster, "display": card_display, "newspaper": card_newspaper,
            "slip": card_slip, "sign": card_sign}[style](s, width)


# ---------------------------------------------------------------- motion and 2.5D drawing
def pose(t, a, b, height, swing=SWING):
    """(degrees towards the camera, dy) against the rest position: drop in while swinging to and fro (towards the
    camera and away from it), swing out, pulled up at the end with a small jerk."""
    u = t - a
    away = height + m(70)                                  # this far up it is out of the frame
    down = 1 - (1 - min(1.0, u / T_IN)) ** 3
    up = max(0.0, (t - (b - T_OUT)) / T_OUT) ** 2
    th = swing * math.exp(-u / DAMP) * math.cos(2 * math.pi * u / PERIOD)
    th += 6.0 * up * math.sin(2 * math.pi * (t - (b - T_OUT)) / 0.35)
    return th, -(1 - down) * away - up * away


def perspective_coeffs(dst, src):
    """Coefficients for Image.transform(PERSPECTIVE): target point -> source point, from four pairs."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        B.append(v)
    return [float(c) for c in np.linalg.solve(np.array(A, float), np.array(B, float))]


def draw_card(im, card, eyes, x0, y0, deg, dy, rope=3):
    """The card hangs from an axis above the frame edge and swings around it: what comes forward grows and moves
    down out of the axis, what goes back shrinks (2.5D)."""
    W = im.width
    zw, zh = card.size
    ay = -m(30)
    cx = x0 + zw / 2
    sn, cs = math.sin(math.radians(deg)), math.cos(math.radians(deg))

    def proj(x, y):
        r = y - ay
        k = m(EYE) / (m(EYE) - r * sn)
        return cx + (x - cx) * k, ay + r * cs * k + dy

    corners = [proj(x0, y0), proj(x0 + zw, y0), proj(x0 + zw, y0 + zh), proj(x0, y0 + zh)]
    bx0, by0 = math.floor(min(e[0] for e in corners)), math.floor(min(e[1] for e in corners))
    bx1, by1 = math.ceil(max(e[0] for e in corners)), math.ceil(max(e[1] for e in corners))
    d = ImageDraw.Draw(im)
    for ox, oy in eyes:
        ex, ey = proj(x0 + ox, y0 + oy)
        if ey > ay:
            d.line((x0 + ox, ay, ex, ey), fill=ROPE_EDGE, width=m(rope + 2))
            d.line((x0 + ox, ay, ex, ey), fill=ROPE, width=m(rope))
    if by1 <= 0 or bx1 <= bx0 or by1 <= by0 or bx0 >= W:
        return
    if abs(deg) < 0.05:
        bx0, by0 = round(x0), round(y0 + dy)
        pic = card
    else:
        k = perspective_coeffs([(e[0] - bx0, e[1] - by0) for e in corners], [(0, 0), (zw, 0), (zw, zh), (0, zh)])
        pic = card.transform((bx1 - bx0, by1 - by0), Image.PERSPECTIVE, k, resample=Image.BICUBIC)
    sx, sy = max(0, -bx0), max(0, -by0)            # only the visible part (alpha_composite takes no negative offsets)
    if sx < pic.width and sy < pic.height:
        im.alpha_composite(pic.crop((sx, sy, pic.width, pic.height)), (max(0, bx0), max(0, by0)))


# ---------------------------------------------------------------- the track
class Track:
    def __init__(self, spec, size, base=Path("."), film=None):
        global S
        self.W, self.H = size
        S = self.H / 756
        self.slips = []
        for i, s in enumerate(spec.get("slips", [])):
            for key in ("quote", "start", "end"):
                if key not in s:
                    raise SystemExit(f"slip {i}: '{key}' is missing")
            st = s.get("style", "slip")
            if st not in STYLES:
                raise SystemExit(f"slip {i}: style {st!r} - one of {', '.join(STYLES)}")
            if s.get("side", "l") not in ("l", "r"):
                raise SystemExit(f"slip {i}: side {s.get('side')!r} - l or r")
            if st != "sign" and not s.get("source"):
                print(f"   NOTE slip {i}: no source - a quote in a film needs a real, named source (quote-slips.md)")
            pic = None
            if st == "photo" and s.get("image"):
                if s["image"] == "frame":
                    pic = grab(film, s["start"], self.W, self.H) if film else None
                else:
                    pic = Image.open(Path(base) / s["image"])
            card, eyes = build_card(s, pic)
            k = self.H / 1080
            margin = round(s.get("margin", 37 if st != "sign" else 62) * k)
            x0 = margin if s.get("side", "l") == "l" else self.W - margin - card.width
            y0 = round(s.get("y", 57 if st != "sign" else 51) * k)
            self.slips.append(dict(s, card=card, eyes=eyes, x0=x0, y0=y0,
                                   swing=s.get("swing", 52.0 if st == "sign" else SWING)))
        self.notice = spec.get("notice")
        self.empty = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        self._key, self._img = None, self.empty

    def frame(self, t):
        key = []
        for i, s in enumerate(self.slips):
            if s["start"] <= t < s["end"]:
                deg, dy = pose(t, s["start"], s["end"], s["card"].height, s["swing"])
                key.append(("s", i, round(deg, 1), round(dy, 1)))
        n = self.notice
        if n and t >= n["start"] and t < n.get("end", 1e12):
            key.append(("n", round(min(1.0, (t - n["start"]) / 1.2), 2)))
        key = tuple(key)
        if key != self._key:
            self._key = key
            if not key:
                self._img = self.empty
            else:
                im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
                for k in key:
                    if k[0] == "s":
                        s = self.slips[k[1]]
                        draw_card(im, s["card"], s["eyes"], s["x0"], s["y0"], k[2], k[3], rope=4 if s.get("style") == "sign" else 3)
                    else:
                        self.draw_notice(im, k[1])
                self._img = im
        return self._img

    def draw_notice(self, im, a):
        n = self.notice
        f = font("italic", round(n.get("size", 34) * self.H / 1080), n.get("font"))
        d = ImageDraw.Draw(im)
        bb = d.textbbox((0, 0), n["text"], font=f)
        y = self.H - round(31 * self.H / 1080) - (bb[3] - bb[1]) - bb[1]
        d.text(((self.W - (bb[2] - bb[0])) / 2 - bb[0], y), n["text"], font=f, fill=(255, 255, 255, int(235 * a)),
               stroke_width=max(1, round(3 * self.H / 1080)), stroke_fill=(0, 0, 0, int(190 * a)))


def grab(video, t, W, H):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    if len(raw) < W * H * 3:
        return Image.new("RGB", (W, H), (90, 90, 90))
    return Image.frombytes("RGB", (W, H), raw[:W * H * 3])


def sheet(track, out, film, size):
    """4 moments per slip (dropping in, swinging, at rest, pulled up) over the film's frame or a grey checker."""
    W, H = size
    tiles = []
    for s in track.slips:
        a, b = s["start"], s["end"]
        for t in (a + 0.2, a + 0.5, (a + b) / 2, b - 0.2):
            bg = grab(film, t, W, H) if film else checker(W, H)
            bg = bg.convert("RGBA")
            bg.alpha_composite(track.frame(t))
            tiles.append(bg.convert("RGB").resize((480, round(480 * H / W))))
    if not tiles:
        raise SystemExit("no slips - nothing to show")
    th = tiles[0].height
    im = Image.new("RGB", (4 * 480, -(-len(tiles) // 4) * th), (0, 0, 0))
    for i, t in enumerate(tiles):
        im.paste(t, (i % 4 * 480, i // 4 * th))
    im.save(out)
    print(f"{out}: one row per slip - dropping in (+0.2 s), swinging (+0.5 s), middle, pulled up (end -0.2 s)")


def checker(W, H):
    yy, xx = np.mgrid[0:H, 0:W]
    c = ((xx // max(8, W // 32) + yy // max(8, W // 32)) % 2) * 30 + 95
    return Image.fromarray(np.repeat(c[..., None], 3, axis=2).astype(np.uint8), "RGB")


def free(path, replace):
    p = Path(path)
    if p.exists() and (p.is_file() or any(p.iterdir())):
        if not replace:
            raise SystemExit(f"{p} exists - nothing is overwritten (add a version to the name, or --replace)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("slips", help="JSON with the slips (see above)")
    ap.add_argument("-o", "--out", help="film (.mp4, with --over) | overlay .mov (ProRes 4444) / .webm (VP9) | folder for PNGs")
    ap.add_argument("--over", help="burn the slips onto this film (sound is copied)")
    ap.add_argument("--from", dest="t0", type=float, default=0.0, help="start second (film time)")
    ap.add_argument("--to", dest="t1", type=float, help="end second (default: film end / last slip + 0.5 s)")
    ap.add_argument("--size", help="WxH of an overlay without --over (default 1920x1080)")
    ap.add_argument("--fps", type=float, help="frame rate of an overlay without --over (default 24)")
    ap.add_argument("--sheet", help="contact sheet PNG: 4 moments per slip (alone: preview without rendering)")
    ap.add_argument("--replace", action="store_true", help="overwrite existing output")
    a = ap.parse_args(argv)
    if not a.out and not a.sheet:
        ap.error("give -o and/or --sheet")
    src = Path(a.slips)
    spec = json.loads(src.read_text(encoding="utf-8"))
    if a.over:
        size, fps = video_size(a.over), video_fps(a.over) or 24.0
        end = duration(a.over)
    else:
        size = tuple(int(x) for x in (a.size or "1920x1080").lower().split("x"))
        fps = a.fps or 24.0
        ends = [s["end"] for s in spec.get("slips", [])] + [spec.get("notice", {}).get("start", 0) + 3]
        end = max(ends) + 0.5
    t1 = min(a.t1, end) if a.t1 else end
    if t1 <= a.t0:
        raise SystemExit(f"--to {t1} is not after --from {a.t0}")
    track = Track(spec, size, src.parent, a.over)
    W, H = size
    if a.sheet:
        free(a.sheet, a.replace)
    if a.out:
        out = Path(a.out).resolve()
        free(out, a.replace)
        n0, n1 = round(a.t0 * fps), round(t1 * fps)
        if a.over or out.suffix.lower() in (".mov", ".webm"):
            tmp = out.with_name(out.stem + ".tmp" + out.suffix)
            raw = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", f"{fps:g}", "-i", "-"]
            if a.over:
                cmd = [ffmpeg(), "-v", "error", "-y", "-ss", f"{a.t0:.4f}", "-t", f"{t1 - a.t0:.4f}", "-i", a.over, *raw,
                       "-filter_complex", "[0:v][1:v]overlay=shortest=1:format=auto[v]", "-map", "[v]", "-map", "0:a?",
                       *h264(), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", str(tmp)]
                n1 += 2                                 # a frame or two more than the film: overlay stops at the film's end
            elif out.suffix.lower() == ".webm":
                cmd = [ffmpeg(), "-v", "error", "-y", *raw, "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0",
                       "-crf", "30", "-row-mt", "1", str(tmp)]
            else:
                cmd = [ffmpeg(), "-v", "error", "-y", *raw, "-c:v", "prores_ks", "-profile:v", "4444",
                       "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(tmp)]
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            for n in range(n0, n1):
                try:
                    p.stdin.write(track.frame(n / fps).tobytes())
                except (BrokenPipeError, OSError):
                    break
            try:
                p.stdin.close()
            except OSError:
                pass
            if p.wait() != 0:
                raise SystemExit("ffmpeg could not encode the slips")
            os.replace(tmp, out)
        else:                                           # PNG sequence f.%04d.png, frame 0 = --from
            if out.exists() and a.replace:
                shutil.rmtree(out)
            out.mkdir(parents=True, exist_ok=True)
            for n in range(n0, n1):
                track.frame(n / fps).save(out / f"f.{n - n0:04d}.png")
        print(f"{out}  {W}x{H} {fps:g} fps, {a.t0:.2f}-{t1:.2f} s, {len(track.slips)} slip(s)")
    if a.sheet:
        sheet(track, a.sheet, a.over, size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
