# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Star dust that changes something: swarms of sparks along a path, a glittering edge where the change happens, single
sparks left floating. A layer drawn over a finished take.

Why in code: asked for star dust, MiniMax H3 painted dots of one size, rings or thick strokes of light. Let the take
make the change alone, without any glow in the prompt ("one kind of cloth simply melts into the other, nothing lights
up" - the word "glow" paints strokes), and lay the dust over it. Read the times off the TAKE, not off the plan: H3
plays an event 0.2-0.6 s away from the time in the prompt.

  uv run sparkle_swarm.py take.mp4 dust.json -o out.mp4 [--sheet s.jpg]
  uv run sparkle_swarm.py take.mp4 dust.json -o still.png --at S      one frame, to place the paths
  ... --only       the dust alone on black (for another editor: blend mode screen)

dust.json (x, y as fractions of the picture, t = seconds of the clip):
  "swarms": [{"path": [[t, x, y], ...], "amount": 12}]           a swarm flies a smooth curve through the points
  "edges":  [{"path": [[t, x0, x1, y], ...]}]                    a line from x0 to x1 that travels with the change
  "drift":  {"from": s, "to": s, "count": 300}                   single sparks floating in the whole picture
  "rgb": [255, 146, 48]   colour of a cooling spark; a fresh one is close to white
  "strength": 1, "glow": 1, "size": 1, "seed": 7
What makes it look like sparks: small turned squares in five sizes, lives of 0.1-1 s, white-hot to amber, a flicker, and
three blurs of different width as glow. The sound of the clip is copied.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import _studio

_studio.use()
from frame_pipe import Writer, frames, probe  # noqa: E402

SIZES, SHARE = (4, 6, 8.5, 11, 14), (.27, .30, .24, .14, .05)
SPARK, GRID, DRIFT = 0, 1, 2


def curve(path, t):
    """Catmull-Rom through [[t, ...], ...]."""
    p = np.asarray(path, float)
    i = int(np.clip(np.searchsorted(p[:, 0], t) - 1, 0, len(p) - 2))
    q = p[[max(i - 1, 0), i, i + 1, min(i + 2, len(p) - 1)]]
    u = np.clip((t - q[1, 0]) / (q[2, 0] - q[1, 0]), 0, 1)
    a, b, c, d = q[:, 1:]
    return .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3)


def check(spec):
    if not any(spec.get(k) for k in ("swarms", "edges", "drift")):
        raise SystemExit("dust.json: none of \"swarms\", \"edges\", \"drift\"")
    for key, n in (("swarms", 3), ("edges", 4)):
        for i, s in enumerate(spec.get(key, [])):
            p = s["path"]
            if len(p) < 2 or any(len(q) != n for q in p):
                raise SystemExit(f"{key}[{i}]: a path needs two or more points of {n} numbers")
            if any(b[0] <= a[0] for a, b in zip(p, p[1:])):
                raise SystemExit(f"{key}[{i}]: the times must rise")


def particles(spec, size):
    """Rows: start, life, x, y, vx, vy, size, angle, turn, kind, phase, brightness (px; made for 1920, scaled)."""
    w, h = size
    k, r, rows = w / 1920, np.random.default_rng(spec.get("seed", 7)), []

    def add(t, life, x, y, vx, vy, g, kind, bright):
        rows.append((t, life, x, y, vx, vy, g * k * spec.get("size", 1), r.uniform(0, 90), r.normal(0, 160), kind,
                     r.uniform(0, 6.3), bright))
    for s in spec.get("swarms", []):
        t0, t1 = s["path"][0][0], s["path"][-1][0]
        for t in np.arange(t0, t1, 1 / 48):
            x, y = curve(s["path"], t) * (w, h)
            v = (curve(s["path"], t) - curve(s["path"], max(t0, t - .03))) * (w, h) / .03
            for _ in range(r.poisson(s.get("amount", 12) * min(1, (t - t0) / .25 + .2) * .95)):
                wide = (9 + 11 * abs(r.normal())) * k
                add(t + r.uniform(0, .02), r.gamma(3, .13) + .12, x + r.normal(0, wide), y + r.normal(0, wide * .8),
                    v[0] * .1 + r.normal(0, 38) * k, v[1] * .1 + (r.normal(0, 32) + 14) * k, r.choice(SIZES, p=SHARE),
                    SPARK, r.uniform(.55, 1.15))
    for s in spec.get("edges", []):
        for t in np.arange(s["path"][0][0], s["path"][-1][0], 1 / 24):
            x0, x1, y = curve(s["path"], t) * (w, w, h)
            x0, x1 = min(x0, x1), max(x0, x1)
            for _ in range(int((x1 - x0) / (55 * k)) + 1):
                add(t, r.uniform(.2, .6), r.uniform(x0, x1), y + abs(r.normal(0, 22)) * k, r.normal(0, 25) * k,
                    r.uniform(10, 60) * k, r.choice(SIZES[:4]), SPARK, r.uniform(.5, 1.1))
            for _ in range(int((x1 - x0) / (5 * k))):      # a fine grid of points, slightly bent like cloth on a body
                gx = round(r.uniform(x0, x1) / (11 * k)) * 11 * k
                bend = ((gx - (x0 + x1) / 2) / ((x1 - x0) / 2 + 1)) ** 2 * 10 * k
                gy = round((y - bend + abs(r.normal(0, 15)) * k) / (11 * k)) * 11 * k
                add(t, r.uniform(.12, .42), gx, gy, 0, 0, r.choice([2, 2.8, 4]), GRID, r.uniform(.6, 1.2))
    if d := spec.get("drift"):
        for _ in range(d.get("count", 300)):
            add(r.uniform(d["from"], d["to"]), r.uniform(1, 2.8), r.uniform(0, w), r.uniform(0, h * .95), r.normal(0, 9) * k,
                r.uniform(2, 16) * k, r.choice([2.4, 3.4, 5]), DRIFT, r.uniform(.25, .8))
    return np.array(rows).reshape(-1, 12)


def layer(parts, t, size, spec):
    """The dust at time t: BGR float, 0 = nothing."""
    w, h = size
    z = np.zeros((h, w, 3), np.float32)
    cool = np.array(spec.get("rgb", [255, 146, 48]), np.float32)[::-1]
    for t0, life, x, y, vx, vy, g, angle, turn, kind, phase, b in parts[(parts[:, 0] <= t) & (parts[:, 0] + parts[:, 1] > t)]:
        d = t - t0
        q = d / life
        b *= min(1, q * 8 + .25) * (1 - q) ** (.5 if kind == DRIFT else .8) * (.72 + .28 * np.sin(phase + t * 23))
        if kind == DRIFT:
            b *= min(1, q * 4)
        px, py = x + vx * (1 - np.exp(-2.2 * d)) / 2.2, y + vy * d
        hot = {SPARK: np.clip((b - .5) * .75, 0, .75), GRID: .35, DRIFT: .25}[int(kind)]
        c = (cool + (255 - cool) * hot) * b * (2.4 if kind == SPARK else 3.2)
        if kind == GRID:
            i, j, m = int(px), int(py), int(2 + g * 1.6 * b)
            if m < i < w - m and m < j < h - m:
                z[j - 1:j + 1, i - 1:i + 1] += c
                z[j, i - m:i + m] += c * .45
                z[j - m:j + m, i] += c * .45
            continue
        s = g * (1 - .35 * q) * .62
        a = np.radians(angle + turn * d) + np.arange(4) * np.pi / 2
        i0, j0, n = int(px - s * 2 - 2), int(py - s * 2 - 2), int(s * 4 + 5)
        if 0 <= i0 < w - n and 0 <= j0 < h - n:
            pts = np.stack([np.cos(a), np.sin(a)], 1) * s * 1.35 + (px - i0, py - j0)
            f = cv2.fillConvexPoly(np.zeros((n, n), np.float32), (pts * 16).round().astype(np.int32), 1.0, cv2.LINE_8, 4)
            z[j0:j0 + n, i0:i0 + n] += cv2.GaussianBlur(f, (0, 0), .55)[..., None] * c
    k = w / 1920
    small = cv2.resize(z, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    glow = sum(cv2.GaussianBlur(small, (0, 0), s * k) * v for s, v in ((3, .85), (11, 1.5), (30, 1.6)))
    z = z + cv2.resize(glow, (w, h)) * cool / 255 * spec.get("glow", 1)
    return 255 * (1 - np.exp(-z * spec.get("strength", 1) / 255))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--at", type=float, help="write only the frame at this second, as a picture")
    ap.add_argument("--only", action="store_true", help="the dust alone on black")
    ap.add_argument("--sheet", help="contact sheet: 12 frames over the length")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    if Path(a.out).resolve() == Path(a.take).resolve():
        raise SystemExit("-o must not be the input")
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    check(spec)
    w, h, fps = probe(a.take)
    fps = fps or spec.get("fps", 24)
    parts = particles(spec, (w, h))

    def put(im, t):
        z = layer(parts, t, (w, h), spec)
        return z if a.only else 255 - (255 - im) * (255 - z) / 255
    if a.at is not None:
        for n, im in enumerate(frames(a.take, (w, h), spec.get("seconds"), fps)):
            if n == round(a.at * fps):
                cv2.imencode(Path(a.out).suffix, np.clip(put(im, n / fps) + .5, 0, 255).astype(np.uint8))[1].tofile(a.out)
                print("->", a.out)
                return
        raise SystemExit(f"--at {a.at}: the clip is shorter")
    with Writer(a.out, (w, h), fps, a.take, a.crf) as out:
        for n, im in enumerate(frames(a.take, (w, h), spec.get("seconds"), fps)):
            out.add(put(im, n / fps))
    print(f"-> {a.out} ({out.n} frames, {len(parts)} sparks)")
    if a.sheet:
        from media import contact_sheet
        contact_sheet(a.out, a.sheet, cols=4, rows=3, width=480)


if __name__ == "__main__":
    main()
