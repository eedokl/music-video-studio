# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""On which beats a line of text may hop: the main beat of every scene, measured in the FINISHED film sound.

A text that hops on the beat grid runs on through drum breaks, hops twice as fast as the ear counts, or listens to the
singer instead of the drums. This script takes only hits that are really played, asks per scene which beats carry it
(the bass drum rises louder on 2+4, on 1+3, or on all four alike) and writes one list for the text layer.

  uv run main_beats.py film_sound.wav --drums drums.wav --grid analysis/hits.json --cuts cuts.txt -o hops.json
         [--drums-at 5.5]      film second at which the drum file starts; the last few ms are measured
         [--bpm 130 --first 27.96]    instead of --grid: a constant grid in film seconds
         [--still 186-192] [--hop 192-201]    what the ear decided: no hops there / keep them there
         [--strong 0.8 --weak 0.48] [--ratio 1.17] [--fps 24]

film_sound  the sound that is in the film. When bars were repeated or cut, the drum file must be cut the same way
--grid      hits.json ("bpm", "offset"), a song sheet ("beats"), or a plain list of seconds, in seconds of the drum file
--cuts      the scene changes in film seconds: a text file (one per line), or "12.5,30.1"

Written: {"hops": [[second, strength], ...], "scenes": [...]}; seconds lie on whole film frames.
  main beat of the scene -> --strong, the second strongest -> --weak, all four alike where the bass is alike
  (a scene on the other two beats than the rest of the film must show it clearly, by 1.3);
  no hop where no hit is heard, in barely heard passages, and on soft hits that lead into a drum pause of 5 s or more.
Read the printed table and let the user judge a short piece with sound before the film is built: a scene whose ratio lies
close to --ratio can go either way.
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
from media import decode  # noqa: E402

SR = 48000
BANDS = ((30, 150), (2000, 10000))      # bass drum and bass / snare and hats
# dB below the loud hits of the film (their 90th percentile)
GONE, FAINT, SOFT = 21, 11, 6
PAUSE = 5.0
TURNED = 1.3                            # a scene on the other beats than the rest of the film must show it this clearly
FEW = 7                                 # a scene with fewer hits is judged together with its neighbour


def clock(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def windows(x, n, hop):
    return np.lib.stride_tricks.sliding_window_view(x, n)[::hop]


def spectrum(x, n, hop, size=6000):
    """|FFT| of overlapping windows, in blocks (a whole film does not fit into memory at once)."""
    w, W = np.hanning(n).astype(np.float32), windows(x, n, hop)
    for i in range(0, len(W), size):
        yield np.abs(np.fft.rfft(W[i:i + size] * w, axis=1))


def place(mix, drums, seconds=2.0, most=0.05):
    """Remaining offset (samples) of the drums against the mix: measured in up to nine loud places, the median counts."""
    n, m = int(seconds * SR), int(most * SR)
    level = [float((drums[i:i + n] ** 2).mean()) for i in range(m, len(drums) - n - m, n)]
    found = []
    for j in np.argsort(level)[::-1][:40][::5] if level else []:
        a = m + int(j) * n
        z, q = mix[a:a + n], drums[a - m:a + n + m]
        if len(z) < n or level[j] < 1e-8:
            continue
        size = 1 << int(np.ceil(np.log2(len(q) + n)))
        c = np.fft.irfft(np.fft.rfft(q, size) * np.conj(np.fft.rfft(z, size)), size)[:2 * m + 1]
        found.append(m - int(np.argmax(c)))
    if not found:
        return 0, 0.0
    return int(np.median(found)), float(np.median(np.abs(np.array(found) - np.median(found)))) / SR * 1000


def hits(drums, beats):
    """Every beat on which the drums play: (beat, exact start, level in dB)."""
    n, hop = 512, 64
    S = np.concatenate([a[:, 1:80].sum(1) for a in spectrum(np.pad(drums, (0, n)), n, hop, 8000)])
    out = []
    for b in beats:
        i0, i1 = int((b - .13) * SR / hop), int((b + .1) * SR / hop)
        if i0 < 0 or i1 > len(S):
            continue
        e = np.log(S[i0:i1] + .3)
        rise = e[14:] - e[:-14]
        k = int(np.argmax(rise))
        at = (i0 + k + 14) * hop
        level = 20 * np.log10(np.sqrt((drums[at:at + int(.2 * SR)] ** 2).mean()) + 1e-6)
        if rise[k] < .8:
            continue
        a = max(0, at - int(.05 * SR))
        s = np.abs(drums[a:at + int(.09 * SR)])            # exact start = first sample clearly above what was there before
        before, peak = s[:int(.02 * SR)].max(), s.max()
        over = np.nonzero(s > max(.15 * peak, 1.5 * before if 1.5 * before < .6 * peak else .5 * peak))[0]
        out.append((b, (a + int(over[0] if len(over) else 0)) / SR, float(level)))
    return out


def salience(mix):
    """How strongly the finished sound rises, per band, on a 5 ms raster."""
    n, hop = 1024, 240
    fr = np.fft.rfftfreq(n, 1 / SR)
    A = np.concatenate([np.stack([np.sqrt((a[:, (fr >= u) & (fr < v)] ** 2).sum(1)) for u, v in BANDS], 1)
                        for a in spectrum(np.pad(mix, (n // 2, n // 2)), n, hop)])
    F = np.zeros_like(A)
    F[3:] = np.maximum(A[3:] - A[:-3], 0)
    return F / np.maximum(np.percentile(F[F.any(1)] if F.any() else F, 90, axis=0), 1e-9), hop


def scenes_of(t, cuts, end):
    """[[from, to, hit numbers]]; scenes with few hits join their neighbour."""
    edges, out = [0.0, *sorted(c for c in cuts if 0 < c < end), end], []
    for a, b in zip(edges, edges[1:]):
        g = np.nonzero((t >= a - .05) & (t < b - .05))[0]
        if not len(g):
            continue
        if out and (len(g) < FEW or len(out[-1][2]) < FEW):
            out[-1][1], out[-1][2] = b, np.concatenate([out[-1][2], g])
        else:
            out.append([a, b, g])
    return out


def spans(texts):
    out = []
    for x in texts or []:
        m = re.fullmatch(r"([\d.]+)-([\d.]+)", x)
        if not m or float(m[2]) <= float(m[1]):
            raise SystemExit(f'"{x}": write a stretch as from-to in film seconds, e.g. 186-192')
        out.append((float(m[1]), float(m[2])))
    return out


def grid_beats(a, seconds):
    if a.grid:
        d = json.loads(Path(a.grid).read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("beats"):
            d = d["beats"]
        if isinstance(d, dict) and d.get("bpm"):
            step, first = 60 / d["bpm"], d.get("offset", 0.0)
            d = np.arange(first % step, seconds, step)
        if isinstance(d, dict) or not len(d):
            raise SystemExit(f'{a.grid}: no "beats" and no "bpm" in it')
        return np.array([float(x["t"] if isinstance(x, dict) else x) for x in d]) + a.drums_at
    if a.bpm and a.first is not None:
        step = 60 / a.bpm
        return np.arange(a.first % step, seconds, step)
    raise SystemExit("give the beat grid: --grid hits.json, or --bpm and --first")


def measure(mix, drums, beats, cuts, still=(), keep=(), strong=.8, weak=.48, ratio=1.17, fps=24.0):
    """-> {"hops", "scenes", "heard", "lag_ms"}"""
    H = hits(drums, beats)
    if len(H) < FEW:
        raise SystemExit(f"only {len(H)} drum hits found on the grid - does the grid fit, is --drums-at right?")
    level = np.array([h[2] for h in H])
    loud = float(np.percentile(level, 90))
    H = [h for h in H if h[2] > loud - GONE]
    t, level = np.array([h[1] for h in H]), np.array([h[2] for h in H]) - loud
    step = float(np.median(np.diff(beats)))
    k = np.concatenate([[0], np.cumsum(np.round(np.diff(t) / step))]).astype(int)          # number of the beat
    F, hop = salience(mix)

    def rise(z, band):
        i = int(z * SR / hop)
        return float(F[max(0, i - 6):i + 8, band].max(initial=0))

    bass = np.array([rise(z, 0) for z in t])
    quiet = level < -FAINT
    for i in np.nonzero(np.diff(t) > PAUSE)[0]:                    # soft hits that lead into a long drum pause
        while i >= 0 and level[i] < -SOFT:
            quiet[i] = True
            i -= 1
    for a, b in keep:
        quiet &= ~((t >= a) & (t < b))
    for a, b in still:
        quiet |= (t >= a) & (t < b)
    # single early or late hits (kick against snare) even out over nine neighbours, by at most 15 ms
    even = t.copy()
    for i in range(len(t)):
        near = np.nonzero(np.abs(k - k[i]) <= 4)[0]
        if len(near) > 3:
            p = float(np.polyfit(k[near] - k[i], t[near], 1)[1])
            even[i] = p if abs(p - t[i]) < .015 else t[i]
    hops, table, lags, S = [], [], [], []
    for a, b, g in scenes_of(t, cuts, len(mix) / SR):
        odd, evn = g[k[g] % 2 == 1], g[k[g] % 2 == 0]
        S.append((a, b, g, odd, evn, float(bass[odd].mean() / max(bass[evn].mean(), 1e-9)) if len(odd) and len(evn) else 1.0))
    # the beats that carry most of the film; a scene that leans the other way only a little counts as "all four"
    usual_odd = sum(len(x[2]) for x in S if x[5] > ratio) >= sum(len(x[2]) for x in S if x[5] < 1 / ratio)
    for a, b, g, odd, evn, r in S:
        up, down = (ratio, max(ratio, TURNED)) if usual_odd else (max(ratio, TURNED), ratio)
        main = odd if r > up else evn if r < 1 / down else g
        lag = []                                                  # the ear hears the hit in the mix a little after its start
        for z in t[main]:
            i = int(z * SR / hop)
            w = F[max(0, i - 8):i + 12].sum(1)
            if len(w):
                lag.append((int(np.argmax(w)) - min(i, 8)) * hop / SR)
        d = max(0.0, float(np.median(lag or [0.0])) - .01)
        kind = "all four" if main is g else "every other" if (main is odd) == usual_odd else "the others"
        table.append({"from": round(a, 2), "to": round(b, 2), "hits": len(g), "ratio": round(max(r, 1 / max(r, 1e-9)), 2),
                      "main": kind, "still": int(quiet[g].sum())})
        chosen = set(main.tolist())
        for i in g:
            if not quiet[i]:
                f = round((even[i] + d) * fps)
                hops.append((f, strong if int(i) in chosen else weak))
                lags.append(1000 * (f / fps - t[i] - d))
    return {"hops": [[round(f / fps, 4), s] for f, s in sorted(dict(hops).items())], "scenes": table, "heard": len(t),
            "lag_ms": [round(min(lags)), round(float(np.mean(lags))), round(max(lags))] if lags else []}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sound")
    ap.add_argument("--drums", required=True)
    ap.add_argument("--drums-at", type=float, default=0.0)
    ap.add_argument("--grid")
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--first", type=float)
    ap.add_argument("--cuts", default="")
    ap.add_argument("--still", action="append")
    ap.add_argument("--hop", action="append")
    ap.add_argument("--strong", type=float, default=.8)
    ap.add_argument("--weak", type=float, default=.48)
    ap.add_argument("--ratio", type=float, default=1.17)
    ap.add_argument("--fps", type=float, default=24.0)
    ap.add_argument("-o", "--out", default="hops.json")
    a = ap.parse_args()
    if a.ratio <= 1:
        ap.error("--ratio must be above 1")
    mix, stem = decode(a.sound, SR), decode(a.drums, SR)
    drums = np.zeros(len(mix), np.float32)

    def lay(offset):
        drums[:] = 0
        i = round(a.drums_at * SR) + offset
        part = stem[max(0, -i):]
        i = max(0, i)
        n = min(len(part), len(mix) - i)
        if n <= 0:
            raise SystemExit("--drums-at lies behind the end of the film sound")
        drums[i:i + n] = part[:n]

    lay(0)
    off, spread = place(mix, drums)
    if spread <= 3:
        lay(off)
    else:
        print(f"WARNING the drums do not lie steadily under the film sound (places differ by {spread:.0f} ms): was the song cut "
              "or lengthened? Cut the drum file the same way.")
        off = 0
    cuts = Path(a.cuts).read_text(encoding="utf-8") if a.cuts and Path(a.cuts).is_file() else a.cuts
    beats = grid_beats(a, len(mix) / SR) + off / SR
    r = measure(mix, drums, beats, [float(x) for x in re.findall(r"\d+(?:\.\d+)?", cuts)], spans(a.still), spans(a.hop), a.strong,
                a.weak, a.ratio, a.fps)
    print(f"drums moved by {1000 * off / SR:+.1f} ms; {r['heard']} hits heard, {len(r['hops'])} hops; hop minus audible hit "
          f"{'/'.join(map(str, r['lag_ms']))} ms (least / mean / most)")
    for s in r["scenes"]:
        edge = "  <- close to --ratio, listen" if abs(s["ratio"] - a.ratio) < .04 else ""
        print(f"  {clock(s['from'])}-{clock(s['to'])}  {s['hits']:3d} hits  stronger beats x{s['ratio']:.2f}  {s['main']:11s}"
              + (f"  {s['still']} kept still" if s["still"] else "") + edge)
    Path(a.out).write_text(json.dumps(r), encoding="utf-8")
    print(a.out)


if __name__ == "__main__":
    main()
