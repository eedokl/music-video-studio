# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.5.4", "torch==2.6.0", "torchaudio==2.6.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Word times by forced alignment: the KNOWN lyrics are laid onto the lead vocal (torchaudio MMS_FA, CPU, about a minute
for a four-minute song). Nothing is recognised, so no word can be missing or misheard.

When: before paid sung takes, and whenever a line seems to start too early. Whisper and the loudness of the lead stem both
took a choir that leaks into the lead for the singer and set a line 2 s too early; the video model then sang along.

  uv run align_words.py lead.wav --lyrics lyrics_clean.txt -o words.json          one line of text per sung line
  uv run align_words.py lead.wav --sheet analysis/song_sheet.json -o sheet_aligned.json    the same sheet, new word times

words.json: {"lines": [{"line", "t", "e", "words": [{"word", "t", "end", "score"}]}]}
--sheet     words keep all their keys; "t", "end", "frame", "end_frame" are new, "aligned" holds the score, lines follow
score       0..1: how well the sound fits the letters. Lines below --low (0.35) are listed: listen there (a line that is
            not sung, sung differently, or only by the choir)
Only sung text: leave (stage directions) and [section] marks out. Letters are reduced to a-z (ae/oe/ue stay a/o/u sounds,
ß = ss); digits must be written as words. Model cache: TORCH_HOME; the first run downloads about 1.2 GB.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402
from media import decode  # noqa: E402

SR = 16000


def letters(word):
    w = unicodedata.normalize("NFKD", word.lower().replace("ß", "ss").replace("’", "'"))
    return re.sub(r"[^a-z']", "", w).strip("'")


def align(sound, lines, threads=8):
    """lines = [[word, ...], ...] -> the same shape with (start, end, score), None for a word without letters."""
    import torch
    import torchaudio
    torch.set_num_threads(threads)
    bundle = torchaudio.pipelines.MMS_FA
    model, D, aligner = bundle.get_model(), bundle.get_dict(), bundle.get_aligner()
    piece, margin, em = 20 * SR, SR, []
    with torch.inference_mode():
        for i in range(0, len(sound), piece):                     # 20 s pieces with 1 s of sound on both sides
            a, b = max(0, i - margin), min(len(sound), i + piece + margin)
            if min(len(sound), i + piece) - i < SR // 10:
                break
            e = model(torch.from_numpy(sound[a:b].copy())[None])[0][0]
            f = len(e) / (b - a)
            em.append(e[round((i - a) * f):round((min(len(sound), i + piece) - a) * f)])
    em = torch.cat(em)
    per = len(sound) / SR / len(em)
    tokens, where = [], []
    for li, words in enumerate(lines):
        tokens.append([D["*"]])                                   # anything may sound between two lines
        where.append(None)
        for wi, w in enumerate(words):
            t = [D[c] for c in letters(w) if c in D]
            if t:
                tokens.append(t)
                where.append((li, wi))
    tokens.append([D["*"]])
    where.append(None)
    out = [[None] * len(w) for w in lines]
    for p, s in zip(where, aligner(em, tokens)):
        if p:
            n = sum(x.end - x.start for x in s)
            out[p[0]][p[1]] = (s[0].start * per, s[-1].end * per, float(sum(x.score * (x.end - x.start) for x in s) / n))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vocals")
    ap.add_argument("--lyrics")
    ap.add_argument("--sheet")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--low", type=float, default=.35)
    a = ap.parse_args()
    if bool(a.lyrics) == bool(a.sheet):
        ap.error("give either --lyrics or --sheet")
    if a.sheet and Path(a.out).resolve() == Path(a.sheet).resolve():
        ap.error("write to another file than the sheet: the old times are needed for the comparison")
    config.setup_env()
    old = None
    if a.sheet:
        sheet = json.loads(Path(a.sheet).read_text(encoding="utf-8"))
        groups = {}
        for w in sheet["words"]:
            groups.setdefault(w.get("line", 0), []).append(w)
        rows = [groups[k] for k in sorted(groups)]
        texts, old = [[w["word"] for w in r] for r in rows], [r[0]["t"] for r in rows]
    else:
        texts = [x.split() for x in Path(a.lyrics).read_text(encoding="utf-8").splitlines() if letters(x)]
    if not any(letters(w) for r in texts for w in r):
        raise SystemExit("no sung words in the text")
    digits = sorted({w for r in texts for w in r if re.search(r"\d", w)})
    if digits:
        print("WARNING digits cannot be aligned, write them as words: " + ", ".join(digits[:8]), file=sys.stderr)
    times = align(decode(a.vocals, SR), texts)
    if a.sheet:
        fps = sheet.get("fps", 24)
        for r, ts in zip(rows, times):
            for w, x in zip(r, ts):
                if x:
                    w.update({"t": round(x[0], 3), "end": round(x[1], 3), "aligned": round(x[2], 2)})
                    if "frame" in w:
                        w["frame"] = round(x[0] * fps)
                    if "end_frame" in w:
                        w["end_frame"] = round(x[1] * fps)
        for i, line in enumerate(sheet.get("lines", [])):
            r = groups.get(line.get("line", line.get("i", i)))
            if r and "t" in line:
                line["t"] = r[0]["t"]
                for k in ("e", "end"):
                    if k in line:
                        line[k] = r[-1]["end"]
        data = sheet
    else:
        data = {"lines": []}
        for r, ts in zip(texts, times):
            ws = [{"word": w, "t": round(x[0], 3), "end": round(x[1], 3), "score": round(x[2], 2)} for w, x in zip(r, ts) if x]
            if ws:
                data["lines"].append({"line": " ".join(r), "t": ws[0]["t"], "e": ws[-1]["end"], "words": ws})
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    n, low, moved = 0, [], []
    for i, (r, ts) in enumerate(zip(texts, times)):
        ts = [x for x in ts if x]
        n += len(ts)
        if ts and np.mean([x[2] for x in ts]) < a.low:
            low.append(f"  {ts[0][0]:7.2f} s  score {np.mean([x[2] for x in ts]):.2f}  {' '.join(r)}")
        if ts and old and abs(ts[0][0] - old[i]) > .3:
            moved.append(f"  {old[i]:7.2f} -> {ts[0][0]:7.2f} s  {' '.join(r)}")
    print(f"{n} words in {len(texts)} lines -> {a.out}")
    if moved:
        print(f"{len(moved)} line starts moved by more than 0.3 s:\n" + "\n".join(moved))
    if low:
        print(f"{len(low)} lines fit badly, listen there:\n" + "\n".join(low))


if __name__ == "__main__":
    main()
