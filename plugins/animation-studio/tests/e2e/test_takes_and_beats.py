"""Tools taken from the film "Let Me Do That for You", on synthetic input:
  main_beats.py   a kick on every beat, louder on 2+4 in the first scene, alike in the second, a drum break and a barely heard
                  passage: hops on the hits, strong / weak as built, none in the break, a drum file that starts late is laid right
  align_words.py  what stops before the model is loaded, and the reduction to letters (no speech, no model here)
  hidden_cuts.py  a jump between two similar pictures is found, a pan is not, --allow silences an ordered jump;
                  take_check.py --one-shot passes it on
  join_takes.py   crash: length kept, wide before, close after; whip: both takes keep their length, only the move is changed;
                  iris: middle follows, black at --shut
  muse.py         lyric lines of the prompt against the measured words"""
import json

from common import Test, expect, need, read_json, script, video_frames, write_json

BEATS = script("song-analysis", "main_beats.py")
ALIGN = script("song-analysis", "align_words.py")
CUTS = script("ai-video", "hidden_cuts.py")
CHECK = script("ai-video", "take_check.py")
JOIN = script("film-finish", "join_takes.py")
MUSE = script("ai-video", "muse.py")

DRUMS = r'''
import sys, wave
import numpy as np
sr, d = 48000, sys.argv[1]
def wav(name, x):
    with wave.open(f"{d}/{name}", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
t = np.arange(int(.18 * sr)) / sr
kick = np.sin(2 * np.pi * 70 * t) * np.exp(-t * 28)
x = np.zeros(40 * sr)
for b in range(78):                       # 120 bpm from 0.5 s: scene 1 up to 10 s, scene 2 up to 20 s, break 20-28 s, then on
    s = .5 + b * .5
    if 20 <= s < 28 or 32 <= s < 34:
        continue
    g = (.8 if b % 2 else .4) if s < 10 else .8
    i = int(s * sr); x[i:i + len(kick)] += g * kick
rng = np.random.default_rng(1)
pad = .02 * np.sin(2 * np.pi * 330 * np.arange(len(x)) / sr) + .002 * rng.normal(size=len(x))
wav("mix.wav", np.roll(x, 0) * .8 + pad)
wav("drums.wav", x[2 * sr + 240:])        # the drum file starts 2.005 s into the film
'''

CLIPS = r'''
import subprocess, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
import _studio; _studio.use()
import media
d, W, H = sys.argv[2], 640, 360
rng = np.random.default_rng(3)
def texture(seed):
    r = np.random.default_rng(seed)
    a = np.kron(r.integers(40, 200, (30, 100)), np.ones((16, 16)))[:H + 60, :W + 800]
    return a.astype(np.uint8)
def clip(name, fs):
    subprocess.run([media.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "24", "-i", "-",
                    "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", f"{d}/{name}"], input=b"".join(np.ascontiguousarray(f).tobytes() for f in fs), check=True)
A, B = texture(1), texture(2)
pan = lambda T, n, k=0: [T[10:10 + H, 2 * (i + k):2 * (i + k) + W] for i in range(n)]
clip("pan.mp4", pan(A, 72))
mixed = (A * .8 + B * .2).astype(np.uint8)
clip("jump.mp4", pan(A, 36) + [f for f in pan(mixed, 36, 90)])
clip("a.mp4", pan(A, 60)); clip("b.mp4", pan(B, 60))
def face(size, x, y, bg):
    f = np.full((H, W), bg, np.uint8); f[y - size // 2:y + size // 2, x - size // 2:x + size // 2] = 220; return f
clip("wide.mp4", [face(40, 300 + i, 120, 60) for i in range(48)])
clip("close.mp4", [face(120, 330, 180, 90) for i in range(48)])
clip("white.mp4", [np.full((H, W), 200, np.uint8)] * 60)
'''


def grey(ctx, path, n, box):
    """Mean brightness of box (w:h:x:y) in frame n."""
    import subprocess

    from common import ffmpeg
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-vf", f"select=eq(n\\,{n}),crop={box},scale=1:1:flags=area,format=gray",
                        "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True)
    expect(len(r.stdout) == 1, f"no frame {n} in {path}")
    return r.stdout[0]


def run_beats(ctx):
    need("ffmpeg")
    d = ctx.dir
    ctx.py(DRUMS, deps_from=[BEATS], name="drums.py", args=[str(d)])
    o = ctx.uv(BEATS, d / "mix.wav", "--drums", d / "drums.wav", "--drums-at", "2", "--bpm", "120", "--first", "0.5", "--cuts", "10,20,28",
               "--still", "36-39", "-o", d / "hops.json").stdout
    expect("+5.0 ms" in o, f"the late drum file must be laid right:\n{o}")
    H = read_json(d / "hops.json")["hops"]
    near = lambda t: next((s for x, s in H if abs(x - t) < .05), None)   # noqa: E731
    expect(near(4.0) == .8 and near(4.5) == .48, f"scene 1: 2+4 strong, 1+3 weak: {H[:8]}")
    expect({near(t) for t in (12.0, 12.5, 13.0)} == {.8}, f"scene 2: all alike: {[h for h in H if 11 < h[0] < 14]}")
    expect(not [h for h in H if 20 <= h[0] < 27.9 or 32 <= h[0] < 33.9 or 36 <= h[0] < 39], f"hops where nothing may hop: {H}")
    expect(all(abs(x * 24 - round(x * 24)) < .01 for x, _ in H), "hops must lie on whole frames")
    r = ctx.uv(BEATS, d / "mix.wav", "--drums", d / "drums.wav", check=False)
    expect(r.returncode and "beat grid" in r.stdout, "without a grid it must stop")

    (d / "marks.txt").write_text("[42]\n...\n", encoding="utf-8")
    r = ctx.uv(ALIGN, d / "mix.wav", "--lyrics", d / "marks.txt", "-o", d / "w.json", check=False)
    expect(r.returncode and "no sung words" in r.stdout and not (d / "w.json").exists(), f"a text without words:\n{r.stdout[-300:]}")
    write_json(d / "sheet.json", {"words": []})
    r = ctx.uv(ALIGN, d / "mix.wav", "--sheet", d / "sheet.json", "-o", d / "sheet.json", check=False)
    expect(r.returncode and "another file" in r.stdout, f"the sheet must not be overwritten:\n{r.stdout[-300:]}")
    ctx.note("forced alignment needs its model and is not run here; both were compared with a real film on 2026-12-28")


def run_joins(ctx):
    need("ffmpeg")
    d = ctx.dir
    ctx.py(CLIPS, deps_from=[JOIN], name="join_clips.py", args=[str(JOIN.parent), str(d)])
    ctx.uv(CUTS, d / "pan.mp4", d / "jump.mp4", "--json", d / "cuts.json", "--sheet", d / "cuts.jpg")
    c = {k.replace("\\", "/").split("/")[-1]: v for k, v in read_json(d / "cuts.json").items()}
    expect(c["pan.mp4"] == [] and [x["frame"] for x in c["jump.mp4"]] == [36] and (d / "cuts.jpg").exists(), f"hidden cuts: {c}")
    expect("no hidden cut" in ctx.uv(CUTS, d / "jump.mp4", "--allow", "1.4-1.6").stdout, "--allow must silence the ordered jump")
    r = ctx.uv(CHECK, d / "jump.mp4", "--one-shot", "--json", d / "check.json", check=False)
    j = next(iter(read_json(d / "check.json").values()))
    expect(j["hidden_cuts"] == [1.5] or j["cuts"] == [1.5], f"take_check.py --one-shot: {j}\n{r.stdout}")

    ctx.uv(JOIN, "crash", d / "wide.mp4", d / "close.mp4", "-o", d / "crash.mp4", "--zoom", "20:27", "--wide-face", "20:320,120,40",
           "--wide-face", "27:327,120,40", "--close-face", "330,180,120", "--sheet", d / "crash.jpg")
    expect(video_frames(d / "crash.mp4") == 48 and (d / "crash.jpg").exists(), "crash: the number of frames must stay")
    before, after = grey(ctx, d / "crash.mp4", 10, "40:40:20:300"), grey(ctx, d / "crash.mp4", 40, "40:40:20:300")
    expect(abs(before - 60) <= 3 and abs(after - 90) <= 3, f"wide before, close after: {before}, {after}")
    big = grey(ctx, d / "crash.mp4", 26, "60:60:300:150")
    expect(big > 150, f"just before the change the face must be large at the place of the close one: {big}")
    r = ctx.uv(JOIN, "crash", d / "close.mp4", d / "wide.mp4", "-o", d / "no.mp4", "--zoom", "20:27", "--wide-face", "20:330,180,120",
               "--close-face", "320,120,40", check=False)
    expect(r.returncode and "not larger" in r.stdout and not (d / "no.mp4").exists(), "takes the wrong way round must stop")

    ctx.uv(JOIN, "whip", d / "a.mp4", d / "b.mp4", "-o", d / "aw.mp4", d / "bw.mp4", "--cut-a", "50", "--cut-b", "9")
    expect(video_frames(d / "aw.mp4") == 60 and video_frames(d / "bw.mp4") == 60, "whip: both takes keep their length")
    for name, new, same, changed in (("a", "aw", 30, 47), ("b", "bw", 40, 12)):
        diff = [abs(grey(ctx, d / f"{name}.mp4", same, b) - grey(ctx, d / f"{new}.mp4", same, b)) for b in ("16:16:100:100", "16:16:400:200")]
        expect(max(diff) <= 4, f"{new}: frames outside the move must stay: {diff}")
        moved = [abs(grey(ctx, d / f"{name}.mp4", changed, b) - grey(ctx, d / f"{new}.mp4", changed, b))
                 for b in ("16:16:100:100", "16:16:400:200", "16:16:300:300", "16:16:500:40")]
        expect(max(moved) > 8, f"{new}: the move is missing: {moved}")
    r = ctx.uv(JOIN, "whip", d / "a.mp4", d / "b.mp4", "-o", d / "x.mp4", d / "y.mp4", "--cut-a", "99", "--cut-b", "9", check=False)
    expect(r.returncode and "outside" in r.stdout, "a cut behind the end must stop")

    ctx.uv(JOIN, "iris", d / "white.mp4", "-o", d / "iris.mp4", "--shut", "2.25", "--seconds", "2", "--at", "0:.25,.5", "--at", "30:.75,.5", "--black", "10")
    expect(video_frames(d / "iris.mp4") == 64, "iris: up to --shut plus --black")
    v = [grey(ctx, d / "iris.mp4", n, b) for n, b in ((2, "20:20:10:10"), (30, "20:20:470:170"), (30, "20:20:150:170"), (58, "640:360:0:0"))]
    expect(v[0] > 190 and v[1] > 190 and v[2] < 25 and v[3] < 20, f"iris: open, on the moved detail, dark beside it, black: {v}")


def run_lines(ctx):
    code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import muse\n"
            "W=[{'word':w,'t':t} for w,t in (('Who',13.8),('switched',14.1),('me',14.5),('on?',14.7),('Where\\'s',18.9))]\n"
            "f=lambda s: muse.line_notes(s, 12.0, W)\n"
            "print(json.dumps([f('1.8-3.0 s, Mara sings: \"Who switched me on?\"'), f('1.5-3.0 s, Mara sings: \"Who switched me on\"'),"
            " f('0.0-1.5 s, Mara sings: \"Who switched me on\"'), f('6.9-8.0 s, Mara sings: \"Wheres\"')]))")
    r = json.loads(ctx.py(code, deps_from=[MUSE], name="lines.py", args=[str(MUSE.parent)]).stdout.strip().splitlines()[-1])
    expect(r[0] == [] and r[3] == [], f"right lines must give no note: {r}")
    expect("starts at 1.80 s" in r[1][0] and 'the vocal has "nothing"' in r[2][0], f"late start / nothing sung: {r}")


TESTS = [Test("main-beats", run_beats, about="song-analysis main_beats.py on built drums; align_words.py without its model"),
         Test("join-takes", run_joins, about="hidden_cuts.py, take_check.py --one-shot, join_takes.py crash / whip / iris"),
         Test("muse-lines", run_lines, about="muse.py: lyric lines of the prompt against the measured words")]
