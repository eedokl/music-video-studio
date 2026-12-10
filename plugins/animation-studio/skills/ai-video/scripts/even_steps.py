# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Even 24 fps from a hosted take that skips a time step: Wan 3.0 downloads (Higgsfield, 2026-12).

Wan 3.0 comes at 30 fps, but after every fifth frame one time step is missing: between frame k and k+1 with
k % 5 == 3 the motion is twice as large. The take stutters in the original already. Thinning it with `fps=24` adds a
second stutter (the background jumps in a camera move), and 25 fps does not help. This script
  1. makes the in-between frame at every double step with RIFE -> an even sequence at 36 pictures per second,
  2. lets RIFE resample that sequence to 24 fps (same duration, sound copied).

  uv run even_steps.py <take.mp4> [...] [--out <dir>] [--phase 0-4] [--fps 24] [--redo] [--check]
    -> <out>/<name>_24.mp4 (default: next to the take). An existing target is kept unless --redo.
    --check  only print what was found (phase, how much larger the double step is), make nothing
    --phase  set the phase by hand; otherwise it is measured (frame differences, grey 160x90)

The phase is found from the picture: in at least 42 % of all groups of five frames the largest step must sit at the
same phase (chance is 20 %; five Wan 3.0 takes gave 49-56 %, Happy Wan and MAGI-2 takes 25-34 %) and be at least
1.15 times the other steps. A take with too little motion to tell, or without the pattern (Happy Wan holds 18 fps content
with DOUBLED frames - that is `drop_doubles.py`-like work, not this) stops with exit code 2.
RIFE runs under the GPU lock (config `rife`, optional `rife_model`).
Measured: a 6 s take of 180 frames -> 216 -> 144 frames, the same pictures as the film's hand-made version.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402
from media import ffmpeg, has_audio  # noqa: E402

PERIOD, SHARE, RATIO = 5, 0.42, 1.15


def differences(path):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-vf", "scale=160:90,format=gray", "-f", "rawvideo",
                          "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, 90, 160).astype(np.float32)
    return np.abs(np.diff(f, axis=0)).mean((1, 2))          # d[k] = step from frame k to k+1


def find_phase(d):
    """-> (phase, share, ratio): the phase that most often holds the largest step of its group of five, in what
    share of the groups (0.2 = chance), and how much larger its steps are than the rest (median of both)."""
    groups = len(d) // PERIOD
    if groups < 3:
        return None, 0.0, 0.0
    g = d[:groups * PERIOD].reshape(groups, PERIOD)
    g = g[g.max(1) > 0.05]                                   # groups without any motion say nothing
    if len(g) < 3:
        return None, 0.0, 0.0
    wins = np.bincount(g.argmax(1), minlength=PERIOD)
    p = int(wins.argmax())
    ratio = float(np.median(g[:, p]) / (np.median(np.delete(g, p, axis=1)) + 1e-6))
    return p, float(wins[p] / len(g)), ratio


def rife(src, dst, n):
    exe = config.need("rife")
    model = config.get("rife_model") or str(Path(exe).parent / "rife-v4.6")
    dst.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([exe, "-i", str(src), "-o", str(dst), "-n", str(n), "-m", model, "-g", "0"],
                       capture_output=True, text=True, errors="replace")
    got = len(list(dst.glob("*.png")))
    if r.returncode or got < n:
        raise SystemExit(f"even_steps: RIFE failed ({r.returncode}, {got} of {n} pictures): {(r.stderr or r.stdout)[-400:]}")


def convert(src, dst, phase, fps):
    """-> (frames in, frames after filling, frames out)."""
    import gpu_lock
    with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".even_steps_") as tmp:
        w = Path(tmp)
        (w / "a").mkdir()
        subprocess.run([ffmpeg(), "-v", "error", "-i", str(src), "-fps_mode", "passthrough", "-start_number", "0",
                        str(w / "a" / "%08d.png")], check=True)
        fa = sorted((w / "a").glob("*.png"))
        n = len(fa)
        gpu_lock.acquire("even_steps", model="rife")          # one GPU job at a time; waits for a running one
        try:
            rife(w / "a", w / "b", 2 * n)                     # b: picture 2k = frame k, 2k+1 = middle of k and k+1
            fb = sorted((w / "b").glob("*.png"))
            (w / "c").mkdir()
            j = 0
            for k in range(n):
                shutil.copy(fa[k], w / "c" / f"{j:08d}.png")
                j += 1
                if k % PERIOD == phase and k + 1 < n:
                    shutil.copy(fb[2 * k + 1], w / "c" / f"{j:08d}.png")
                    j += 1
            n_out = round(j * fps / 36)
            rife(w / "c", w / "d", n_out)
        finally:
            gpu_lock.release()
        audio = has_audio(src)
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-framerate", str(fps), "-i", str(w / "d" / "%08d.png"),
                        *(["-i", str(src), "-map", "0:v", "-map", "1:a:0", "-c:a", "copy"] if audio else []),
                        "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(dst)], check=True)
    return n, j, n_out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--phase", type=int, choices=range(PERIOD))
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    bad = 0
    for t in a.takes:
        src = Path(t).resolve()
        if not src.exists():
            sys.exit(f"even_steps: missing {src}")
        out = Path(a.out).resolve() if a.out else src.parent
        dst = out / f"{src.stem}_{a.fps}.mp4"
        phase, share, ratio = find_phase(differences(src))
        found = phase is not None and share >= SHARE and ratio >= RATIO
        note = (f"largest step at frame % {PERIOD} == {phase} in {share:.0%} of the groups, {ratio:.2f} x the other steps"
                if phase is not None else "too short or no motion")
        if a.check:
            print(f"{src.name}: {note}{'' if found else '  -> NOT the Wan 3.0 pattern'}")
            bad += not found
            continue
        if a.phase is not None:
            phase = a.phase
        elif not found:
            print(f"{src.name}: no double step found ({note}); not converted. --phase sets it by hand.", file=sys.stderr)
            bad += 1
            continue
        if dst.exists() and not a.redo:
            print(f"{dst.name}: exists, kept (--redo makes it again)")
            continue
        out.mkdir(parents=True, exist_ok=True)
        n, j, n_out = convert(src, dst, phase, a.fps)
        print(f"{dst.name}: {n} -> {j} -> {n_out} frames (phase {phase}, {ratio:.2f} x)", flush=True)
    if bad:
        sys.exit(2)


if __name__ == "__main__":
    main()
