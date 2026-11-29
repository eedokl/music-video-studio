# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""How does one recording lie against another one of the same music - shifted, and does the shift stay the same?

  uv run time_lag.py REF.wav OTHER.wav [--band low|voice|all] [--span 30] [--json out.json]

Two uses, both learned on a real film:
  - a second language version of a song (a new generation of the same song): it rarely runs parallel to the first.
    The one measured ran 0.57 % slower and had a shorter intro: 2.30 s ahead in the first verse, 1.17 s in the last
    chorus. One global shift leaves more than half a second at both ends; a tempo change of that size fits it.
  - stems against the mix they belong to: downloaded stems can start earlier than the song file in the project
    (measured: 0.80 s, constant). Compare a stem with the mix before comparing anything with the stem.

lag = seconds in OTHER minus seconds in REF for the same musical moment (other[t + lag] ~ ref[t]).
Measured on the onset envelope (rise of the log-mel spectrum, numpy only) in windows of 10 s every 5 s around the
global lag. --band low (default, 40-150 Hz: bass drum and bass - the steadiest part of a produced song, and the same
in both language versions), voice (300-3400 Hz), all. Windows that jump away from their neighbours are dropped
(a window can lock one beat or one bar off).
Prints the lag along the song, whether it is steady, and - when it drifts - the speed and delay that lay OTHER on
REF:  play OTHER <speed> times faster, then delay it by <delay> s.  As a module: measure(), onsets(), best_lag(),
along() (the windows, with a vote of wide windows when one correlation over the whole song locked wrongly).
"""
import argparse
import json

import numpy as np

import _studio  # noqa: E402
_studio.use()
from media import decode  # noqa: E402

SR, HOP = 22050, 256
FPS = SR / HOP
BANDS = {"low": (40, 150), "voice": (300, 3400), "all": None}
STEADY = 0.15            # s: a lag that stays within this range along the song is one shift


def mel_bank(n_fft=2048, n_mels=128, sr=SR):
    """Triangular mel filters (Slaney-style spacing, no normalisation) - numpy only. -> (filters, centre Hz)"""
    hz2mel = lambda f: 2595 * np.log10(1 + f / 700)
    mel2hz = lambda m: 700 * (10 ** (m / 2595) - 1)
    pts = mel2hz(np.linspace(hz2mel(0), hz2mel(sr / 2), n_mels + 2))
    freqs = np.linspace(0, sr / 2, n_fft // 2 + 1)
    fb = np.zeros((n_mels, len(freqs)), np.float32)
    for i in range(n_mels):
        lo, c, hi = pts[i], pts[i + 1], pts[i + 2]
        fb[i] = np.maximum(0, np.minimum((freqs - lo) / (c - lo + 1e-9), (hi - freqs) / (hi - c + 1e-9)))
    return fb, pts[1:-1]


def onsets(path, band=None, n_fft=2048):
    """Onset envelope (spectral flux of the log-mel spectrogram, like librosa.onset.onset_strength) in numpy:
    mel power in dB (80 dB range), frame-to-frame increase, rectified, averaged over the bands; z-normalised.
    band: None / "all" = every band, or a name of BANDS, or (low Hz, high Hz)."""
    y = decode(path, SR).astype(np.float32)
    y = np.pad(y, n_fft // 2, mode="reflect")
    n = 1 + (len(y) - n_fft) // HOP
    win = np.hanning(n_fft + 1)[:-1].astype(np.float32)
    fb, centre = mel_bank(n_fft)
    band = BANDS.get(band, band) if isinstance(band, str) else band
    if band:
        keep = (centre >= band[0]) & (centre <= band[1])
        if keep.sum() < 2:
            raise ValueError(f"band {band} holds fewer than two mel bands")
        fb = fb[keep]
    mel = np.empty((n, fb.shape[0]), np.float32)
    for a in range(0, n, 2048):                       # STFT in blocks (all at once would need ~2 GB for a song)
        idx = np.arange(a, min(n, a + 2048))[:, None] * HOP + np.arange(n_fft)[None, :]
        mel[a:a + len(idx)] = np.abs(np.fft.rfft(y[idx] * win, axis=1)) ** 2 @ fb.T
    mel = 10 * np.log10(np.maximum(mel, 1e-10))
    mel = np.maximum(mel, mel.max() - 80.0)
    out = np.concatenate([[0.0], np.maximum(0.0, np.diff(mel, axis=0)).mean(axis=1)]).astype(np.float32)
    return (out - out.mean()) / (out.std() + 1e-9)


def best_lag(ref, other, lo, hi):
    """lag (frames) so that other[t + lag] ~ ref[t]; FFT cross-correlation, normalised by overlap."""
    n = 1 << int(np.ceil(np.log2(len(ref) + len(other))))
    c = np.fft.irfft(np.fft.rfft(other, n) * np.conj(np.fft.rfft(ref, n)), n)
    lags = np.arange(n)
    lags[lags > n // 2] -= n
    best, arg = -1e9, 0
    for lag, v in zip(lags, c):
        if lo <= lag <= hi:
            ov = min(len(ref), len(other) - lag) - max(0, -lag)
            if ov > 0:
                s = v / ov
                if s > best:
                    best, arg = s, lag
    return arg, best


def blurred(x, frames):
    """Moving average over `frames` envelope frames."""
    return np.convolve(x, np.ones(frames, np.float32) / frames, mode="same") if frames > 1 else x


def window_lags(ref, other, centre, win=10.0, step=5.0, span=3.0, blur=5):
    """The lag in windows along REF: [(ref second of the window's middle, lag s, correlation 0..1), ...].
    centre = the global lag in frames; every window searches centre +- span seconds.
    blur: the envelopes are averaged over this many frames (5 = 58 ms) first. Onsets are one or two frames wide; a
    version that drifts 1 % moves them by 8 frames inside a 10 s window, and unblurred they no longer meet."""
    w, st, sp = int(win * FPS), int(step * FPS), int(span * FPS)
    ref, other = blurred(ref, blur), blurred(other, blur)
    out = []
    for s in range(0, len(ref) - w + 1, st):
        r = ref[s:s + w] - ref[s:s + w].mean()
        a = max(0, s + centre - sp)                                        # at the song's ends: the lags that exist
        o = other[a:min(len(other), s + centre + sp + w)]
        if len(o) < w + 1 or not r.any():
            continue
        num = np.correlate(o, r, "valid")                                  # one value per lag
        c0 = np.concatenate([[0.0], np.cumsum(o, dtype=np.float64)])
        c2 = np.concatenate([[0.0], np.cumsum(o.astype(np.float64) ** 2)])
        mean = (c0[w:] - c0[:-w]) / w
        var = (c2[w:] - c2[:-w]) - w * mean ** 2
        score = num / np.sqrt(np.maximum(var, 1e-9) * float((r * r).sum()))
        k = int(np.argmax(score))
        out.append(((s + w / 2) / FPS, (a - s + k) / FPS, float(score[k])))
    return out


def rough_lag(ref, other, span=30.0):
    """The lag found by a vote of 10 s windows that each search +- span seconds (frames). One correlation over the
    whole song fails when the other version drifts: its peak smears over the whole drift and a side peak wins
    (seen: 24 s off on a 60 s song that ran 0.6 % slower). A window is short enough not to notice the drift."""
    pts = window_lags(ref, other, 0, win=10.0, step=5.0, span=span, blur=12)
    if not pts:
        return None
    top = max(p[2] for p in pts)
    good = sorted(p[1] for p in pts if p[2] >= 0.6 * top)
    return int(round(good[len(good) // 2] * FPS))


def along(ref, other, lag, span=30.0):
    """Windows around the global lag; when they do not agree with each other, around the lag the windows vote for.
    ref, other: onset envelopes; lag in frames. -> (lag used in frames, all windows, steady windows)"""
    pts = window_lags(ref, other, lag)
    kept = steady(pts) if pts else []
    if len(kept) < max(4, len(pts) // 2) or (kept and float(np.median([p[2] for p in kept])) < 0.3):
        vote = rough_lag(ref, other, span)
        if vote is not None and abs(vote - lag) > FPS:
            pts2 = window_lags(ref, other, vote)
            kept2 = steady(pts2) if pts2 else []
            if kept2 and (not kept or np.median([p[2] for p in kept2]) > np.median([p[2] for p in kept])):
                return vote, pts2, kept2
    return lag, pts, kept


def median_line(t, g):
    """Theil-Sen line: the median of the slopes between all pairs of windows at least 20 s apart, and the median
    of what is left. A third of the windows can be anywhere without moving it. -> (slope, offset)"""
    t, g = np.asarray(t, float), np.asarray(g, float)
    i, j = np.triu_indices(len(t), 1)
    far = (t[j] - t[i]) >= 20
    slope = float(np.median((g[j] - g[i])[far] / (t[j] - t[i])[far])) if far.sum() >= 3 else 0.0
    return slope, float(np.median(g - slope * t))


def steady(points, far=0.6, jump=0.25, reach=2):
    """Drop the windows that measured something else than the music both versions share:
      - far from the line through most windows (where the versions differ - another intro, an announcement -
        several neighbours agree on a wrong lag, so comparing neighbours alone kept them),
      - alone: away from the median of their neighbours (locked one beat or one bar off).
    The line rule is wide on purpose: a version whose tempo changes on the way (measured: 0.35 % slower, a jump of
    0.4 s in a half-time bridge, then 0.45 %) leaves the line by half a second and still belongs."""
    if len(points) < 4:
        return list(points)
    t, g = np.array([p[0] for p in points]), np.array([p[1] for p in points])
    slope, offset = median_line(t, g)
    ok = np.abs(g - slope * t - offset) <= far
    idx = np.where(ok)[0]
    keep = []
    for n, i in enumerate(idx):
        near = g[idx[max(0, n - reach):n + reach + 1]]
        if abs(g[i] - np.median(near)) <= jump:
            keep.append(points[i])
    return keep


def spread(r):
    """Middle and half width of the residuals without the outermost 2.5 % on each side (one window in forty may
    have measured a passage that differs). -> (middle, half width)"""
    lo, hi = np.percentile(r, [2.5, 97.5])
    return float((hi + lo) / 2), float((hi - lo) / 2)


def fit(points):
    """The straight line through the lags that leaves the smallest error at both ends (the ear forgives nothing at
    one end; a least-squares line would trade the ends for the middle):  lag(t) = offset + slope * t.
    -> {"offset", "slope", "error", "worst", "worst_at", "shift", "shift_error", "speed", "delay"}
    error = half the width of what is left over, without the outermost 2.5 % of the windows on each side;
    worst, worst_at = the largest left-over of any window and its song second (a passage to look at).
    shift = the one lag with the smallest such error, shift_error = that error.
    speed, delay: OTHER played `speed` times faster and then delayed by `delay` seconds lies on REF."""
    t = np.array([p[0] for p in points])
    g = np.array([p[1] for p in points])
    shift, shift_error = spread(g)
    best = (shift_error, 0.0, shift)
    if len(points) >= 4 and t.max() - t.min() > 20:
        slope0 = (g[-1] - g[0]) / (t[-1] - t[0])
        for slope in np.linspace(min(slope0, 0.0) - 0.004, max(slope0, 0.0) + 0.004, 601):
            mid, e = spread(g - slope * t)
            if e < best[0]:
                best = (e, float(slope), mid)
    error, slope, offset = best
    left = np.abs(g - slope * t - offset)
    return {"offset": offset, "slope": slope, "error": error, "worst": float(left.max()), "worst_at": float(t[left.argmax()]),
            "shift": shift, "shift_error": shift_error, "speed": 1 + slope, "delay": -offset / (1 + slope)}


def measure(ref, other, band="low", span=30.0, lo=None, hi=None):
    """Global lag and the lag along the song.  ref, other: files.  -> {"lag", "score", "points", "kept", **fit}
    lo, hi (seconds) narrow the search for the global lag (default: +- span)."""
    a, b = onsets(ref, band), onsets(other, band)
    lag, score = best_lag(a, b, int((-span if lo is None else lo) * FPS), int((span if hi is None else hi) * FPS))
    used, pts, kept = along(a, b, lag, span)
    out = {"lag": used / FPS, "score": float(score), "points": pts, "kept": kept, "band": band}
    if used != lag:
        out["whole_song_lag"] = lag / FPS          # what one correlation over everything said (smeared by the drift)
    if kept:
        out.update(fit(kept))
    return out


def report(m, ref="REF", other="OTHER"):
    """The measurement in words -> list of lines."""
    lines = [f"global lag {m['lag']:+.3f} s (score {m['score']:.2f}, band {m['band']}; {other} minus {ref})"]
    if "whole_song_lag" in m:
        lines.append(f"  (one correlation over the whole song said {m['whole_song_lag']:+.2f} s - smeared by the drift; "
                     "the windows vote for the lag above)")
    kept = m.get("kept") or []
    if len(kept) < 4:
        return lines + ["too few clear windows to say whether the lag stays the same (short or sparse material)"]
    pick = [kept[int(round(i * (len(kept) - 1) / 4))] for i in range(5)]
    lines.append("lag along the song: " + "  ".join(f"{int(t // 60)}:{t % 60:04.1f} {lag:+.2f}" for t, lag, _ in pick)
                 + f"   ({len(kept)} of {len(m['points'])} windows)")
    if m["shift_error"] <= STEADY:
        lines.append(f"steady: one shift of {m['shift']:+.3f} s fits within {m['shift_error']:.2f} s")
    else:
        lines.append(f"DRIFTS: one shift ({m['shift']:+.2f} s) leaves up to {m['shift_error']:.2f} s at the ends; "
                     f"{other} runs {abs(m['slope']) * 100:.2f} % {'slower' if m['slope'] > 0 else 'faster'}")
        lines.append(f"  with speed {m['speed']:.5f} and delay {m['delay']:+.3f} s it fits within {m['error']:.2f} s"
                     + (f" (worst window {m['worst']:.2f} s at {int(m['worst_at'] // 60)}:{m['worst_at'] % 60:02.0f})"
                        if m["worst"] > m["error"] + 0.05 else "")
                     + ("" if m["error"] <= STEADY + 0.05 else "  (still not steady: the tempo itself changes, or sections differ)"))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref")
    ap.add_argument("other")
    ap.add_argument("--band", default="low", choices=sorted(BANDS))
    ap.add_argument("--span", type=float, default=30.0, help="search the global lag within +- this many seconds")
    ap.add_argument("--json", help="write the measurement here")
    a = ap.parse_args()
    m = measure(a.ref, a.other, None if a.band == "all" else a.band, a.span)
    m["band"] = a.band
    print("\n".join(report(m)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(m, f, indent=1)


if __name__ == "__main__":
    main()
