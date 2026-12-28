"""film-finish fps48.py --film: any film at 48 fps without a project - same length and sound, twice the frames, the hard
cut stays hard, a flash is no cut. RIFE is replaced by a stub that averages neighbours (no GPU)."""
import json

from common import Test, expect, ffprobe, need, script

FPS48 = script("film-finish", "fps48.py")
STUB = r"""
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy as np
from PIL import Image
import fps48                      # puts the shared scripts on the path
import config, gpu_lock
need = config.need
config.need = lambda k: "rife" if k == "rife" else need(k)
gpu_lock.acquire = lambda *a, **k: None


def rife(d_in, d_out):
    d_out.mkdir()
    fr = [np.asarray(Image.open(p).convert("RGB"), np.float32) for p in sorted(d_in.glob("*.png"))]
    out = []
    for i, f in enumerate(fr):
        for g in (f, (f + fr[min(i + 1, len(fr) - 1)]) / 2):
            out.append(d_out / f"{len(out):08d}.png")
            Image.fromarray(g.astype(np.uint8)).save(out[-1])
    return out


fps48.rife = rife
sys.argv = sys.argv[1:]
fps48.main()
"""


def run(ctx):
    need("ffmpeg")
    d = ctx.dir
    # 60 frames test picture, hard cut, 90 frames mandelbrot; a flash (brighter picture) at frames 20-21
    ctx.ff("-f", "lavfi", "-i", "testsrc=s=320x180:r=24:d=2.5,eq=brightness=0.3:enable='between(n,20,21)'", "-f", "lavfi", "-i",
           "mandelbrot=s=320x180:r=24:start_scale=0.5", "-f", "lavfi", "-i", "sine=f=300:d=6.25", "-filter_complex",
           "[0:v]trim=end_frame=60,setsar=1,format=yuv420p[a];[1:v]trim=end_frame=90,setsar=1,format=yuv420p[b];"
           "[a][b]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a", "-c:a", "aac", "-shortest", d / "film.mp4")

    def go(*args):
        return ctx.py(STUB, deps_from=(FPS48,), args=(FPS48.parent, "--film", d / "film.mp4", *args)).stdout
    out = go()
    p = ctx.run([ffprobe(), "-v", "error", "-count_frames", "-show_entries",
                 "stream=codec_type,r_frame_rate,nb_read_frames,duration", "-of", "json", d / "film_48fps.mp4"])
    st = {s["codec_type"]: s for s in json.loads(p.stdout)["streams"]}
    expect(st["video"]["r_frame_rate"] == "48/1" and int(st["video"]["nb_read_frames"]) == 300, f"300 frames at 48: {st}")
    expect(abs(float(st["video"]["duration"]) - 6.25) < 0.05 and "audio" in st, f"same length, sound kept: {st}")
    expect("hard cuts at 2.50 s" in out and "148 in-betweens" in out, f"one cut (the flash is none):\n{out[-300:]}")
    out = go("--cuts", "1.0,2.5", "-o", d / "given.mp4")
    expect("hard cuts at 1.00 s, 2.50 s" in out and (d / "given.mp4").exists(), f"--cuts:\n{out[-300:]}")
    r = ctx.uv(FPS48, "--film", d / "film.mp4", "-o", d / "film.mp4", check=False)
    expect(r.returncode and "must not be the film itself" in r.stdout, f"never over the film:\n{r.stdout[-300:]}")
    ctx.note("150 -> 300 frames, cut at 2.50 s kept hard, flash smoothed, sound copied")


TESTS = [Test("fps48-film", run, about="fps48.py --film: 48 fps for any finished film, hard cuts kept (RIFE stubbed, no GPU)")]
