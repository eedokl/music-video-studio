# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Score takes of a song sung again (another language, a cover on the same melody) against the original.

  uv run cover_score.py REFERENCE TAKE [TAKE ...] [--group] [--json out.json]

REFERENCE and every TAKE are analysed song projects (new_project.py + `analyze.py --only 1,2,3`; a project that only
has `analysis/quick.json` is read too and marked "quick" - the quick pass misplaces lines on weak takes, so pick the
take from full analyses). Line i of a take's lyrics must be the translation of line i of the reference's lyrics: the
same number of lines, line starts are compared one to one.

Per take:
  lines   median of |line start - reference line start|, lines more than 1 s / 2 s off (and which)
  parts   the largest difference of a section start (markers.json of the take)
  words   words the transcription recognised / all words - how clearly it is sung. Score the reference too
          (it is printed first): the original of the song measured here reads 93 %, and that is the ceiling
  group   with --group and earshot configured: does a group sing the choruses? Mean over 3 s windows of
          similarity("several women singing together") - similarity("one woman singing alone"), choruses minus
          verses. A sung-solo chorus read -0.003, a group chorus +0.03 to +0.05 (the original: +0.029).
          A relative reading between takes of one song, not a count of voices.
At the end, with two or more takes of the SAME lyrics: the words unclear in every take. Those are the ones to
replace in the text - a word unclear in one take is the take, a word unclear in all of them is the word (or its
place: the first word of a line is swallowed whatever it is).
Writes <take>/score.json. As a module: score(reference_dir, take_dir, group=False).
"""
import argparse
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

GROUP = "a choir, several women singing together in harmony, group vocals"
SOLO = "one woman singing alone, solo female vocal"
WIN, STEP = 3.0, 1.5
HEARD = ("recognized", "recognised")


def load(folder):
    a = Path(folder) / "analysis"
    f = a / "song_sheet.json"
    if not f.exists() and not (a / "quick.json").exists():
        sys.exit(f"{folder}: no analysis/song_sheet.json - run analyze.py on the project first")
    return json.loads((f if f.exists() else a / "quick.json").read_text(encoding="utf-8")), f.exists()


def markers(folder):
    f = Path(folder) / "analysis" / "markers.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def group_minus_solo(audio, lines, marks):
    """[(section, start, end, mean group-solo, windows)] - None when earshot is not configured."""
    ear = config.get("earshot")
    if not ear:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="cover_group_"))
    try:
        spans, names = [], {}
        for i, m in enumerate(marks):
            last = (marks[i + 1]["line"] - 1) if i + 1 < len(marks) else len(lines) - 1
            spans.append((m["marker"], lines[m["line"]]["t"], lines[last]["end"]))
        for k, (_, a, e) in enumerate(spans):
            t = a
            while t + WIN <= e + 0.01:
                f = f"s{k:02d}_{int(t * 100):06d}.wav"
                subprocess.run([config.need("ffmpeg"), "-y", "-v", "error", "-ss", str(t), "-t", str(WIN), "-i",
                                str(audio), "-ac", "1", str(tmp / f)], check=True)
                names.setdefault(k, []).append(f)
                t += STEP
        res = {}
        for key, query in (("g", GROUP), ("s", SOLO)):
            out = tmp / f"{key}.json"
            cmd = [str(ear), "rank", query, str(tmp), "--json", "--out", str(out)]
            if str(ear).lower().endswith((".cmd", ".bat")):
                cmd = ["cmd", "/c", *cmd]
            subprocess.run(cmd, check=True, capture_output=True)
            res[key] = {x["name"]: x["cosine"] for x in json.loads(out.read_text(encoding="utf-8"))["results"]}
        rows = []
        for k, (name, a, e) in enumerate(spans):
            d = [res["g"][f] - res["s"][f] for f in names.get(k, [])]
            rows.append((name, a, e, statistics.mean(d) if d else None, len(d)))
        return rows
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def chorus_minus_verse(rows):
    ch = [r[3] for r in rows if r[3] is not None and "chorus" in r[0].lower() and "pre" not in r[0].lower()]
    ve = [r[3] for r in rows if r[3] is not None and "verse" in r[0].lower()]
    return round(statistics.mean(ch) - statistics.mean(ve), 3) if ch and ve else None


def words_of(sheet):
    words = sheet["words"]
    unclear = {}
    for w in words:
        if w.get("source") not in HEARD:
            unclear.setdefault(str(w["line"]), []).append(w["word"])
    return sum(1 for w in words if w.get("source") in HEARD), len(words), unclear


def score(reference, take, group=False):
    ref, _ = load(reference)
    c, full = load(take)
    take = Path(take)
    if len(c["lines"]) != len(ref["lines"]):
        sys.exit(f"{take.name}: {len(c['lines'])} lyric lines, the reference has {len(ref['lines'])} - "
                 "line i must be the translation of line i")
    d = [c["lines"][i]["t"] - ref["lines"][i]["t"] for i in range(len(ref["lines"]))]
    marks = markers(take)
    heard, total, unclear = words_of(c)
    res = {"take": take.name, "analysis": "full" if full else "quick", "duration": c.get("duration"),
           "line_median_abs": round(statistics.median(abs(x) for x in d), 2),
           "lines_over_1s": sum(1 for x in d if abs(x) > 1), "lines_over_2s": sum(1 for x in d if abs(x) > 2),
           "section_max_abs": round(max((abs(d[m["line"]]) for m in marks), default=0.0), 2),
           "words_recognised": heard, "words": total, "chorus_minus_verse": None,
           "off": [[i, round(x, 1)] for i, x in enumerate(d) if abs(x) > 2], "unclear": unclear}
    if group and marks:
        rows = group_minus_solo(take / "song.wav", c["lines"], marks)
        if rows is None:
            print("--group: earshot is not configured (check_tools.py --set earshot=...) - left out", file=sys.stderr)
        else:
            res["chorus_minus_verse"] = chorus_minus_verse(rows)
    return res


def stubborn(results):
    """Words unclear in every take: {line: [words]} (takes must share their lyrics)."""
    out = {}
    for line in set.intersection(*(set(r["unclear"]) for r in results)) if results else ():
        common = set.intersection(*(set(r["unclear"][line]) for r in results))
        if common:
            out[line] = [w for w in results[0]["unclear"][line] if w in common]
    return dict(sorted(out.items(), key=lambda kv: int(kv[0])))


def main():
    ap = argparse.ArgumentParser(description="Timing, clear words and group chorus of cover takes against the original.")
    ap.add_argument("reference")
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--group", action="store_true", help="group or solo chorus (needs earshot)")
    ap.add_argument("--json", help="write all results to this file")
    a = ap.parse_args()
    ref, full = load(a.reference)
    heard, total, _ = words_of(ref)
    print(f"reference {Path(a.reference).name} ({'full' if full else 'quick'} analysis): {ref.get('duration', 0):.1f} s, "
          f"words {heard}/{total} ({100 * heard / max(total, 1):.0f} %)")
    results = []
    for take in a.takes:
        r = score(a.reference, take, a.group)
        (Path(take) / "score.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        results.append(r)
        g = "" if r["chorus_minus_verse"] is None else f" | chorus-verse {r['chorus_minus_verse']:+.3f}"
        print(f"{r['take']:22s} {r['duration'] or 0:6.1f} s  lines med {r['line_median_abs']:.2f} s, "
              f">1s {r['lines_over_1s']:2d}, >2s {r['lines_over_2s']:2d}, parts max {r['section_max_abs']:.1f} s | "
              f"words {r['words_recognised']}/{r['words']} ({100 * r['words_recognised'] / max(r['words'], 1):.0f} %)"
              f"{g}{'' if r['analysis'] == 'full' else '  [quick]'}")
    if len(results) > 1 and len({r["words"] for r in results}) == 1:
        s = stubborn(results)
        print("unclear in every take: " + ("; ".join(f"line {k}: {' '.join(v)}" for k, v in s.items()) or "nothing"))
    if a.json:
        Path(a.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
