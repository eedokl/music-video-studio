"""film-finish quote_slips.py: sourced quotes on themed cards swing in on two ropes and are pulled up again.
Checks on a plain synthetic film: the slip is absent before its start and after its end, stands in its window on
the chosen side (the other side stays clean), moves while it swings in, the sound is kept; the transparent overlay
has an alpha channel; every card style builds (sheet preview); nothing is overwritten."""
import subprocess

from common import Test, expect, ffmpeg, has_audio, need, script, video_frames, write_json

SLIPS = script("film-finish", "quote_slips.py")

CHECK = r'''
import subprocess, sys
import numpy as np
ff, out = sys.argv[1], sys.argv[2]
raw = subprocess.run([ff, "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3).astype(np.float32)
bg = np.float32([20, 32, 60])
chg = lambda i, x0, x1: float((np.abs(f[i, :, x0:x1] - bg).sum(axis=2) > 40).mean())
print("M", "before", chg(12, 0, 640))
print("M", "rest_right", chg(60, 320, 640))
print("M", "rest_left", chg(60, 0, 320))
print("M", "after", chg(84, 0, 640))
print("M", "swing", min(float(np.abs(f[27] - f[30]).mean()), float(np.abs(f[30] - f[33]).mean())))
print("M", "rest_still", float(np.abs(f[62] - f[64]).mean()))
'''


def run_slips(ctx):
    need("ffmpeg")
    bg = ctx.dir / "film.mp4"
    ctx.ff("-f", "lavfi", "-i", "color=c=0x14203c:s=640x360:r=24:d=4", "-f", "lavfi", "-i", "sine=f=330:d=4",
           "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", bg)
    spec = ctx.dir / "slips.json"
    write_json(spec, {"slips": [{"quote": "„Die Lesesucht ist ein thörigter, schädlicher Mißbrauch einer sonst "
                                          "guten Sache …“", "source": "J. G. Hoche, 1794", "start": 1.0, "end": 3.0,
                                 "style": "book", "side": "r", "header": "Von der Lesesucht."}]})
    out = ctx.dir / "film_quotes_v1.mp4"
    ctx.uv(SLIPS, spec, "--over", bg, "-o", out)
    expect(video_frames(out) == 96, f"frames: {video_frames(out)}")
    expect(has_audio(out), "the film's sound must be kept")
    res = ctx.py(CHECK, deps_from=[SLIPS], name="slips_check.py", args=[ffmpeg(), out]).stdout
    m = {w[1]: float(w[2]) for w in (line.split() for line in res.splitlines()) if len(w) == 3 and w[0] == "M"}
    expect(m["before"] < 0.001, f"nothing before the slip's start: {m}")
    expect(m["after"] < 0.001, f"nothing after the slip's end: {m}")
    expect(m["rest_right"] > 0.08, f"the slip stands in the right half: {m}")
    expect(m["rest_left"] < 0.002, f"the left half (where the singer is) stays clean: {m}")
    expect(m["swing"] > 0.5, f"the slip moves while it swings in: {m}")
    ctx.note(f"slip covers {m['rest_right']:.0%} of the right half, left {m['rest_left']:.2%}")

    mov = ctx.dir / "quotes.mov"                    # transparent overlay
    ctx.uv(SLIPS, spec, "-o", mov, "--size", "640x360", "--fps", "24")
    info = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(mov)], capture_output=True, text=True, errors="replace").stderr
    expect("yuva444p" in info or "4444" in info, f"overlay without alpha: {info[-300:]}")
    expect(video_frames(mov) == 84, f"overlay frames: {video_frames(mov)} (slip end 3.0 + 0.5 s at 24 fps)")

    every = ctx.dir / "styles.json"                 # every card style builds
    styles = ["book", "photo", "poster", "display", "newspaper", "slip", "sign"]
    write_json(every, {"slips": [{"quote": "Schrei\nden Regen\nan" if s == "sign" else "„Anything But Calculators“",
                                  "source": "" if s == "sign" else "Washington, April 1986", "start": i * 2.0,
                                  "end": i * 2.0 + 1.8, "style": s, "side": "lr"[i % 2], "header": "TEST",
                                  **({"image": "frame"} if s == "photo" else {})} for i, s in enumerate(styles)]})
    ctx.uv(SLIPS, every, "--sheet", ctx.dir / "sheet.png", "--over", bg)
    expect((ctx.dir / "sheet.png").exists(), "no sheet")

    r = ctx.uv(SLIPS, spec, "--over", bg, "-o", out, check=False)
    expect(r.returncode != 0, "an existing film must not be overwritten")


TESTS = [Test("quote-slips", run_slips, about="quote_slips.py: quote cards on ropes, side, window, alpha overlay, styles")]
