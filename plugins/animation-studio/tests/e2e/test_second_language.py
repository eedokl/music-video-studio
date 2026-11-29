"""A second language version on a finished film: song-analysis time_lag.py (does the other version run parallel?),
film-finish second_audio.py (one shift / shift + tempo), language_check.py (lines that will not sit on the mouths)
and take_cut.py patch (the film with some frame ranges replaced). Synthetic song: bursts at irregular times, the
"other version" the same song 1.2 % slower with 2 s less at its start - what a newly generated song did to a real film."""
import math
import random
import struct
import wave

from common import Test, expect, expect_film, has_audio, need, read_json, script, song_sheet, video_frames, write_json
from test_take_cut import W, H, bar_frames, take

LAG = script("song-analysis", "time_lag.py")
SECOND = script("film-finish", "second_audio.py")
CHECK = script("film-finish", "language_check.py")
CUT = script("film-finish", "take_cut.py")
SR, SECONDS, SLOW, CUT_START = 22050, 60.0, 0.988, 2.0     # 1.2 %: a 60 s test song needs twice the real drift to leave 0.3 s
SLOPE = 1 / SLOW - 1                                   # lag(t) = SLOPE * t - CUT_START


def song(path):
    """Bass bursts (70 Hz) with a click at irregular times - nothing repeats, so no window can lock a beat off."""
    rnd, t, starts = random.Random(7), 0.4, []
    while t < SECONDS - 0.3:
        starts.append((t, rnd.uniform(0.5, 1.0)))
        t += rnd.uniform(0.23, 0.71)
    n = int(SECONDS * SR)
    y = [0.0] * n
    for t0, amp in starts:
        a = int(t0 * SR)
        for k in range(min(int(0.16 * SR), n - a)):
            x = k / SR
            y[a + k] += amp * (0.6 * math.exp(-22 * x) * math.sin(2 * math.pi * 70 * x)
                               + 0.3 * math.exp(-90 * x) * math.sin(2 * math.pi * 1500 * x))
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 30000)) for v in y))


def run_second_language(ctx):
    need("ffmpeg")
    d = ctx.dir
    ref = d / "ref.wav"
    song(ref)
    ctx.ff("-i", ref, "-af", f"atrim=start=0.8,asetpts=PTS-STARTPTS", d / "stem.wav")
    ctx.ff("-i", ref, "-af", f"asetrate={SR * SLOW:.2f},aresample={SR},atrim=start={CUT_START},asetpts=PTS-STARTPTS", d / "en.wav")

    # --- time_lag: a stem that starts 0.8 s early is steady; the slower version drifts, and by how much
    out = ctx.uv(LAG, ref, d / "stem.wav", "--json", d / "stem.json").stdout
    m = read_json(d / "stem.json")
    expect("steady" in out and abs(m["shift"] + 0.8) < 0.03 and m["shift_error"] < 0.03,
           f"a recording that starts 0.8 s early must read as steady at -0.80 s:\n{out}")
    out = ctx.uv(LAG, ref, d / "en.wav", "--json", d / "en.json").stdout
    m = read_json(d / "en.json")
    expect("DRIFTS" in out, f"a version that runs 1.2 % slower must be reported as drifting:\n{out}")
    expect(abs(m["slope"] - SLOPE) < 0.0012, f"slope {m['slope']:.5f}, expected {SLOPE:.5f}")
    expect(abs(m["delay"] - CUT_START / (1 + SLOPE)) < 0.08 and m["error"] < 0.08,
           f"delay {m['delay']:.3f} (expected {CUT_START / (1 + SLOPE):.3f}), left over {m['error']:.3f}")
    expect(m["shift_error"] > 0.15, f"one shift should leave about 0.3 s at the ends, measured {m['shift_error']:.3f}")

    # --- second_audio: warns about the drift; --tempo auto lays the other version on the film
    proj = d / "proj"
    proj.mkdir()
    write_json(proj / "project.json", {"name": "E2E second language", "language": "de", "fps": 24,
                                       "source": {"path": str(ref), "from": 0.0}})
    ctx.ff("-i", ref, "-ar", "48000", "-ac", "2", proj / "song.wav")
    ctx.ff("-f", "lavfi", "-i", f"color=gray:s=160x90:r=24:d={SECONDS}", "-i", ref, "-c:v", "libx264", "-preset", "ultrafast",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", proj / "film.mp4")
    out = ctx.uv(SECOND, "--project", proj, "--song", d / "en.wav", "--language", "en").stdout
    expect("DRIFTS" in out and "--tempo auto" in out, f"second_audio.py must say that one shift is a compromise:\n{out}")
    out = ctx.uv(SECOND, "--project", proj, "--song", d / "en.wav", "--language", "en", "--tempo", "auto").stdout
    film = proj / "film_en.mp4"
    expect(film.exists() and has_audio(film), "film_en.mp4 missing")
    kept = read_json(proj / "cache" / "audio_en.json")
    expect(abs(kept["speed"] - (1 + SLOPE)) < 0.0012 and abs(kept["offset"] + CUT_START) < 0.1,
           f"kept speed {kept['speed']:.5f} / offset {kept['offset']:.3f}, expected {1 + SLOPE:.5f} / {-CUT_START}")
    ctx.ff("-i", film, "-map", "0:a:1", d / "track2.wav")
    ctx.uv(LAG, ref, d / "track2.wav", "--json", d / "track2.json")
    t2 = read_json(d / "track2.json")
    expect(abs(t2["shift"]) < 0.08 and t2["shift_error"] < 0.08,
           f"track 2 should lie on the film's song: shift {t2['shift']:+.3f} s, range {t2['shift_error']:.3f} s")
    out = ctx.uv(SECOND, "--project", proj, "--song", d / "en.wav", "--language", "en", "--tempo", "auto", "--offset", "1",
                 check=False)
    expect(out.returncode != 0, "--tempo auto together with --offset must be refused")

    # --- language_check: the same words; one line sung later, one pick-up held early, one last note that ends early
    def line(i, t, words, shift=0.0, first_from=None, last_to=None):
        out = [(w, t + 0.5 * k + shift, t + 0.5 * k + 0.4 + shift, i) for k, w in enumerate(words)]
        if first_from is not None:
            out[0] = (out[0][0], first_from, out[0][2], i)
        if last_to is not None:
            out[-1] = (out[-1][0], out[-1][1], last_to, i)
        return out

    first = (line(0, 5.0, "eins zwei drei vier".split()) + line(1, 10.0, "fünf sechs sieben acht".split())
             + line(2, 15.0, "neun zehn elf zwölf".split()) + line(3, 20.0, "eins zwei drei vier".split(), last_to=22.6))
    write_json(proj / "analysis" / "song_sheet.json", song_sheet(SECONDS, first))
    f = lambda t: round(t * kept["speed"] + kept["offset"], 3)          # project seconds -> other-version seconds
    other = (line(0, 5.0, "one two three four".split()) + line(1, 10.0, "five six seven eight".split(), shift=0.6)
             + line(2, 15.0, "nine ten eleven twelve".split(), first_from=14.2) + line(3, 20.0, "one two three four".split()))
    write_json(d / "other_sheet.json", song_sheet(SECONDS, [(w, f(t0), f(t1), i) for w, t0, t1, i in other]))
    out = ctx.uv(CHECK, "--project", proj, "--other", d / "other_sheet.json", "--language", "en", "--json", d / "lines.json").stdout
    rows = read_json(d / "lines.json")
    expect(not rows[0]["why"], f"line 0 is the same in both versions, reported: {rows[0]['why']}")
    expect(any("later (the mouth sings first)" in w for w in rows[1]["why"]) and rows[1]["clear"],
           f"line 1 is sung 0.6 s later: {rows[1]}")
    expect(any("first word held" in w for w in rows[2]["why"]) and not any("sung" in w for w in rows[2]["why"]),
           f"line 2 has a pick-up held 0.8 s early and sits otherwise: {rows[2]['why']}")
    expect(any("ends" in w and "mouth stays open" in w for w in rows[3]["why"]), f"line 3's last note ends 0.7 s early: {rows[3]['why']}")
    expect("to look at: 1 clear, 2 slight" in out, f"three of four lines differ:\n{out}")

    # --- take_cut.py patch: the finished film with two ranges replaced, a longer ending and its own sound
    take(ctx, d / "film.mp4", 96, sound=440)
    take(ctx, d / "mid.mp4", 40, reverse=True)
    take(ctx, d / "end.mp4", 30, reverse=True)
    write_json(d / "patch.json", {"fps": 24, "frames": 116, "sound": "ref.wav",
                                  "parts": [{"file": "end.mp4", "first": 96}, {"file": "mid.mp4", "first": 40, "from": 45, "to": 60}]})
    out = ctx.uv(CUT, "patch", d / "film.mp4", d / "patch.json", "-o", d / "film_en.mp4").stdout
    expect("116 of 116 frames ok" in out, f"take_cut.py patch did not confirm the frame count:\n{out}")
    expect_film(ctx, d / "film_en.mp4", 116)
    pos, fwd, rev = bar_frames(d / "film_en.mp4"), bar_frames(d / "film.mp4"), bar_frames(d / "mid.mp4")
    for k, want in ((0, fwd[0]), (44, fwd[44]), (45, rev[5]), (59, rev[19]), (60, fwd[60]), (95, fwd[95]), (96, rev[0]), (115, rev[19])):
        expect(abs(pos[k] - want) < 0.6, f"patched film frame {k} shows bar position {pos[k]:.1f}, expected {want:.1f}")
    write_json(d / "bad.json", {"parts": [{"file": "mid.mp4", "first": 40}, {"file": "end.mp4", "first": 60}]})
    r = ctx.uv(CUT, "patch", d / "film.mp4", d / "bad.json", check=False)
    expect(r.returncode == 2 and "overlap" in r.stdout, f"overlapping parts must be refused:\n{r.stdout}")
    expect(video_frames(d / "film.mp4") == 96, "the film itself must stay untouched")
    ctx.note(f"drift {m['slope'] * 100:.2f} % found (true {SLOPE * 100:.2f} %), one shift leaves {m['shift_error']:.2f} s, "
             f"with tempo track 2 lies within {t2['shift_error']:.2f} s; 3 of 4 lines flagged; patch 116 frames exact")


TESTS = [Test("film-finish-second-language", run_second_language,
              about="second language on a finished film: time_lag.py drift, second_audio.py --tempo, language_check.py, take_cut.py patch")]
