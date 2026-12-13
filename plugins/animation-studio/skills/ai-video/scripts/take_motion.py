# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==4.13.0.92"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Does a take move? Measure it before it is shown or a batch follows it.

  uv run take_motion.py <take.mp4 | folder> [...] [--min 3.0] [--json out.json]

Per take: motion = mean absolute grey difference per frame at 160x88 (the measure of mouth.motion_check), the value
per second, the share of quiet seconds (below 1.0) and the same measure for the middle of the picture only.
Verdict:
  STILL   motion below --min (default 3.0), or more than half of the seconds quiet
  EDGES   the whole picture moves but the middle does not (centre below --min and below 40 % of the whole): a seated
          figure in front of streaking lamps - look at the strip, the number alone is misleading
  ok      everything else
Exit code 2 when a take is STILL, so a batch script can refuse to go on.

Reference values (2026-12): takes with "locked camera on a tripod" and only looks 0.2-0.9; the same start images
with a timed chain of whole-body movements and a moving camera 7.7-10.7; films the user liked for their movement
15-20; a film of tripod takes 1.6. How to write for movement: references/seedance.md "Movement".
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

VIDEO = {".mp4", ".mov", ".webm", ".mkv"}


def measure(video):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    prev, d, c = None, [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (160, 88)).astype(np.float32)
        if prev is not None:
            a = np.abs(g - prev)
            d.append(float(a.mean()))
            c.append(float(a[22:66, 40:120].mean()))          # the middle half of the picture
        prev = g
    cap.release()
    if not d:
        return None
    d, c = np.array(d), np.array(c)
    n = max(1, int(round(fps)))
    per_s = [round(float(d[i:i + n].mean()), 1) for i in range(0, len(d) - n // 2, n)]
    return {"motion": round(float(d.mean()), 2), "centre": round(float(c.mean()), 2), "per_second": per_s,
            "quiet_share": round(sum(1 for x in per_s if x < 1.0) / len(per_s), 2), "seconds": round(len(d) / fps, 2)}


def verdict(m, low):
    if m["motion"] < low or m["quiet_share"] > 0.5:
        return "STILL"
    if m["centre"] < low and m["centre"] < 0.4 * m["motion"]:
        return "EDGES"
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--min", type=float, default=3.0)
    ap.add_argument("--json")
    a = ap.parse_args()
    files = []
    for x in a.inputs:
        p = Path(x)
        files += sorted(q for q in p.iterdir() if q.suffix.lower() in VIDEO) if p.is_dir() else [p]
    out, still = {}, 0
    for f in files:
        m = measure(f)
        if m is None:
            print(f"{f.name:<28} unreadable")
            continue
        m["verdict"] = verdict(m, a.min)
        still += m["verdict"] == "STILL"
        out[str(f)] = m
        print(f"{f.name:<28} {m['verdict']:<6} motion {m['motion']:>5}  centre {m['centre']:>5}  per second {m['per_second']}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")
    if still:
        print(f"{still} take(s) read as a still: rewrite the prompt (references/seedance.md 'Movement') before showing them.")
        sys.exit(2)


if __name__ == "__main__":
    main()
