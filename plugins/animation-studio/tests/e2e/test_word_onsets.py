"""song-analysis word_onsets.py: four short noise bursts 0.2-0.4 s apart over a low hum (a whispered count on a stem
with bleed) come back within 0.04 s, named by --words; the hum alone is no entry; too few entries stop with exit 2."""
import json

from common import Test, expect, need, script

WORD_ONSETS = script("song-analysis", "word_onsets.py")
AT = [1.00, 1.20, 1.48, 1.80]


def run(ctx):
    need("ffmpeg")
    stem = ctx.dir / "lead.wav"
    gate = "+".join(f"between(t\\,{t}\\,{t + 0.11})" for t in AT)
    # white noise only inside the bursts (the whisper) + a steady 180 Hz hum (bleed, below the high-pass)
    ctx.ff("-f", "lavfi", "-i", "anoisesrc=d=3:c=white:r=24000:a=0.4:seed=5",
           "-f", "lavfi", "-i", "sine=f=180:r=24000:d=3",
           "-filter_complex", f"[0:a]volume='{gate}':eval=frame[n];[1:a]volume=0.2[h];[n][h]amix=inputs=2:normalize=0",
           stem)
    r = ctx.uv(WORD_ONSETS, stem, "--from", "0.5", "--to", "2.5", "--words", "eins zwei drei vier", "--json")
    rows = json.loads(r.stdout[r.stdout.index("["):])
    expect([x.get("word") for x in rows] == ["eins", "zwei", "drei", "vier"], f"four named entries: {rows}")
    off = [round(x["t"] - t, 3) for x, t in zip(rows, AT)]
    expect(all(abs(o) <= 0.04 for o in off), f"each entry within 0.04 s of its burst, got offsets {off}")
    plot = ctx.uv(WORD_ONSETS, stem, "--from", "0.5", "--to", "2.5", "--words", "eins zwei drei vier", "--plot").stdout
    expect(plot.count("<- ") == 4 and "<- drei" in plot, "the plot marks the four entries")
    few = ctx.uv(WORD_ONSETS, stem, "--from", "0.5", "--to", "2.5", "--words", "a b c d e f", check=False)
    expect(few.returncode == 2 and "only 4 entries" in (few.stdout + (few.stderr or "")),
           f"six words for four bursts must stop: {few.stdout}")
    hum = ctx.uv(WORD_ONSETS, stem, "--from", "2.0", "--to", "2.9", "--json")
    expect(json.loads(hum.stdout[hum.stdout.index("["):]) == [], "the hum alone holds no entry")
    ctx.note(f"entries off by {off} s; hum alone: none; six words for four bursts refused")


TESTS = [
    Test("song-analysis-word-onsets", run, about="song-analysis word_onsets.py: entries of four quick noise bursts "
         "(a whispered count) found within 0.04 s and named"),
]
