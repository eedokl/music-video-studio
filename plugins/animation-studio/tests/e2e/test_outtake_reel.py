"""film-finish outtake_reel.py: title card + two outtakes with clapperboard, call, clack, sounds and a caption, from
synthetic clips (one moving with sound, one still without sound). Checks: frame count = card + boards + takes, the
board stands over a still (the picture outside the board does not change while it is up) and the take moves after it,
the clap and the effect land at their computed times, the muted take sound stays muted, out.json timeline, sheet."""
import json

from common import Test, expect, ffmpeg, need, script, video_frames

REEL = script("film-finish", "outtake_reel.py")

# board 1: clack = 0.15 + 0.8 + 0.12 = 1.07 s, board 1.47 s -> 37 frames (1.48 s); board 2 (no call): 0.92 s -> 23
CARD, B1, N1, B2, N2 = 30, 37, 50, 23, 25

CHECK = r'''
import subprocess, sys
import numpy as np
ff, out, card, b1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
raw = subprocess.run([ff, "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640).astype(np.float32)
top = f[:, :60, :]
print("M", "still", np.abs(top[card + 2:card + b1] - top[card + 2]).mean())
print("M", "moving", np.abs(f[card + b1 + 40] - f[card + b1]).mean())
print("M", "board", abs(f[card + 10, 200:330, 120:520].mean() - f[card + b1 + 5, 200:330, 120:520].mean()))
a = np.frombuffer(subprocess.run([ff, "-v", "error", "-i", out, "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                                 capture_output=True).stdout, np.float32)
env = np.array([np.abs(a[i:i + 80]).max() for i in range(0, len(a) - 80, 80)])
loud = lambda t0, t1: env[round(t0 * 100):round(t1 * 100)].max()
tc, tf = 1.2 + 1.07, 1.2 + 1.48 + 1.2
print("M", "clack", loud(tc - 0.03, tc + 0.05))
print("M", "effect", loud(tf - 0.03, tf + 0.1))
print("M", "muted", loud(tf + 0.3, tf + 0.6))
'''


def run_reel(ctx):
    need("ffmpeg")
    d = ctx.dir
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=4", "-f", "lavfi", "-i", "sine=f=220:r=48000:d=4",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", d / "a.mp4")
    ctx.ff("-f", "lavfi", "-i", "color=c=0x3060a0:s=640x360:r=25:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           d / "b.mp4")
    ctx.ff("-f", "lavfi", "-i", "sine=f=600:r=48000:d=0.8", d / "call.wav")       # a 0.8 s "announcement"
    ctx.ff("-f", "lavfi", "-i", "anoisesrc=d=0.1:a=0.9:r=48000", d / "bonk.wav")
    reel = {"fps": 25, "size": [640, 360], "card": "Outtakes", "card_s": 1.2,
            "board": {"production": "Test Film", "director": "Nobody", "camera": "a sheep"},
            "items": [{"file": "a.mp4", "from": 0.5, "to": 2.5, "scene": "14", "take": "3", "call": "call.wav",
                       "take_sound": False, "sounds": [[1.2, "bonk.wav", -2]],
                       "caption": {"at": 0.8, "text": "Mangar is polymorphed."}},
                      {"file": "b.mp4", "from": 0.0, "to": 1.0, "scene": "38", "take": "1", "note": "deleted scene"}]}
    (d / "reel.json").write_text(json.dumps(reel), encoding="utf-8")
    out = d / "reel.mp4"
    log = ctx.uv(REEL, d / "reel.json", out, "--sheet", d / "sheet.png").stdout

    total = CARD + B1 + N1 + B2 + N2
    expect(video_frames(out) == total, f"frames: {video_frames(out)}, expected {total}\n{log}")
    info = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    tl = [p["t"] for p in info["timeline"]]
    expect(tl == [0.0, 1.2, round((CARD + B1 + N1) / 25, 3)], f"timeline: {info['timeline']}")
    expect((d / "sheet.png").exists(), "no sheet")
    expect("board 1.48 s" in log and "board 0.92 s" in log, f"board lengths:\n{log}")

    res = ctx.py(CHECK, deps_from=[REEL], name="outtake_check.py", args=[ffmpeg(), out, CARD, B1]).stdout
    m = {w[1]: float(w[2]) for w in (line.split() for line in res.splitlines()) if len(w) == 3 and w[0] == "M"}
    expect(m["still"] < 1.0, f"the picture should stand still under the board: {m}")
    expect(m["moving"] > 3.0, f"the take should move after the board: {m}")
    expect(m["board"] > 5.0, f"the board should be visible in the middle of the picture: {m}")
    expect(m["clack"] > 0.3, f"no clap at its time: {m}")
    expect(m["effect"] > 0.3, f"no effect at its time: {m}")
    expect(m["muted"] < 0.05, f"take_sound false: the take's sine should be muted: {m}")


TESTS = [Test("outtake-reel", run_reel,
              about="outtake_reel.py: title card, clapperboard over a still, call + clack + sounds, caption, timeline")]
