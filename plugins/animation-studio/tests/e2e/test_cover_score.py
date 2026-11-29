"""A song sung again on the original's melody: song-analysis cover_score.py compares takes with the original line by
line. Synthetic analyses only (no audio, no model): a reference, a take that sits on it, a take that runs ahead from
the second section on, and a take with another number of lines (refused)."""
from common import Test, expect, read_json, script, song_sheet, write_json

SCORE = script("song-analysis", "cover_score.py")
LINES = 8


def project(d, name, shift=lambda i: 0.0, unclear=(), lines=LINES):
    """A project folder with analysis/song_sheet.json + markers.json: 3 words per line, one line every 5 s."""
    words = []
    for i in range(lines):
        t = 2.0 + 5.0 * i + shift(i)
        words += [(f"w{i}_{k}", round(t + 0.5 * k, 3), round(t + 0.5 * k + 0.4, 3), i) for k in range(3)]
    sheet = song_sheet(2.0 + 5.0 * lines + 4, words)
    for w in sheet["words"]:
        if w["word"] in unclear:
            w["source"] = "aligned"
    p = d / name
    (p / "analysis").mkdir(parents=True)
    write_json(p / "analysis" / "song_sheet.json", sheet)
    write_json(p / "analysis" / "markers.json", [{"marker": "Verse 1", "line": 0}, {"marker": "Chorus", "line": 4}])
    return p


def run_cover_score(ctx):
    d = ctx.dir
    ref = project(d, "original")
    good = project(d, "take_good", shift=lambda i: 0.2 if i % 2 else -0.1, unclear=("w1_0", "w6_2"))
    ahead = project(d, "take_ahead", shift=lambda i: 0.0 if i < 4 else -3.0, unclear=("w1_0", "w2_1", "w6_2", "w7_0"))
    out = ctx.uv(SCORE, ref, good, ahead, "--json", d / "all.json").stdout
    g, a = read_json(good / "score.json"), read_json(ahead / "score.json")
    expect(g["line_median_abs"] <= 0.2 and g["lines_over_1s"] == 0 and g["lines_over_2s"] == 0,
           f"a take 0.1-0.2 s around the original must read as on time: {g}")
    expect(a["lines_over_2s"] == 4 and [x[0] for x in a["off"]] == [4, 5, 6, 7] and abs(a["section_max_abs"] - 3.0) < 0.01,
           f"a take 3 s ahead from the chorus on: four lines and the chorus start are off: {a}")
    expect(g["words_recognised"] == 22 and g["words"] == 24 and a["words_recognised"] == 20,
           f"recognised words counted wrongly: {g['words_recognised']}/{g['words']}, {a['words_recognised']}")
    expect("unclear in every take: line 1: w1_0; line 6: w6_2" in out,
           f"the words unclear in both takes are w1_0 and w6_2:\n{out}")
    expect("reference original" in out and "24/24 (100 %)" in out, f"the reference's own word rate is printed first:\n{out}")
    expect(len(read_json(d / "all.json")) == 2, "--json holds one entry per take")
    short = project(d, "take_short", lines=LINES - 1)
    r = ctx.uv(SCORE, ref, short, check=False)
    expect(r.returncode != 0 and "line i must be the translation of line i" in (r.stderr + r.stdout),
           f"a take with another number of lines must be refused:\n{r.stdout}{r.stderr}")
    ctx.note(f"on-time take median {g['line_median_abs']:.2f} s; drifting take {a['lines_over_2s']} lines > 2 s; "
             "words unclear in every take listed; line-count mismatch refused")


TESTS = [Test("song-analysis-cover-score", run_cover_score,
              about="cover on the original's melody: cover_score.py line timing, recognised words, words unclear in every take")]
