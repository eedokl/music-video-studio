# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==1.2.3", "numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Does the figure of a take move like the figure of its reference? For takes led by a blockout or a real clip
(video_ref.py). One person, whole body in the picture; CPU, about 10 s per 5-s take.

  uv run pose_match.py <take.mp4> [...] --ref <blockout.mp4> [--json out.json]

--ref: the reference as a LIT picture (Blender workbench / clay render, or the real clip), same framing and frame rate -
not the depth video, the pose detector needs a body it can see.
Per take: r of the left-right distance of ankles and wrists in windows of 16 frames (1 = same leg in front at the same
time, 0 = drifted, -1 = the OTHER leg in front), wide strides counted in both, mean distance of the joints in pixels of
a 1344 wide picture. Read the windows, not the total: one swap in the middle averages to 0 and looks like noise.
Verdict per limb pair: follows (every window >= 0.7) / swaps at <s> (falls by more than 1.4 within two
windows) / drifts from <s>.
Checked on a blockout with known joints: found joints 7-15 px off, r 0.98. A body in profile hides one side, so look
at the frames before you believe a single window.
Config: pose_landmarker = path of MediaPipe's pose_landmarker_heavy.task (download it from the MediaPipe Pose Landmarker
page; `check_tools.py --set pose_landmarker=<path>` or POSE_LANDMARKER).
"""
import argparse
import json
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

WIN, STEP = 16, 14
PARTS = {"shoulder": (11, 12), "elbow": (13, 14), "wrist": (15, 16), "hip": (23, 24), "knee": (25, 26), "ankle": (27, 28)}


def pose(path):
    """[frames, 33, 2] joint positions scaled to a 1344 wide picture, NaN without a person; and the frame rate."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    import cvio
    m = config.get("pose_landmarker")
    if not m or not Path(m).exists():
        raise SystemExit("pose_landmarker_heavy.task not configured: download it from the MediaPipe Pose Landmarker page "
                         "and run `check_tools.py --set pose_landmarker=<path>` (or set POSE_LANDMARKER).")
    det = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(m)), running_mode=vision.RunningMode.VIDEO))
    cap = cvio.video_capture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    rows = []
    while True:
        ok, im = cap.read()
        if not ok:
            break
        k = 1344 / im.shape[1]
        r = det.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(im, cv2.COLOR_BGR2RGB)),
                                 int(len(rows) * 1000 / fps))
        rows.append([[p.x * im.shape[1] * k, p.y * im.shape[0] * k] for p in r.pose_landmarks[0]] if r.pose_landmarks
                    else [[np.nan] * 2] * 33)
    det.close()
    if not rows:
        raise SystemExit(f"{path}: no frames")
    return np.array(rows), fps


def _r(a, b):
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() < 8 or np.std(a[ok]) < 1e-6 or np.std(b[ok]) < 1e-6:
        return None
    return round(float(np.corrcoef(a[ok], b[ok])[0, 1]), 2)


def strides(x):
    """Frames where the feet are widest apart (local maximum over +-5 frames, above a quarter of the widest: a walk seen from the front is narrow)."""
    d = np.convolve(np.nan_to_num(np.abs(x[:, 27, 0] - x[:, 28, 0])), np.ones(3) / 3, "same")
    return [i for i in range(2, len(d) - 2) if d[i] == d[max(0, i - 5):i + 6].max() and d[i] > .25 * d.max()]


def verdict(windows, fps):
    w = [(i, r) for i, r in enumerate(windows) if r is not None]
    for k, (i, r) in enumerate(w):
        if r < .7:
            if k and w[k - 1][1] - min(v for _, v in w[k:k + 2]) > 1.4:      # the swap may sit inside one window
                return f"swaps at {i * STEP / fps:.1f} s"
            end = " and ends on the other side" if w[-1][1] < -.4 else ""
            return f"drifts from {i * STEP / fps:.1f} s{end}"
    return "follows" if any(r is not None for r in windows) else "not measurable"


def compare(take, ref, fps=24):
    """take, ref: arrays of pose(). Pure arithmetic, no detector."""
    n = min(len(take), len(ref))
    t, g = take[:n], ref[:n]
    res = {"frames": n, "no_person": int(np.isnan(t[:, 0, 0]).sum()),
           "strides": {"take": strides(t), "reference": strides(g)}}
    for name in ("ankle", "wrist"):
        le, ri = PARTS[name]
        a, b = t[:, le, 0] - t[:, ri, 0], g[:, le, 0] - g[:, ri, 0]
        win = [_r(a[i:i + WIN], b[i:i + WIN]) for i in range(0, max(1, n - WIN + 1), STEP)]
        res[name] = {"r_all": _r(a, b), "windows": win, "verdict": verdict(win, fps)}
    res["px"] = {k: None if np.isnan(d).all() else round(float(np.nanmean(d)), 1) for k, v in PARTS.items()
                 for d in [np.linalg.norm(t[:, v] - g[:, v], axis=2)]}
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--ref", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    ref, fps = pose(a.ref)
    if np.isnan(ref[:, 0, 0]).mean() > .2:
        raise SystemExit(f"{a.ref}: no body found in {int(np.isnan(ref[:, 0, 0]).sum())} of {len(ref)} frames - use a lit render")
    out = {}
    for f in a.takes:
        x, tf = pose(f)
        if abs(tf - fps) > .1:
            raise SystemExit(f"{f}: {tf:.2f} fps, the reference has {fps:.2f}")
        r = out[f] = compare(x, ref, fps)
        s = r["strides"]
        print(f"{Path(f).name}: {r['frames']} frames, no person in {r['no_person']}; strides {len(s['take'])} (reference "
              f"{len(s['reference'])})")
        for k, label in (("ankle", "legs"), ("wrist", "arms")):
            print(f"  {label}: {r[k]['verdict']}  windows {r[k]['windows']}")
        print("  joints px:", r["px"], flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
