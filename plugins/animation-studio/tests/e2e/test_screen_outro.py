"""film-finish screen_outro.py: the camera pushes into a monitor of the running shot, a line is typed with key clicks.
Checks on a synthetic shot with a bright moving quad (tracked per frame): the shot before the push is unchanged,
after the arrival the screen fills the frame, the text grows while it is typed, the tube ends black; the wav has
the length of the video and a click at every printed key time with silence just before it; no overwrite."""
import re

from common import Test, expect, ffmpeg, need, script, video_frames, write_json

OUTRO = script("film-finish", "screen_outro.py")

MAKE = r'''
import subprocess, sys
import numpy as np
ff, out = sys.argv[1], sys.argv[2]
p = subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "24", "-i", "-",
                      "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
for n in range(72):
    f = np.zeros((360, 640, 3), np.uint8); f[:] = (150, 60, 60)
    x = 250 + n // 2
    f[130:230, x:x + 140] = 245
    p.stdin.write(f.tobytes())
p.stdin.close(); p.wait()
'''

CHECK = r'''
import subprocess, sys, wave
import numpy as np
ff, out, wav, arrive, keys = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), [float(x) for x in sys.argv[5].split(",")]
raw = subprocess.run([ff, "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3).astype(np.float32)
red = lambda i: float(((f[i, ..., 0] > 110) & (f[i, ..., 1] < 100)).mean())
lit = lambda i: float((f[i, ..., 1] > 120).mean())
A = round(arrive * 24)
print("M", "red_start", red(5))
print("M", "red_screen", red(A + 4))
print("M", "dark_screen", float((f[A + 4].mean(axis=2) < 60).mean()))
print("M", "lit_0", lit(A + 4))
print("M", "lit_1", lit(round((arrive + keys[len(keys) // 2]) * 24) + 1))
print("M", "lit_2", lit(round((arrive + keys[-1]) * 24) + 3))
print("M", "last", float(f[-1].mean()))
print("M", "frames", len(f))
w = wave.open(wav)
sr, n = w.getframerate(), w.getnframes()
a = np.frombuffer(w.readframes(n), np.int16).reshape(-1, 2).astype(np.float32).mean(axis=1)
print("M", "wav_s", n / sr)
keys = [arrive + k for k in keys]                     # wav time 0 = the first frame
pk = [np.abs(a[int(k * sr):int((k + 0.02) * sr)]).max() for k in keys]
pre = [np.abs(a[int((k - 0.010) * sr):int((k - 0.001) * sr)]).max() for k in keys]
print("M", "click_min", float(min(pk)))
print("M", "pre_max", float(max(pre)))
print("M", "silent_before", float(np.abs(a[:int((keys[0] - 0.01) * sr)]).max()))
'''


def run_outro(ctx):
    need("ffmpeg")
    shot = ctx.dir / "shot.mp4"
    ctx.py(MAKE, deps_from=[OUTRO], name="outro_make.py", args=[ffmpeg(), shot])
    quads = ctx.dir / "monitor.json"
    write_json(quads, {"quads": [[[250 + n // 2, 130], [390 + n // 2, 130], [390 + n // 2, 230], [250 + n // 2, 230]]
                                 for n in range(72)]})
    out = ctx.dir / "outro_v1.mp4"
    r = ctx.uv(OUTRO, shot, "-o", out, "--quads", quads, "--push", "1.0", "--text", "MADE WITH AI",
               "--type", "hello rain", "--answer", "it falls anyway.", "--sheet", ctx.dir / "sheet.png")
    tail = int(re.search(r"\+ (\d+) frames on the screen", r.stdout).group(1))
    arrive = float(re.search(r"arrival ([\d.]+) s", r.stdout).group(1))
    keys = [float(x) - arrive for x in re.search(r"^keys (.+)$", r.stdout, re.M).group(1).split()]
    expect(len(keys) == len("hello rain"), f"one key time per letter: {keys}")
    n = video_frames(out)
    expect(n == 72 + tail, f"frames {n}, expected the shot (72) + the screen ({tail})")
    wav = ctx.dir / "outro_v1.wav"
    expect(wav.exists(), "no wav of the key clicks")
    res = ctx.py(CHECK, deps_from=[OUTRO], name="outro_check.py",
                 args=[ffmpeg(), out, wav, arrive, ",".join(f"{k:.4f}" for k in keys)]).stdout
    m = {w[1]: float(w[2]) for w in (line.split() for line in res.splitlines()) if len(w) == 3 and w[0] == "M"}
    expect(m["red_start"] > 0.5, f"the shot runs unchanged before the push: {m}")
    expect(m["red_screen"] < 0.005 and m["dark_screen"] > 0.7, f"after the arrival the screen fills the frame: {m}")
    expect(m["lit_0"] > 0.002, f"the still line stands on the screen: {m}")
    expect(m["lit_0"] < m["lit_1"] < m["lit_2"], f"the typed text grows: {m}")
    expect(m["last"] < 3, f"the tube ends black: {m}")
    expect(abs(m["wav_s"] - n / 24) < 0.05, f"wav {m['wav_s']:.2f} s vs video {n / 24:.2f} s: {m}")
    expect(m["click_min"] > 1500 and m["pre_max"] < 300, f"a click at every key time, silence just before: {m}")
    expect(m["silent_before"] < 50, f"no sound before the first key: {m}")
    expect((ctx.dir / "sheet.png").exists(), "no sheet")
    ctx.note(f"{len(keys)} clicks (min peak {m['click_min']:.0f}), text {m['lit_0']:.3f} -> {m['lit_2']:.3f}")

    r = ctx.uv(OUTRO, shot, "-o", out, "--quad", "250,130", "390,130", "390,230", "250,230", check=False)
    expect(r.returncode != 0, "an existing outro must not be overwritten")
    out2 = ctx.dir / "outro_fixed.mp4"                  # a fixed quad, no typing, sound muxed
    ctx.uv(OUTRO, shot, "-o", out2, "--quad", "250,130", "390,130", "390,230", "250,230", "--push", "0.5",
           "--text", "THE END", "--no-rain", "--mux")
    expect(out2.exists() and (ctx.dir / "outro_fixed.wav").exists(), "fixed-quad outro missing")


TESTS = [Test("screen-outro", run_outro, about="screen_outro.py: push into a tracked monitor, typing, clicks wav, CRT off")]
