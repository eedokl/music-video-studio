# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Bring a take (or a start image) to the tones and the softness of a reference: a neighbouring shot, the start image, a
film whose look is wanted. One tone curve per colour channel for the whole shot + a light blur when the take is harder.

Image and video models make pictures darker, more colourful and sharper than a photographed film (measured on one film:
shadows 5 instead of 15, edges +60 %). A look over the whole film does not repair that; a curve per shot does.

  uv run match_take.py take.mp4 --ref reference.mp4 -o out.mp4       five frames spread over both, compared in pairs
         [--from s --to s]  [--ref-from s --ref-to s]    the parts that show the same moment
  uv run match_take.py start.png --ref look.png -o start_look.png    a picture before it goes into the video model
         [--box x0 y0 x1 y1]     compare only this part (fractions) - leave burned-in text and bars out
         [--strength 0.75]       1 = the full curve; [--no-soften]; [--lut out.cube] = also keep the curve as a LUT

The reference must show about the same things: the curve matches how much of the picture is dark, mid and bright.
A shot whose light changes on purpose (a lamp goes on) is reported: compare a part before or after it. Look at take and
result side by side; keep the raw take when in doubt. The sound is copied.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import _studio

_studio.use()
from encoding import h264  # noqa: E402
from frame_pipe import EXACT, is_picture, picture  # noqa: E402
from media import duration, ffmpeg  # noqa: E402

Q = np.r_[0, .5, 1, 2, 4, 7, 12, 20, 30, 40, 50, 60, 70, 80, 88, 93, 96, 98, 99, 99.6, 100]
GREY = np.array([.114, .587, .299])
SIZE = (960, 540)              # both sides are measured at this size
MAX_BLUR = .8                  # px at that size


def samples(path, a, b, n):
    """n frames between a and b (a picture: the picture once)."""
    if is_picture(path):
        return [picture(path, SIZE)]
    b = b if b is not None else duration(path)
    if b is None or b <= a:
        raise SystemExit(f"{path}: nothing between {a} and {b} s")
    out = []
    for t in np.linspace(a, b, n + 2)[1:-1]:
        r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-vf",
                            f"scale={SIZE[0]}:{SIZE[1]}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           capture_output=True).stdout
        if len(r) != SIZE[0] * SIZE[1] * 3:
            raise SystemExit(f"{path}: no frame at {t:.2f} s")
        out.append(np.frombuffer(r, np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(np.float32))
    return out


def tone_curve(a, b):
    """Rising curve a -> b per channel from the quantiles, smoothed: (256, 3)."""
    lut = np.zeros((256, 3))
    for c in range(3):
        x, y = np.percentile(a[..., c], Q), np.percentile(b[..., c], Q)
        x, i = np.unique(x, return_inverse=True)       # a large even area sits on many quantiles: its mean target
        y = np.bincount(i, y) / np.bincount(i)
        k = np.hanning(27)[1:-1]
        v = np.convolve(np.pad(np.interp(np.arange(256), x, y), 12, "edge"), k / k.sum(), "valid")
        lut[:, c] = np.maximum.accumulate(np.clip(v, 0, 255))
    return lut


def use(im, lut):
    return np.stack([np.interp(im[..., c], np.arange(256), lut[:, c]) for c in range(3)], -1).astype(np.float32)


def edges(ims):
    g = [im @ GREY for im in ims]
    return float(np.mean([np.abs(np.diff(x, axis=1)).mean() + np.abs(np.diff(x, axis=0)).mean() for x in g]))


def main():
    import cv2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take")
    ap.add_argument("--ref", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--from", dest="a", type=float, default=0.0)
    ap.add_argument("--to", dest="b", type=float)
    ap.add_argument("--ref-from", type=float, default=0.0)
    ap.add_argument("--ref-to", type=float)
    ap.add_argument("--box", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"), default=(0, 0, 1, 1))
    ap.add_argument("--strength", type=float, default=.75)
    ap.add_argument("--no-soften", action="store_true")
    ap.add_argument("--lut")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if out in (Path(a.take).resolve(), Path(a.ref).resolve()):
        raise SystemExit("-o must not be an input")
    if not 0 <= a.strength <= 1:
        raise SystemExit("--strength 0..1")
    if is_picture(a.take) != is_picture(out):
        raise SystemExit("-o must be a picture for a picture and a clip for a clip")
    for f in (a.take, a.ref):
        if not Path(f).is_file():
            raise SystemExit(f"{f} not found")
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(a.box, SIZE * 2))
    if x1 - x0 < 32 or y1 - y0 < 32:
        raise SystemExit("--box is too small (x0 y0 x1 y1 as fractions 0..1)")
    T = [im[y0:y1, x0:x1] for im in samples(a.take, a.a, a.b, 5)]
    R = [im[y0:y1, x0:x1] for im in samples(a.ref, a.ref_from, a.ref_to, 5)]
    if len(T) == len(R) > 1:
        gap = [float((r @ GREY).mean() - (t @ GREY).mean()) for t, r in zip(T, R)]
        if max(gap) - min(gap) > 20:
            print(f"WARN: the distance to the reference changes inside the shot ({min(gap):+.0f} to {max(gap):+.0f} of 255) - "
                  "light goes on or off, or the parts do not show the same moment; one curve cannot fit both", flush=True)
    t, r = np.concatenate(T), np.concatenate(R)
    lut = np.arange(256)[:, None] * (1 - a.strength) + tone_curve(t, r) * a.strength
    done = [use(im, lut) for im in T]

    def off(ims):
        return float(np.abs(np.concatenate(ims).reshape(-1, 3).mean(0) - r.reshape(-1, 3).mean(0)).mean())
    want, blur = edges(R), 0.0
    while not a.no_soften and blur < MAX_BLUR and edges(
            [cv2.GaussianBlur(im, (0, 0), blur) if blur else im for im in done]) > want * 1.1:
        blur = round(blur + .1, 2)
    print(f"colour distance {off(T):.1f} -> {off(done):.1f} of 255 | edges {edges(T):.2f} -> {edges(done):.2f}, "
          f"reference {want:.2f} -> blur {blur}", flush=True)
    cube = "LUT_1D_SIZE 256\n" + "\n".join(f"{c[2] / 255:.5f} {c[1] / 255:.5f} {c[0] / 255:.5f}" for c in lut) + "\n"
    if a.lut:
        Path(a.lut).write_text(cube, encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    if is_picture(a.take):
        im = use(picture(a.take), lut)
        if blur:
            im = cv2.GaussianBlur(im, (0, 0), blur * im.shape[1] / SIZE[0])
        cv2.imencode(out.suffix, np.clip(im + .5, 0, 255).astype(np.uint8))[1].tofile(str(out))
    else:
        tmp = out.with_name(out.stem + ".part" + out.suffix)
        with tempfile.TemporaryDirectory() as d:            # run there: no drive letter to escape in the filter
            (Path(d) / "c.cube").write_text(cube, encoding="utf-8")
            vf = "format=gbrp16le,lut1d=c.cube"
            if blur:
                from frame_pipe import probe
                vf += f",gblur=sigma={blur * probe(a.take)[0] / SIZE[0]:.3f}"
            p = subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(Path(a.take).resolve()), "-vf", vf, "-map", "0:v",
                                "-map", "0:a?", "-c:a", "copy", *h264(a.crf), *EXACT, "-pix_fmt", "yuv420p", str(tmp)], cwd=d)
        if p.returncode:
            tmp.unlink(missing_ok=True)
            raise SystemExit("match_take: encoding failed")
        tmp.replace(out)
    print("->", a.out)


if __name__ == "__main__":
    main()
