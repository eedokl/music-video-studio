# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A soft band of light that glides over a shot (or swells and fades on one spot), drawn in code over a finished take.

Why in code: a video model asked for "a column of light glides across the picture" (MiniMax H3) drew a hard, opaque
white neon tube that hid the figure and crossed twice as fast as asked, and nothing in a prompt sets WHERE the light
is at which frame. Generate the shot without the light and lay the band over it here: exact path, speed and look.
The light works mainly as a multiplier (bright surfaces - a dress, a face - gain most, a dark room only a little) plus
a faint screen haze (a glass reflection). Its keyframes can be read off a reference film with video-review
`ref_light.py measure`, which writes exactly the JSON this script reads.

  uv run light_sweep.py in.mp4 out.mp4 light.json [--at SONG_SECONDS] [--crf 14]

light.json (x as a fraction of the picture width, 0 = left; t in seconds from the clip's first frame, or in song
seconds when --at gives the song time of that first frame):
  path      [[t, x], ...]   band centre over time (linear between keyframes, held outside)
  amp       [[t, 0..1], ...] brightness over time (0 outside the keyframes); without it the band is on at full
            strength between the first and last path keyframe
  x0, x1, t0, t1            instead of path: straight from x0 at t0 to x1 at t1; "fade" (0..0.5) = share of that time
                            used to fade in and out
  hw, edge  flat-topped band (half width, soft edge) - what reference lights looked like; without hw a gaussian core
            of sigma "width"
  glow, glow_amp            sigma and strength of the wide glow around the core (default 0.06 / 0.25)
  gain      how much brighter lit surfaces get in the core (1.0 = +100 %), default 0.8
  flat      screen haze in the core, 0..1, default 0.1
  rgb       colour of the light, default [1, 1, 1]; warm light e.g. [1.0, 0.92, 0.80]
Values that matched two light sweeps of a reference film: a cold scanner band crossing a full figure
{"hw": 0.03, "edge": 0.008, "glow": 0.05, "glow_amp": 0.15, "gain": 1.1, "flat": 0.42}; a warm soft light on a face
close-up {"hw": 0.045, "edge": 0.03, "glow": 0.07, "glow_amp": 0.2, "gain": 0.8, "flat": 0.08, "rgb": [1, .92, .8]}.
The sound of the input is copied unchanged.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402


def probe(path):
    """(width, height, fps, has_audio) from ffmpeg's stream lines."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", r)
    if not m:
        raise SystemExit(f"{path}: no video stream found")
    f = re.search(r"([\d.]+) fps", r)
    return int(m.group(1)), int(m.group(2)), float(f.group(1)) if f else 24.0, "Audio:" in r


def shifted(p, at):
    """Song-time keyframes -> clip-time keyframes."""
    p = dict(p)
    for k in ("path", "amp"):
        if p.get(k):
            p[k] = [[q[0] - at, q[1]] for q in p[k]]
    for k in ("t0", "t1"):
        if k in p:
            p[k] -= at
    return p


def envelope(p, t):
    if p.get("amp"):
        return float(np.interp(t, [q[0] for q in p["amp"]], [q[1] for q in p["amp"]], left=0.0, right=0.0))
    t0, t1 = p["t0"], p["t1"]
    if not t0 <= t <= t1:
        return 0.0
    fade = p.get("fade", 0.0)
    if fade <= 0:
        return 1.0
    u = (t - t0) / max(t1 - t0, 1e-6)
    e = min(1.0, u / fade, (1 - u) / fade)
    return e * e * (3 - 2 * e)


def centre(p, t):
    if p.get("path"):
        return float(np.interp(t, [q[0] for q in p["path"]], [q[1] for q in p["path"]]))
    u = min(1.0, max(0.0, (t - p["t0"]) / max(p["t1"] - p["t0"], 1e-6)))
    return p["x0"] + (p["x1"] - p["x0"]) * u


def band(p, xs, t):
    xc = centre(p, t)
    if "hw" in p:
        e = max(p.get("edge", 0.01), 1e-4)
        core = np.clip((p["hw"] + e - np.abs(xs - xc)) / (2 * e), 0, 1)
        core = core * core * (3 - 2 * core)
    else:
        core = np.exp(-0.5 * ((xs - xc) / p.get("width", 0.04)) ** 2)
    b = core + p.get("glow_amp", 0.25) * np.exp(-0.5 * ((xs - xc) / p.get("glow", 0.06)) ** 2)
    return b * envelope(p, t)


def check(p):
    if not p.get("path") and not all(k in p for k in ("x0", "x1", "t0", "t1")):
        raise SystemExit("light.json needs \"path\" or x0/x1/t0/t1")
    if p.get("path"):
        p.setdefault("t0", p["path"][0][0])
        p.setdefault("t1", p["path"][-1][0])
    return p


def apply(inp, out, p, at=None, crf=14):
    """Draw the light over inp -> out. at = song time of the first frame when the keyframes are in song seconds."""
    p = check(shifted(p, at) if at is not None else dict(p))
    w, h, fps, audio = probe(inp)
    dec = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(inp), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    cmd = [ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps:g}",
           "-i", "-"]
    if audio:
        cmd += ["-i", str(inp), "-map", "0:v", "-map", "1:a", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", "fast", "-pix_fmt", "yuv420p", str(out)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    xs = (np.arange(w, dtype=np.float32) + 0.5) / w
    rgb = np.array(p.get("rgb", (1, 1, 1)), np.float32)
    gain, flat = p.get("gain", 0.8), p.get("flat", 0.1)
    n = 0
    while True:
        buf = dec.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        img = np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0
        b = band(p, xs, n / fps).astype(np.float32)[None, :, None]
        if b.max() > 1e-4:
            img = img * (1.0 + gain * b * rgb)                    # light on surfaces: bright ones gain most
            img = 1.0 - (1.0 - img) * (1.0 - flat * b * rgb)      # faint haze of the glass
        enc.stdin.write((np.clip(img, 0, 1) * 255.0 + 0.5).astype(np.uint8).tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if enc.returncode or n == 0:
        raise SystemExit(f"light_sweep: encoding {out} failed ({n} frames)")
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("light", help="light.json (or the JSON text itself)")
    ap.add_argument("--at", type=float, help="song time of the clip's first frame: keyframes are in song seconds")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    src = a.light.strip()
    p = json.loads(src if src.startswith("{") else Path(src).read_text(encoding="utf-8"))
    p = p.get("light", p)                                     # ref_light.py output carries it under "light"
    print(f"{apply(a.inp, a.out, p, a.at, a.crf)} frames -> {a.out}")


if __name__ == "__main__":
    main()
