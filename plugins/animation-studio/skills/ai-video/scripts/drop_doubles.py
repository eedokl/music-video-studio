# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Copies of hosted takes without the doubled frame (Higgsfield MAGI-2 / Seedance downloads).

MAGI renders 24 fps, Higgsfield delivers 25 fps and repeats one frame per second for it (raw take frame 24, 49, 74 ...).
Pans stutter once a second and cuts land a frame off. This writes copies without those frames; the originals stay.

  uv run drop_doubles.py <takes dir> [--out <dir>] [--only a,b] [--keep a,b] [--head] [--json]
      --out:  target folder (default: <takes dir>/../takes24)
      --only: exactly these takes (file names without .mp4)
      --keep: locally made takes (not hosted): copied unchanged
      --head: a foreign frame at the very start (jump > 30 in the first 6 frames) is replaced by the first clean frame
              (same frame count)
    -> <out>/<name>.mp4 (same names; sound copied unchanged - the picture is SHORTER, sung takes need their offset
       measured again) and <out>/doubles.json {name: {"removed": [...], "frames_in", "frames_out", "head"}}

A frame is removed only near the 25-frame grid (24 + 25*m +- 1) and when it hardly differs from the frame before
(< 35 % of its neighbourhood or below 0.8 absolute, grey 160x90). In motion too calm to measure, a grid frame is
removed only when it is almost identical - otherwise it stays (then it is no double). At most one per second.
Takes joined from two downloads, or cut at the start, carry the double at another phase (found 2026-12: frames 11,
36, 61 ... and 196, 221 ... in a joined flight that the fixed grid missed): a low frame that has another one 24-26
frames away counts too. Never mark such a take "made locally" (--keep) - check it.
On fast motion drop the doubles: a mean frame (--middle) shows as a ghost; --middle only for calm shots.

Measured 2026-12 on about 60 MAGI-2 takes of one series: 5 frames removed per 5-s take, 10 per 10-s take; positions
drift by one now and then (e.g. 123/148 instead of 124/149), which is why the grid allows +-1.
When a take must keep its full length (fixed sung timing), do not drop - keep the original or blend the double with
its neighbours instead (`--middle` writes <name>_m.mp4: the doubled frame replaced by the mean of its two neighbours).
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
from media import ffmpeg, has_audio  # noqa: E402

FPS = 25


def small(path):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-vf", "scale=160:90,format=gray", "-f", "rawvideo",
                          "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 90, 160).astype(np.float32)


def find(path):
    """-> (removed frame numbers, frame count, head) for one take."""
    f = small(path)
    d = np.r_[0, np.abs(np.diff(f, axis=0)).mean((1, 2))]
    jump = [j for j in range(1, 7) if j < len(d) and d[j] > 30]
    head = jump[0] if jump else 0
    low = []
    for j in range(2, len(d) - 1):
        around = float(np.median(np.r_[d[max(1, j - 6):j], d[j + 1:j + 7]]))
        if d[j] < 0.35 * around or d[j] < 0.8:
            low.append(j)
    grid = {j for j in low if min(abs(j - 24 - 25 * m) for m in range(0, len(d) // 25 + 1)) <= 1}
    # takes joined from several downloads (or trimmed at the start) carry the double at their own phase: a low frame
    # counts as a double when another low frame lies 24-26 frames before or after it (the once-a-second rhythm)
    chain = {j for j in low if any(24 <= abs(j - k) <= 26 for k in low)}
    out = []
    for j in sorted(grid | chain):
        if not out or j - out[-1] > 3:                 # at most one per second
            out.append(j)
    return out, len(f), head


def write(src, dst, removed, head=0, middle=False):
    audio = has_audio(src)
    if middle:
        return write_middle(src, dst, set(removed), audio)
    else:
        sel = "+".join(f"eq(n\\,{j})" for j in removed)
        vf = (f"split[k1][k2];[k1][k2]freezeframes=first=0:last={head - 1}:replace={head}," if head else "")
        vf += (f"select='not({sel})'," if removed else "") + f"setpts=N/({FPS}*TB)"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", *(["-map", "0:a:0"] if audio else []),
                    "-vf", vf, "-r", str(FPS), "-c:v", "libx264", "-crf", "10", "-preset", "medium", "-pix_fmt", "yuv420p",
                    *(["-c:a", "copy"] if audio else []), str(dst)], check=True)


def write_middle(src, dst, removed, audio):
    """Same length: every doubled frame j becomes the mean of frames j-1 and j+1 (full resolution, piped)."""
    w, h = (int(x) for x in subprocess.run([ffmpeg().replace("ffmpeg", "ffprobe"), "-v", "error", "-select_streams", "v:0",
                                            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(src)],
                                           capture_output=True, text=True, check=True).stdout.strip().split(",")[:2])
    dec = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(FPS), "-i", "-", "-i", str(src), "-map", "0:v", *(["-map", "1:a:0", "-c:a", "copy"]
                            if audio else []), "-c:v", "libx264", "-crf", "10", "-preset", "medium", "-pix_fmt", "yuv420p",
                            str(dst)], stdin=subprocess.PIPE)
    size = w * h * 3
    prev = held = None
    n = 0
    while True:
        b = dec.stdout.read(size)
        if len(b) < size:
            break
        cur = np.frombuffer(b, np.uint8)
        if held is not None:                       # frame n-1 was a double: mean of n-2 and n
            enc.stdin.write(((prev.astype(np.uint16) + cur) // 2).astype(np.uint8).tobytes())
            held = None
        if n in removed and prev is not None:
            held = cur
        else:
            enc.stdin.write(b)
            prev = cur
        n += 1
    if held is not None:
        enc.stdin.write(held.tobytes())
    enc.stdin.close()
    dec.wait()
    if enc.wait():
        sys.exit(f"ffmpeg failed on {src}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("takes")
    ap.add_argument("--out")
    ap.add_argument("--only")
    ap.add_argument("--keep", default="")
    ap.add_argument("--head", action="store_true")
    ap.add_argument("--middle", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    src = Path(a.takes).resolve()
    out = Path(a.out).resolve() if a.out else src.parent / "takes24"
    out.mkdir(parents=True, exist_ok=True)
    info_p = out / "doubles.json"
    info = json.loads(info_p.read_text(encoding="utf-8")) if info_p.exists() else {}
    keep = set(filter(None, a.keep.split(",")))
    files = [src / f"{k}.mp4" for k in a.only.split(",")] if a.only else sorted(src.glob("*.mp4"))
    for p in files:
        if not p.exists():
            sys.exit(f"missing: {p}")
        dst = out / (f"{p.stem}_m.mp4" if a.middle else p.name)
        if p.stem in keep:
            shutil.copy2(p, dst)
            info[p.stem] = {"removed": [], "frames_in": None, "frames_out": None, "unchanged": True}
        else:
            removed, n, head = find(p)
            head = head if a.head else 0
            write(p, dst, removed, head, a.middle)
            info[p.stem] = {"removed": removed, "frames_in": n, "frames_out": n if a.middle else n - len(removed),
                            "head": head}
        info_p.write_text(json.dumps(info, indent=1), encoding="utf-8")
        if not a.json:
            r = info[p.stem]
            print(f"{p.stem:12s} " + ("copied unchanged" if r.get("unchanged") else
                                      f"{r['frames_in']} -> {r['frames_out']} frames, doubles {r['removed']}"), flush=True)
    if a.json:
        print(json.dumps({p.stem: info[p.stem] for p in files}, indent=1))


if __name__ == "__main__":
    main()
