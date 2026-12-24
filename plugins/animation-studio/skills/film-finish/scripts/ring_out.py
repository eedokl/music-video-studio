# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "scipy==1.18.1"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Let a song that stops dead ring out: a synthetic reverb tail of its last chord, faded into the song's own end.

    uv run ring_out.py song.wav out.wav --chord 241.0 242.2 [--rt 7] [--xfade 0.7] [--fade 246.5 249.3]
                      [--end 250.2] [--seed 7]

--chord A B: the last chord, from its attack (A) to the point where the song should hand over (B) - choose B
inside the held chord, before the song's hard stop and before any second attack. The chord A..B is convolved with
a decaying noise impulse (RT60 = --rt seconds, low-passed a little so it does not hiss); only the part of the
reverb AFTER B is used, so the tail holds no copy of the attack. Its level is matched to the song's last 0.1 s
before B, and song and tail cross with an equal-power fade of --xfade seconds at B. Then a fade out (--fade
from to) and silence up to --end. The song file is never changed; out.wav (24-bit, the song's rate and channels)
is refused when it exists.

The level report (RMS per 0.25 s from B on) must fall steadily: a rise of more than 1.5 dB is reported as a BUMP.
Learned on "After the Wedding" (2026-12): the first tail used the reverb from the chord's attack on and started at
243.0 - a second attack ("at 0:11 it sounds strange, after that better"). Hand over earlier (242.2), take the tail
from B on, cross for 0.7 s. Afterwards let the film's picture run as long as the new sound (end card held).
"""
import argparse
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve

import _studio  # noqa: E402
_studio.use()
from media import ffmpeg  # noqa: E402


def read(path):
    info = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                          errors="replace").stderr
    m = re.search(r"Audio:.*?(\d+) Hz, (mono|stereo|(\d) channels)", info)
    if not m:
        sys.exit(f"{path}: no audio stream")
    sr = int(m.group(1))
    ch = 1 if m.group(2) == "mono" else 2 if m.group(2) == "stereo" else int(m.group(3))
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-acodec", "pcm_f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).astype(np.float64), sr


def write(path, y, sr):
    y = np.clip(y, -1, 1)
    q = np.round(y * 8388607).astype(np.int32)
    b = q.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].reshape(-1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(y.shape[1])
        w.setsampwidth(3)
        w.setframerate(sr)
        w.writeframes(b.tobytes())


def rms_db(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)


def ring_out(x, sr, a, b, rt=7.0, xfade=0.7, fade=None, end=None, seed=7):
    ch = x.shape[1]
    src = x[int(a * sr):int(b * sr)]
    rng = np.random.default_rng(seed)
    n = int(rt * 1.6 * sr)
    t = np.arange(n) / sr
    ir = rng.standard_normal((n, ch)) * np.exp(-6.9 * t / rt)[:, None]
    for k in range(ch):
        ir[:, k] = np.convolve(ir[:, k], np.ones(24) / 24, "same")
    tail = np.stack([fftconvolve(src[:, k], ir[:, k]) for k in range(ch)], 1)
    seg = tail[len(src):]
    target = np.sqrt((x[int((b - 0.1) * sr):int(b * sr)] ** 2).mean())
    seg = seg * target / (np.sqrt((seg[:int(0.1 * sr)] ** 2).mean()) + 1e-9)
    end = end or b + rt + 1.0
    total = int(end * sr)
    y = np.zeros((max(total, len(x)), ch))
    y[:len(x)] = x
    i0, xf = int(b * sr), int(xfade * sr)
    w = (np.sin(np.linspace(0, np.pi / 2, xf)) ** 2)[:, None]
    y[i0:i0 + xf] = y[i0:i0 + xf] * np.sqrt(1 - w) + seg[:xf] * np.sqrt(w)
    rest = seg[xf:]
    m = max(0, min(len(rest), total - i0 - xf))
    y[i0 + xf:i0 + xf + m] = rest[:m]
    y[i0 + xf + m:] = 0
    f0, f1 = fade if fade else (end - 3.0, end - 0.5)
    f0, f1 = int(f0 * sr), int(f1 * sr)
    y[f0:f1] *= (np.linspace(1, 0, f1 - f0) ** 2)[:, None]
    y[f1:] = 0
    return y[:total]


def report(y, sr, b, until):
    """RMS per 0.25 s from b; returns the bumps (rises > 1.5 dB while the tail should only fall)."""
    step = int(0.25 * sr)
    levels = []
    for s in np.arange(int(b * sr), int(until * sr) - step, step):
        levels.append((s / sr, rms_db(y[s:s + step])))
    bumps = [(t1, l1 - l0) for (t0, l0), (t1, l1) in zip(levels, levels[1:]) if l1 - l0 > 1.5 and l1 > -70]
    print("level from the hand-over: " + "  ".join(f"{t:.2f}s {db:.0f}" for t, db in levels[::2]))
    for t, d in bumps:
        print(f"  BUMP at {t:.2f} s: +{d:.1f} dB - hand over earlier (--chord ... B) or before a second attack")
    return bumps


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("song")
    ap.add_argument("out")
    ap.add_argument("--chord", nargs=2, type=float, required=True, metavar=("A", "B"))
    ap.add_argument("--rt", type=float, default=7.0)
    ap.add_argument("--xfade", type=float, default=0.7)
    ap.add_argument("--fade", nargs=2, type=float, metavar=("FROM", "TO"))
    ap.add_argument("--end", type=float)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        sys.exit(f"{out} exists - choose a new name (the old file is kept)")
    x, sr = read(a.song)
    A, B = a.chord
    if not 0 <= A < B <= len(x) / sr:
        sys.exit(f"--chord must lie inside the song (0..{len(x) / sr:.2f} s)")
    y = ring_out(x, sr, A, B, a.rt, a.xfade, a.fade, a.end, a.seed)
    write(out, y, sr)
    print(f"{out}: {len(y) / sr:.2f} s (song {len(x) / sr:.2f} s)")
    report(y, sr, B, (a.fade[0] if a.fade else len(y) / sr - 3.0))


if __name__ == "__main__":
    main()
