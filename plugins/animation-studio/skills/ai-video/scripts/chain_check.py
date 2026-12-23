# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==4.13.0.92"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Check one take of a seamless chain before the next one is built on it (h3_chain.py runs this after every take).

  uv run chain_check.py takes/s5.mp4 [more.mp4 ...] [--prev takes/s4.mp4] [--sheet check/s5_sheet.jpg] [--json]

  cut      the largest frame-to-frame scene score of ffmpeg. A wanted transformation is fluid; a jump is a fault.
           Measured on a sung chain of 23 takes (2026-12): unwanted hard cuts 0.33 and 0.35, good takes up to 0.15.
  motion   mean grey difference per frame at 160x88 (take_motion.py), with the highest second. In the same chain the
           user called 26-29 hectic and liked films at 15-20; the limit 23 lies between.
  colour   the largest change of the mean colour between two half seconds, and where. Only a hint where to look: a back
           wall that suddenly turned yellow shows up here, and so does every wanted change of place.
Exit code 2 when a take has a cut or is hectic. The numbers do NOT see people appearing out of nothing, somebody walking
through glass, doubled props, lamp stands or a jacket that changes colour: for that the sheet shows 4 frames a second,
with the last second of the take before (red frame) in front of it. Look at it frame by frame.
"""
import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import _studio  # noqa: E402
_studio.use()
import take_motion  # noqa: E402
from media import ffmpeg  # noqa: E402

CUT = 0.25
HECTIC = 23.0
FPS = 24
STEP = 6            # one picture of the sheet every 6 frames


def scene(path):
    """(largest scene score, its second); the first 0.1 s has nothing to compare with."""
    out = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-vf",
                          "scale=320:-1,select='gte(scene,0)',metadata=print:key=lavfi.scene_score:file=-",
                          "-an", "-f", "null", "-"], capture_output=True, text=True, check=True).stdout
    best, at, t = 0.0, 0.0, 0.0
    for ln in out.splitlines():
        if "pts_time:" in ln:
            t = float(ln.rsplit("pts_time:", 1)[1].split()[0])
        elif "scene_score=" in ln and t >= 0.1:
            v = float(ln.split("=", 1)[1])
            if v > best:
                best, at = v, t
    return round(best, 3), round(at, 2)


def frames(path):
    cap, out = cv2.VideoCapture(str(path)), []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        out.append(cv2.resize(f, (320, 180)))
    cap.release()
    return out


def colour(path):
    """(largest change of the mean Lab colour between two half seconds, its second)."""
    lab = [cv2.cvtColor(f, cv2.COLOR_BGR2LAB).reshape(-1, 3).mean(0) for f in frames(path)]
    h = FPS // 2
    m = [np.mean(lab[i:i + h], 0) for i in range(0, len(lab) - h + 1, h)]
    d = [float(np.linalg.norm(b - a)) for a, b in zip(m, m[1:])]
    return (round(max(d), 1), round((d.index(max(d)) + 1) * h / FPS, 2)) if d else (0.0, 0.0)


def measure(path):
    m = take_motion.measure(path)
    if m is None:
        raise SystemExit(f"{path}: unreadable")
    (cut, cut_at), (col, col_at) = scene(path), colour(path)
    return {"cut": cut, "cut_at": cut_at, "motion": m["motion"], "motion_max": max(m["per_second"]),
            "colour": col, "colour_at": col_at}


def faults(r, cut=CUT, hectic=HECTIC):
    return ([f"HARD CUT at {r['cut_at']} s"] if r["cut"] > cut else []) + (["HECTIC"] if r["motion"] > hectic else [])


def line(r):
    return (f"cut {r['cut']:.2f} at {r['cut_at']} s, motion {r['motion']} (max {r['motion_max']}), "
            f"colour {r['colour']} at {r['colour_at']} s")


def sheet(path, dst, prev=None, cols=8):
    tiles = []
    for f in frames(prev)[-FPS::STEP] if prev else []:
        cv2.rectangle(f, (0, 0), (319, 179), (0, 0, 255), 4)
        tiles.append(f)
    for i, f in enumerate(frames(path)):
        if i % STEP == 0:
            cv2.putText(f, f"{i / FPS:.2f}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            tiles.append(f)
    tiles += [np.zeros((180, 320, 3), np.uint8)] * (-len(tiles) % cols)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    img = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    dst.write_bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--prev", help="with --sheet: the take before, its last second is shown first")
    ap.add_argument("--sheet", help="with ONE take: write the frame sheet")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.sheet and len(a.takes) != 1:
        raise SystemExit("--sheet takes one take")
    res = {}
    with ThreadPoolExecutor(4) as pool:
        measured = list(pool.map(measure, a.takes))
    for t, r in zip(a.takes, measured):
        r["faults"] = faults(r)
        res[t] = r
        if not a.json:
            print(f"{Path(t).name:<20} {line(r)} - {'; '.join(r['faults']) or 'ok'}", flush=True)
    if a.json:
        print(json.dumps(res, indent=1))
    if a.sheet:
        sheet(a.takes[0], a.sheet, a.prev)
    return 2 if any(r["faults"] for r in res.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
