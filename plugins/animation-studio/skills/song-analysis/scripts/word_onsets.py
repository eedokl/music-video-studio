# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Where exactly does each word start? Entries of short, quick or whispered words from the vocal stem.

Whisper's word times are too coarse for an overlay that must light up ON the word: four whispered numbers
("eins, zwei, drei, vier") lay 0.2-0.3 s apart and came back as one lump. A whisper is noise, so it shows above
2 kHz where the band is quiet; a sung word shows in the full stem. An overlay follows the word in the sound, never
the gesture in the picture: digits that lit when the finger pointed were sent back, on the whispered word they stayed
("Advent bei uns zu Haus", 2026-12).

  uv run word_onsets.py <stem.wav> [<stem2.wav> ...] --from 39.0 --to 41.6
         [--words "eins zwei drei vier"] [--count 4] [--highpass 2000] [--rise 6] [--gap 0.12] [--json] [--plot]
    -> the entries in song seconds, strongest rise first when --count picks, printed in time order.
    several stems  the loudest of them per moment (lead and backing vocals both whisper)
    --words        names the entries in order; their number is the --count
    --highpass     Hz; 2000 for whispers and consonants (default), 0 for the sung voice
    --rise         dB the level must climb within 30 ms to count as an entry
    --gap          shortest distance of two entries in seconds
    --plot         the level as a text curve, one line per 20 ms, entries marked - look at it before trusting the list

The times are estimates from loudness (+-0.05 s); a word that starts with a soft sound (w, m, vowel) comes late.
Read the plot, and lay the overlay 1-2 frames BEFORE the entry rather than after it.
Keep the window tight around the words: --count / --words keep the STRONGEST rises, and a loud word just before the
phrase wins against a soft one inside it (a window 0.8 s too early returned two wrong entries of four). One word can
show as two rises - "drei" as a sharp burst (dr) and a plateau (ei) 0.12 s later; the word starts at the burst.
Measured on that film: 39.90 / 40.11 / 40.26 / 40.71 s, the same phrase a chorus later 81.22 / 81.47 / 81.59 / 82.10 s.
In Python: `onsets(level(paths, t0, t1, highpass), ...)`.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _studio  # noqa: E402
_studio.use("song-analysis")
from media import ffmpeg  # noqa: E402

SR, HOP = 24000, 240                    # 10 ms


def level(paths, t0, t1, highpass=2000):
    """-> dB level per 10 ms between t0 and t1 (song seconds): the loudest of the given files."""
    best = None
    for p in paths:
        af = ["-af", f"highpass=f={highpass}:poles=2,highpass=f={highpass}:poles=2"] if highpass else []
        raw = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(p), *af,
                              "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.float32)
        n = len(x) // HOP
        if n < 5:
            sys.exit(f"word_onsets: {Path(p).name} holds no sound between {t0} and {t1} s")
        db = 20 * np.log10(np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(1)) + 1e-7)
        best = db if best is None else np.maximum(best[:min(len(best), n)], db[:min(len(best), n)])
    return best


def onsets(db, rise=6.0, gap=0.12, count=None):
    """-> [(seconds from the start of db, rise in dB)] in time order."""
    floor, top = np.percentile(db, 15), db.max()
    loud = floor + max(6.0, 0.3 * (top - floor))          # an entry must end up clearly above the quiet level
    found, k, n = [], 3, len(db)
    while k < n - 1:
        up = db[k] - db[k - 3:k].min()
        if up >= rise and db[k:k + 6].max() >= loud:
            j = k                                           # walk back to where the climb began
            while j > 0 and db[j - 1] < db[j] - 0.5 and db[j] > floor + 3:
                j -= 1
            peak = db[k:k + 6].max()
            found.append((j / 100, float(peak - db[max(0, j - 1)])))
            k = j + max(1, round(gap * 100))
            while k < n - 1 and db[k] > db[k - 1]:          # still the same climb
                k += 1
        else:
            k += 1
    if count and len(found) > count:
        found = sorted(sorted(found, key=lambda f: -f[1])[:count])
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stems", nargs="+")
    ap.add_argument("--from", dest="t0", type=float, required=True)
    ap.add_argument("--to", dest="t1", type=float, required=True)
    ap.add_argument("--words")
    ap.add_argument("--count", type=int)
    ap.add_argument("--highpass", type=int, default=2000)
    ap.add_argument("--rise", type=float, default=6.0)
    ap.add_argument("--gap", type=float, default=0.12)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--plot", action="store_true")
    a = ap.parse_args(argv)
    for p in a.stems:
        if not Path(p).exists():
            sys.exit(f"word_onsets: missing {p}")
    if a.t1 <= a.t0:
        sys.exit("word_onsets: --to must be later than --from")
    words = a.words.split() if a.words else None
    db = level(a.stems, a.t0, a.t1, a.highpass)
    found = onsets(db, a.rise, a.gap, len(words) if words else a.count)
    rows = [{"t": round(a.t0 + t, 2), "rise_db": round(r, 1), **({"word": words[i]} if words and i < len(words) else {})}
            for i, (t, r) in enumerate(found)]
    if a.plot:
        marks = {round(t * 100) // 2: i for i, (t, _) in enumerate(found)}
        lo = np.percentile(db, 5)
        for i in range(0, len(db) - 1, 2):
            v = max(db[i], db[i + 1])
            tag = f"  <- {rows[marks[i // 2]].get('word', 'entry')}" if i // 2 in marks else ""
            print(f"{a.t0 + i / 100:7.2f} {v:6.1f} " + "#" * max(0, int((v - lo) / 1.5)) + tag)
    if a.json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['t']:7.2f} s  +{r['rise_db']:4.1f} dB  {r.get('word', '')}")
    if words and len(found) < len(words):
        print(f"word_onsets: only {len(found)} entries for {len(words)} words - lower --rise or look at --plot",
              file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
