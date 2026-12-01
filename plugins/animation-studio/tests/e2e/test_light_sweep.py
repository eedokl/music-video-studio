"""film-finish light_sweep.py + video-review ref_light.py: a light drawn over a synthetic clip with a cut, then measured
back. Checks: sound copied, frame count kept, the cut found, the drawn path read back within 0.02 picture widths and
at the drawn speed (straight-line fit), song-time keyframes (--at) land where clip-time ones do, the keyframes that
measure writes are accepted by light_sweep.py as they are, and compare prints both sides."""
import json

from common import Test, expect, ffmpeg, need, script

SWEEP = script("film-finish", "light_sweep.py")
MEASURE = script("video-review", "ref_light.py")


def run_light(ctx):
    need("ffmpeg")
    src = ctx.dir / "clip.mp4"
    # two shots (grey, then darker grey) of 2 s each, with sound; the light crosses the first shot right -> left
    ctx.ff("-f", "lavfi", "-i", "color=c=0x909090:s=640x360:r=24:d=2", "-f", "lavfi", "-i",
           "color=c=0x404040:s=640x360:r=24:d=2", "-f", "lavfi", "-i", "sine=f=330:r=48000:d=4",
           "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", src)
    light = {"path": [[0.2, 0.9], [1.8, 0.3]], "hw": 0.03, "edge": 0.01, "gain": 1.0, "flat": 0.3}
    (ctx.dir / "light.json").write_text(json.dumps(light), encoding="utf-8")
    lit = ctx.dir / "lit.mp4"
    out = ctx.uv(SWEEP, src, lit, ctx.dir / "light.json").stdout
    expect("96 frames" in out, f"light_sweep.py should keep 96 frames:\n{out}")
    probe = ctx.run([ffmpeg(), "-hide_banner", "-i", lit], check=False).stdout
    expect("Audio:" in probe, "light_sweep.py dropped the sound")

    meas = ctx.dir / "meas.json"
    ctx.uv(MEASURE, "measure", lit, "--from", "0", "--to", "4", "--out", meas)
    m = json.loads(meas.read_text(encoding="utf-8"))
    expect(any(abs(c - 2.0) < 0.06 for c in m["cuts"]), f"cut at 2.0 s not found: {m['cuts']}")
    for t, x in ((0.5, 0.9 - 0.6 * 0.3 / 1.6), (1.0, 0.6), (1.5, 0.9 - 0.6 * 1.3 / 1.6)):
        q = min(m["frames"], key=lambda f: abs(f["t"] - t))
        expect(q["x"] is not None and abs(q["x"] - x) < 0.02, f"centre at {t} s: measured {q['x']}, drawn {x:.3f}")
    s0 = m["shots"][0]
    expect(abs(s0.get("widths_per_s", 0) + 0.375) < 0.03 and s0["r2"] > 0.99,
           f"speed should be -0.375 widths/s, even: {s0}")
    expect(m["light"] and abs(m["light"]["path"][0][1] - 0.9) < 0.03, f"keyframes: {m['light']}")

    # song-time keyframes: the same light 100 s later in song time, clip starting at song 100.0
    song = dict(light, path=[[100.2, 0.9], [101.8, 0.3]])
    (ctx.dir / "song.json").write_text(json.dumps(song), encoding="utf-8")
    lit2 = ctx.dir / "lit_song.mp4"
    ctx.uv(SWEEP, src, lit2, ctx.dir / "song.json", "--at", "100")
    m2 = ctx.dir / "meas2.json"
    ctx.uv(MEASURE, "measure", lit2, "--from", "0", "--to", "2", "--offset", "-100", "--out", m2)
    q = min(json.loads(m2.read_text(encoding="utf-8"))["frames"], key=lambda f: abs(f["t"] - 101.0))
    expect(abs(q["x"] - 0.6) < 0.02, f"--at / --offset: centre at song 101.0 should be 0.6, got {q}")

    # measure's own output goes straight back into light_sweep.py
    ctx.uv(SWEEP, src, ctx.dir / "relit.mp4", meas)
    cmp = ctx.uv(MEASURE, "compare", "--ref", lit, "--mine", ctx.dir / "relit.mp4", "--from", "0.5", "--to", "1.5",
                 "--step", "0.5").stdout
    expect("widths/s" in cmp and cmp.count("|") >= 6, f"compare output:\n{cmp}")


TESTS = [Test("light-sweep", run_light,
              about="light_sweep.py draws a light over a clip with a cut; ref_light.py measures it back (path, speed, cut)")]
