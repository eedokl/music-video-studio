# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Measure a moving light in a film frame by frame - to rebuild a reference light exactly, and to check the rebuild.

Lesson from rebuilding two light sweeps of a reference film: keyframes read off every 0.4 s gave a sweep that sped
up and slowed down three-fold, although the reference band moved perfectly evenly (0.23 picture widths per second);
and both reference lights "stopped in the middle" only because the cut came there. So: sample EVERY frame, measure
past the cut, and compare the rebuild with the same numbers.

  measure  film.mp4 --from S --to S [--offset 0] [--rows 0,1] [--out light.json]
           every frame in the window: column brightness (mean over the rows) minus a per-shot baseline (a low
           percentile of each column over the shot's frames, i.e. that column without the light) -> centre (centroid
           of the region above half the peak), width and lift (peak, 0..255) per frame; cuts are found and each shot
           gets its own baseline. Writes light.json: "frames" [{t, x, w, lift, shot}], "cuts", per shot the speed of
           a straight-line fit (picture widths / s, r2), and "light" = keyframes film-finish `light_sweep.py` reads
           directly (path, amp, hw - thinned to the points that matter; style values gain/flat/rgb you set by eye).
           Times are film seconds - offset (offset = this film's time - the time you want, e.g. reference time - song
           time), so the keyframes can be in song seconds (light_sweep.py --at).
  compare  --ref ref.mp4 --mine film.mp4 --from S --to S [--offset 0] [--step 0.25]
           both measured the same way (the reference at t + offset), a table of centre and lift side by side.

The baseline needs frames of the shot where a column is NOT lit: a light that covers the same spot during the whole
shot has no baseline there (the lift then reads too low - widen the window into frames before the light comes).
Lift is measured on the picture, so a light that only brightens a dark room reads weaker than on a white dress:
compare a rebuild with the reference on the same shot content, not across different shots.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402

WIDTH = 214           # columns measured (854 px reference / 4)


def frames(path, t0, t1, rows=(0.0, 1.0)):
    """(times, column profiles [n, WIDTH], small grey frames for cut detection) of path between t0 and t1."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", r)
    if not m:
        raise SystemExit(f"{path}: no video stream found")
    w, h = int(m.group(1)), int(m.group(2))
    f = re.search(r"([\d.]+) fps", r)
    fps = float(f.group(1)) if f else 24.0
    hh = max(2, round(h * WIDTH / w / 2) * 2)
    raw = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.4f}", "-i", str(path), "-t", f"{t1 - t0:.4f}",
                          "-vf", f"scale={WIDTH}:{hh}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    img = np.frombuffer(raw, np.uint8).reshape(-1, hh, WIDTH).astype(np.float32)
    y0, y1 = int(rows[0] * hh), max(int(rows[0] * hh) + 1, int(rows[1] * hh))
    prof = img[:, y0:y1, :].mean(axis=1)
    return t0 + np.arange(len(img)) / fps, prof, img, fps


def cuts_of(img):
    """Frame indices where a new shot starts (picture difference far above the usual frame-to-frame change)."""
    if len(img) < 3:
        return []
    d = np.abs(np.diff(img, axis=0)).mean(axis=(1, 2))
    lim = max(12.0, 5.0 * float(np.median(d)))
    return [i + 1 for i in np.flatnonzero(d > lim)]


def thin(pts, tol):
    """Ramer-Douglas-Peucker on [[t, v], ...]: keep the points a straight line between kept points misses by > tol."""
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    ts = np.array([p[0] for p in pts])
    vs = np.array([p[1] for p in pts])
    line = a[1] + (b[1] - a[1]) * (ts - a[0]) / max(b[0] - a[0], 1e-9)
    i = int(np.argmax(np.abs(vs - line)))
    if abs(vs[i] - line[i]) <= tol:
        return [pts[0], pts[-1]]
    return thin(pts[:i + 1], tol)[:-1] + thin(pts[i:], tol)


def measure(path, t0, t1, offset=0.0, rows=(0.0, 1.0), pct=10, min_lift=6.0):
    ts, prof, img, fps = frames(path, t0, t1, rows)
    cut = cuts_of(img)
    bounds = [0] + cut + [len(ts)]
    out, shots = [], []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        if b - a < 2:
            continue
        base = np.percentile(prof[a:b], pct, axis=0)
        rec = []
        for i in range(a, b):
            lift = np.convolve(prof[i] - base, np.ones(3) / 3, mode="same")
            j = int(np.argmax(lift))
            peak = float(lift[j])
            if peak < min_lift:
                rec.append(dict(t=round(float(ts[i]) - offset, 4), x=None, w=None, lift=round(max(peak, 0.0), 1), shot=k))
                continue
            l = j
            while l > 0 and lift[l - 1] >= peak / 2:
                l -= 1
            r = j
            while r < WIDTH - 1 and lift[r + 1] >= peak / 2:
                r += 1
            seg = lift[l:r + 1]
            x = float(((np.arange(l, r + 1) + 0.5) * seg).sum() / seg.sum()) / WIDTH
            rec.append(dict(t=round(float(ts[i]) - offset, 4), x=round(x, 4), w=round((r - l + 1) / WIDTH, 4),
                            lift=round(peak, 1), shot=k))
        out += rec
        lit = [q for q in rec if q["x"] is not None]
        sh = dict(shot=k, start=round(float(ts[a]) - offset, 4), end=round(float(ts[b - 1]) - offset + 1 / fps, 4),
                  lit_frames=len(lit))
        if len(lit) >= 4:
            tt, xx = np.array([q["t"] for q in lit]), np.array([q["x"] for q in lit])
            c = np.polyfit(tt, xx, 1)
            res = xx - np.polyval(c, tt)
            sh.update(widths_per_s=round(float(c[0]), 4),
                      r2=round(1 - float((res ** 2).sum()) / max(float(((xx - xx.mean()) ** 2).sum()), 1e-9), 4),
                      peak_lift=max(q["lift"] for q in lit))
        shots.append(sh)
    return dict(source=Path(path).name, window=[t0, t1], offset=offset, fps=fps,
                cuts=[round(float(ts[i]) - offset, 4) for i in cut], shots=shots, frames=out)


def keyframes(m):
    """light_sweep.py keyframes from the shot with the strongest light."""
    lit = [s for s in m["shots"] if s["lit_frames"]]
    if not lit:
        return None
    best = max(lit, key=lambda s: s.get("peak_lift", 0))["shot"]
    fr = [q for q in m["frames"] if q["shot"] == best]
    peak = max(q["lift"] for q in fr) or 1.0
    strong = [q for q in fr if q["x"] is not None and q["lift"] >= 0.25 * peak]
    path = thin([[q["t"], q["x"]] for q in strong], 0.01)
    amp = thin([[q["t"], round(q["lift"] / peak, 3)] for q in fr], 0.04)
    widths = [q["w"] for q in strong]
    return dict(path=path, amp=amp, hw=round(float(np.median(widths)) / 2, 4) if widths else 0.03,
                edge=0.01, gain=0.8, flat=0.1, rgb=[1, 1, 1], shot=best,
                note="path/amp/hw measured; edge, glow, gain, flat, rgb are starting values - set them by eye")


def cmd_measure(a):
    m = measure(a.film, a.t0, a.t1, a.offset, tuple(a.rows))
    m["light"] = keyframes(m)
    out = Path(a.out)
    out.write_text(json.dumps(m, indent=1), encoding="utf-8")
    for s in m["shots"]:
        sp = f", {s['widths_per_s']:+.3f} widths/s (r2 {s['r2']:.3f}), peak lift {s['peak_lift']:.0f}" if "r2" in s else ""
        print(f"shot {s['shot']}: {s['start']:.3f}-{s['end']:.3f} s, {s['lit_frames']} lit frames{sp}")
    if m["light"]:
        L = m["light"]
        print(f"keyframes (shot {L['shot']}): path {len(L['path'])} points {L['path'][0][1]:.3f} -> "
              f"{L['path'][-1][1]:.3f}, amp {len(L['amp'])} points, half width {L['hw']}")
    else:
        print("no light found (raise the window or lower --min-lift)")
    print(f"-> {out}")


def at(m, t):
    fr = m["frames"]
    if not fr:
        return None
    return min(fr, key=lambda q: abs(q["t"] - t))


def cmd_compare(a):
    ref = measure(a.ref, a.t0 + a.offset, a.t1 + a.offset, a.offset, tuple(a.rows))
    mine = measure(a.mine, a.t0, a.t1, 0.0, tuple(a.rows))
    print(f"cuts  ref {ref['cuts']}  mine {mine['cuts']}")
    print("     t |  ref x   lift |  mine x  lift")
    t = a.t0
    while t <= a.t1 + 1e-6:
        r, s = at(ref, t), at(mine, t)
        f = lambda q: (f"{q['x']:7.3f}" if q and q["x"] is not None else "      -") + f" {q['lift'] if q else 0:6.0f}"
        print(f"{t:6.2f} | {f(r)} | {f(s)}")
        t += a.step
    for name, m in (("ref", ref), ("mine", mine)):
        for s in m["shots"]:
            if "r2" in s:
                print(f"{name} shot {s['shot']}: {s['widths_per_s']:+.3f} widths/s, r2 {s['r2']:.3f}, peak {s['peak_lift']:.0f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("film")
    c = sub.add_parser("compare")
    c.add_argument("--ref", required=True)
    c.add_argument("--mine", required=True)
    c.add_argument("--step", type=float, default=0.25)
    for p in (m, c):
        p.add_argument("--from", dest="t0", type=float, required=True)
        p.add_argument("--to", dest="t1", type=float, required=True)
        p.add_argument("--offset", type=float, default=0.0)
        p.add_argument("--rows", type=lambda s: [float(v) for v in s.split(",")], default=[0.0, 1.0])
    m.add_argument("--out", default="light.json")
    a = ap.parse_args()
    (cmd_measure if a.cmd == "measure" else cmd_compare)(a)


if __name__ == "__main__":
    main()
