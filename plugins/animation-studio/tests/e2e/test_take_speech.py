"""voice take_speech.py: a clean "line" of two tone bursts is laid where a "take" has them - later, further apart and
over a quiet room tone. Checked: `measure` finds the take's two pieces, `fit` writes a wav as long as the shot window
with both bursts at the take's times, a piece that would need too much tempo is reported as CLIPPED, and "at" / "cuts"
set the pieces by hand. No speech recognition (plan key "pieces"), no GPU."""
import re

from common import Test, audio_samples, audio_seconds, expect, first_loud, need, read_json, script, write_json

TAKE_SPEECH = script("voice", "take_speech.py")
SR = 48000


def burst(a, b, amp=0.5, f=440):
    return f"if(between(t\\,{a}\\,{b})\\,{amp}\\,0)*sin(2*PI*{f}*t)"


def run_take_speech(ctx):
    need("ffmpeg")
    line, take = ctx.dir / "line.wav", ctx.dir / "take.wav"
    # the line: 0.2-1.0 s and 1.4-2.2 s; the take says it at 1.5-2.3 s and 3.6-4.4 s over a quiet hum
    ctx.ff("-f", "lavfi", "-i", f"aevalsrc={burst(0.2, 1.0)}+{burst(1.4, 2.2)}:s={SR}:d=2.6", line)
    ctx.ff("-f", "lavfi", "-i", f"aevalsrc={burst(1.5, 2.3)}+{burst(3.6, 4.4)}+0.004*sin(2*PI*330*t):s={SR}:d=5", take)

    out = ctx.uv(TAKE_SPEECH, "measure", take, "--pieces", "2").stdout
    got = [(float(a), float(b)) for a, b in re.findall(r"^\s+([\d.]+) -\s+([\d.]+) s", out, re.M)]
    expect(len(got) == 2 and abs(got[0][0] - 1.5) <= 0.05 and abs(got[1][0] - 3.6) <= 0.05,
           f"take_speech.py measure: expected pieces from 1.5 and 3.6 s\n{out}")

    plan = ctx.dir / "plan.json"
    write_json(plan, {"out": "shots", "shots": [
        {"shot": "a", "take": "take.wav", "from": 1.0, "to": 5.0, "line": "line.wav", "pieces": 2},
        {"shot": "b", "take": "take.wav", "from": 1.0, "to": 5.0, "line": "line.wav", "at": [[2.0, 2.4], [3.0, 3.8]],
         "cuts": [1.2]}]})
    out = ctx.uv(TAKE_SPEECH, "fit", plan).stdout
    wav = ctx.dir / "shots" / "a.wav"
    expect(wav.exists() and abs(audio_seconds(wav) - 4.0) <= 0.02, f"shot a is not 4.0 s long\n{out}")
    x = audio_samples(wav, SR)
    t1 = first_loud(x, SR, 3000)
    t2 = first_loud(x, SR, 3000, start=1.6)
    expect(t1 is not None and abs(t1 - 0.5) <= 0.06, f"piece 1 of shot a starts at {t1} s of the shot, the take has it at 0.5 s")
    expect(t2 is not None and abs(t2 - 2.6) <= 0.06, f"piece 2 of shot a starts at {t2} s of the shot, the take has it at 2.6 s")
    expect(first_loud(x, SR, 3000, start=3.6) is None, "shot a: sound after the second piece")
    rep = read_json(ctx.dir / "shots" / "take_speech.json")
    expect([r["clipped"] for r in rep["a"]] == [False, False] and all(abs(r["tempo"] - 1.0) <= 0.03 for r in rep["a"]),
           f"shot a: equal pieces must keep their tempo: {rep['a']}")
    # shot b, by hand: piece 1 has 0.8 s of line for 0.4 s of take -> tempo limit 1.15, CLIPPED and running into nothing
    y = audio_samples(ctx.dir / "shots" / "b.wav", SR)
    t1 = first_loud(y, SR, 3000)
    expect(t1 is not None and abs(t1 - 1.0) <= 0.06, f"shot b: piece 1 starts at {t1} s, 'at' puts it at 1.0 s of the shot")
    expect(rep["b"][0]["clipped"] and abs(rep["b"][0]["tempo"] - 1.15) < 0.001 and not rep["b"][1]["clipped"],
           f"shot b: piece 1 must be clipped at 1.15, piece 2 not: {rep['b']}")
    expect("CLIPPED" in out, "fit did not print CLIPPED for shot b")

    bad = ctx.dir / "bad.json"
    write_json(bad, {"shots": [{"shot": "c", "take": "take.wav", "from": 1.0, "to": 5.0, "line": "line.wav", "pieces": 3}]})
    r = ctx.uv(TAKE_SPEECH, "fit", bad, check=False)
    expect(r.returncode != 0 and "by hand" in (r.stdout + r.stderr), "three pieces asked of a two-piece line must stop with a hint")
    ctx.note("measure 2 pieces at 1.5 / 3.6 s; fit: pieces at the take's times within 0.06 s, clip at 1.15 reported, "
             "'at' and 'cuts' by hand, wrong piece count stops")


TESTS = [Test("voice-take-speech", run_take_speech, about="take_speech.py: a line laid where a take speaks it (sound follows picture)")]
