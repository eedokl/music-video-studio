# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Are the steps from frame to frame even? Check any take, and speed one up without making it stutter.

A camera move shows every uneven step: a frame that is missing (the picture jumps twice as far once) or a frame that
stands twice. Both come from hosted models and from our own cut:
  - a Seedance 2.5 flight at 480p came with single larger steps (about once a second, later every 4-5 frames),
  - speeding a take up with `setpts=PTS/1.3,fps=24` drops about every fourth frame: every third step is doubled.
    That was done to the opening flight of a finished film and was seen by the user as stutter (2026-12).

  uv run step_check.py <take.mp4> [...] [--json]
      -> per take: steps measured, skipped frames, doubled frames, cuts, verdict. Exit code 2 when a take is uneven.
  uv run step_check.py <take.mp4> --speed 1.3 [--fps 24] [--out <dir>] [--no-fill] [--redo]
      -> <out>/<name>_x1.30.mp4: an in-between frame from RIFE at every skipped step, then RIFE resamples the whole
         take to round(frames / speed) pictures - even steps at the new speed. --speed 1 only evens the take out
         (sound copied; at any other speed the sound is left out, it would no longer fit).

Never speed a take up by dropping frames, and never slow one down. A take with a fixed pattern has its own tool:
`even_steps.py` (Wan 3.0, double step after every fifth frame), `drop_doubles.py` (25 fps with doubled frames) - a take
with doubled frames is reported here and not converted.

How a step is judged: the mean grey difference of two neighbouring frames (160x90) against the median of its six
neighbours. 1.35-2.6 x is a skipped frame, more is a cut or a larger jump (left alone), <= 0.25 x a doubled frame; steps without motion
say nothing; a take counts as uneven above 4 % skipped steps. Measured on one film (2026-12): the Seedance flight 29
skips in 216 steps, its `fps=24` speed-up to 1.3 x 42 in 166, the same speed-up with ffmpeg's minterpolate 8 (and it
bent a railing that passed quickly), with --speed 1.3 here 2 in 166; three local H3 takes with people 1-4 (<= 2 %).
RIFE smears thin things that cross the picture very fast (the same railing, two or three frames): look at those frames.
RIFE runs under the GPU lock (config `rife`, optional `rife_model`), like even_steps.py.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
from media import ffmpeg, has_audio  # noqa: E402
from even_steps import differences, rife  # noqa: E402

SKIP, CUT, DOUBLE, SPAN = 1.35, 2.6, 0.25, 3
MOTION = 0.3            # a step below this grey difference is no motion
UNEVEN = 0.04           # more than this share of the moving steps skipped -> uneven (people moving give 1-2 %)


def judge(d):
    """-> dict: per-step ratio to its neighbours and the frames after which a frame is missing / doubled / cut."""
    n = len(d)
    ratio = np.ones(n)
    for k in range(n):
        near = np.concatenate([d[max(0, k - SPAN):k], d[k + 1:k + 1 + SPAN]])
        if len(near) >= 3 and np.median(near) > MOTION / 2:
            ratio[k] = d[k] / np.median(near)
    moving = d > MOTION
    cuts = [int(k) for k in np.flatnonzero((ratio >= CUT) & moving)]
    skips = [int(k) for k in np.flatnonzero((ratio >= SKIP) & (ratio < CUT) & moving)]
    doubles = [int(k) for k in np.flatnonzero(ratio <= DOUBLE)]
    steps = int(moving.sum())
    share = len(skips) / steps if steps else 0.0
    if steps < 6:
        verdict = "too little motion to tell"
    elif doubles and len(doubles) >= max(2, 0.02 * n):
        verdict = "DOUBLED frames"
    elif share > UNEVEN and len(skips) >= 3:
        verdict = "UNEVEN: frames skipped"
    else:
        verdict = "even"
    return {"steps": n, "moving": steps, "skips": skips, "doubles": doubles, "cuts": cuts, "share": round(share, 3),
            "verdict": verdict}


def convert(src, dst, skips, speed, fps):
    """-> (frames in, frames after filling, frames out)."""
    import gpu_lock
    with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".step_check_") as tmp:
        w = Path(tmp)
        (w / "a").mkdir()
        subprocess.run([ffmpeg(), "-v", "error", "-i", str(src), "-fps_mode", "passthrough", "-start_number", "0",
                        str(w / "a" / "%08d.png")], check=True)
        fa = sorted((w / "a").glob("*.png"))
        n = len(fa)
        gpu_lock.acquire("step_check", model="rife")           # one GPU job at a time; waits for a running one
        try:
            src_dir, j = w / "a", n
            if skips:
                rife(w / "a", w / "b", 2 * n)                  # b: picture 2k = frame k, 2k+1 = middle of k and k+1
                fb = sorted((w / "b").glob("*.png"))
                (w / "c").mkdir()
                fill, j = set(skips), 0
                for k in range(n):
                    shutil.copy(fa[k], w / "c" / f"{j:08d}.png")
                    j += 1
                    if k in fill and k + 1 < n:
                        shutil.copy(fb[2 * k + 1], w / "c" / f"{j:08d}.png")
                        j += 1
                src_dir = w / "c"
            n_out = round(n / speed)
            if n_out == j:
                out_dir = src_dir
            else:
                rife(src_dir, w / "d", n_out)
                out_dir = w / "d"
        finally:
            gpu_lock.release()
        audio = has_audio(src) and speed == 1
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-framerate", str(fps), "-i", str(out_dir / "%08d.png"),
                        *(["-i", str(src), "-map", "0:v", "-map", "1:a:0", "-c:a", "copy"] if audio else []),
                        "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(dst)], check=True)
    return n, j, n_out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--speed", type=float, help="make an even version at this speed (>= 1; 1 = only even it out)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--out")
    ap.add_argument("--no-fill", action="store_true", help="do not fill skipped steps, only resample")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.speed is not None and a.speed < 1:
        sys.exit("step_check: a take is never slowed down (--speed must be >= 1)")
    bad, report = 0, {}
    for t in a.takes:
        src = Path(t).resolve()
        if not src.exists():
            sys.exit(f"step_check: missing {src}")
        r = judge(differences(src))
        report[src.name] = r
        if not a.json:
            print(f"{src.name}: {r['steps']} steps, {r['moving']} with motion - {len(r['skips'])} skipped"
                  f" ({r['share']:.0%}), {len(r['doubles'])} doubled, {len(r['cuts'])} cuts -> {r['verdict']}")
            if r["skips"]:
                print("  frame missing after frame: " + " ".join(map(str, r["skips"][:40]))
                      + (" ..." if len(r["skips"]) > 40 else ""))
        if a.speed is None:
            bad += r["verdict"] in ("DOUBLED frames", "UNEVEN: frames skipped")
            continue
        if r["verdict"] == "DOUBLED frames":
            print(f"{src.name}: doubled frames - use drop_doubles.py first; not converted", file=sys.stderr)
            bad += 1
            continue
        out = Path(a.out).resolve() if a.out else src.parent
        dst = out / f"{src.stem}_x{a.speed:.2f}.mp4"
        if dst.exists() and not a.redo:
            print(f"{dst.name}: exists, kept (--redo makes it again)")
            continue
        out.mkdir(parents=True, exist_ok=True)
        n, j, n_out = convert(src, dst, [] if a.no_fill else r["skips"], a.speed, a.fps)
        after = judge(differences(dst))
        print(f"{dst.name}: {n} -> {j} -> {n_out} frames; now {len(after['skips'])} skipped of {after['moving']}"
              f" -> {after['verdict']}", flush=True)
    if a.json:
        print(json.dumps(report, indent=1))
    if bad:
        sys.exit(2)


if __name__ == "__main__":
    main()
