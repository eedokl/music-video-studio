# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Sound follows picture: lay a spoken line where a video take speaks it.

A video model that is given a spoken line as audio reference (Seedance) speaks it again with its own timing: it
starts later and makes the pauses between the sentences longer. The clean line therefore no longer fits the mouth.
This script measures where the take speaks, cuts the clean line at its own pauses and lays every piece where the take
has it - same start, and by a small tempo change about the same length.

  uv run take_speech.py measure <take.mp4|line.wav> [--pieces N] [--from s --to s]     where is sound? (prints pieces)
  uv run take_speech.py fit plan.json [--only shot ...]                                writes one wav per shot

plan.json (paths relative to the file):
  {"out": "shots", "language": "de", "tempo": [0.9, 1.15],
   "shots": [{"shot": "n04", "take": "takes/04_d1.mp4", "from": 0.8, "to": 6.0, "line": "lines/s02.wav",
              "text": "Seit dem Morgengrauen sitz ich hier! | Ich will den Drachen doch nur erschlagen."},
             {"shot": "n10", "take": "takes/10_d1.mp4", "from": 1.1, "to": 4.0, "line": "lines/s07.wav",
              "at": [[1.38, 2.1]]}]}
  from, to   the window of the take the film shows (take seconds); the wav is exactly that long
  text       the words of the line, "|" where it falls into pieces (at the pauses between sentences). The words are
             found by Whisper (hear.py) in the take's sound and in the line; start and end of every piece are then
             set on the level around those words. This is the normal way: a take's sound has room noise, steps and
             sometimes invented music, so level alone finds too much.
  pieces     without "text": split both sounds at their longest pauses into that many pieces (clean material only)
  at         [[from, to], ...] in take seconds: where the take speaks each piece - when the measurement is wrong
             (a mumbled word, one word alone: Whisper cannot place a lone word reliably)
  cuts       [seconds, ...] in the line: where it is cut into pieces (instead of the measurement)
  tempo      allowed speed change [slowest, fastest]; outside 0.9-1.15 a voice is heard as slowed or sped up. A piece
             that would need more is laid at the right start with the limit and reported as CLIPPED: speak that line
             again, brisker or slower, rather than widening the limit.
Writes <out>/<shot>.wav (44.1 kHz mono, the line's own level) and <out>/take_speech.json with every placement.
Whisper waits for the shared GPU lock; while another job holds the card, set WHISPER_CPU=1 (small model, slower).

Tried on a sketch of 10 spoken shots (16 pieces, Whisper small on the CPU): the starts agreed with the hand-made
cut to about 0.2 s; in a wide walking shot the first sentence came out too short - give "at" there. Most pieces
were CLIPPED: a take rarely speaks a sentence at the line's speed.
Check the result on the picture (ai-video mouth.py curve against the wav's level), on close-ups only; in wide and
two-shots the curve says nothing - look at a strip. Speech recognition's first word of a file often starts at 0.00:
this script measures level, not words.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402
import media  # noqa: E402

SR = 16000
HOP = 160                 # 10 ms


def level(path):
    """Speech-band level per 10 ms of a file's sound."""
    raw = subprocess.run([media.ffmpeg(), "-v", "error", "-i", str(path), "-vn", "-af", "highpass=f=150,lowpass=f=3800",
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    n = len(y) // HOP
    return np.sqrt((y[:n * HOP].reshape(n, HOP).astype(np.float64) ** 2).mean(axis=1)) if n else np.zeros(0)


def chunks(e, t0=0.0, t1=None, floor=0.08, join=0.12, shortest=0.06):
    """Stretches above the floor (a share of the loud level) between t0 and t1 -> [[from, to], ...] in seconds."""
    a, b = int(round(t0 * 100)), len(e) if t1 is None else min(len(e), int(round(t1 * 100)))
    part = e[a:b]
    if len(part) == 0 or part.max() <= 0:
        return []
    on = part > floor * np.percentile(part, 97)
    out, start = [], None
    for i, v in enumerate(list(on) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append([(a + start) / 100, (a + i) / 100])
            start = None
    joined = []
    for c in out:
        if joined and c[0] - joined[-1][1] < join:
            joined[-1][1] = c[1]
        else:
            joined.append(c)
    return [c for c in joined if c[1] - c[0] >= shortest]


def pieces(ch, n):
    """Merge chunks across their shortest pauses until n pieces are left (= split at the n-1 longest pauses)."""
    ch = [list(c) for c in ch]
    while len(ch) > n:
        k = min(range(len(ch) - 1), key=lambda i: ch[i + 1][0] - ch[i][1])
        ch[k:k + 2] = [[ch[k][0], ch[k + 1][1]]]
    return ch


def by_cuts(ch, cuts, end):
    """Pieces of a line from explicit cut times: the speech between two cuts."""
    edges = [0.0] + sorted(cuts) + [end]
    out = []
    for a, b in zip(edges, edges[1:]):
        inside = [c for c in ch if c[1] > a and c[0] < b]
        if not inside:
            raise SystemExit(f"take_speech: no speech between the cuts {a:.2f} and {b:.2f} s")
        out.append([max(a, inside[0][0]), min(b, inside[-1][1])])
    return out


def hear(jobs, language):
    """[(path, text)] -> {path: [{"word", "t", "end"}]}: the script words with Whisper's times (hear.py, as voice.py runs it)."""
    if not jobs:
        return {}
    with tempfile.TemporaryDirectory() as d:
        job = Path(d) / "hear.json"
        job.write_text(json.dumps([{"path": str(p), "text": t, "language": language} for p, t in jobs],
                                  ensure_ascii=False), encoding="utf-8")
        subprocess.run(config.gpu_runner(["faster-whisper", "numpy"]) + [str(Path(__file__).with_name("hear.py")), str(job)],
                       check=True, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        res = json.loads(job.with_suffix(".out.json").read_text(encoding="utf-8"))
    return {p: r["words"] for p, r in res.items()}


def by_words(e, words, counts, reach=0.35, share=0.2, gap=0.25):
    """Pieces from word times. Word stamps are rough - the first word of a file is often stretched back to 0 - so
    only the END of a piece is taken from them: from there the level is followed backwards through the speech (over
    pauses shorter than `gap`) to where it began. It never stops later than the end of the piece's first word (a one-word piece: its start)."""
    spans, i = [], 0
    for n in counts:
        spans.append([words[i]["t"], words[i + n - 1]["end"], min(words[i]["end"], words[i + n - 1]["t"])])
        i += n
    out = []
    for k, (a, b, first_end) in enumerate(spans):
        lo = int(100 * (spans[k - 1][1] if k else 0.0))
        hi = int(100 * min(spans[k + 1][0] if k + 1 < len(spans) else len(e) / 100, b + reach))
        core = e[int(a * 100):max(int(a * 100) + 1, int(b * 100))]
        if len(core) == 0 or hi <= lo:
            out.append([float(a), float(b)])
            continue
        loud = e > share * np.percentile(core, 97)
        on = [j for j in range(lo, min(hi, len(e))) if loud[j]]
        if not on:
            out.append([float(a), float(b)])
            continue
        end = on[-1]
        start = quiet = end
        for j in range(end, lo - 1, -1):
            if loud[j]:
                start = quiet = j
            elif (quiet - j) / 100 >= gap and j / 100 <= first_end:
                break
        out.append([start / 100, (end + 1) / 100])
    return out


def fit_shot(root, out_dir, s, tempo_lim, heard):
    f0, f1 = float(s["from"]), float(s["to"])
    line = root / s["line"]
    le = level(line)
    counts = [len(p.split()) for p in s["text"].split("|")] if s.get("text") else None
    n = len(counts) if counts else int(s.get("pieces", len(s["at"]) if "at" in s else 1))
    if s.get("cuts"):
        lp = by_cuts(chunks(le), s["cuts"], len(le) / 100)
    elif counts:
        lp = by_words(le, heard[str(line)], counts)
        ch = chunks(le)                                  # the line is clean: no piece may end inside a sounding stretch
        for k, p in enumerate(lp):
            nxt = lp[k + 1][0] if k + 1 < len(lp) else len(le) / 100
            for c0, c1 in ch:
                if c0 <= p[1] <= c1 + 0.05:
                    p[1] = min(max(p[1], c1), max(p[1], nxt - 0.02))
    else:
        lp = pieces(chunks(le), n)
    if "at" in s:
        tp = [[float(a), float(b)] for a, b in s["at"]]
    elif counts:
        tp = by_words(level(root / s["take"]), heard[str(root / s["take"])], counts)
    else:
        tp = pieces(chunks(level(root / s["take"]), f0, f1), n)
    if len(lp) != n or len(tp) != n:
        raise SystemExit(f"take_speech: shot {s['shot']}: {n} piece(s) asked, the line has {len(lp)} and the take "
                         f"{len(tp)} - give \"cuts\" (line) or \"at\" (take) by hand; `measure` shows what was found")
    fc, ins, rec = [], [], []
    for i, ((l0, l1), (t0, t1)) in enumerate(zip(lp, tp)):
        want = (l1 - l0) / max(0.05, t1 - t0)
        tempo = min(tempo_lim[1], max(tempo_lim[0], want))
        s0, s1 = max(0.0, l0 - 0.03), l1 + 0.08
        if i + 1 < n:
            s1 = min(s1, (l1 + lp[i + 1][0]) / 2)                     # never into the next piece
        at = max(0.0, t0 - 0.03 - f0)
        fc.append(f"[0]atrim={s0:.3f}:{s1:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.01,"
                  f"afade=t=out:st={max(0.0, s1 - s0 - 0.03):.3f}:d=0.03,atempo={tempo:.3f},"
                  f"adelay={int(round(at * 1000))}:all=1[p{i}]")
        ins.append(f"[p{i}]")
        end = t0 + (l1 - l0) / tempo
        rec.append({"line": [round(l0, 3), round(l1, 3)], "take": [round(t0, 3), round(t1, 3)], "tempo": round(tempo, 3),
                    "clipped": bool(abs(tempo - want) > 0.005), "ends": round(end, 3),
                    "overlaps_next": bool(i + 1 < n and end > tp[i + 1][0]), "outside": bool(end > f1 or t0 < f0)})
    mix = "".join(ins) + (f"amix=inputs={n}:normalize=0," if n > 1 else "anull,") + f"apad=whole_dur={f1 - f0:.3f}[o]"
    dst = out_dir / f"{s['shot']}.wav"
    subprocess.run([media.ffmpeg(), "-y", "-v", "error", "-i", str(line), "-filter_complex", ";".join(fc + [mix]),
                    "-map", "[o]", "-t", f"{f1 - f0:.3f}", "-ar", "44100", "-ac", "1", str(dst)], check=True)
    return rec


def cmd_fit(a):
    plan_file = Path(a.plan).resolve()
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    root = plan_file.parent
    out_dir = root / plan.get("out", "shots")
    out_dir.mkdir(parents=True, exist_ok=True)
    lim = [float(v) for v in plan.get("tempo", [0.9, 1.15])]
    report_file = out_dir / "take_speech.json"
    report = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else {}
    todo = [s for s in plan["shots"] if not a.only or s["shot"] in a.only]
    jobs = {}
    for s in todo:
        if s.get("text"):
            plain = " ".join(s["text"].replace("|", " ").split())
            if not s.get("cuts"):
                jobs[str(root / s["line"])] = plain
            if "at" not in s:
                jobs[str(root / s["take"])] = plain
    heard = hear(list(jobs.items()), plan.get("language"))
    for s in todo:
        rec = fit_shot(root, out_dir, s, lim, heard)
        report[s["shot"]] = rec
        for i, r in enumerate(rec):
            flags = "".join(f"  {k.upper()}" for k in ("clipped", "overlaps_next", "outside") if r[k])
            print(f"{s['shot']} piece {i + 1}: line {r['line'][0]:.2f}-{r['line'][1]:.2f} s -> take "
                  f"{r['take'][0]:.2f}-{r['take'][1]:.2f} s, tempo {r['tempo']:.2f}{flags}")
    report_file.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"-> {out_dir}")


def cmd_measure(a):
    e = level(a.file)
    ch = chunks(e, a.t_from, a.t_to)
    if a.pieces:
        ch = pieces(ch, a.pieces)
    print(f"{Path(a.file).name}: {len(e) / 100:.2f} s, {len(ch)} piece(s) of speech-band sound")
    for i, (c0, c1) in enumerate(ch):
        gap = f"   (pause before: {c0 - ch[i - 1][1]:.2f} s)" if i else ""
        print(f"  {c0:6.2f} - {c1:6.2f} s  {c1 - c0:5.2f} s{gap}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Lay spoken lines where video takes speak them.")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("file")
    m.add_argument("--pieces", type=int)
    m.add_argument("--from", dest="t_from", type=float, default=0.0)
    m.add_argument("--to", dest="t_to", type=float)
    m.set_defaults(fn=cmd_measure)
    f = sub.add_parser("fit")
    f.add_argument("plan")
    f.add_argument("--only", nargs="+")
    f.set_defaults(fn=cmd_fit)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
