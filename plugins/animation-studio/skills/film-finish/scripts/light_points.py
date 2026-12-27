# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Small lights that switch on at an exact time, and glints that swell and go out again, drawn over a take or a still.

Why in code: MiniMax H3 moves a light event back (small lamps on a dress came on 1 s late) and does not let a light
go out again (a glowing seal kept glowing). Generate the shot with the lights OFF and do not mention them; the lights
themselves come from a picture of the end state, so they sit where the picture model painted them.

  uv run light_points.py take.mp4 lights.json -o out.mp4 [--sheet s.jpg]      take.mp4 may be a picture ("seconds")
  uv run light_points.py take.mp4 lights.json -o still.png --at S             one frame, to look at

lights.json (positions and lengths as fractions of the picture: x of its width, y of its height; t = seconds of the clip):
  "seconds", "fps"   length of the result when the input is a picture (fps default 24)
  "push"             slow camera push over the still, share per second (0.03 = 3 %); "push_at": [x, y] centre
  "points"           lights cut out of a picture in which they are on:
      {"lit": "end.png",             same framing as the take, lights on (path relative to the JSON)
       "zone": [[x, y], ...],        polygon around the lights; nothing outside it is used (default: the whole picture)
       "at": 0.5, "ramp": 0.2        on from 0.5 s, full 0.2 s later - or "amp": [[t, 0..1], ...]
       "size": 0.021, "level": 135   largest light (share of the width) and how bright its core is (0-255)
       "rgb": [0.92, 0.72, 0.55], "halo": 0.95, "gain": 1,
       "follow": true, "max_shift": 0.013}    the lights move with the body: shift measured per frame inside the zone
  "glints"           a spark on a spot or along a path:
      {"path": [[t, x, y], ...], "amp": [[t, 0..1], ...], "r": 0.006, "rgb": [210, 170, 110], "cross": true}
The sound of a clip is copied. Bigger moving bands of light: light_sweep.py. Swarms of sparks: sparkle_swarm.py.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import _studio

_studio.use()
from frame_pipe import Writer, amount, frames, is_picture, keyed, picture, probe  # noqa: E402


def cut_out(item, base, size):
    """The lights of item["lit"] as an additive BGR layer + what is needed to follow the body."""
    w, h = size
    s = picture(base / item["lit"], size)
    zone = np.ones((h, w), np.float32)
    box = (0, 0, w, h)
    if item.get("zone"):
        z = np.array(item["zone"], np.float32) * (w, h)
        zone = cv2.fillPoly(np.zeros((h, w), np.float32), [z.round().astype(np.int32)], 1.0)
        zone = cv2.GaussianBlur(zone, (0, 0), w * .003)
        x0, y0 = np.floor(z.min(0)).astype(int).clip(0)
        x1, y1 = np.ceil(z.max(0)).astype(int)
        box = (x0, y0, min(x1, w), min(y1, h))
    k = max(3, round(item.get("size", .021) * w)) | 1
    level = item.get("level", 135)
    small = np.clip(s - cv2.morphologyEx(cv2.GaussianBlur(s, (0, 0), 1), cv2.MORPH_OPEN, np.ones((k, k), np.uint8)), 0, 255)
    core = (s.max(-1) > level).astype(np.float32)
    near = np.clip(cv2.GaussianBlur(core, (0, 0), w * .0073) * 14, 0, 1)
    a = small.max(-1) * near * zone
    rgb = np.array(item.get("rgb", [.92, .72, .55]), np.float32)[::-1]
    layer = a[..., None] * rgb + cv2.GaussianBlur(a, (0, 0), w * .0047)[..., None] * rgb ** 3 * item.get("halo", .95) * 1.3
    if layer.max() < 20:
        raise SystemExit(f"{item['lit']}: no lights found - brightest spot in the zone "
                         f"{float((s.max(-1) * zone).max()):.0f}, \"level\" is {level}, \"size\" {k} px")
    dark = level * .66                        # lights are clipped away: the body is compared, not the lamps
    x0, y0, x1, y1 = box
    ref = cv2.cvtColor(np.minimum(s, dark)[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    return dict(item, layer=(layer * item.get("gain", 1)).astype(np.float32), box=box, dark=dark, ref=ref,
                window=cv2.createHanningWindow((x1 - x0, y1 - y0), cv2.CV_32F), last=(0.0, 0.0), lost=0)


def shift(p, im):
    """How far the body has moved against the lit picture (px); a jump past max_shift keeps the last value."""
    x0, y0, x1, y1 = p["box"]
    g = cv2.cvtColor(np.minimum(im, p["dark"])[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    (dx, dy), _ = cv2.phaseCorrelate(p["ref"], g, p["window"])
    if max(abs(dx), abs(dy)) > p.get("max_shift", .013) * im.shape[1]:
        p["lost"] += 1
    else:
        p["last"] = (dx, dy)
    return p["last"]


def glint(g, t, xx, yy):
    w = xx.shape[1]
    x, y = keyed(g["path"], t)
    dx, dy, r = np.abs(xx - x * w), np.abs(yy - y * xx.shape[0]), g.get("r", .006) * w
    a = np.exp(-(dx ** 2 + dy ** 2) / r ** 2)
    if g.get("cross", True):
        a = a + .5 * np.exp(-dx / (r * 2.2) - dy / (r * .22)) + .5 * np.exp(-dy / (r * 2.2) - dx / (r * .22))
    return a[..., None] * np.array(g.get("rgb", [210, 170, 110]), np.float32)[::-1]


def run(src, spec, base):
    """Yields (fps, size) first, then every finished frame."""
    w, h, fps = probe(src)
    fps = fps or spec.get("fps", 24)
    yield fps, (w, h)
    points = [cut_out(p, base, (w, h)) for p in spec.get("points", [])]
    if not points and not spec.get("glints"):
        raise SystemExit("lights.json: neither \"points\" nor \"glints\"")
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    px, py = np.array(spec.get("push_at", [.5, .5])) * (w, h)
    for n, im in enumerate(frames(src, (w, h), spec.get("seconds"), fps)):
        t = n / fps
        add = np.zeros_like(im)
        for p in points:
            dx, dy = shift(p, im) if p.get("follow", True) and not is_picture(src) else (0, 0)
            if a := amount(p, t):
                add += a * cv2.warpAffine(p["layer"], np.float32([[1, 0, dx], [0, 1, dy]]), (w, h))
        for g in spec.get("glints", []):
            if a := amount(g, t):
                add += a * glint(g, t, xx, yy)
        im = im + add
        if spec.get("push"):
            z = 1 + spec["push"] * t
            im = cv2.warpAffine(im, np.float32([[z, 0, px * (1 - z)], [0, z, py * (1 - z)]]), (w, h), flags=cv2.INTER_CUBIC,
                                borderMode=cv2.BORDER_REPLICATE)
        yield im
    for p in points:
        if p["lost"]:
            print(f"WARN {p['lit']}: in {p['lost']} of {n + 1} frames the body moved further than max_shift - the lights kept "
                  "their last place there; look at the sheet", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--at", type=float, help="write only the frame at this second, as a picture")
    ap.add_argument("--sheet", help="contact sheet: 12 frames over the length")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    if Path(a.out).resolve() == Path(a.take).resolve():
        raise SystemExit("-o must not be the input")
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    it = run(a.take, spec, Path(a.spec).resolve().parent)
    fps, size = next(it)
    if a.at is not None:
        for n, im in enumerate(it):
            if n == round(a.at * fps):
                cv2.imencode(Path(a.out).suffix, np.clip(im + .5, 0, 255).astype(np.uint8))[1].tofile(a.out)
                print("->", a.out)
                return
        raise SystemExit(f"--at {a.at}: the clip is shorter")
    with Writer(a.out, size, fps, a.take, a.crf) as w:
        for im in it:
            w.add(im)
    print(f"-> {a.out} ({w.n} frames)")
    if a.sheet:
        from media import contact_sheet
        contact_sheet(a.out, a.sheet, cols=4, rows=3, width=480)


if __name__ == "__main__":
    main()
