"""film-finish release tools on a synthetic film: release_clips.py (9:16 face window and full picture, 1:1 full
picture, lyrics + a card + hook + end line, own sound, no overwrite), thumbnails.py (a plain and a before/after
thumbnail, 1280x720 under 2 MB, overview) and ring_out.py (a chord that stops dead rings out without a bump)."""
import json
import re

from common import FPS, Test, check_video, expect, has_audio, need, script, video_frames

CLIPS = script("film-finish", "release_clips.py")
THUMBS = script("film-finish", "thumbnails.py")
RING = script("film-finish", "ring_out.py")


def size_of(ctx, path):
    from common import ffmpeg
    import subprocess
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace")
    m = re.search(r"(?:Video|Stream).*?(\d{3,5})x(\d{3,5})", r.stderr)
    return (int(m.group(1)), int(m.group(2))) if m else None


def run_release(ctx):
    need("ffmpeg")
    film = ctx.dir / "film.mp4"
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate={FPS}:duration=8", "-f", "lavfi", "-i",
           "sine=frequency=330:sample_rate=48000:duration=8", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest", film)
    card = ctx.dir / "card.png"
    ctx.ff("-f", "lavfi", "-i", "color=c=0x203040:s=600x160", "-frames:v", "1", card)
    spec = {"film": "film.mp4", "title": "Test Film", "out_dir": "out",
            "lyrics": [[1.0, 3.0, "a first sung line"], [3.2, 5.5, "and a second one that is a little longer"]],
            "cards": [{"from": 4.0, "to": 6.5, "image": "card.png"}],
            "clips": {"face": {"from": 1.0, "to": 7.0, "hook": ["A hook line", "*with accent*"]},
                      "full": {"from": 0.5, "to": 4.5, "frame": "full", "end_seconds": 1.0, "hook": ["Full picture"]},
                      "square": {"from": 0, "to": 6, "format": "square", "frame": "full", "hook": ["Square *clip*"]}}}
    (ctx.dir / "release.json").write_text(json.dumps(spec), encoding="utf-8")
    out = ctx.uv(CLIPS, ctx.dir / "release.json", "--sheet", cwd=ctx.dir).stdout
    expect("card.png stands 2.5 s" in out, f"no note for a card too short to read:\n{out}")
    want = {"short_face.mp4": ((1080, 1920), 6.0), "short_full.mp4": ((1080, 1920), 4.0),
            "square_square.mp4": ((1080, 1080), 6.0)}
    for name, (wh, sec) in want.items():
        p = ctx.dir / "out" / name
        expect(p.exists() and not check_video(p), f"{name}: missing or broken")
        expect(size_of(ctx, p) == wh, f"{name}: {size_of(ctx, p)} instead of {wh}")
        expect(abs(video_frames(p) - round(sec * FPS)) <= 1, f"{name}: {video_frames(p)} frames, want {round(sec * FPS)}")
        expect(has_audio(p), f"{name}: no sound")
        expect((ctx.dir / "out" / (p.stem + "_sheet.png")).exists(), f"{name}: no contact sheet")
    ctx.uv(CLIPS, ctx.dir / "release.json", "--only", "full", cwd=ctx.dir)
    expect((ctx.dir / "out" / "short_full_v2.mp4").exists(), "a second run must keep the clip and write _v2")

    thumbs = {"film": "film.mp4", "out_dir": "out",
              "thumbs": {"plain": {"at": 2.0, "text": ["TWO *WORDS*"], "place": "left"},
                         "split": {"at": 1.0, "text": ["*BEFORE*"], "px": 60,
                                   "split": {"at": 6.0, "text": ["AFTER"]}}}}
    (ctx.dir / "thumbs.json").write_text(json.dumps(thumbs), encoding="utf-8")
    ctx.uv(THUMBS, ctx.dir / "thumbs.json", cwd=ctx.dir)
    for n in ("thumb_plain.jpg", "thumb_split.jpg", "thumbs_overview.jpg"):
        p = ctx.dir / "out" / n
        expect(p.exists(), f"{n} missing")
    for n in ("thumb_plain.jpg", "thumb_split.jpg"):
        p = ctx.dir / "out" / n
        expect(size_of(ctx, p) == (1280, 720), f"{n}: {size_of(ctx, p)}")
        expect(p.stat().st_size < 2 * 1024 * 1024, f"{n} is over YouTube's 2 MB")

    song = ctx.dir / "song.wav"     # a held chord that stops dead at 3.0 s
    ctx.ff("-f", "lavfi", "-i", "aevalsrc=0.3*(sin(2*PI*220*t)+sin(2*PI*277*t)+sin(2*PI*330*t))/3*lt(t\\,3):s=48000:d=3",
           "-ac", "2", song)
    ring = ctx.dir / "ring.wav"
    out = ctx.uv(RING, song, ring, "--chord", "1.5", "2.6", "--rt", "3", "--end", "7").stdout
    expect(ring.exists(), "ring_out.py wrote nothing")
    m = re.search(r"ring\.wav: ([\d.]+) s", out)
    expect(m and abs(float(m.group(1)) - 7.0) < 0.01, f"ring_out.py length:\n{out}")
    expect("BUMP" not in out, f"the tail must fall steadily:\n{out}")
    levels = [float(x) for x in re.findall(r"s (-?\d+)", out.split("hand-over:")[1].splitlines()[0])]
    expect(len(levels) >= 3 and levels[-1] < levels[0] - 10, f"the tail does not die away: {levels}")
    r = ctx.uv(RING, song, ring, "--chord", "1.5", "2.6", check=False)
    expect(r.returncode != 0, "an existing output must not be overwritten")
    ctx.note(f"tail {levels[0]:.0f} -> {levels[-1]:.0f} dB")


TESTS = [Test("release", run_release, about="release_clips.py / thumbnails.py / ring_out.py: promo clips, "
              "thumbnails, a song's tail")]
