# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A cut the video model hid inside a take that was ordered as ONE shot.

take_check.py finds the hard ones (a jump of 25 grey levels). A hidden cut lies between two similar pictures: same person,
same place, but the group is gone, four chairs stand there, the head jumps. Two measures, both relative to the frames around:
  jump     one frame-to-frame difference more than twice as large as every neighbour within four frames
  points   share of picture points (ORB) found again at about the same place in the next frame falls below a quarter
Several weak frames within half a second are a whip pan or a fast flight, not a cut.

  uv run hidden_cuts.py <take.mp4> [...] [--allow 2.3-2.8] [--sheet cuts.jpg] [--json out.json]
  uv run take_check.py <take.mp4> --one-shot        the same, together with the other checks

--allow   a stretch where a jump was ordered (a crash zoom reads as a cut); may be given several times
--sheet   the last picture before and the first after every find, side by side: look before you call it a cut
Lightning and lamps going on are found too. No find is no proof: look at the strip as well, and count the people.
Exit code 0 always: the finds are for the eye.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

import _studio  # noqa: E402
_studio.use()
from media import ffmpeg, video_fps  # noqa: E402

W, H = 640, 360


def read(path):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"scale={W}:{H}:flags=area,format=bgr24",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw[:len(raw) // (W * H * 3) * (W * H * 3)], np.uint8).reshape(-1, H, W, 3)


def around(v, i, n=4):
    return np.r_[v[max(0, i - n):i], v[i + 1:i + 1 + n]]


def find(frames):
    """Numbers of the frames that start a new picture -> [(frame, "jump" / "points" / "jump+points")]."""
    n = len(frames)
    if n < 3:
        return []
    small = [f[::3, ::3].astype(np.int16) for f in frames]
    d = np.array([0.0] + [float(np.abs(small[i] - small[i - 1]).mean()) for i in range(1, n)])
    jump = {i for i in range(1, n) if d[i] / (around(d[1:], i - 1).max(initial=0) + 1.5) > 2}
    orb, match = cv2.ORB_create(600), cv2.BFMatcher(cv2.NORM_HAMMING, True)
    last, again = None, np.ones(n)
    for i, f in enumerate(frames):
        kp, de = orb.detectAndCompute(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None)
        if last and last[1] is not None and de is not None and min(len(kp), len(last[0])) >= 20:
            good = sum(m.distance < 50 and np.hypot(*np.subtract(last[0][m.queryIdx].pt, kp[m.trainIdx].pt)) < 30
                       for m in match.match(last[1], de))
            again[i] = good / min(len(kp), len(last[0]))
        last = (kp, de)
    weak = [i for i in range(1, n) if again[i] < .25 * np.median(around(again[1:], i - 1))] if n > 2 else []
    points = {i for i in weak if not any(0 < abs(i - j) < 12 for j in weak)}
    out = []
    for i in sorted(jump | points):
        if out and i - out[-1][0] <= 1:
            continue
        out.append((i, "+".join(k for k, s in (("jump", jump), ("points", points)) if s & {i, i + 1})))
    return out


def spans(texts):
    out = []
    for x in texts or []:
        m = re.fullmatch(r"([\d.]+)-([\d.]+)", x)
        if not m:
            raise SystemExit(f'--allow "{x}": write it as from-to in seconds of the take, e.g. 2.3-2.8')
        out.append((float(m[1]), float(m[2])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--allow", action="append")
    ap.add_argument("--sheet")
    ap.add_argument("--json")
    a = ap.parse_args()
    allow, out, rows = spans(a.allow), {}, []
    for p in a.inputs:
        F = read(p) if Path(p).is_file() else []
        if not len(F):
            print(f"{Path(p).name:<28} unreadable")
            continue
        fps = video_fps(p) or 24.0
        hits = [(i, k) for i, k in find(F) if not any(x - .02 <= i / fps <= y + .02 for x, y in allow)]
        out[str(p)] = [{"frame": i, "t": round(i / fps, 2), "by": k} for i, k in hits]
        print(f"{Path(p).name:<28} " + (", ".join(f"{i / fps:.2f} s ({k})" for i, k in hits) if hits else "no hidden cut found"))
        for i, _ in hits:
            pair = np.hstack([F[i - 1], F[i]]).copy()
            cv2.putText(pair, f"{Path(p).stem}  {i / fps:.2f} s", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 0, 0), 4)
            cv2.putText(pair, f"{Path(p).stem}  {i / fps:.2f} s", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 255, 255), 2)
            rows.append(pair)
    if a.sheet and rows:
        ok, buf = cv2.imencode(".jpg", np.vstack(rows[:20]), [cv2.IMWRITE_JPEG_QUALITY, 88])
        Path(a.sheet).write_bytes(buf.tobytes())
        print(a.sheet)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
