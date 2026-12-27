"""Frames in, frames out: the raw-video pipe shared by the light and particle layers (light_points.py,
sparkle_swarm.py). Imported only. The importing script declares numpy and opencv."""
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

import _studio

_studio.use()
from encoding import h264, video_size  # noqa: E402
from media import ffmpeg  # noqa: E402

# ffmpeg rounds RGB -> YUV down by default: a neutral grey came out 1-3 steps greener
EXACT = ["-sws_flags", "bicubic+accurate_rnd+full_chroma_int"]
PICTURES = {".png", ".jpg", ".jpeg", ".webp"}


def is_picture(path):
    return Path(path).suffix.lower() in PICTURES


def picture(path, size=None):
    """BGR float32, scaled to size (w, h)."""
    im = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR) if Path(path).is_file() else None
    if im is None:
        raise SystemExit(f"cannot read the picture {path}")
    if size and (im.shape[1], im.shape[0]) != tuple(size):
        im = cv2.resize(im, tuple(size), interpolation=cv2.INTER_CUBIC)
    return im.astype(np.float32)


def probe(path):
    """(width, height, fps) of a clip or picture; fps None for a picture."""
    if not Path(path).is_file():
        raise SystemExit(f"{path} not found")
    if is_picture(path):
        im = picture(path)
        return im.shape[1], im.shape[0], None
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace").stderr
    f = re.search(r"([\d.]+) fps", r)
    return *video_size(path), float(f.group(1)) if f else 24.0


def frames(path, size, seconds=None, fps=24):
    """The frames of a clip, or a picture repeated for `seconds`: BGR float32 at size (w, h)."""
    w, h = size
    if is_picture(path):
        if not seconds:
            raise SystemExit(f"{path} is a picture - give \"seconds\"")
        im = picture(path, size)
        for _ in range(round(seconds * fps)):
            yield im.copy()
        return
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h}:flags=lanczos+accurate_rnd+full_chroma_int", "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    try:
        while len(buf := p.stdout.read(w * h * 3)) == w * h * 3:
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32)
    finally:
        p.stdout.close()
        p.wait()


class Writer:
    """with Writer(out, size, fps, sound_from) as w: w.add(frame). The sound of sound_from is copied when it has one.
    Written to a temporary name and renamed at the end, so a failed run never replaces a good file."""

    def __init__(self, out, size, fps, sound_from=None, crf=14):
        self.out, self.n = Path(out), 0
        self.tmp = self.out.with_name(self.out.stem + ".part" + self.out.suffix)
        self.out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{size[0]}x{size[1]}",
               "-r", f"{fps:g}", "-i", "-"]
        if sound_from and not is_picture(sound_from):
            cmd += ["-i", str(sound_from), "-map", "0:v", "-map", "1:a?", "-c:a", "copy"]
        self.p = subprocess.Popen(cmd + [*h264(crf), *EXACT, "-pix_fmt", "yuv420p", str(self.tmp)], stdin=subprocess.PIPE)

    def add(self, im):
        self.p.stdin.write(np.clip(im + .5, 0, 255).astype(np.uint8).tobytes())
        self.n += 1

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        self.p.stdin.close()
        self.p.wait()
        if kind or self.p.returncode or not self.n:
            self.tmp.unlink(missing_ok=True)
            if not kind:
                raise SystemExit(f"encoding {self.out} failed ({self.n} frames)")
            return False
        self.tmp.replace(self.out)
        return False


def keyed(points, t):
    """Linear between keyframes [[t, a, b, ...], ...], held outside -> array of the values at t."""
    k = np.asarray(points, float)
    return np.array([np.interp(t, k[:, 0], k[:, c]) for c in range(1, k.shape[1])])


def amount(item, t):
    """Brightness 0..1 of a light: "amp" keyframes (0 before the first, held after the last), else on from "at" with a rise of "ramp" seconds."""
    if item.get("amp"):
        k = item["amp"]
        return float(np.interp(t, [q[0] for q in k], [q[1] for q in k], left=0.0, right=float(k[-1][1])))
    return float(np.clip((t - item.get("at", 0.0)) / max(item.get("ramp", .2), 1e-3), 0, 1))
