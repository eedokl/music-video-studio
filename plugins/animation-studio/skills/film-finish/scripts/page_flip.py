# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A page-flip prologue ("previously ..."): comic pages of the story so far flip over faster and faster on a dark
table, the last page can come alive (a clip plays inside it), then the page of the film's first frame flips open and
the camera pushes into it until the picture fills the screen - the film begins without a cut.

Own drawing code (a page hinged at its left edge, perspective + shadow), no borrowed opening design. Found on a
series film (2026-12, 26 pages + one live page, 16.7 s). What the user's notes fixed:
- **More pages, flipping faster and faster**: hold 0.95 s x 0.80 per page (never under 0.04 s), flip 0.30 s x 0.92
  (never under 0.12 s). A handful of pages at one speed read as a slide show.
- The camera moves in while the pages flip (zoom 0.74 -> 0.9); a standing table is dead.
- Only pages of the story's figures in their painted world: check every still on a sheet - one real-world shot
  among the pages slipped in once.
- **No whoosh on the push-in.** A wind sound there was called bad; let the first shot's own atmosphere fade in
  under the push instead (film_sound.py: the take's first seconds mirrored as a pre-roll).
- Music: ONE uncut piece of the series' song under the pages; it may break off on a sound of the live page.
- The film title belongs on the first shot after the push (text_card.py is for cards; a title over a shot is a PNG
  faded in and out) - upper line small at the top, main line at the bottom, clear of the heads.

    uv run page_flip.py flip.json out.mp4 [--sheet sheet.png]

flip.json (paths relative to the file):
  size [1920, 1080], fps 25
  pages  ["p01.png", {"file": "old_film.mp4", "at": 648.0}, ...]      stills or frames of a film
  hold 0.95, hold_factor 0.80, hold_min 0.04, flip 0.30, flip_factor 0.92, flip_min 0.12
  zoom [0.74, 0.9]
  live   {"file": "old_film.mp4", "from": 782.8, "to": 787.9}        optional: the last page plays (with its sound)
  into   {"file": "first_shot.mp4", "at": 0.0, "push": 2.2}          optional: flip to this frame and push in;
                                                                      cut the film's first shot from "at" behind it
  flip_sound "paper.wav", flip_db -15                                 optional: one sound per flip, softer each time
Writes out.mp4 (sound: the flips and the live page) and out.json with the times of every flip, "live", "into" and
"film" - marks for the music and the atmosphere in film_sound.py.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402

SR = 48000
BORDER = 26 / 1080                       # white page border as a share of the height


class Flip:
    def __init__(self, size, fps):
        self.W, self.H, self.fps = size[0], size[1], fps
        self.b = max(2, round(BORDER * self.H))
        rng = np.random.default_rng(5)
        t = np.clip(rng.normal(26, 3, (self.H // 4, self.W // 4, 1)) * np.array([1.0, 0.92, 0.85]), 0, 255)
        self.table = Image.fromarray(t.astype(np.uint8)).resize(size, Image.BICUBIC)

    def frame_of(self, path, t=0.0):
        r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-vf",
                            f"scale={self.W}:{self.H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(r) < self.W * self.H * 3:
            raise SystemExit(f"no picture at {t} s in {path}")
        return Image.frombuffer("RGB", (self.W, self.H), r[:self.W * self.H * 3]).copy()

    def clip(self, path, t0, t1):
        r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(path), "-vf",
                            f"fps={self.fps},scale={self.W}:{self.H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True).stdout
        a = np.frombuffer(r, np.uint8)
        a = a[:len(a) // (self.W * self.H * 3) * self.W * self.H * 3].reshape(-1, self.H, self.W, 3)
        return [Image.fromarray(x) for x in a]

    def page(self, im):
        """A picture as a comic page: paper border and a fine ink line."""
        b = self.b
        s = Image.new("RGB", (self.W, self.H), (244, 238, 226))
        s.paste(im.resize((self.W - 2 * b, self.H - 2 * b), Image.LANCZOS), (b, b))
        ImageDraw.Draw(s).rectangle((b - 2, b - 2, self.W - b + 1, self.H - b + 1), outline=(30, 24, 20), width=3)
        return s

    def _coeff(self, q):
        src = [(0, 0), (self.W, 0), (self.W, self.H), (0, self.H)]
        A = []
        for (x, y), (u, v) in zip(q, src):
            A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        return np.linalg.solve(np.array(A, float), np.array(src, float).reshape(8)).tolist()

    def render(self, under, over=None, p=0.0, z=0.8):
        """`under` lies on the table; `over` flips away to the left with progress p (0..1), hinged at its left edge."""
        W, H = self.W, self.H
        c = self.table.copy()
        w, h = W * z, H * z; x, y = (W - w) / 2, (H - h) / 2
        k = H / 1080
        sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rectangle((x + 14 * k, y + 18 * k, x + w + 14 * k, y + h + 18 * k), fill=150)
        c.paste((0, 0, 0), mask=sh.filter(ImageFilter.GaussianBlur(16 * k)))
        c.paste(under.resize((int(w), int(h)), Image.BILINEAR), (int(x), int(y)))
        if over is not None and p < 1:
            e = p * p * (3 - 2 * p); th = e * np.pi / 2 * 1.05
            bw = w * max(0.0, np.cos(th)); up = 0.16 * np.sin(th) * h
            if bw > 4:
                q = [(x, y), (x + bw, y - up), (x + bw, y + h + up), (x, y + h)]
                m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).polygon(q, fill=255)
                o = over.point(lambda v, f=1 - 0.45 * np.sin(th): int(v * f))
                t = o.transform((W, H), Image.PERSPECTIVE, self._coeff(q), Image.BILINEAR)
                s2 = Image.new("L", (W, H), 0)
                ImageDraw.Draw(s2).polygon([(a + 26 * k * (1 - e), b + 10 * k) for a, b in q], fill=int(120 * (1 - e)))
                c.paste((0, 0, 0), mask=s2.filter(ImageFilter.GaussianBlur(14 * k)))
                c.paste(t, mask=m)
        return c


def sound(path, start=0.0, seconds=None):
    cmd = [ffmpeg(), "-v", "error", "-ss", f"{start:.3f}"] + (["-t", f"{seconds:.3f}"] if seconds else []) + \
          ["-i", str(path), "-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).reshape(-1, 2).copy()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("flip"); ap.add_argument("out")
    ap.add_argument("--sheet", help="contact sheet of all pages (check every page before the render is shown)")
    a = ap.parse_args(argv)
    cf = Path(a.flip).resolve(); base = cf.parent
    c = json.loads(cf.read_text(encoding="utf-8"))
    out = Path(a.out).resolve()
    if out.exists():
        raise SystemExit(f"{out} exists - nothing is overwritten, add a version to the name")
    size, fps = tuple(c.get("size", [1920, 1080])), int(c.get("fps", 25))
    F = Flip(size, fps)

    def still(p):
        if isinstance(p, dict):
            return F.frame_of(base / p["file"], float(p.get("at", 0)))
        return Image.open(base / p).convert("RGB").resize(size, Image.LANCZOS)

    stills = [still(p) for p in c["pages"]]
    if len(stills) < 2:
        raise SystemExit("a page flip needs at least two pages")
    if a.sheet:
        cols = 6; tw, th = 320, round(320 * size[1] / size[0]); rows = -(-len(stills) // cols)
        sheet = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20))
        for i, s in enumerate(stills):
            t = s.resize((tw, th)); ImageDraw.Draw(t).text((6, 4), str(i + 1), fill=(255, 255, 0))
            sheet.paste(t, (i % cols * tw, i // cols * th))
        sheet.save(a.sheet)
    pages = [F.page(s) for s in stills]
    n = len(pages)
    hold = [max(c.get("hold_min", 0.04), c.get("hold", 0.95) * c.get("hold_factor", 0.80) ** i) for i in range(n)]
    flip = [max(c.get("flip_min", 0.12), c.get("flip", 0.30) * c.get("flip_factor", 0.92) ** i) for i in range(n)]
    live = [F.page(f) for f in F.clip(base / c["live"]["file"], float(c["live"]["from"]), float(c["live"]["to"]))] if c.get("live") else []
    into = c.get("into")
    first = F.frame_of(base / into["file"], float(into.get("at", 0))) if into else None
    z0, z1 = c.get("zoom", [0.74, 0.9])
    if not live and not into:
        hold[-1] = max(hold[-1], 0.6)

    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    tmp_v = out.with_name(out.stem + ".tmpv.mp4")
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p",
                            str(tmp_v)], stdin=subprocess.PIPE)
    count = 0

    def put(im):
        nonlocal count
        enc.stdin.write(im.tobytes()); count += 1

    seq = pages
    total = sum(int(hold[i] * fps) + int(flip[i] * fps) for i in range(len(seq)))
    marks = {"flips": []}
    k = 0
    zoom = lambda: z0 + (z1 - z0) * (k / max(1, total)) ** 1.3    # noqa: E731
    for i, s in enumerate(seq):
        nxt = seq[i + 1] if i + 1 < len(seq) else (live[0] if live else None)
        for _ in range(int(hold[i] * fps)):
            put(F.render(s, z=zoom())); k += 1
        if nxt is None:
            break
        marks["flips"].append(round(count / fps, 3))
        nf = max(2, int(flip[i] * fps))
        for j in range(nf):
            put(F.render(nxt, s, (j + 1) / nf, z=zoom())); k += 1
    z_live = 0.97 if into else z1
    last = seq[-1]
    if live:
        marks["live"] = round(count / fps, 3)
        for j, f in enumerate(live):                  # the page plays; the camera keeps moving in
            put(F.render(f, z=z1 + (z_live - z1) * (j / len(live)) ** 0.8))
        last = live[-1]
    if into:
        fp = F.page(first)
        marks["into"] = round(count / fps, 3)
        marks["flips"].append(marks["into"])
        z = z_live if live else z1
        nf = max(2, int(0.36 * fps))
        for j in range(nf):
            put(F.render(fp, last, (j + 1) / nf, z=z))
        nf = max(2, int(float(into.get("push", 2.2)) * fps))
        full = 1.0 / (1 - 2 * F.b / size[1]) * 1.004  # zoom at which the border has left the picture
        for j in range(nf):
            e = (j + 1) / nf; e = e * e * (3 - 2 * e)
            im = F.render(fp, z=z + (full - z) * e)
            if e > 0.75:                              # the page becomes the film frame itself
                im = Image.blend(im, first, (e - 0.75) / 0.25)
            put(im)
    marks["film"] = round(count / fps, 3)
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg could not encode the picture")

    track = np.zeros((int(count / fps * SR), 2), np.float32)

    def lay(s, t0, fade=0.08):
        i = int(t0 * SR); s = s[:max(0, len(track) - i)].copy()
        f = min(int(fade * SR), len(s) // 2)
        if f:
            s[-f:] *= np.linspace(1, 0, f)[:, None]; s[:min(f, 480)] *= np.linspace(0, 1, min(f, 480))[:, None]
        track[i:i + len(s)] += s

    if c.get("flip_sound"):
        fs = sound(base / c["flip_sound"]); fs /= np.abs(fs).max() + 1e-9
        for i, t in enumerate(marks["flips"]):
            g = 10 ** ((float(c.get("flip_db", -15)) - min(6, i * 0.4)) / 20)
            lay(fs[:int((max(0.16, flip[min(i, n - 1)] + 0.1)) * SR)] * g, max(0.0, t - 0.03))
    if live:
        lay(sound(base / c["live"]["file"], float(c["live"]["from"]), float(c["live"]["to"]) - float(c["live"]["from"])), marks["live"], 0.15)
    raw = out.with_name(out.stem + ".tmp.f32"); raw.write_bytes(np.clip(track, -1, 1).astype("<f4").tobytes())
    try:
        r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(tmp_v), "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(raw),
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "224k", "-t", f"{count / fps:.4f}", str(tmp)],
                           capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            raise SystemExit(f"ffmpeg could not write the prologue: {r.stderr[-300:]}")
    finally:
        raw.unlink(missing_ok=True); tmp_v.unlink(missing_ok=True)
    os.replace(tmp, out)
    marks["frames"], marks["seconds"] = count, round(count / fps, 3)
    out.with_suffix(".json").write_text(json.dumps(marks, indent=1), encoding="utf-8")
    print(f"{out}  {count / fps:.2f} s, {len(marks['flips'])} flips" + (f", live page at {marks['live']} s" if live else "")
          + (f", film begins at {marks['film']} s" if into else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
