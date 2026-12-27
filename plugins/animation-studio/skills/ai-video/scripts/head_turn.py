# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==1.2.3", "numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Where does the head turn away in a take? Face direction over the whole length, several times per second.

  uv run head_turn.py <take.mp4> [...] [--from 0.5 --to 4.2] [--json out.json]
  uv run take_check.py <take.mp4> --head          the same, together with the other checks

Why: a video model invents what the references do not show. When a real person turned into profile, H3 drew a nose
that was far too big; face_id.py on five frames of the take did not notice, because the turn lay between them.

MediaPipe reads the turn of the head (yaw, 0 = towards the camera) every third frame (8 per second at 24 fps):
  TURN   beyond 35 degrees for two readings in a row, or beyond 45 degrees in a single one
  LOST   no face for two readings in a row although there was one before: profile, hidden, or turned away. On a take
         that shows a face in fewer than a third of the readings nothing is judged ("no face to follow").
One face is followed: the largest in the first reading that has one, then the nearest to it.
A hint for the eye, never a verdict: a wanted turn is reported too, and very small faces
are searched in enlarged cut-outs and can still be missed. Four takes are measured at the same time.
Config: face_landmarker (see mouth.py). CPU.
"""
import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
from cvio import video_capture  # noqa: E402
from mouth import landmarker_model  # noqa: E402

TURNED, FAR = 35.0, 45.0
EVERY = 3
SHARE = 1 / 3


def _landmarker():
    from mediapipe.tasks.python import BaseOptions, vision
    return vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=landmarker_model()), num_faces=4,
        output_facial_transformation_matrixes=True))


def _faces(lm, bgr, x0, y0, side_w, side_h):
    """Faces of one cut-out of the picture: [(middle, width, yaw)], middle and width as shares of the whole picture."""
    import cv2
    import mediapipe as mp
    H, W = bgr.shape[:2]
    part = bgr[y0:y0 + side_h, x0:x0 + side_w]
    if part.shape[1] < 640:
        part = cv2.resize(part, None, fx=640 / part.shape[1], fy=640 / part.shape[1], interpolation=cv2.INTER_CUBIC)
    r = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(part, cv2.COLOR_BGR2RGB))))
    out = []
    for pts, m in zip(r.face_landmarks or [], r.facial_transformation_matrixes or []):
        x = np.array([q.x * side_w + x0 for q in pts]) / W
        y = np.array([q.y * side_h + y0 for q in pts]) / H
        m = np.asarray(m)
        out.append((np.array([x.mean(), y.mean()]), float(np.ptp(x)), math.degrees(math.atan2(m[0, 2], m[2, 2]))))
    return out


def _tiles(W, H):
    """Overlapping squares over the picture: the detector misses faces under about a tenth of the picture width."""
    side = int(min(W, H) * 0.62)
    xs = sorted({round(v) for v in np.linspace(0, W - side, max(2, math.ceil(W / (side / 2)) - 1))})
    ys = sorted({round(v) for v in np.linspace(0, H - side, max(2, math.ceil(H / (side / 2)) - 1))})
    return [(x, y, side, side) for y in ys for x in xs]


def readings(path, start=0.0, end=None, every=EVERY):
    """[(second, yaw in degrees or None, face width as a share of the picture width)]"""
    import cv2
    lm = _landmarker()
    cap = video_capture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    out, at, width, i = [], None, 0.0, -1
    while True:
        ok, f = cap.read()
        i += 1
        if not ok:
            break
        t = i / fps
        if i % every or t < start:
            continue
        if end is not None and t > end:
            break
        H, W = f.shape[:2]
        found = _faces(lm, f, 0, 0, W, H)
        near = lambda fs: [q for q in fs if at is None or np.linalg.norm(q[0] - at) < 0.25]
        if not near(found) and at is not None:           # where the face was, enlarged - two sizes
            for k in (3, 5):
                side = int(min(max(k * width * W, 96), W, H))
                x0, y0 = (int(np.clip(c * s - side / 2, 0, s - side)) for c, s in zip(at, (W, H)))
                found = _faces(lm, f, x0, y0, side, side)
                if near(found):
                    break
        elif not found and i % (every * 4) == 0:         # nobody found yet: search the tiles twice a second
            found = [q for tile in _tiles(W, H) for q in _faces(lm, f, *tile)]
        found = near(found)
        if not found:
            out.append((round(t, 2), None, 0.0))
            continue
        pick = max(found, key=lambda q: q[1]) if at is None else min(found, key=lambda q: np.linalg.norm(q[0] - at))
        at, width = pick[0], pick[1]
        out.append((round(t, 2), round(pick[2], 1), round(width, 3)))
    cap.release()
    lm.close()
    return out


def judge(rows):
    """{"yaw_max", "turns": [[from, to, yaw]], "lost": [[from, to]], "seen": share of readings with a face}"""
    seen = [r for r in rows if r[1] is not None]
    res = {"seen": round(len(seen) / len(rows), 2) if rows else 0.0, "yaw_max": None, "turns": [], "lost": []}
    if not rows or len(seen) < SHARE * len(rows):
        return res
    res["yaw_max"] = max((r[1] for r in seen), key=abs)

    def stretches(test, one=lambda r: False):
        run = []
        for r in rows + [None]:
            if r is not None and test(r):
                run.append(r)
                continue
            if len(run) >= 2 or any(one(r) for r in run):
                yield run
            run = []

    first = next(i for i, r in enumerate(rows) if r[1] is not None)
    res["turns"] = [[q[0][0], q[-1][0], max((r[1] for r in q), key=abs)]
                    for q in stretches(lambda r: r[1] is not None and abs(r[1]) > TURNED,
                                       lambda r: abs(r[1]) > FAR)]
    res["lost"] = [[q[0][0], q[-1][0]] for q in stretches(lambda r: r[1] is None and r[0] > rows[first][0])]
    return res


def notes(res):
    if res["yaw_max"] is None:
        return ["head: no face to follow"]
    return [f"head TURN {a}-{b} s (up to {abs(y):.0f} degrees) - look at nose and face there, enlarged" for a, b, y in res["turns"]] + \
           [f"head: face LOST {a}-{b} s - profile, hidden or turned away?" for a, b in res["lost"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--from", dest="start", type=float, default=0.0, help="second the cut starts to use the take")
    ap.add_argument("--to", dest="end", type=float, help="second the cut stops using it")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    with ProcessPoolExecutor(max_workers=min(4, len(a.takes))) as pool:
        measured = list(pool.map(readings, a.takes, [a.start] * len(a.takes), [a.end] * len(a.takes)))
    for p, rows in zip(a.takes, measured):
        res = judge(rows)
        out[str(p)] = {**res, "notes": notes(res), "readings": rows}
        yaw = "-" if res["yaw_max"] is None else f"{res['yaw_max']:.0f}"
        print(f"{Path(p).name:<28} {'look' if notes(res) else 'ok':<5} largest turn {yaw} degrees, face in {res['seen']:.0%} of {len(rows)} readings")
        for n in notes(res):
            print(f"{'':<28}   {n}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
