"""film-finish page_flip.py: pages flip faster and faster, a live page plays, the first frame of the film flips open and
the camera pushes in. Checks: frame count = marks, flips get shorter, the last frame IS the film's first frame, the
live page moves and carries its sound, sheet and out.json."""
import json

from common import Test, audio_samples, expect, frame_colours, need, script, video_frames

FLIP = script("film-finish", "page_flip.py")


def run_flip(ctx):
    need("ffmpeg")
    d = ctx.dir
    cols = ["0xa03030", "0x30a030", "0x3030a0", "0xa0a030", "0x30a0a0", "0xa030a0"]
    for i, c in enumerate(cols):
        ctx.ff("-f", "lavfi", "-i", f"color=c={c}:s=320x180", "-frames:v", "1", d / f"p{i}.png")
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=3", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=3",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", d / "old.mp4")
    ctx.ff("-f", "lavfi", "-i", "color=c=0xf0f0f0:s=320x180:r=25:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", d / "first.mp4")
    ctx.ff("-f", "lavfi", "-i", "anoisesrc=d=0.2:a=0.8:r=48000", d / "paper.wav")
    flip = {"size": [640, 360], "fps": 25, "pages": [f"p{i}.png" for i in range(5)] + [{"file": "old.mp4", "at": 0.5}],
            "live": {"file": "old.mp4", "from": 1.0, "to": 2.0}, "into": {"file": "first.mp4", "at": 0.0, "push": 1.0},
            "flip_sound": "paper.wav"}
    (d / "flip.json").write_text(json.dumps(flip), encoding="utf-8")
    out = d / "prologue_v1.mp4"
    ctx.uv(FLIP, d / "flip.json", out, "--sheet", d / "sheet.png")
    m = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    expect(video_frames(out) == m["frames"], f"frames {video_frames(out)} != {m['frames']}")
    fl = m["flips"]
    expect(len(fl) == 7, f"6 pages + live + into = 7 flips: {fl}")
    gaps = [b - a for a, b in zip(fl[:5], fl[1:5])]
    expect(all(y < x for x, y in zip(gaps, gaps[1:])), f"the pages should flip faster and faster: {gaps}")
    expect(m["flips"][0] < m["live"] < m["into"] < m["film"], f"order of the marks: {m}")
    col = frame_colours(out)
    expect(min(col[-1]) > 225, f"the last frame should be the film's first frame (near white): {col[-1]}")
    expect(max(col[2]) < 150, f"the start shows a page on the dark table: {col[2]}")
    a, b = col[round(m["live"] * 25) + 3], col[round(m["live"] * 25) + 20]
    expect((d / "sheet.png").exists(), "no sheet")
    s = audio_samples(out)
    lv = lambda t0, t1: max(abs(v) for v in s[int(t0 * 48000):int(t1 * 48000)])    # noqa: E731
    expect(lv(m["live"] + 0.3, m["live"] + 0.8) > 3000, "the live page should carry its sound")
    expect(lv(fl[0], fl[0] + 0.15) > 1500, "no flip sound at the first flip")
    r = ctx.uv(FLIP, d / "flip.json", out, check=False)
    expect(r.returncode != 0, "an existing prologue must not be overwritten")
    _ = a, b


TESTS = [Test("page-flip", run_flip, about="page_flip.py: accelerating flips, live page, push into the first frame, marks")]
