# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Technical faults of a take, found before anybody looks at it: frozen frames, black, a cut nobody asked for,
soft stretches, blown or sunk exposure, silence and clipped sound.

  uv run take_check.py <take.mp4 | folder> [...] [--cuts-ok] [--json out.json]
  uv run take_check.py film.mp4 --film            a finished film: cuts are wanted, black may open and close it
  uv run take_check.py <take.mp4> --head --strip strips [--from 0.5 --to 4.2]     every take that shows a face
  uv run take_check.py <take.mp4> --one-shot       a take ordered as one continuous shot

--head    where the head turns away or the face is lost (head_turn.py, MediaPipe on the CPU, own uv environment;
          needs the config key face_landmarker). Notes only: a turn can be wanted.
--one-shot  also look for hidden cuts between two similar pictures (hidden_cuts.py, OpenCV, own uv environment). Notes only:
          a crash zoom that was ordered reads as a cut too.
--strip   a folder: <take>_strip.jpg with 16 pictures spread over the whole length, for the eye
--from/--to   the part the cut uses, for --head and --strip; the other checks always read the whole take

take_motion.py asks "does it move enough?", this script asks "is something broken?". Both run on the pilot take.

What is read (grey frames at 320x180 through ffmpeg, sound at 16 kHz mono):
  FREEZE      the picture stands still for 0.25 s or more: every frame stays within encoder noise of the frame the
              stretch began with (limit 0.15, or 8 % of the take's usual frame difference for re-encoded hosted
              takes). A calm ending that slowly settles drifts away from its first frame and is NOT a freeze. At the
              very end of a take (3 frames or more, after clear movement) it is the model's closing freeze: reported
              as "end freeze" with the last usable second - a note, not a fault. ONE repeated picture between frames
              that move is a doubled frame (drop_doubles.py), not a freeze.
  BLACK       frames with nothing in them (98 % of the picture below level 24) - in a take always a fault
  CUT         one frame-to-frame jump of 25 or more (the measure of cut_check.py); --cuts-ok for multi-shot takes.
              Three or more jumps within a quarter second of each other are "flashes" (lightning, a strobe, a spell
              effect) - a note
  soft        seconds whose sharpness (variance of the Laplacian) falls below 35 % of the take's median: the model
              lost focus or smeared a fast move - look at that second on the strip
  bright/dark more than 25 % of the picture burnt out (above 250) / mean level below 28 over the whole take
  sound       silent stretches of 0.5 s or more (below -55 dBFS), peaks at full scale, the take's level in dBFS;
              a take without a sound track reads "no sound" in its line and is no note
Verdict: FAULT (freeze inside the take, black, cut) -> exit code 2; "note" (everything else); "ok".
--film: cuts are listed as a count only, black at the start and the end is allowed, a freeze counts from 1 s
(a title card that stands on purpose is still listed - the list is for reading, the exit code stays 0 for notes).

The numbers are thresholds on measured values, no model looks at the picture: a take can pass here and still show
a sixth finger. The dense strip (--strip) stays the last word: five or six
pictures are too few, a head turned into profile (with an invented nose) lay between them and was missed.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import media  # noqa: E402
from media import ffmpeg  # noqa: E402

VIDEO = {".mp4", ".mov", ".webm", ".mkv"}
W, H = 320, 180
STILL = 0.15         # mean grey difference to the first frame of a stretch below this = the same picture. Measured
                     # 2026-12: a looped frame 0.00-0.09, a calm ending that settles 0.13 -> 0.58 over 13 frames,
                     # the repeated frames of a re-encoded 25-fps MAGI-2 take 0.3-0.6 next to movement of 14
STILL_SHARE, STILL_MOST = 0.08, 1.2
HARD = 25.0          # cut_check.py HARD
SOFT_SHARE = 0.35    # a second this far below the take's median sharpness
SILENT_DB = -55.0


def frames(path):
    """Per frame: difference to the frame before (first = nan), sharpness, mean level, share burnt out, 98th percentile;
    "small" = the frames at 160x90 (uint8)."""
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"scale={W}:{H}:flags=area,format=gray",
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = W * H
    diff, sharp, level, burnt, top, keep = [], [], [], [], [], []
    prev = None
    while True:
        raw = p.stdout.read(n)
        if len(raw) < n:
            break
        f = np.frombuffer(raw, np.uint8).reshape(H, W).astype(np.float32)
        small = f.reshape(H // 2, 2, W // 2, 2).mean((1, 3))
        diff.append(float(np.abs(small - prev).mean()) if prev is not None else np.nan)
        prev = small
        keep.append(np.rint(small).astype(np.uint8))
        lap = f[1:-1, 2:] + f[1:-1, :-2] + f[2:, 1:-1] + f[:-2, 1:-1] - 4 * f[1:-1, 1:-1]
        sharp.append(float(lap.var()))
        level.append(float(f.mean()))
        burnt.append(float((f > 250).mean()))
        top.append(float(np.percentile(f, 98)))
    p.stdout.close()
    p.wait()
    return {k: np.array(v) for k, v in (("diff", diff), ("sharp", sharp), ("level", level), ("burnt", burnt), ("top", top),
                                        ("small", keep))}


def held_frames(small, limit):
    """Frame i is held when it still shows the picture of an earlier frame: it stays within the noise limit of the
    frame the stretch began with (so slow movement, which drifts, is not held) -> bool array."""
    n = len(small)
    held = np.zeros(n, bool)
    if n < 2:
        return held
    anchor = small[0].astype(np.float32)
    for i in range(1, n):
        f = small[i].astype(np.float32)
        if float(np.abs(f - anchor).mean()) < limit:
            held[i] = True
        else:
            anchor = f
    return held


def runs(mask, least):
    """Runs of True in mask that are at least `least` long -> [(first, last)] (inclusive)."""
    out, start = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= least:
                out.append((start, i - 1))
            start = None
    return out


def some(items, most=8):
    items = list(items)
    return ", ".join(items[:most]) + (f" (+{len(items) - most} more, see --json)" if len(items) > most else "")


def spans(numbers):
    """[3, 4, 5, 9] -> [(3, 5), (9, 9)]"""
    out = []
    for x in numbers:
        if out and x == out[-1][1] + 1:
            out[-1] = (out[-1][0], x)
        else:
            out.append((x, x))
    return out


def sound(path, sr=16000):
    if not media.has_audio(path):
        return None
    y = media.decode(path, sr)
    if not len(y):
        return None
    win = sr // 20                                            # 50 ms
    k = len(y) // win
    rms = np.sqrt((y[:k * win].astype(np.float64).reshape(k, win) ** 2).mean(1)) if k else np.zeros(0)
    db = 20 * np.log10(rms + 1e-12)
    silent = [[round(a * 0.05, 2), round((b + 1) * 0.05, 2)] for a, b in runs(db < SILENT_DB, 10)]
    peak = float(np.abs(y).max())
    return {"level_db": round(float(20 * np.log10(np.sqrt((y.astype(np.float64) ** 2).mean()) + 1e-12)), 1),
            "peak_db": round(float(20 * np.log10(peak + 1e-12)), 1), "clipped": bool(peak >= 0.999),
            "silent": silent, "all_silent": bool(len(db) and (db < SILENT_DB).all())}


def check(path, film=False, cuts_ok=False):
    m = frames(path)
    n = len(m["diff"])
    if n < 2:
        return None
    fps = media.video_fps(path) or 24.0
    t = lambda i: round(i / fps, 2)
    d = m["diff"]
    faults, notes = [], []
    r = {"frames": n, "fps": round(fps, 3), "seconds": round(n / fps, 2)}

    # black first: a black stretch stands still too and must not be reported twice
    black = m["top"] < 24
    r["black"] = [[t(a), t(b + 1)] for a, b in runs(black, 2)]
    for a, b in runs(black, 2):
        edge = a == 0 or b == n - 1
        (notes if film and edge else faults).append(f"BLACK {t(a)}-{t(b + 1)} s")

    # frame i is "held" when it shows the picture of frame i-1
    limit = min(STILL_MOST, max(STILL, STILL_SHARE * float(np.nanmedian(d))))
    held = held_frames(m["small"], limit) & ~black
    least = max(2, int(round((1.0 if film else 0.25) * fps)))
    r["freezes"], r["usable_to"] = [], r["seconds"]
    for a, b in runs(held, 2):
        at_end = b == n - 1 and not film
        if b - a + 1 < least:
            # a short stand at the end counts only after clear movement (a calm ending stands "almost" all the time)
            before = d[max(1, a - 6):a]
            if not at_end or not len(before) or float(np.median(before)) < 4 * limit:
                continue
        r["freezes"].append([t(a - 1), t(b + 1)])
        if at_end:
            r["usable_to"] = t(a - 1)
            notes.append(f"end freeze from {t(a - 1)} s ({t(b + 1) - t(a - 1):.2f} s) - use the take up to {t(a - 1)} s")
        else:
            (notes if film else faults).append(f"FREEZE {t(a - 1)}-{t(b + 1)} s")
    # a doubled frame: ONE repeated picture between frames that clearly move
    singles = sum(1 for a, b in runs(held, 1) if b == a and 0 < a - 1 and a + 1 < n
                  and min(d[a - 1], d[a + 1]) > 4 * max(d[a], limit / 4))
    r["doubled_frames"] = singles
    if singles >= max(2, n / fps / 2) and not film:
        notes.append(f"{singles} doubled frames - drop_doubles.py")

    # jumps that stand close together are ONE event: one or two = a cut, three or more = flashes (lightning, a strobe)
    jumps = [i for i in range(1, n) if d[i] >= HARD and not (black[i] or black[i - 1])]
    groups = []
    for i in jumps:
        if groups and i - groups[-1][-1] <= max(2, fps / 4):
            groups[-1].append(i)
        else:
            groups.append([i])
    cuts = [g[0] for g in groups if len(g) < 3]
    flashes = [[t(g[0]), t(g[-1])] for g in groups if len(g) >= 3]
    r["cuts"], r["flashes"] = [t(i) for i in cuts], flashes
    if flashes:
        notes.append("flashes " + some(f"{a}-{b} s" for a, b in flashes))
    if cuts and film:
        notes.append(f"{len(cuts)} cuts")
    elif cuts:
        (notes if cuts_ok else faults).append("CUT at " + some(f"{t(i)} s" for i in cuts))

    step = max(1, int(round(fps)))
    lit = ~black
    med = float(np.median(m["sharp"][lit])) if lit.any() else 0.0
    r["sharpness"] = round(med, 1)
    soft = []
    for s in range(0, n - step // 2, step):
        part = m["sharp"][s:s + step][lit[s:s + step]]
        if len(part) and med > 0 and float(np.median(part)) < SOFT_SHARE * med:
            soft.append(s // step)
    r["soft_seconds"] = soft
    if soft and not film:
        notes.append("soft in second " + some(str(a) if a == b else f"{a}-{b}" for a, b in spans(soft)))

    r["level"] = round(float(m["level"][lit].mean()), 1) if lit.any() else 0.0
    r["burnt"] = round(float(m["burnt"].mean()), 3)
    if r["burnt"] > 0.25:
        notes.append(f"bright: {r['burnt']:.0%} of the picture burnt out")
    if lit.any() and r["level"] < 28:
        notes.append(f"dark: mean level {r['level']}")

    s = r["sound"] = sound(path)
    if s is not None:
        if s["all_silent"]:
            notes.append("sound track is silent")
        elif s["silent"]:
            least_s = 1.0 if film else 0.5
            gaps = [g for g in s["silent"] if g[1] - g[0] >= least_s and not (film and (g[0] == 0 or g[1] >= r["seconds"] - 0.1))]
            if gaps:
                notes.append("silent " + some(f"{a}-{b} s" for a, b in gaps))
        if s["clipped"]:
            notes.append("sound clips (peak at full scale)")
    r["faults"], r["notes"] = faults, notes
    r["verdict"] = "FAULT" if faults else "note" if notes else "ok"
    return r


def strip(path, folder, start, end):
    """16 pictures from start to end, evenly spread, 4 x 4, read from left to right -> the file."""
    out = Path(folder) / f"{Path(path).stem}_strip.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(path),
                    "-vf", f"fps={16 / (end - start):.5f}:round=up,scale=560:-2,tile=4x4", "-frames:v", "1", "-q:v", "3", str(out)], check=True)
    return out


def heads(files, start, end):
    """{file: {"notes", "yaw_max", ...}} from head_turn.py, which needs MediaPipe and so runs in its own environment."""
    with tempfile.TemporaryDirectory() as d:
        js = Path(d) / "head.json"
        cmd = ["uv", "run", str(Path(__file__).resolve().parent / "head_turn.py"), *map(str, files), "--from", str(start), "--json", str(js)]
        r = subprocess.run(cmd + (["--to", str(end)] if end is not None else []), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode or not js.exists():
            sys.exit("head_turn.py failed:\n" + (r.stderr or r.stdout)[-1500:])
        return json.loads(js.read_text(encoding="utf-8"))


def hidden(files):
    """{file: [{"t", "by"}]} from hidden_cuts.py, which needs OpenCV and so runs in its own environment."""
    with tempfile.TemporaryDirectory() as d:
        js = Path(d) / "cuts.json"
        r = subprocess.run(["uv", "run", str(Path(__file__).resolve().parent / "hidden_cuts.py"), *map(str, files), "--json", str(js)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode or not js.exists():
            sys.exit("hidden_cuts.py failed:\n" + (r.stderr or r.stdout)[-1500:])
        return json.loads(js.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--film", action="store_true", help="a finished film instead of single takes")
    ap.add_argument("--cuts-ok", action="store_true", help="multi-shot takes: a cut is a note, not a fault")
    ap.add_argument("--head", action="store_true", help="also report where the head turns away (MediaPipe)")
    ap.add_argument("--one-shot", action="store_true", help="also look for hidden cuts between similar pictures (OpenCV)")
    ap.add_argument("--strip", metavar="FOLDER", help="also write a strip of 16 pictures per take")
    ap.add_argument("--from", dest="start", type=float, default=0.0, help="--head / --strip: first second the cut uses")
    ap.add_argument("--to", dest="end", type=float, help="--head / --strip: last second the cut uses")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.end is not None and a.end <= a.start:
        ap.error("--to must lie after --from")
    files = []
    for x in a.inputs:
        p = Path(x)
        files += sorted(q for q in p.iterdir() if q.suffix.lower() in VIDEO) if p.is_dir() else [p]
    out, bad = {}, 0
    real = [f for f in files if f.exists()]
    turned = heads(real, a.start, a.end) if a.head and real else {}
    jumps = hidden(real) if a.one_shot and real else {}
    for f in files:
        r = check(f, a.film, a.cuts_ok) if f.exists() else None
        if r is None:
            print(f"{f.name:<28} unreadable")
            continue
        out[str(f)] = r
        if str(f) in turned:
            h = r["head"] = {k: v for k, v in turned[str(f)].items() if k not in ("notes", "readings")}
            h["notes"] = turned[str(f)]["notes"]
            r["notes"] += h["notes"]
            r["verdict"] = "note" if r["verdict"] == "ok" and r["notes"] else r["verdict"]
        r["hidden_cuts"] = [x["t"] for x in jumps.get(str(f), []) if not any(abs(x["t"] - c) < .1 for c in r["cuts"])]
        if r["hidden_cuts"]:
            r["notes"].append("hidden cut? at " + some(f"{t} s" for t in r["hidden_cuts"]) + " - look at the frames before and after")
            r["verdict"] = "note" if r["verdict"] == "ok" else r["verdict"]
        bad += r["verdict"] == "FAULT"
        snd = f"sound {r['sound']['level_db']} dB" if r["sound"] else "no sound"
        print(f"{f.name:<28} {r['verdict']:<5} {r['seconds']:>6} s  sharp {r['sharpness']:>6}  level {r['level']:>5}  {snd}")
        for x in r["faults"] + r["notes"]:
            print(f"{'':<28}   {x}")
        if a.strip:
            end = min(a.end or r["seconds"], r["seconds"])
            if end > a.start:
                r["strip"] = str(strip(f, a.strip, a.start, end))
                print(f"{'':<28}   strip: {r['strip']}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")
    if bad:
        print(f"{bad} take(s) with a fault: look at the named seconds before the take is shown or cut in.")
        sys.exit(2)


if __name__ == "__main__":
    main()
