# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""YouTube thumbnails (1280x720 JPG, under 2 MB) from frames of a finished film or a take, lettering drawn in code.

    uv run thumbnails.py thumbs.json [--only name,name]

Make three that differ in kind, not three crops of one idea (a joke, a feeling, a before/after) and let YouTube's
"Test & compare" / dynamic thumbnails choose: on "After the Wedding" the director's favourite (a quiet, emotional
frame) lost to the cheeky one (knife, sunglasses, cake) - picking one in advance would have been wrong.
Lettering: 2-5 words, a heavy face, one *accent* word, on the side of the picture where the face is not; the frame
gets a little contrast and colour, and a dark gradient under the lettering.

Spec (paths relative to the spec file):
{
  "film": "versions/film_no_text.mp4",
  "out_dir": "release", "accent": [255, 196, 92], "font": "seguibl.ttf",
  "thumbs": {
    "cake":  {"at": 237.7, "focus": [0.45, 0.4], "text": ["I'M BRINGING THE *CAKE.*"], "place": "bottom", "px": 92},
    "ring":  {"at": 165.0, "text": ["THE AI", "AGENTS", "GOT *MARRIED*"], "place": "right", "px": 100},
    "more":  {"source": "takes/s19z_2048.mp4", "frame": 213, "text": ["A LITTLE", "MORE", "*TIME.*"], "place": "left"},
    "split": {"at": 108.7, "focus": [0.5, 0.35], "text": ["*BEFORE THE WEDDING*"], "place": "bottom-left", "px": 62,
              "split": {"at": 114.2, "focus": [0.5, 0.45], "text": ["AFTER"]}}
  }
}
"at" = film second; or "source" + "frame" (frame number of another file, e.g. an upscaled take not in the film).
"focus" = the point (0..1) kept in view when the frame is cropped to 16:9. "place": left | right | bottom |
bottom-left | bottom-right (text size "px" at 1280x720). "split": a second frame on the right half with its own text (before/after),
divided by a white line.
Output: thumb_<name>.jpg (an existing file is kept, the new one gets _v2 ...) and thumbs_overview.jpg (all of them,
two per row, for choosing).
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

import _studio  # noqa: E402
_studio.use()
import release_text as RT  # noqa: E402
from media import ffmpeg  # noqa: E402

W, H = 1280, 720
MAX_BYTES = 2 * 1024 * 1024 - 20000      # YouTube's thumbnail limit is 2 MB


def grab(src, at=None, frame=None):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "f.png"
        if frame is not None:
            cmd = [ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf", f"select='eq(n\\,{int(frame)})'",
                   "-vsync", "0", "-frames:v", "1", str(p)]
        else:
            cmd = [ffmpeg(), "-v", "error", "-y", "-ss", f"{float(at):.3f}", "-i", str(src), "-frames:v", "1", str(p)]
        subprocess.run(cmd, check=True)
        if not p.exists():
            sys.exit(f"{src}: no frame at {at if frame is None else 'frame ' + str(frame)}")
        return Image.open(p).convert("RGB")


def fit(im, w, h, fx=0.5, fy=0.5):
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x = min(max(0, round(im.width * fx - w / 2)), im.width - w)
    y = min(max(0, round(im.height * fy - h / 2)), im.height - h)
    return im.crop((x, y, x + w, y + h))


def pop(im):
    return ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(1.12)).enhance(1.15)


def shade(im, place, strength=200):
    """dark gradient on the side the text stands"""
    w, h = im.size
    m = Image.new("L", (w, h))
    d = ImageDraw.Draw(m)
    if place in ("left", "right"):
        part = 0.5
        for x in range(w):
            a = x / w if place == "right" else 1 - x / w
            d.line((x, 0, x, h), fill=round(strength * max(0.0, (a - (1 - part)) / part) ** 1.4))
    else:
        for y in range(h):
            a = (y / h - 0.55) / 0.45
            d.line((0, y, w, y), fill=round(strength * max(0.0, a) ** 1.3))
    return Image.composite(Image.new("RGB", (w, h), (8, 8, 14)), im, m)


def letter(im, lines, place, px, accent, face, x_range=(0, W)):
    f = RT.font("heavy", px, face)
    widest = max(RT.line_width(z, f) for z in lines)
    x0, x1 = x_range
    if widest > (x1 - x0) * (0.62 if place in ("left", "right") else 0.95):
        print(f"  NOTE: '{' / '.join(lines)}' is wide for place {place} - fewer words or a smaller px")
    align = {"left": "left", "bottom-left": "left", "right": "right", "bottom-right": "right"}.get(place, "center")
    strip = RT.lines_image(lines, f, x1 - x0, accent, outline=max(3, px // 22), align=align)
    if place in ("left", "right"):
        y = max(0, (H - strip.height) // 2 - round(px * 0.6))
    else:
        y = H - strip.height - round(px * 0.35)
    base = im.convert("RGBA")
    base.alpha_composite(strip, (x0, max(0, y)))
    return base.convert("RGB")


def make(name, t, spec, base, accent):
    def picture(d, w):
        src = base / d["source"] if d.get("source") else base / spec["film"]
        raw = grab(src, d.get("at"), d.get("frame"))
        fx, fy = d.get("focus", [0.5, 0.45])
        return pop(fit(raw, w, H, fx, fy))
    face = spec.get("font")
    px = int(t.get("px", 96))
    place = t.get("place", "bottom")
    if t.get("split"):
        s = t["split"]
        im = Image.new("RGB", (W, H))
        im.paste(picture(t, W // 2), (0, 0))
        im.paste(picture(s, W // 2), (W // 2, 0))
        im = shade(im, "bottom", 190)
        ImageDraw.Draw(im).line((W // 2, 0, W // 2, H), fill=(255, 255, 255), width=8)
        im = letter(im, t.get("text", []), "bottom-left", px, accent, face, (0, W // 2 + 200))
        im = letter(im, s.get("text", []), "bottom-right", px, accent, face, (W // 2, W))
    else:
        im = shade(picture(t, W), place)
        im = letter(im, t.get("text", []), place, px, accent, face)
    return im


def save(im, folder, stem):
    p = folder / f"{stem}.jpg"
    k = 2
    while p.exists():
        p = folder / f"{stem}_v{k}.jpg"
        k += 1
    q = 93
    while True:
        im.save(p, quality=q)
        if p.stat().st_size <= MAX_BYTES or q <= 60:
            break
        q -= 5
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--only")
    a = ap.parse_args()
    spec_p = Path(a.spec).resolve()
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    base = spec_p.parent
    out_dir = base / spec.get("out_dir", ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    thumbs = spec.get("thumbs") or {}
    names = a.only.split(",") if a.only else list(thumbs)
    bad = [n for n in names if n not in thumbs]
    if bad:
        sys.exit(f"unknown thumbs: {bad}")
    accent = RT.rgba(spec.get("accent"))[:3]
    made = []
    for n in names:
        t = thumbs[n]
        if t.get("at") is None and t.get("frame") is None:
            sys.exit(f"{n}: needs 'at' (film second) or 'source' + 'frame'")
        p = save(make(n, t, spec, base, accent), out_dir, f"thumb_{n}")
        made.append(p)
        print(f"{p.name}: {p.stat().st_size / 1024:.0f} KB")
    if len(made) > 1:
        cols, tw, th = 2, 640, 360
        rows = (len(made) + 1) // 2
        sheet = Image.new("RGB", (cols * tw + 30, rows * th + (rows + 1) * 10), (30, 30, 30))
        for i, p in enumerate(made):
            sheet.paste(Image.open(p).resize((tw, th)), (10 + (i % 2) * (tw + 10), 10 + (i // 2) * (th + 10)))
        sheet.save(out_dir / "thumbs_overview.jpg", quality=88)
        print("thumbs_overview.jpg:", ", ".join(p.stem for p in made), "(reading order)")


if __name__ == "__main__":
    main()
