"""film-finish film_sound.py: a cue sheet under a synthetic dialogue film. Checks: the music ducks under the dialogue,
a level point lowers ONE uncut cue slowly (no jump reported), a cue that is cut in hard is reported as a jump, marks
and "end" resolve, the tail of black carries the music on, an existing output is never overwritten."""
import json

from common import Test, audio_samples, expect, need, script, video_frames

SOUND = script("film-finish", "film_sound.py")


def rms(s, sr, t0, t1):
    x = s[int(t0 * sr):int(t1 * sr)]
    return (sum(v * v for v in x) / max(1, len(x))) ** 0.5


def run_sound(ctx):
    need("ffmpeg")
    d = ctx.dir
    # film: 12 s, "dialogue" (a 300 Hz tone) from 4 to 6 s only
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=12", "-f", "lavfi", "-i",
           "aevalsrc=0.3*sin(2*PI*300*t)*between(t\\,4\\,6):s=48000:d=12", "-ac", "2", "-c:v", "libx264", "-pix_fmt",
           "yuv420p", "-c:a", "aac", "-shortest", d / "film.mp4")
    ctx.ff("-f", "lavfi", "-i", "sine=f=1000:r=48000:d=30", "-ac", "2", d / "song.wav")
    cues = {"film": "film.mp4", "out": "film_sound_v1.mp4", "tail": 2, "marks": {"quiet": 8.0},
            "tracks": {"music": {"duck_db": -12}},
            "cues": [{"track": "music", "file": "song.wav", "src": 5.0, "at": 0.5, "to": "end+1.5", "rms_db": -20,
                      "fade_in": 2.5, "fade_out": 2.5, "points": [["quiet", -14, 2.0]]}]}
    (d / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
    log = ctx.uv(SOUND, d / "cues.json").stdout
    out = d / "film_sound_v1.mp4"
    expect("jumps in beds (> 10 dB in 0.5 s): 0" in log, f"a slow ramp must not count as a jump:\n{log}")
    expect(video_frames(out) == 350, f"frames with 2 s tail: {video_frames(out)}")
    s = audio_samples(out)
    free, ducked, low, tail = rms(s, 48000, 3.0, 3.8), 0, rms(s, 48000, 10.5, 11.5), rms(s, 48000, 12.2, 12.8)
    expect(low < free * 0.3, f"level point -14 dB: {free:.0f} -> {low:.0f}")
    expect(tail > 20, f"music should ring on in the tail: {tail:.0f}")
    # ducking: measure the 1 kHz music alone under the dialogue with a band-pass
    ctx.ff("-i", out, "-af", "bandpass=f=1000:w=100", d / "music_only.wav")
    m = audio_samples(d / "music_only.wav")
    free, ducked = rms(m, 48000, 3.0, 3.6), rms(m, 48000, 4.8, 5.6)
    expect(ducked < free * 0.45, f"music should duck under the dialogue: {free:.0f} -> {ducked:.0f}")
    r = ctx.uv(SOUND, d / "cues.json", check=False)
    expect(r.returncode != 0 and "exists" in (r.stdout + r.stderr), "an existing film must not be overwritten")
    # a second piece cut in hard on the same bed -> reported, --strict fails
    cues["cues"].append({"track": "music", "file": "song.wav", "at": 7.0, "to": 7.6, "rms_db": -6, "fade_in": 0.0, "fade_out": 0.0})
    (d / "hard.json").write_text(json.dumps(cues), encoding="utf-8")
    r = ctx.uv(SOUND, d / "hard.json", "--check-only", "--strict", check=False)
    expect(r.returncode == 1 and "0:06." in r.stdout, f"the hard cut should be reported near 0:07:\n{r.stdout}")


TESTS = [Test("film-sound", run_sound,
              about="film_sound.py: cue sheet, ducking under dialogue, level points, jump check, tail, no overwrite")]
