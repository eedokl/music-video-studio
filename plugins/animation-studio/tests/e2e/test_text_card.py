"""film-finish text_card.py: letters arrive one after the other out of a blur, a streak of light crosses the lettering.
Checks: length and sound track, an empty card at the start, the lettering grows from left to right, the streak
changes the lettering's colour for a moment and leaves it as before, no overwrite."""
from common import Test, expect, ffmpeg, has_audio, need, script, video_frames

CARD = script("film-finish", "text_card.py")

CHECK = r'''
import subprocess, sys
import numpy as np
ff, out = sys.argv[1], sys.argv[2]
raw = subprocess.run([ff, "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3).astype(np.float32)
dark = lambda i, x0, x1: float((f[i, 120:240, x0:x1].sum(axis=2) < 300).mean())
print("M", "empty", dark(2, 0, 640))
print("M", "left_early", dark(16, 0, 320))
print("M", "right_early", dark(16, 320, 640))
print("M", "full", dark(40, 0, 640))
print("M", "shine", float(np.abs(f[55] - f[40]).max()))
print("M", "after", float(np.abs(f[80] - f[40]).mean()))
'''


def run_card(ctx):
    need("ffmpeg")
    out = ctx.dir / "card_v1.mp4"
    ctx.uv(CARD, "To be continued", out, "--size", "640x360", "--seconds", "3.4", "--sheet", ctx.dir / "sheet.png")
    expect(video_frames(out) == 85, f"frames: {video_frames(out)}")
    expect(has_audio(out), "the card needs a (silent) sound track")
    res = ctx.py(CHECK, deps_from=[CARD], name="card_check.py", args=[ffmpeg(), out]).stdout
    m = {w[1]: float(w[2]) for w in (line.split() for line in res.splitlines()) if len(w) == 3 and w[0] == "M"}
    expect(m["empty"] < 0.001, f"the card should start empty: {m}")
    expect(m["left_early"] > 0.004 and m["right_early"] < m["left_early"] * 0.3, f"letters arrive from the left: {m}")
    expect(m["full"] > m["left_early"], f"the full lettering stands: {m}")
    expect(m["shine"] > 60, f"no streak of light at 2.2 s: {m}")
    expect(m["after"] < 1.5, f"after the streak the card is as before: {m}")
    expect((ctx.dir / "sheet.png").exists(), "no sheet")
    r = ctx.uv(CARD, "x", out, check=False)
    expect(r.returncode != 0, "an existing card must not be overwritten")


TESTS = [Test("text-card", run_card, about="text_card.py: letters out of a blur, light streak, silent sound track")]
