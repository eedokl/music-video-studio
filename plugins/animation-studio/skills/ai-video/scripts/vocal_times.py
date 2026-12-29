# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Sung takes, before and after. Before: do the seconds in the prompt fit the voice that is really in the song? After: is
the sound in the finished take (audio out) the vocal that was sent (audio in), at every moment?
Free, a second per take. muse.py and seedance.py run it themselves and do not send a take that fails.

  uv run vocal_times.py <lead stem> --from 73.5 --seconds 9 --prompt prompts/19.txt
          exit 0 = the times fit, 2 = they do not (each problem in one line)
  uv run vocal_times.py <lead stem> --from 73.5 --seconds 9          only show where the voice sounds, to write the prompt
  uv run vocal_times.py <sent.wav> --out <take.mp4>                  audio in against audio out, second by second
          exit 2 = the sound is late, early, drifts, or the model sang something else. This is the measure for the SOUND; the
          mouth is judged by eye, SyncNet or mouth.py - and only against a sound that passed here

The voice is measured on the ORIGINAL stem over the whole take, the reserve after the cut included - not on the piece that
is sent: a piece that was faded out or padded with silence would hide exactly the fault this looks for.
Read from the prompt: `0.5-3.5 s, <who> sings: "..."` and `From 7.6 s the same singer keeps singing ...: "..."`.
Problems:
  - voice without words: the song sings for more than 0.35 s where the prompt has no line (the mouth stays closed)
  - words without voice: a line starts more than 0.25 s before the voice does, or nothing is sung during the line
Voice = within 30 dB of the loudest moment of the span. A choir that leaks into the lead stem counts as voice.
"""
import argparse
import array
import math
import re
import subprocess
import sys
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

RATE, STEP = 8000, 0.02
FLOOR, ABSOLUTE = 30.0, -50.0       # dB below the loudest moment / quieter than this is never a voice
GAP, SHORT = 0.25, 0.35             # a rest shorter than GAP belongs to the line; voice shorter than SHORT is ignored
LATE, EDGE = 0.25, 0.2
LINE = re.compile(r'([\d.]+)\s*[-–]\s*([\d.]+) s\b[^"\n]*\bsings?\b[^"\n]*"([^"]+)"')
RUNS_ON = re.compile(r'from ([\d.]+) s[^"\n]*(?:keeps singing|keeps lip-syncing)[^"\n]*"([^"]+)"', re.I)


def voiced(stem, start, seconds):
    """[(from, to), ...] in take seconds where the stem sounds."""
    raw = subprocess.run([config.need("ffmpeg"), "-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(stem),
                          "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    pcm = array.array("h", raw[:len(raw) // 2 * 2])
    if sys.byteorder == "big":
        pcm.byteswap()
    n = int(RATE * STEP)
    level = [10 * math.log10(sum(x * x for x in pcm[i:i + n]) / n / 32768 ** 2 + 1e-12) for i in range(0, len(pcm) - n + 1, n)]
    if not level or max(level) < ABSOLUTE:
        return []
    limit, spans = max(max(level) - FLOOR, ABSOLUTE), []
    for i, x in enumerate(level):
        if x < limit:
            continue
        a, b = i * STEP, (i + 1) * STEP
        if spans and a - spans[-1][1] <= GAP:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    return [(round(a, 2), round(b, 2)) for a, b in spans if b - a >= 0.06]


def lines(text, seconds):
    """[(from, to, words), ...] of the sung lines in a prompt."""
    found = [(float(a), float(b), q) for a, b, q in LINE.findall(text)]
    return sorted(found + [(float(a), float(seconds), q) for a, q in RUNS_ON.findall(text)])


def problems(text, stem, start, seconds, sing=None):
    """The faults as sentences; [] = the prompt fits the song. sing = the vocal that is sent ends after so many seconds."""
    sung, voice, out = lines(text, seconds), voiced(stem, start, seconds), []
    if sing is not None and sing < seconds:
        rest = sum(b - max(a, sing) for a, b in voice if b > sing)
        if rest > SHORT:
            out.append(f"the vocal is cut after {sing:g} s, but the song sings on for {rest:.1f} s of the take")
    for a, b, q in sung:
        inside = [(max(a - EDGE, v0), min(b, v1)) for v0, v1 in voice if v0 < b and v1 > a - EDGE]
        if not inside:
            out.append(f'"{q}" ({a:g}-{b:g} s): no voice there')
        elif inside[0][0] - a > LATE:
            out.append(f'"{q}" starts at {a:g} s in the prompt, the voice at {inside[0][0]:.2f} s')
    for v0, v1 in voice:
        at = v0
        for a, b, _ in [*sung, (seconds + EDGE, seconds + EDGE, "")]:
            stop = min(v1, a - EDGE)
            if stop - at > SHORT:
                out.append(f"the song sings at {at:.2f}-{stop:.2f} s (song {start + at:.2f}-{start + stop:.2f} s), the prompt "
                           "has no words there")
            at = max(at, b + EDGE) if b > v0 - EDGE else at
            if at >= v1:
                break
    return out


def gate(a, found):
    """For the scripts that pay: True = send. Prints the problems; --times-ok "why" lets a take through knowingly."""
    for x in found:
        print("   TIMES: " + x)
    if found and a.send and not a.times_ok:
        print("NOT SENT: the seconds in the prompt do not fit the voice in the song (vocal_times.py). Correct the prompt or the "
              'span. Only if the measurement is wrong here (a choir in the lead stem): --times-ok "why".')
        return False
    return True


def envelope(path, seconds=None):
    """Loudness in dB every 10 ms."""
    cut = ["-t", f"{seconds:.3f}"] if seconds else []
    raw = subprocess.run([config.need("ffmpeg"), "-nostdin", "-v", "error", *cut, "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE), "-f",
                          "s16le", "-"], capture_output=True).stdout      # no sound track: empty, not a crash after a paid take
    pcm, n = array.array("h", raw[:len(raw) // 2 * 2]), RATE // 100
    if sys.byteorder == "big":
        pcm.byteswap()
    level = [10 * math.log10(sum(x * x for x in pcm[i:i + n]) / n / 32768 ** 2 + 1e-12) for i in range(0, len(pcm) - n + 1, n)]
    top = max(level, default=-120)
    return [max(x - top, -40.0) for x in level]


def pearson(a, b):
    n, ma, mb = len(a), sum(a) / len(a), sum(b) / len(b)
    va, vb = sum((x - ma) ** 2 for x in a), sum((x - mb) ** 2 for x in b)
    return 0.0 if va < n or vb < n else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def in_out(sent, take, window=1.0, reach=0.5):
    """[(second, offset in s, r), ...] for windows with voice; offset > 0 = the take's sound is later than the vocal."""
    a, b, w, m = envelope(sent), envelope(take), int(window * 100), int(reach * 100)
    rows = []
    for i in range(0, len(a) - w + 1, w // 2):
        if sum(x > -30 for x in a[i:i + w]) < w * .3 or max(a[i:i + w]) - min(a[i:i + w]) < 3:
            continue                                      # hardly any voice, or an even tone that fits everywhere
        best = max(((pearson(a[i:i + w], b[i + k:i + k + w]), -abs(k), k) for k in range(-m, m + 1)
                    if i + k >= 0 and i + k + w <= len(b)), default=(0.0, 0, 0))
        rows.append((i / 100, best[2] / 100, best[0]))
    return rows


def report_in_out(sent, take):
    if not envelope(take):
        print("PROBLEM: the take has no sound to compare")
        return 2
    rows, found = in_out(sent, take), []
    for t, k, r in rows:
        print(f"  {t:5.1f} s  offset {k:+.2f} s  r {r:.2f}")
    sure = sorted(k for _, k, r in rows if r >= .8)
    weak = [t for t, _, r in rows if r < .8]
    if not rows:
        found.append("no voice in the audio that was sent")
    if sure:
        mid = sure[len(sure) // 2]
        print(f"audio in / audio out: offset {mid:+.2f} s, spread {sure[-1] - sure[0]:.2f} s, {len(sure)} of {len(rows)} windows sure")
        if abs(mid) > .04:
            found.append(f"the take's sound is {abs(mid):.2f} s {'later' if mid > 0 else 'earlier'} than the vocal")
        if sure[-1] - sure[0] > .08:
            found.append(f"the offset moves by {sure[-1] - sure[0]:.2f} s inside the take")
    if len(weak) > len(rows) / 4:
        found.append("the take sounds different from the vocal at " + ", ".join(f"{t:.1f}" for t in weak) + " s - sung anew?")
    a, b = envelope(sent), envelope(take)
    extra = [i for i in range(10, min(len(a), len(b)) - 10) if max(a[i - 10:i + 11]) <= -39 and b[i] > -25]
    if len(extra) > SHORT * 100:
        found.append(f"the model sings where the vocal is silent, from {extra[0] / 100:.1f} s ({len(extra) / 100:.1f} s in all)")
    for x in found:
        print("PROBLEM: " + x)
    if not found:
        print("ok: the take carries the vocal unchanged and in place")
    return 2 if found else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stem")
    ap.add_argument("--from", dest="start", type=float, help="song second the take starts at")
    ap.add_argument("--seconds", type=float, help="length of the take, reserve included")
    ap.add_argument("--out", help="the finished take: compare its sound with <stem> = the vocal that was sent")
    ap.add_argument("--prompt", help="text file with the finished prompt (take seconds)")
    a = ap.parse_args()
    if not Path(a.stem).is_file():
        sys.exit(f"{a.stem} not found")
    if a.out:
        if not Path(a.out).is_file():
            sys.exit(f"{a.out} not found")
        return report_in_out(a.stem, a.out)
    if a.start is None or a.seconds is None:
        ap.error("--from and --seconds are needed (or --out <take>)")
    print("voice: " + (", ".join(f"{x:.2f}-{y:.2f} s" for x, y in voiced(a.stem, a.start, a.seconds)) or "none"))
    if not a.prompt:
        return 0
    text = Path(a.prompt).read_text(encoding="utf-8")
    found = problems(text, a.stem, a.start, a.seconds)
    for x in found:
        print("PROBLEM: " + x)
    print("the times do not fit - correct the prompt or the span before generating" if found else
          f"ok: {len(lines(text, a.seconds))} sung line(s) fit the voice")
    return 2 if found else 0


if __name__ == "__main__":
    sys.exit(main())
