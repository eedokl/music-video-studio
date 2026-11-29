# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Second language on the first language's picture: which lines will not sit on the mouths?

  uv run language_check.py --project . --other other_project [--language en] [--speed 1.0057 --offset -2.55]
                           [--limit 0.3] [--json out.json]

The film's mouths follow the FIRST version's words. After second_audio.py has laid the other version on the film
(one shift, or shift + tempo), the two voices are on the same beat - but not on the same words:
  - a line the other singer starts later or earlier (a whole half verse came 0.5-0.9 s late on the film this was
    learned on: the mouths sang before the voice),
  - a pick-up that is held long (the chorus's first word 0.8 s before the mouth opens),
  - a last note that is shorter (the mouth stays open with no voice),
  - a pause where the first version holds a word (a mouth movement with nothing to hear),
  - spoken parts: an announcement sits freely on the music, seconds off.
None of these shows in an onset measurement of the mix. This script compares the word times of both versions in film
seconds, line by line, and lists the lines to look at - before anything is re-cut or rendered.

--project   the film's song project (analysis/song_sheet.json = the words the mouths follow)
--other     the other version analysed as its own song project (new_project.py + analyze.py), or its song_sheet.json.
            Both lyrics must have the same lines in the same order (a translation written line by line).
--speed, --offset   other-version seconds = project seconds * speed + offset. Default: cache/audio_<language>.json
            written by second_audio.py.
--limit     a line is reported when it is sung this much later or earlier as a whole (default 0.35 s); single
            events (a held first word, a last note that ends early, a pause) need 1.7 times as much
"As a whole" = the median of the differences at five places along the line (first word, quarter, middle, three
quarters, last word). A line's first word alone says little: pick-up words ("and", "I") wander by half a second in
both versions while everything after them agrees.
The list comes in two parts: CLEAR (1.4 times the limit and more) and slight. On the real film (57 lines): 13 clear -
the spoken intro and outro (2-4 s), a half verse sung 0.6-0.8 s later, last notes that end early - and 13 slight.
Of the three places the viewer named, one was clear, one slight, and one was missed: there the FIRST version's own
word times were wrong (a chorus Whisper had placed badly). So: a clean song sheet of the first version first
(song-analysis fix_timing / refine_timing), and what this list does not name is not thereby in sync.
Word times of sung lines are good to about 0.15 s, on held notes worse: read the list as "look here", then look
(a frame strip of the shot, the take's own lip times from voice take_speech.py measure).
"""
import argparse
import json
import sys
from pathlib import Path

import _studio  # noqa: E402
_studio.use("song-analysis")
from song_project import Project  # noqa: E402


def sheet_of(path):
    p = Path(path)
    f = p if p.is_file() else p / "analysis" / "song_sheet.json"
    if not f.exists():
        raise SystemExit(f"{f} missing - analyse the other version as a song project first (song-analysis analyze.py)")
    return json.loads(f.read_text(encoding="utf-8"))


def lines_of(sheet, to_film=lambda t: t):
    """Per lyric line: start, end, first word's length, the longest pause between two words and where it is."""
    words = {}
    for w in sheet.get("words", []):
        if "line" in w:
            words.setdefault(w["line"], []).append(w)
    out = []
    for i, line in enumerate(sheet["lines"]):
        ws = sorted(words.get(i, []), key=lambda w: w["t"])
        t, e = (ws[0]["t"], ws[-1].get("end", ws[-1]["t"])) if ws else (line["t"], line.get("end", line["t"]))
        gap, at = 0.0, None
        for a, b in zip(ws, ws[1:]):
            g = b["t"] - a.get("end", a["t"])
            if g > gap:
                gap, at = g, a.get("word", "")
        first = ws[0].get("end", ws[0]["t"]) - ws[0]["t"] if ws else 0.0
        out.append({"text": line.get("text", ""), "t": to_film(t), "end": to_film(e), "first": first, "gap": gap,
                    "gap_after": at, "words": len(ws), "on": [to_film(w["t"]) for w in ws]})
    return out


def at_share(on, share):
    """The onset time at a share (0..1) of the way through a line's words, between two words by interpolation."""
    x = share * (len(on) - 1)
    i = min(int(x), len(on) - 2) if len(on) > 1 else 0
    return on[i] + (x - i) * (on[i + 1] - on[i]) if len(on) > 1 else on[0]


def as_a_whole(a, b):
    """How much later (+) the other version sings a line: the median difference at five places along it."""
    d = sorted(at_share(b, k) - at_share(a, k) for k in (0.0, 0.25, 0.5, 0.75, 1.0))
    return d[2]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--other", required=True, help="the other version's song project folder or song_sheet.json")
    ap.add_argument("--language", help="read speed and offset from cache/audio_<language>.json")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--offset", type=float)
    ap.add_argument("--limit", type=float, default=0.35)
    ap.add_argument("--json")
    a = ap.parse_args()
    P = Project(a.project)
    speed, offset = a.speed, a.offset
    if offset is None:
        found = sorted(P.cache.glob(f"audio_{a.language or '*'}.json"))
        if len(found) != 1:
            raise SystemExit("give --offset (and --speed), or --language of a second_audio.py run"
                             + (f" - found {[f.name for f in found]}" if found else ""))
        m = json.loads(found[0].read_text(encoding="utf-8"))
        speed, offset = (m["speed"] if speed is None else speed), m["offset"]
    speed = speed or 1.0
    first = lines_of(P.sheet())
    other = lines_of(sheet_of(a.other), lambda t: (t - offset) / speed)
    if len(first) != len(other):
        print(f"WARNING: {len(first)} lines here, {len(other)} in the other version - compared in order as far as they go; "
              "write the translation line by line", file=sys.stderr)
    rows, lim, single = [], a.limit, a.limit * 1.7
    for i, (x, y) in enumerate(zip(first, other)):
        why = []
        d0, d1 = y["t"] - x["t"], y["end"] - x["end"]
        if len(x["on"]) >= 2 and len(y["on"]) >= 2:
            whole = as_a_whole(x["on"], y["on"])
            if abs(whole) > lim:
                why.append(f"sung {abs(whole):.2f} s {'later (the mouth sings first)' if whole > 0 else 'earlier (the voice comes first)'}")
            else:                                  # the line sits: single events inside it
                df = y["first"] / speed - x["first"]
                if d0 < -single and df > single:
                    why.append(f"first word held {df:.2f} s longer and starting {-d0:.2f} s early (the voice before the mouth)")
                if d1 < -single:
                    why.append(f"ends {-d1:.2f} s earlier (the mouth stays open)")
                dg = y["gap"] / speed - x["gap"]
                if dg > single:
                    why.append(f"a pause of {y['gap'] / speed:.2f} s after \"{y['gap_after']}\" that the picture does not have")
                elif dg < -single:
                    why.append(f"no pause where the picture pauses {x['gap']:.2f} s after \"{x['gap_after']}\"")
        else:
            whole = d0
            if abs(d0) > lim:
                why.append(f"starts {abs(d0):.2f} s {'later' if d0 > 0 else 'earlier'} (too few words placed to say more)")
        size = max([abs(whole) / lim] + ([max(abs(d0), abs(d1)) / single] if why and abs(whole) <= lim else []))
        rows.append({"line": i, "film": round(x["t"], 2), "whole": round(whole, 2), "start": round(d0, 2), "end": round(d1, 2),
                     "clear": bool(why) and size >= 1.4, "why": why, "first": x["text"], "other": y["text"]})
    bad = [r for r in rows if r["why"]]
    clear = [r for r in bad if r["clear"]]
    print(f"{len(rows)} lines, other version = project seconds * {speed:.5f} {offset:+.3f} s; to look at: {len(clear)} clear, "
          f"{len(bad) - len(clear)} slight (limit {lim} s)")
    for title, group in (("CLEAR", clear), ("slight", [r for r in bad if not r["clear"]])):
        if group:
            print(f"{title}:")
        for r in group:
            print(f"  {int(r['film'] // 60)}:{r['film'] % 60:04.1f}  line {r['line']:2d}  {'; '.join(r['why'])}")
            print(f"          {r['other'][:70]}  |  {r['first'][:50]}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
