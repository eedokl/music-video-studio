"""Bold promo lettering shared by release_clips.py and thumbnails.py: installed fonts only, an accent colour
marked with *stars* inside a line, a dark outline and a soft drop shadow (readable on any picture, also on a phone).

    import release_text as RT
    f = RT.font("heavy", 82)
    im = RT.lines_image(["They gave the AI", "*one little job.*"], f, width=1080, accent=(255, 196, 92))
    RT.with_alpha(im, 0.5); RT.wrap("long text", f, 960); RT.gradient(1080, 560, top=True)
"""
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIRS = ["C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/System/Library/Fonts/Supplemental/",
             os.path.expandvars("%LOCALAPPDATA%/Microsoft/Windows/Fonts/")]
FACES = {
    "heavy": ["seguibl.ttf", "ariblk.ttf", "impact.ttf", "DejaVuSans-Bold.ttf"],
    "semibold": ["seguisb.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}
WHITE = (255, 255, 255, 255)
ACCENT = (255, 196, 92, 255)
_FONTS = {}


def find_face(names):
    for n in names:
        if n and Path(n).is_file():
            return str(n)
        for d in FONT_DIRS:
            if n and Path(d + n).exists():
                return d + n
    return None


def font(role, px, override=None):
    """Font of a role ("heavy", "semibold") or a file name / path; never downloads."""
    key = (role, int(px), override)
    if key not in _FONTS:
        f = find_face(([override] if override else []) + FACES.get(role, [role]))
        _FONTS[key] = ImageFont.truetype(f, max(6, int(px))) if f else ImageFont.load_default(max(6, int(px)))
    return _FONTS[key]


def rgba(c, default=ACCENT):
    if c is None:
        return default
    c = tuple(int(v) for v in c)
    return c + (255,) if len(c) == 3 else c


def parts(line, accent):
    """'I'M BRINGING THE *CAKE.*' -> [("I'M BRINGING THE ", white), ("CAKE.", accent)]"""
    out = []
    for k, t in enumerate(line.split("*")):
        if t:
            out.append((t, accent if k % 2 else WHITE))
    return out


def wrap(text, f, width):
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    lines, z = [], ""
    for w in text.split():
        t = (z + " " + w).strip()
        if z and d.textlength(t.replace("*", ""), font=f) > width:
            lines.append(z)
            z = w
        else:
            z = t
    return lines + [z] if z else lines


def line_width(line, f):
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    return d.textlength(line.replace("*", ""), font=f)


def lines_image(lines, f, width, accent=ACCENT, outline=None, align="center", shadow=True):
    """Transparent strip of `width` px with the lines (strings with *accent* marks) drawn centred / left / right."""
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    px = f.size
    outline = max(3, px // 14) if outline is None else outline
    hz = round(px * 1.12)
    pad = round(px * 0.3)
    im = Image.new("RGBA", (width, hz * len(lines) + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    di, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    off = max(3, px // 16)
    for j, line in enumerate(lines):
        segs = parts(line, accent)
        w = sum(d.textlength(t, font=f) for t, _ in segs)
        x = {"left": pad, "right": width - pad - w}.get(align, (width - w) / 2)
        for t, c in segs:
            ds.text((x + off, pad + j * hz + off * 1.4), t, font=f, fill=(0, 0, 0, 190))
            di.text((x, pad + j * hz), t, font=f, fill=c, stroke_width=outline, stroke_fill=(8, 8, 14, 255))
            x += d.textlength(t, font=f)
    if not shadow:
        return im
    return Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(2, px // 11))), im)


def with_alpha(im, al):
    if al >= 1:
        return im
    a = im.getchannel("A").point(lambda v: round(v * max(0.0, al)))
    im = im.copy()
    im.putalpha(a)
    return im


def gradient(w, h, top, strength=170, color=(4, 4, 10)):
    """Dark band fading into the picture: top=True dark at the top edge, else at the bottom edge."""
    v = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(v)
    for y in range(h):
        s = (1 - y / h) if top else y / h
        d.line((0, y, w, y), fill=color + (round(strength * s ** 1.5),))
    return v
