# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Music, atmosphere and accents under a finished DIALOGUE film from one cue sheet - without one hard jump.

The film keeps its own sound (the spoken takes). Every cue is a piece of a sound file laid at a film time on a named
track; a track ducks under the dialogue, a cue can move its level through slow ramps, and after the mix every
"bed" track is checked for level jumps (more than 10 dB within 0.5 s, levels under -34 dB count as silence) - the places a viewer hears as "the music
was cut". Found on a 9-minute dialogue film (2026-12); the rules behind it: references/film-sound.md.

    uv run film_sound.py cues.json [--out film_sound.mp4] [--check-only] [--strict] [--wav mix.wav]

cues.json (paths relative to the file):
  film    "film.mp4"                      its sound stays at 0 dB ("film_db": -2 to lower it)
  out     "film_sound.mp4"                never an existing file - add a version to the name
  tail    0                               seconds of black after the film in which the music rings out
  duck    {"threshold_db": -40, "smooth": 0.9}     dialogue = film sound above the threshold, smoothed
  tracks  {"music": {"duck_db": -5}, "atmo": {"duck_db": 0}, "fx": {"bed": false}}
                                          bed true (default) = checked for jumps; false for short accents
  marks   {"alley": 213.4}                names for film times; every time below may be a number, a mark name,
                                          "alley+1.5" / "alley-2", or "end" (film end) / "end+1"
  cues    [{"track": "music", "file": "song.wav" or ["stem_a.wav", "stem_b.wav"] (stems are summed),
            "src": 180.0,                 second in the file that plays at "at"
            "at": "alley-2.5", "to": "end",        film time; without "to": the whole file
            "rms_db": -24  or  "peak_db": -9,      level of the piece (rms for beds, peak for accents)
            "fade_in": 3.0, "fade_out": 6.0,
            "points": [["alley", -26, 7.0], ["platform", 0, 0.3]],
                                          level moves: from that time the cue glides to that offset (dB) in so
                                          many seconds - ONE uncut piece that goes down and comes back instead
                                          of two pieces with a cut between them
            "lowpass": 900, "pa": true,   "pa" = loudspeaker sound (band-pass + short echo): announcements, mall music
            "loop": true,                 repeat a short atmosphere up to "to" (with 0.5 s crossfades)
            "echo_tail": 2.5}]            ring out as an echo when the source simply stops
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402

SR = 48000
JUMP_DB, JUMP_S, FLOOR_DB = 10.0, 0.5, -34.0     # below the floor a bed counts as silent


def db(x):
    return 10.0 ** (x / 20.0)


def load(path, start=0.0, seconds=None, af=None):
    cmd = [ffmpeg(), "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.4f}"]
    if seconds is not None:
        cmd += ["-t", f"{seconds:.4f}"]
    cmd += ["-i", str(path), "-vn"] + (["-af", af] if af else []) + ["-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"cannot read the sound of {path}: {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()


def when(v, marks, end):
    """A film time: number, mark name, "name+1.5", "end-2"."""
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([^+\-\s][^+\-]*?)\s*(?:([+-])\s*([\d.]+))?\s*", str(v))
    if not m:
        raise SystemExit(f"cannot read the time {v!r}")
    name, sign, off = m.group(1), m.group(2), m.group(3)
    try:
        base = float(name)
    except ValueError:
        if name == "end":
            base = end
        elif name in marks:
            base = float(marks[name])
        else:
            raise SystemExit(f"time {v!r}: no mark '{name}' (marks: {', '.join(marks) or 'none'})") from None
    return base + (float(off) if off else 0.0) * (-1 if sign == "-" else 1)


def envelope(points, t0, n, marks, end):
    """Gain curve of a cue from its level points: from each point's time the offset glides to its dB in `ramp` s."""
    g = np.zeros(n, np.float32)                      # offsets in dB
    for p in sorted(([when(p[0], marks, end), float(p[1]), float(p[2]) if len(p) > 2 else 1.0] for p in points),
                    key=lambda p: p[0]):
        i0 = int(round((p[0] - t0) * SR)); i1 = i0 + max(1, int(p[2] * SR))
        a, b = max(0, i0), min(n, i1)
        if b > a:                                    # the glide starts from the level reached so far
            start = float(g[a])
            x = (np.arange(a, b) - i0) / (i1 - i0)
            g[a:b] = start + (p[1] - start) * (x * x * (3 - 2 * x))
        if i1 < n:
            g[max(0, i1):] = p[1]
    return db(g)


def cue_sound(c, base, marks, end, total):
    files = c["file"] if isinstance(c["file"], list) else [c["file"]]
    at = when(c["at"], marks, end)
    to = when(c["to"], marks, end) if "to" in c else None
    if to is not None and to <= at:
        raise SystemExit(f"cue {files[0]}: 'to' ({to:.2f}) is not after 'at' ({at:.2f})")
    af = []
    if c.get("lowpass"):
        af.append(f"lowpass=f={float(c['lowpass'])}")
    if c.get("pa"):
        af.append("highpass=f=350,lowpass=f=3200,aecho=0.8:0.6:60|130:0.35|0.2")
    src = float(c.get("src", 0.0))
    want = None if to is None else to - at
    a = None
    for f in files:
        p = (base / f) if not Path(f).is_absolute() else Path(f)
        if not p.exists():
            raise SystemExit(f"cue file missing: {p}")
        x = load(p, src, None if c.get("loop") else want, ",".join(af) or None)
        if a is None:
            a = x
        else:
            n = max(len(a), len(x)); a = np.pad(a, ((0, n - len(a)), (0, 0))) + np.pad(x, ((0, n - len(x)), (0, 0)))
    if c.get("loop") and want is not None and len(a) > SR:
        need, xf = int(want * SR), int(0.5 * SR)
        out = a.copy()
        while len(out) < need:                       # tile with equal-power crossfades
            r = np.linspace(0, np.pi / 2, xf)[:, None]
            out = np.concatenate([out[:-xf], out[-xf:] * np.cos(r) + a[:xf] * np.sin(r), a[xf:]])
        a = out[:need]
    elif want is not None:
        a = a[:int(want * SR)]
    if not len(a):
        raise SystemExit(f"cue {files[0]}: no sound from second {src} on")
    if "peak_db" in c:
        a *= db(float(c["peak_db"])) / (np.abs(a).max() + 1e-9)
    else:
        loud = a[np.abs(a).max(axis=1) > 1e-4]       # level of the sounding part, not of the pauses
        a *= db(float(c.get("rms_db", -24))) / (float(np.sqrt((loud ** 2).mean())) + 1e-9 if len(loud) else 1.0)
    if c.get("points"):
        a *= envelope(c["points"], at, len(a), marks, end)[:, None]
    fi, fo = min(int(float(c.get("fade_in", 0.02)) * SR), len(a) // 2), min(int(float(c.get("fade_out", 0.1)) * SR), len(a) // 2)
    if fi:
        a[:fi] *= np.linspace(0, 1, fi)[:, None]
    if fo:
        a[-fo:] *= np.linspace(1, 0, fo)[:, None]
    if c.get("echo_tail"):                           # the last second repeats, softer each time
        n = int(float(c["echo_tail"]) * SR); seg = a[-min(SR, len(a)):].copy(); start = len(a) - len(seg)
        a = np.pad(a, ((0, n), (0, 0)))
        for d, g in ((0.33, 0.5), (0.66, 0.28), (0.99, 0.15), (1.32, 0.08)):
            s0 = start + int(d * SR); e = seg[:max(0, len(a) - s0)]
            a[s0:s0 + len(e)] += e * g
    i = int(round(at * SR))
    if i < 0:
        a, i = a[-i:], 0
    return i, a[:max(0, total - i)]


def duck_curve(dialogue, threshold_db, smooth):
    """0..1: how much dialogue there is (50 ms RMS above the threshold, smoothed over `smooth` seconds)."""
    w = SR // 20
    m = dialogue.mean(axis=1)
    k = len(m) // w
    rms = np.sqrt((m[:k * w].reshape(k, w) ** 2).mean(axis=1))
    on = (rms > db(threshold_db)).astype(np.float32)
    n = max(1, int(smooth * 20))
    on = np.convolve(np.pad(on, n, mode="edge"), np.ones(n, np.float32) / n, mode="same")[n:-n]
    return np.interp(np.arange(len(m)), (np.arange(k) + 0.5) * w, on).astype(np.float32)


def jumps(track, name):
    """Level jumps of a bed: RMS in 0.25 s steps, compared 0.5 s apart."""
    w = SR // 4
    m = track.mean(axis=1); k = len(m) // w
    lv = 20 * np.log10(np.sqrt((m[:k * w].reshape(k, w) ** 2).mean(axis=1)) + 1e-9)
    lv = np.maximum(lv, FLOOR_DB)                    # a fade from or into silence is no jump while it stays soft
    st = int(JUMP_S / 0.25); out = []
    for i in range(k - st):
        a, b = lv[i], lv[i + st]
        if abs(b - a) > JUMP_DB:
            if out and i * 0.25 - out[-1]["t"] < 1.0:
                if abs(b - a) > abs(out[-1]["db"]):
                    out[-1] = {"track": name, "t": round(i * 0.25, 2), "db": round(float(b - a), 1)}
                continue
            out.append({"track": name, "t": round(i * 0.25, 2), "db": round(float(b - a), 1)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cues")
    ap.add_argument("--out")
    ap.add_argument("--check-only", action="store_true", help="mix and report the jumps, write no film")
    ap.add_argument("--strict", action="store_true", help="exit code 1 when a bed has a jump")
    ap.add_argument("--wav", help="also write the mix as a wav")
    a = ap.parse_args(argv)
    cf = Path(a.cues).resolve(); base = cf.parent
    cfg = json.loads(cf.read_text(encoding="utf-8"))
    film = base / cfg["film"]
    if not film.exists():
        raise SystemExit(f"film missing: {film}")
    out = Path(a.out).resolve() if a.out else base / cfg.get("out", film.stem + "_sound.mp4")
    if out.exists() and not a.check_only:
        raise SystemExit(f"{out} exists - nothing is overwritten, give the new mix a new name")
    dia = load(film) * db(float(cfg.get("film_db", 0)))
    end = len(dia) / SR
    tail = float(cfg.get("tail", 0))
    total = len(dia) + int(tail * SR)
    marks = cfg.get("marks", {})
    tr_cfg = cfg.get("tracks", {})
    tracks = {}
    for c in cfg.get("cues", []):
        name = c.get("track", "music")
        t = tracks.setdefault(name, np.zeros((total, 2), np.float32))
        i, s = cue_sound(c, base, marks, end, total)
        t[i:i + len(s)] += s
    dk = cfg.get("duck", {})
    curve = np.pad(duck_curve(dia, float(dk.get("threshold_db", -40)), float(dk.get("smooth", 0.9))), (0, total - len(dia)))
    found = []
    mix = np.pad(dia, ((0, total - len(dia)), (0, 0)))
    for name, t in tracks.items():
        tc = tr_cfg.get(name, {})
        if tc.get("bed", True):
            found += jumps(t, name)                  # checked before ducking: ducking is slow by construction
        d = float(tc.get("duck_db", -5 if name == "music" else 0))
        mix += t * (db(d * curve)[:, None] if d else 1.0)
    mix = np.tanh(mix * 0.95) / 0.95 * db(-1)
    print(f"film {end:.2f} s + tail {tail:g} s, tracks: " + ", ".join(f"{n} ({len([c for c in cfg['cues'] if c.get('track', 'music') == n])} cues)" for n in tracks))
    print(f"jumps in beds (> {JUMP_DB:g} dB in {JUMP_S} s): {len(found)}")
    for j in found:
        print(f"  {int(j['t'] // 60)}:{j['t'] % 60:05.2f}  {j['track']}  {j['db']:+.1f} dB")
    if a.check_only:
        return 1 if (found and a.strict) else 0
    raw = out.with_name(out.stem + ".tmp.f32")
    raw.write_bytes(mix.astype("<f4").tobytes())
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    v = ["-c:v", "copy"] if not tail else ["-vf", f"tpad=stop_duration={tail}:color=black", "-c:v", "libx264", "-crf", "16",
                                           "-preset", "medium", "-pix_fmt", "yuv420p"]
    try:
        r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(film), "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(raw),
                            "-map", "0:v:0", "-map", "1:a:0", *v, "-c:a", "aac", "-b:a", "256k", "-t", f"{total / SR:.4f}", str(tmp)],
                           capture_output=True, text=True, errors="replace")
        if r.returncode != 0:
            raise SystemExit(f"ffmpeg could not write the film: {r.stderr[-400:]}")
        if a.wav:
            subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(raw), str(a.wav)], check=True)
    finally:
        raw.unlink(missing_ok=True)
    os.replace(tmp, out)
    out.with_suffix(".json").write_text(json.dumps({"film": film.name, "seconds": round(total / SR, 3), "jumps": found,
                                                    "tracks": sorted(tracks)}, indent=1), encoding="utf-8")
    print(out)
    return 1 if (found and a.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
