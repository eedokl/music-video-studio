"""film-finish lights_text.py: lettering as a chain of fairy lights over a video.
Synthetic take (ffmpeg colour source + a sine tone): 48 frames 320x180 at 24 fps. A standing title "HI" switches on
at 0.5 s on the left, a mark "7" follows two hand keyframes on the right from 1.0 s. Checks: same frame count, size
and frame rate as the input, the sound packets are copied unchanged, no lit pixel before a switch-on time, light
after it, the picture under the title gets darker, the mark's light sits at its interpolated keyframe position; on a
plain colour: the corner note appears in its corner after its time; a bad spec stops with exit 2; no overwrite."""
from common import Skip, Test, expect, ffmpeg, has_audio, need, script, video_fps, video_frames, write_json

LIGHTS = script("film-finish", "lights_text.py")
W, H, N, FPS = 320, 180, 48, 24
KEYS = {"0": [240, 150], "47": [287, 150]}
SIZE, LIFT = 0.25, 0.6

SPEC = {"seed": 4, "items": [
    {"kind": "title", "at": [0.3, 0.45], "darken": 0.4,
     "lines": [{"words": ["HI"], "on": [0.5], "size": 0.3, "y": -0.2}]},
    {"kind": "marks", "size": SIZE, "lift": LIFT,
     "marks": [{"text": "7", "on": 1.0, "keys": KEYS}]}]}

CHECK = r'''
import subprocess, sys
import numpy as np
ff, take, out = sys.argv[1:4]
W, H = 320, 180
dec = lambda f: np.frombuffer(subprocess.run([ff, "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                             capture_output=True).stdout, np.uint8).reshape(-1, H, W, 3).astype(np.int16)
a, b = dec(take), dec(out)
print("M frames_in", len(a))
print("M frames_out", len(b))
up = (b - a).max(axis=3)                                  # how much brighter than the take
lit = up > 40
print("M before_title", int(up[:12].max()))               # frames 0-11 = before 0.5 s
print("M title_lit", int(lit[18:, :, :180].sum(axis=(1, 2)).min()))
print("M before_mark", int(lit[:24, :, 200:].sum()))      # frames 0-23 = before 1.0 s
print("M mark_lit", int(lit[32:, :, 200:].sum(axis=(1, 2)).min()))
print("M darker", float((a[30, 150:, :180] - b[30, 150:, :180]).mean()))   # under the title, away from the light
print("M untouched", float(np.abs(b[4] - a[4]).mean()))
for i in (32, 40, 47):
    ys, xs = np.nonzero(lit[i, :, 200:])
    wgt = up[i, :, 200:][ys, xs].astype(float)
    print("M", f"mark_x_{i}", float((xs * wgt).sum() / wgt.sum()) + 200)
    print("M", f"mark_y_{i}", float((ys * wgt).sum() / wgt.sum()))
'''

NOTE_CHECK = r'''
import subprocess, sys
import numpy as np
ff, out = sys.argv[1:3]
f = np.frombuffer(subprocess.run([ff, "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True).stdout, np.uint8).reshape(-1, 180, 320, 3).astype(np.int16)
print("M frames", len(f))
bright = f.sum(axis=3) > 500                              # the picture is 12,16,30; snowflakes stay under 400
print("M early", int(bright[:5].sum()))                   # frames 0-4 = before the first word (0.2 s)
print("M note_early", int(bright[:12, 140:, 160:].sum())) # frames 0-11 = before the note (0.5 s)
print("M title", int(bright[10:24].sum()))
print("M corner", int(bright[-1, 140:, 160:].sum()))
print("M elsewhere", int(bright[-1].sum() - bright[-1, 140:, 160:].sum()))
'''


def measures(text):
    return {w[1]: float(w[2]) for w in (line.split() for line in text.splitlines()) if len(w) == 3 and w[0] == "M"}


def packets(ctx, f):
    return ctx.run([ffmpeg(), "-v", "error", "-i", f, "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"]).stdout.strip()


def run_lights(ctx):
    need("ffmpeg")
    take = ctx.dir / "take.mp4"
    ctx.ff("-f", "lavfi", "-i", f"color=c=0x283850:s={W}x{H}:r={FPS}:d=2", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=2",
           "-frames:v", str(N), "-t", "2", "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", "-c:a", "aac", take)
    spec = ctx.dir / "spec.json"
    write_json(spec, SPEC)
    out = ctx.dir / "lights_v1.mp4"
    r = ctx.uv(LIGHTS, take, spec, "--out", out, "--sheet", ctx.dir / "sheet.png", check=False)
    if r.returncode and "no font found" in r.stdout:
        raise Skip("none of the fonts lights_text.py looks for is installed")
    expect(r.returncode == 0, f"lights_text.py exited {r.returncode}:\n{r.stdout[-800:]}")
    expect(video_frames(take) == N, f"the synthetic take has {video_frames(take)} frames")
    expect(video_frames(out) == N, f"frames: {video_frames(out)}, the take has {N}")
    expect(video_fps(out) == video_fps(take) == FPS, f"frame rate: {video_fps(out)}")
    expect(has_audio(out), "the take's sound was dropped")
    expect(packets(ctx, out) == packets(ctx, take), "the sound was not copied unchanged")
    expect((ctx.dir / "sheet.png").exists(), "no contact sheet")
    m = measures(ctx.py(CHECK, deps_from=[LIGHTS], name="lights_check.py", args=[ffmpeg(), take, out]).stdout)
    expect(m["frames_in"] == N and m["frames_out"] == N, f"decoded frames / size: {m}")
    expect(m["before_title"] < 12, f"something lights up before the first word's switch-on time: {m}")
    expect(m["untouched"] < 2.0, f"a frame before the lettering should be the take's own picture: {m}")
    expect(m["title_lit"] > 60, f"the title is not lit after 0.75 s: {m}")
    expect(m["before_mark"] == 0, f"the mark is lit before its time: {m}")
    expect(m["mark_lit"] > 15, f"the mark is not lit: {m}")
    expect(m["darker"] > 15, f"the picture under the title is not darkened: {m}")
    worst = 0.0
    for i in (32, 40, 47):
        x = KEYS["0"][0] + (KEYS["47"][0] - KEYS["0"][0]) * i / 47
        y = KEYS["0"][1] - LIFT * round(SIZE * H)
        d = max(abs(m[f"mark_x_{i}"] - x), abs(m[f"mark_y_{i}"] - y))
        worst = max(worst, d)
        expect(d < 4.0, f"frame {i}: the mark sits at {m[f'mark_x_{i}']:.1f}, {m[f'mark_y_{i}']:.1f}, "
                        f"its keyframes say {x:.1f}, {y:.1f}")
    ctx.note(f"title lit >= {int(m['title_lit'])} px, mark within {worst:.1f} px of its keyframes, "
             f"picture {m['darker']:.0f}/255 darker under the title")

    # a plain colour as the picture, a title that flies through, a note in the corner
    spec2 = ctx.dir / "spec_note.json"
    write_json(spec2, {"items": [
        {"kind": "title", "lines": [{"text": "A B", "on": [0.2, 0.4], "size": 0.3}], "fly": {"start": 0, "end": 1.2},
         "sparks": 20, "snow": 10},
        {"kind": "note", "text": "AI-generated", "corner": "bottom-right", "size": 0.09, "from": 0.5, "fade": 0.3,
         "opacity": 1.0, "color": [255, 255, 255]}]})
    out2 = ctx.dir / "note_v1.mp4"
    ctx.uv(LIGHTS, "color:12,16,30", spec2, "--out", out2, "--size", f"{W}x{H}", "--seconds", "4", "--fps", "24")
    n = measures(ctx.py(NOTE_CHECK, deps_from=[LIGHTS], name="lights_note_check.py", args=[ffmpeg(), out2]).stdout)
    expect(n["frames"] == 96, f"4 s at 24 fps are 96 frames: {n}")
    expect(n["early"] == 0 and n["note_early"] == 0, f"light or note before its switch-on time: {n}")
    expect(n["title"] > 100, f"no title light between 0.4 and 1 s: {n}")
    expect(n["corner"] > 40 and n["elsewhere"] == 0, f"the note belongs in the bottom right corner, the title is gone: {n}")

    bad = ctx.dir / "bad.json"
    write_json(bad, {"items": [{"kind": "title", "lines": [{"words": ["A", "B"], "on": [0.1]}]}]})
    r = ctx.uv(LIGHTS, take, bad, "--out", ctx.dir / "bad.mp4", check=False)
    expect(r.returncode == 2 and "one switch-on time per word" in r.stdout, f"a bad spec must stop with exit 2:\n{r.stdout[-300:]}")
    r = ctx.uv(LIGHTS, take, spec, "--out", out, check=False)
    expect(r.returncode != 0, "an existing output must not be overwritten")


TESTS = [Test("lights-text", run_lights, about="lights_text.py: fairy-light title on word times, marks on keyframes, corner note")]
