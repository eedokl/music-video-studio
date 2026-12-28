# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Joins between two finished takes that look like a camera move, and an iris that follows a detail. The film's timing never
moves: no frame is added, dropped or stretched, so lips stay in time.

  crash   a wide and a close take of the SAME song time become one shot with a crash zoom onto the face
    uv run join_takes.py crash wide.mp4 close.mp4 -o out.mp4 --zoom 59:66 --wide-face 59:640,250,60 --wide-face 66:652,248,61
           --close-face 640,260,230 [--close-shift 0] [--tighter 1.0] [--settle 3]
    The wide take is enlarged faster and faster from frame 59 until its face is as large as in the close take; at frame 66 the
    close take goes on. Between two frames, never mixed: a blend gives a ghost face. Faces: middle x, y and width in px of the
    take; measure them on the frames named.
    --close-shift n   close take's frame = wide take's frame + n;  --tighter 1.2 = the zoom runs on in the close take
  whip    a whip pan between two different shots
    uv run join_takes.py whip a.mp4 b.mp4 -o a_whip.mp4 b_whip.mp4 --cut-a 201 --cut-b 9 [--frames 17] [--before 8] [--left]
    a and b come back in full length with the move painted in: replace them in the cut and change nothing else.
    --cut-a = first frame of a the cut no longer shows, --cut-b = first frame of b it shows. The bridge between the pictures is
    the mirrored edge of b. Put it into a pause of the voice and give it the direction of the whip pans the film already has.
  iris    the end of a film closes in a circle onto a detail that moves
    uv run join_takes.py iris take.mp4 -o out.mp4 --shut 6.4 --at 90:.52,.61 --at 140:.53,.58 [--radius .24] [--seconds 3] [--black 40]
    --shut = second in which it is closed; it closes to --radius (of the height), rests there a moment, then goes on until
    black; --at frame:x,y = middle in fractions of the picture. A fixed iris BETWEEN two shots: transitions.py.

All: [--sheet s.jpg] = the frames of the move with their numbers. The takes' own sound is copied. Check the light too: two takes
can have the same mean brightness while the face jumps from 42 to 56.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np

import _studio

_studio.use()
from frame_pipe import Writer, frames, probe  # noqa: E402

MOMENTS = 24            # open shutter: so many moments are averaged per frame


def load(path, size=None):
    w, h, fps = probe(path)
    size = size or (w, h)
    F = [np.clip(f + .5, 0, 255).astype(np.uint8) for f in frames(path, size)]
    if not F:
        raise SystemExit(f"{path}: no frames")
    return F, size, fps, w


def save(out, F, size, fps, sound):
    with Writer(out, size, fps, sound) as w:
        for f in F:
            w.add(f.astype(np.float32))
    print(out, len(F), "frames")


def sheet(path, F, numbers):
    if not path:
        return
    P = [cv2.putText(cv2.resize(F[n], (480, 270), interpolation=cv2.INTER_AREA), str(n), (8, 28), cv2.FONT_HERSHEY_SIMPLEX, .8,
                     (0, 255, 255), 2) for n in numbers if 0 <= n < len(F)]
    P += [np.zeros_like(P[0])] * (-len(P) % 5)
    ok, buf = cv2.imencode(".jpg", np.vstack([np.hstack(P[i:i + 5]) for i in range(0, len(P), 5)]))
    Path(path).write_bytes(buf.tobytes())
    print(path)


def numbers(text, n, what):
    try:
        v = [float(x) for x in text.split(",")]
    except ValueError:
        v = []
    if len(v) != n:
        raise SystemExit(f'{what}: "{text}" - {n} numbers with commas are needed')
    return v


def keyed(texts, n, what):
    """["59:640,250,60", ...] -> sorted array [[frame, a, b, ...]]"""
    out = []
    for x in texts:
        k, _, rest = x.partition(":")
        if not rest or not k.isdigit():
            raise SystemExit(f'{what}: "{x}" - write it as frame:numbers')
        out.append([int(k), *numbers(rest, n, what)])
    return np.array(sorted(out), float)


def at(K, t):
    return np.array([np.interp(t, K[:, 0], K[:, c]) for c in range(1, K.shape[1])])


def view(f, src, dst, s):
    """f enlarged s times, the point src lands on dst; the picture always stays filled."""
    h, w = f.shape[:2]
    x = min(max(src[0] - dst[0] / s, 0), w - w / s)
    y = min(max(src[1] - dst[1] / s, 0), h - h / s)
    return cv2.warpAffine(f, np.float32([[s, 0, -x * s], [0, s, -y * s]]), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def crash(a):
    try:
        A, B = (int(x) for x in a.zoom.split(":"))
    except ValueError:
        raise SystemExit("--zoom: write it as first:change, e.g. 59:66") from None
    wide, size, fps, _ = load(a.wide)
    close, _, _, own = load(a.close, size)
    if not 0 < A < B < len(wide) or not 0 <= B + a.close_shift < len(close):
        raise SystemExit(f"--zoom {a.zoom}: the wide take has {len(wide)} frames, the close take {len(close)}")
    K = keyed(a.wide_face, 3, "--wide-face")
    near_face = np.array(numbers(a.close_face, 3, "--close-face")) * size[0] / own
    Z = near_face[2] / at(K, B)[2]
    if Z <= 1:
        raise SystemExit(f"the face in the close take ({near_face[2]:.0f} px) is not larger than in the wide one ({at(K, B)[2]:.0f} px)")

    def far(t):
        n, k = min(int(t), B), min(max((t - A) / (B - A), 0), 1) ** 2
        f = at(K, n)
        return view(wide[n], f[:2], f[:2] * (1 - k) + near_face[:2] * k, Z ** k)

    def near(t):
        n, u = min(int(t) + a.close_shift, len(close) - 1), min(max((t - B) / max(a.settle, 1e-6), 0), 1)
        return view(close[n], near_face[:2], near_face[:2], a.tighter ** (1 - (1 - u) ** 2))

    moving = B + (a.settle if a.tighter > 1 else 0)
    length = min(len(wide), len(close) - a.close_shift)
    out = []
    for n in range(length):
        if n < A:
            out.append(wide[n])
        elif n >= moving:
            out.append(near(n) if a.tighter > 1 else close[n + a.close_shift])
        else:
            g = far if n < B else near
            out.append(np.mean([g(n + j / MOMENTS).astype(np.float32) for j in range(MOMENTS)], 0).astype(np.uint8))
    print(f"zoom x{Z:.2f} in {B - A} frames" + (f"; {len(wide) - length} frames at the end are missing in the close take" if length < len(wide) else ""))
    save(a.out, out, size, fps, a.wide)
    sheet(a.sheet, out, range(A - 2, moving + 6))


def whip(a):
    A, size, fps, _ = load(a.a)
    B, _, _, _ = load(a.b, size)
    w, h = size
    if not 0 < a.cut_a <= len(A) or not 0 <= a.cut_b < len(B):
        raise SystemExit(f"a has {len(A)} frames, b has {len(B)}: --cut-a / --cut-b lie outside")
    after = a.frames - a.before
    if a.before < 1 or after < 1 or a.before > a.cut_a or a.cut_b + after > len(B):
        raise SystemExit("--before must lie between 1 and --frames - 1, and both takes must be long enough for the move")
    need_a, need_b = a.cut_a + after - len(A), a.before - a.cut_b
    if max(need_a, need_b) > 0:
        print(f"note: {max(need_a, 0)} frames of a after its end and {max(need_b, 0)} of b before its start are held stills (inside the blur)")
    bridge = w // 2

    def x(t):                                               # ease in and out over the whole move
        u = min(max((t + a.before) / a.frames, 0), 1)
        return (w + bridge) * (u * u * u * (u * (6 * u - 15) + 10))

    turn = (lambda f: f) if not a.left else (lambda f: f[:, ::-1])
    edge = min(bridge, round(w * .2))
    ramp = np.linspace(0, 1, edge, dtype=np.float32)[None, :, None]
    oa, ob = list(A), list(B)
    for n in range(-a.before, after):
        p = turn(A[min(a.cut_a + n, len(A) - 1)]).astype(np.float32)
        q = turn(B[max(a.cut_b + n, 0)]).astype(np.float32)
        br = q[:, :bridge][:, ::-1].copy()
        br[:, :edge] = br[:, :edge] * ramp + p[:, w - edge:][:, ::-1] * (1 - ramp)
        pan, v = np.hstack([p, br, q]), max(1, int(x(n + .35) - x(n - .35))) | 1
        if v > 1:
            pan = cv2.blur(pan, (v, 1))
        f = cv2.warpAffine(pan, np.float32([[1, 0, -x(n)], [0, 1, 0]]), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        f = np.ascontiguousarray(turn(np.clip(f + .5, 0, 255).astype(np.uint8)))
        if n < 0:
            oa[a.cut_a + n] = f
        else:
            ob[a.cut_b + n] = f
    print("px per frame:", " ".join(str(round(x(n + 1) - x(n))) for n in range(-a.before, after)))
    save(a.out[0], oa, size, fps, a.a)
    save(a.out[1], ob, size, fps, a.b)
    joined = oa[a.cut_a - a.before - 2:a.cut_a] + ob[a.cut_b:a.cut_b + after + 2]
    sheet(a.sheet, joined, range(len(joined)))


def iris(a):
    F, size, fps, _ = load(a.take)
    w, h = size
    K = keyed(a.at, 2, "--at")
    end = int(np.ceil(a.shut * fps))
    if end > len(F):
        print(f"note: the take ends {end - len(F)} frames before --shut, its last picture is held")
    yy, xx = np.mgrid[:h, :w]
    s = lambda u: (lambda v: v * v * (3 - 2 * v))(float(np.clip(u, 0, 1)))     # noqa: E731
    small, first, last = a.radius * h, a.seconds * .44, a.seconds * .41      # closing to the rest, and from the rest to black
    out = []
    for n in range(end + a.black):
        f, t = F[min(n, len(F) - 1)], n / fps
        cx, cy = at(K, n) * (w, h)
        r = np.hypot(xx - cx, yy - cy)
        full = float(r.max()) + 4
        u = float(np.clip((t - (a.shut - a.seconds)) / first, 0, 1))
        R = small + (full - small) * (1 - u) ** 2
        if t > a.shut - last:
            R = small * (1 - s((t - a.shut + last) / last) ** .8)
        if t >= a.shut - 1e-6:
            R = -2
        out.append(f if u == 0 else (f * np.clip(R - r + .5, 0, 1)[..., None]).astype(np.uint8))
    save(a.out, out, size, fps, a.take)
    first_n = max(0, round((a.shut - a.seconds) * fps))
    sheet(a.sheet, out, np.linspace(first_n, end, 15).round().astype(int))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crash")
    c.add_argument("wide")
    c.add_argument("close")
    c.add_argument("-o", "--out", required=True)
    c.add_argument("--zoom", required=True)
    c.add_argument("--wide-face", action="append", required=True)
    c.add_argument("--close-face", required=True)
    c.add_argument("--close-shift", type=int, default=0)
    c.add_argument("--tighter", type=float, default=1.0)
    c.add_argument("--settle", type=int, default=3)
    c.set_defaults(run=crash)
    w = sub.add_parser("whip")
    w.add_argument("a")
    w.add_argument("b")
    w.add_argument("-o", "--out", nargs=2, required=True)
    w.add_argument("--cut-a", type=int, required=True)
    w.add_argument("--cut-b", type=int, required=True)
    w.add_argument("--frames", type=int, default=17)
    w.add_argument("--before", type=int, default=8)
    w.add_argument("--left", action="store_true", help="the camera turns to the left (default: to the right)")
    w.set_defaults(run=whip)
    i = sub.add_parser("iris")
    i.add_argument("take")
    i.add_argument("-o", "--out", required=True)
    i.add_argument("--shut", type=float, required=True)
    i.add_argument("--at", action="append", required=True)
    i.add_argument("--radius", type=float, default=.24)
    i.add_argument("--seconds", type=float, default=3.0)
    i.add_argument("--black", type=int, default=40)
    i.set_defaults(run=iris)
    for p in (c, w, i):
        p.add_argument("--sheet")
    a = ap.parse_args()
    if a.cmd == "crash" and a.tighter < 1:
        ap.error("--tighter must be 1 or more")
    ins = {Path(p).resolve() for p in (getattr(a, k, None) for k in ("wide", "close", "a", "b", "take")) if p}
    if ins & {Path(p).resolve() for p in (a.out if isinstance(a.out, list) else [a.out])}:
        ap.error("the output must be another file than the takes")
    a.run(a)


if __name__ == "__main__":
    main()
