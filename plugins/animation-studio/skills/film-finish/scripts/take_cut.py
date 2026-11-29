# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Frame-exact cut of a film from takes that keep time only roughly (hosted video models that sing a line again).

  uv run take_cut.py cut takes_cut.json [-o film.mp4] [--from s --to s] [--sound song|takes|both]
                         [--picture-root up --size 1920x1080] [--rife] [--crf 17]
  uv run take_cut.py freezes film.mp4            frozen frames next to motion (a padded seam: 1-3 of them, then a jump)
  uv run take_cut.py seams takes_cut.json film.mp4    every seam inside one take: a designed jump, or smooth (measured)
  uv run take_cut.py trace film.mp4 take.mp4 --from s --to s    which take frame every film frame shows
  uv run take_cut.py patch film.mp4 patch.json [-o out.mp4]     a finished film with some frame ranges replaced

takes_cut.json (paths relative to its folder; times in song seconds):
  {"fps": 24, "size": [854, 480], "song": "song.wav",
   "fit": {"takes/43b.mp4": [841, 464, 854, 480]},
   "segments": [
     {"take": "takes/01.mp4", "from": 0.0,  "to": 5.2,  "in": 0.0},
     {"take": "takes/02.mp4", "from": 5.2,  "to": 6.77, "in": 0.63},
     {"take": "takes/02.mp4", "from": 6.77, "to": 8.8,  "in": 2.2, "out": 3.4, "mode": "soft"}]}

A segment shows a take from song second "from" to "to". "in" = the take second shown at "from" (it holds the
measured offset of that take). Without "out" the piece runs at natural speed. With "out" the take piece in..out is
retimed to fill the window, by "mode":
  soft        (default) soft speed change: normal speed in and out, slowest in the middle, on computed in-between
              frames (ffmpeg minterpolate, 8x). A hard switch to slow motion and back reads as a stop.
  soft_rife   the same curve on in-between frames from RIFE (config "rife"; runs under the GPU lock)
  even        constant speed, in-between frames from minterpolate when slowed by more than 5 %
  even_rife   constant speed on RIFE frames
  raw         constant speed by repeating frames, no computed frames: for pictures whose brightness changes from
              frame to frame (a flickering light), where interpolation invents blurred faces
--rife turns soft into soft_rife and even into even_rife (minterpolate is far too slow at 1080p).
"fit": a take that was started from a frame of another take can come back re-framed, the start picture filling
only the top left w x h of a W x H frame: [w, h, W, H] crops that part and scales it up.

What the cut guarantees (each rule is a fault a viewer found in a real film):
  - every piece has exactly its number of frames, taken from the film's frame grid, so nothing accumulates; the
    frame count of the finished file is checked (exit 1 when it is wrong)
  - a piece that continues the piece before it in the same take starts on exactly the frame where that one stopped
  - retimed pieces use whole source frames and `fps=<fps>:round=up` (each film frame shows the picture AT its time)
  - a natural-speed piece is never padded with its last frame: a take that ends too early is an error (exit 2)
--picture-root: the picture comes from the same relative paths under another folder (the upscaled takes: same
frames, larger), timing and sound still from the takes of the list. Results never overwrite: an existing output
gets a new name. The filter graph goes through a file (a film's graph is longer than a Windows command line).

patch: a variant of a finished film (another language version, a re-cut intro, a shot without its written text) is
the film itself with a few frame ranges replaced - not a second cut of everything. patch.json (paths relative to it):
  {"fps": 24, "frames": 5934, "sound": "sound_en.wav",
   "parts": [{"file": "pieces/intro.mp4",  "first": 0,    "from": 0,    "to": 442},
             {"file": "pieces/bot2.mp4",   "first": 4027, "from": 4171, "to": 4315},
             {"file": "pieces/outro.mp4",  "first": 5539}]}
  first      the film frame the piece's first frame stands for
  from, to   film frames taken from the piece (to exclusive); default: the whole piece from "first" on
  frames     length of the result; default: the film's length, or the end of the last part when that lies later
  sound      the result's sound track (cut or padded to the length); default: the film's own sound
Everything is counted in frames of the film's grid: frame = round(seconds * fps), and a piece cut with `cut` whose
first "from" and last "to" are such frame numbers / fps has exactly the frames it replaces. A piece may be longer
than the range it is used for (a shot cut whole, used from the frame where the written text begins). Pieces must
have the film's size and frame rate. The picture is encoded once more (--crf, default 16).
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402
import derived  # noqa: E402
from encoding import h264  # noqa: E402
from media import check_video, ffmpeg, has_audio, video_fps  # noqa: E402

MODES = ("soft", "soft_rife", "even", "even_rife", "raw")
HANDLE = 8            # spare source frames after a retimed piece: its last film frames come from real pictures
FACTOR = 8            # in-between frames per source frame for the soft curve
JOIN = 0.06           # s: a piece whose "in" is this close to the end of the piece before continues it
MINTERPOLATE = "mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"


def stop(msg):
    print("take_cut: " + msg, file=sys.stderr)
    raise SystemExit(2)


# ------------------------------------------------------------------ measuring files
def packet_frames(path):
    """Number of video frames of a file (counted without decoding)."""
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "null", "-",
                        "-progress", "pipe:1", "-nostats"], capture_output=True, text=True, errors="replace")
    n = re.findall(r"frame=\s*(\d+)", r.stdout)
    return int(n[-1]) if n else 0


def gray_frames(path, w=160, h=90, start=None, seconds=None):
    """Every frame of a video (or of a part of it) as float32 gray pictures of w x h."""
    cmd = [ffmpeg(), "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.4f}", "-t", f"{seconds:.4f}"]
    cmd += ["-i", str(path), "-map", "0:v:0", "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def script_option():
    """The ffmpeg option that reads a filter graph from a file (the old name went away after ffmpeg 7)."""
    out = subprocess.run([ffmpeg(), "-version"], capture_output=True, text=True, errors="replace").stdout
    m = re.search(r"ffmpeg version n?(\d+)\.", out)
    return "-/filter_complex" if m and int(m.group(1)) >= 7 else "-filter_complex_script"


# ------------------------------------------------------------------ the plan: frames, not times
def load(path):
    path = Path(path).resolve()
    try:
        cut = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        stop(f"cannot read {path.name}: {e}")
    if not isinstance(cut.get("segments"), list) or not cut["segments"]:
        stop(f'{path.name}: "segments" must be a list with at least one segment')
    return cut, path.parent


def plan(cut, base, rife=False, counts=None):
    """One dict per segment: film frames, source frames n0..n1, mode, stretch, whether it joins the piece before.
    counts: {take: frames} for the checks against the take's length (None = do not look at the files)."""
    fps = float(cut.get("fps", 24))
    segs = cut["segments"]
    for i, s in enumerate(segs):
        for k in ("take", "from", "to"):
            if k not in s:
                stop(f'segment {i + 1}: "{k}" is missing')
        if s["to"] <= s["from"]:
            stop(f'segment {i + 1} ({s["take"]}): "to" {s["to"]} is not after "from" {s["from"]}')
        if i and abs(s["from"] - segs[i - 1]["to"]) > 1e-6:
            stop(f'segment {i + 1} ({s["take"]}) starts at {s["from"]} s but the one before ends at '
                 f'{segs[i - 1]["to"]} s - the segments must follow each other without a gap or an overlap')
    t0, out, last = segs[0]["from"], [], None
    for i, s in enumerate(segs):
        take, tin = s["take"], float(s.get("in", 0.0))
        k0 = round((s["from"] - t0) * fps)
        frames = round((s["to"] - t0) * fps) - k0
        if frames < 1:
            stop(f'segment {i + 1} ({take}) is shorter than one frame')
        same = bool(last) and last["take"] == take
        joins = same and abs(tin - last["end_time"]) < JOIN
        # Source frames, not source times: cut times rarely sit on the take's frame grid, and two pieces of one take
        # then overlap by a frame (shown twice, then a jerk).
        n0 = last["end_frame"] if joins else round(tin * fps)
        if "out" in s:
            mode = s.get("mode", "soft")
            if mode not in MODES:
                stop(f'segment {i + 1} ({take}): unknown mode "{mode}" - one of {", ".join(MODES)}')
            if rife:
                mode = {"soft": "soft_rife", "even": "even_rife"}.get(mode, mode)
            if s["out"] <= tin:
                stop(f'segment {i + 1} ({take}): "out" {s["out"]} is not after "in" {tin}')
            n1 = n0 + max(1, round((s["out"] - tin) * fps))
            end_time = float(s["out"])
        else:
            if "mode" in s:
                stop(f'segment {i + 1} ({take}): "mode" needs "out" (the take second where the retimed piece ends)')
            mode, n1, end_time = "natural", n0 + frames, tin + (s["to"] - s["from"])
        have = (n1 - n0) / fps
        stretch = frames / fps / have
        limit = float(cut.get("max_stretch", 3.5))
        if not 1 / limit <= stretch <= limit:
            stop(f'segment {i + 1} ({take}): retimed x{stretch:.2f} - outside 1/{limit:g}..{limit:g} ("max_stretch")')
        if mode.startswith("soft") and frames / fps - have <= -have / 2:
            stop(f'segment {i + 1} ({take}): a soft speed-up to less than half the length would run backwards in '
                 'the middle - use "even"')
        if counts is not None:
            n = counts[take]
            if n1 > n:
                what = (f"the take has {n} frames, the piece needs frames {n0}..{n1 - 1}: it ends {n1 - n} frame(s) "
                        "too early")
                if mode == "natural":
                    stop(f'segment {i + 1} ({take}): {what}. Enter the take earlier, end the segment earlier, or '
                         'retime a piece with "out" - a piece padded with its last frame shows as a stutter')
                stop(f'segment {i + 1} ({take}): {what} ("out" is after the end of the take)')
        out.append({"i": i, "take": take, "k0": k0, "frames": frames, "n0": n0, "n1": n1, "mode": mode,
                    "have": have, "stretch": stretch, "joins": joins, "same": same, "in": tin,
                    "prev_end": last["end_time"] if same else None})
        last = {"take": take, "end_time": end_time, "end_frame": n1}
    return out, fps, t0


def select(pieces, cut, t_from, t_to):
    segs = cut["segments"]
    keep = [p for p in pieces if (t_from is None or segs[p["i"]]["from"] >= t_from - 1e-6)
            and (t_to is None or segs[p["i"]]["from"] < t_to - 1e-6)]
    if not keep:
        stop("no segment starts between --from and --to")
    return keep


# ------------------------------------------------------------------ RIFE in-between frames
def rife_piece(src, n0, n1, pre, fps, cache, tag):
    """A run of take frames n0..n1-1 with FACTOR x in-between frames as a video at fps * FACTOR. RIFE's picture k
    sits at source position k / FACTOR, so the plain multiple of the frame rate is the right rate."""
    exe = config.need("rife")
    model = config.get("rife_model") or str(Path(exe).parent / "rife-v4.6")
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{tag}_f{n0}_{n1}.mp4"
    spec = {"n0": n0, "n1": n1, "factor": FACTOR, "fps": fps, "pre": pre, "model": Path(model).name, "v": 1}
    if derived.fresh(target, [src], spec):
        return target
    with derived.build(target, [src], spec) as b, tempfile.TemporaryDirectory(dir=cache) as tmp:
        d_in, d_out = Path(tmp) / "in", Path(tmp) / "out"
        d_in.mkdir()
        d_out.mkdir()
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(src), "-vf",
                        f"{pre}trim=start_frame={n0}:end_frame={n1},setpts=PTS-STARTPTS,format=rgb24",
                        "-fps_mode", "passthrough", str(d_in / "%08d.png")], check=True)
        n = len(list(d_in.glob("*.png")))
        import gpu_lock
        gpu_lock.acquire("take_cut", model="rife")        # one GPU job at a time; waits for a running one
        try:
            r = subprocess.run([exe, "-i", str(d_in), "-o", str(d_out), "-n", str(n * FACTOR), "-m", model, "-g", "0"],
                               capture_output=True, text=True, errors="replace")
        finally:
            gpu_lock.release()
        got = len(list(d_out.glob("*.png")))
        if r.returncode or got < n * FACTOR:
            raise SystemExit(f"take_cut: RIFE failed ({r.returncode}, {got} of {n * FACTOR} pictures): "
                             f"{(r.stderr or r.stdout)[-400:]}")
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-framerate", f"{fps * FACTOR:.6f}", "-i", str(d_out / "%08d.png"),
                        "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(b.path)], check=True)
    print(f"   rife: {target.name} ({n} -> {n * FACTOR} pictures)")
    return target


# ------------------------------------------------------------------ the cut
def soft_curve(p, fps):
    """setpts expression: film time u = t + D * (t/H - sin(2 pi t/H) / (2 pi)); D = extra time, H = source length."""
    d, h = p["frames"] / fps - p["have"], p["have"]
    return f"setpts='(T+{d:.5f}*(T/{h:.5f}-sin(2*PI*T/{h:.5f})/(2*PI)))/TB'"


def rel(path, base):
    try:
        return Path(path).resolve().relative_to(base).as_posix()   # short paths: the command line has a length limit
    except ValueError:
        return str(path)


def cut_film(a):
    cut, base = load(a.cut)
    takes = sorted({s["take"] for s in cut["segments"] if "take" in s})
    missing = [t for t in takes if not (base / t).exists()]
    if missing:
        stop("take file(s) not found: " + ", ".join(missing[:8]))
    root = Path(a.picture_root).resolve() if a.picture_root else base
    if a.picture_root:
        lost = [t for t in takes if not (root / t).exists()]
        if lost:
            stop(f"not under --picture-root {a.picture_root}: " + ", ".join(lost[:8]))
    counts = {t: packet_frames(base / t) for t in takes}
    pieces, fps, _ = plan(cut, base, rife=a.rife, counts=counts)
    pieces = select(pieces, cut, a.t_from, a.t_to)
    segs = cut["segments"]
    w, h = (int(x) for x in a.size.lower().split("x")) if a.size else cut.get("size", [1280, 720])
    song = cut.get("song")
    sound = a.sound or ("song" if song else "takes")
    if sound in ("song", "both") and not song:
        stop(f'--sound {sound} needs "song" in {Path(a.cut).name}')
    if song and not (base / song).exists():
        stop(f"song file not found: {song}")
    total = sum(p["frames"] for p in pieces)
    t_start = segs[pieces[0]["i"]]["from"]
    out = Path(a.out).resolve() if a.out else base / (Path(a.cut).stem + ".mp4")
    k = 2
    while out.exists():                                   # a player may hold the old file: never overwrite
        out = out.with_name(f"{re.sub(r'_v\d+$', '', out.stem)}_v{k}{out.suffix}")
        k += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    cache = base / "cache" / "take_cut"
    cache.mkdir(parents=True, exist_ok=True)
    fit = cut.get("fit", {})
    pre = {t: ("" if abs((video_fps(root / t) or fps) - fps) < 0.01 else f"fps={fps:g},") for t in takes}

    inputs, vparts, aparts = [], [], []

    def add(path):
        inputs.extend(["-i", rel(path, base)])
        return len(inputs) // 2 - 1

    for j, p in enumerate(pieces):
        t, n0, n1, frames, mode = p["take"], p["n0"], p["n1"], p["frames"], p["mode"]
        crop = ""
        if t in fit:
            fw, fh, of_w, of_h = fit[t]
            crop = f"crop=iw*{fw}/{of_w}:ih*{fh}/{of_h}:0:0,"
        tail = f"{crop}scale={w}:{h},setsar=1"
        pad = f"tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},setpts=PTS-STARTPTS"
        if mode == "natural":
            vparts.append(f"[{add(root / t)}:v]{pre[t]}trim=start_frame={n0}:end_frame={n1},setpts=PTS-STARTPTS,"
                          f"{tail}[v{j}]")
        elif mode.endswith("_rife"):
            tag = re.sub(r"[^A-Za-z0-9]+", "_", f"{root.name}_{Path(t).with_suffix('').as_posix()}")
            piece = rife_piece(root / t, n0, min(n1 + HANDLE, counts[t]), pre[t], fps, cache, tag)
            retime = soft_curve(p, fps) if mode == "soft_rife" else f"setpts={p['stretch']:.5f}*(PTS-STARTPTS)"
            vparts.append(f"[{add(piece)}:v]setpts=PTS-STARTPTS,{retime},fps={fps:g}:round=up,{tail},{pad}[v{j}]")
        else:
            # a little MORE source than needed: the frame-count trim then ends on real frames
            src = f"[{add(root / t)}:v]{pre[t]}trim=start_frame={n0}:end_frame={n1 + HANDLE},setpts=PTS-STARTPTS,"
            if mode == "soft":
                retime = f"minterpolate=fps={fps * FACTOR:g}:{MINTERPOLATE},{soft_curve(p, fps)},fps={fps:g}:round=up"
            elif mode == "even" and p["stretch"] > 1.05:
                retime = f"setpts={p['stretch']:.5f}*PTS,minterpolate=fps={fps:g}:{MINTERPOLATE}"
            else:                                         # raw, or a change too small for computed frames
                retime = f"setpts={p['stretch']:.5f}*PTS,fps={fps:g}:round=up"
            vparts.append(f"{src}{retime},{tail},{pad}[v{j}]")
        if p["stretch"] > 1.001 or p["stretch"] < 0.999:
            print(f"   {t} {segs[p['i']]['from']:g}-{segs[p['i']]['to']:g} s: {mode}, x{p['stretch']:.2f}")
            if 1.001 < p["stretch"] <= 1.05 and mode in ("even", "raw"):
                print(f"      a stretch this small repeats one frame about every {round(1 / (p['stretch'] - 1))} frames "
                      "- enter the take earlier and let the piece run at natural speed instead")
        if sound in ("takes", "both"):
            want = frames / fps
            if has_audio(base / t):
                speed = 1 / p["stretch"]
                tempo = "".join(f"atempo={x:.5f}," for x in ([0.5, speed / 0.5] if speed < 0.5 else [speed]))
                aparts.append(f"[{add(base / t)}:a]atrim={n0 / fps:.5f}:{n0 / fps + p['have']:.5f},asetpts=PTS-STARTPTS,"
                              f"{tempo}aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={want:.5f},"
                              f"atrim=0:{want:.5f}[a{j}]")
            else:
                aparts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{want:.5f}[a{j}]")

    n = len(pieces)
    graph = vparts + [f"{''.join(f'[v{j}]' for j in range(n))}concat=n={n}:v=1:a=0,setpts=N/{fps:g}/TB[vout]"]
    audio_in = []
    if sound in ("song", "both"):
        audio_in = ["-ss", f"{t_start:.4f}", "-t", f"{total / fps:.4f}", "-i", rel(base / song, base)]
        amap = f"{len(inputs) // 2}:a:0"
    if sound in ("takes", "both"):
        graph += aparts + [f"{''.join(f'[a{j}]' for j in range(n))}concat=n={n}:v=0:a=1[aout]"]
    enc = [*h264(crf=a.crf, preset=a.preset), "-pix_fmt", "yuv420p", "-frames:v", str(total)]
    aenc = ["-c:a", "aac", "-b:a", "192k"]
    script = cache / f"{out.stem}_filter.txt"
    script.write_text(";\n".join(graph), encoding="utf-8")
    tmp = out.with_name(f".tmp.{out.name}")
    cmd = [ffmpeg(), "-v", "error", "-y", *inputs, *audio_in, script_option(), rel(script, base), "-map", "[vout]"]
    outs = [(tmp, out)]
    if sound == "takes":
        cmd += ["-map", "[aout]", *enc, *aenc, rel(tmp, base)]
    else:
        cmd += ["-map", amap, "-af", f"apad=whole_dur={total / fps:.4f}", *enc, *aenc, "-t", f"{total / fps:.4f}",
                rel(tmp, base)]
        if sound == "both":                               # the takes' own sound next to it, to hear what they sang
            wav = out.with_name(f".tmp.{out.stem}_takesound.wav")
            cmd += ["-map", "[aout]", rel(wav, base)]
    r = subprocess.run(cmd, cwd=str(base), capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise SystemExit(f"take_cut: ffmpeg failed:\n{r.stderr[-1500:]}\n(filter graph: {script})")
    if sound == "both":
        other = out.with_name(f"{out.stem}_takesound{out.suffix}")
        tmp2 = other.with_name(f".tmp.{other.name}")
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(tmp), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", *aenc, "-shortest", str(tmp2)], check=True)
        wav.unlink()
        outs.append((tmp2, other))
    for t_, o in outs:
        t_.replace(o)
    got = len(gray_frames(out, 16, 9))
    err = check_video(out)
    ok = got == total and not err
    print(f"{out.name}: {total / fps:.2f} s, {n} pieces, {got} of {total} frames "
          f"{'ok' if got == total else 'FRAME COUNT WRONG'}" + (f"; decode errors: {err[:200]}" if err else ""))
    for o in outs[1:]:
        print(f"{o[1].name}: the same picture with the takes' own sound")
    report_freezes(out, fps)
    print(f"next: take_cut.py seams {Path(a.cut).name} {out.name}   (every seam inside a take)")
    return 0 if ok else 1


# ------------------------------------------------------------------ diagnoses
def freeze_runs(path):
    """[first, last] film frames that repeat the frame before while there is motion around them."""
    a = gray_frames(path)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    hits = [i + 1 for i in range(len(d)) if d[i] < 0.08 and d[max(0, i - 3):i + 6].max() > 2.0]
    runs = []
    for f in hits:
        if runs and f - runs[-1][1] <= 1:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    return runs, len(d) + 1


def report_freezes(path, fps):
    runs, n = freeze_runs(path)
    print(f"{Path(path).name}: {n} frames, {len(runs)} freeze(s) next to motion")
    for f0, f1 in runs:
        print(f"   {f0 / fps:7.2f} s  frame {f0}: {f1 - f0 + 1} frame(s)")
    return runs


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def seams(a):
    cut, base = load(a.cut)
    pieces, fps, t0 = plan(cut, base, rife=False)
    pieces = select(pieces, cut, a.t_from, a.t_to)
    first = pieces[0]["k0"]
    d = np.abs(np.diff(gray_frames(a.film), axis=0)).mean(axis=(1, 2))
    faults = jumps = 0
    for p in pieces[1:]:
        if not p["same"]:
            continue                                      # a cut to another take: a cut, not a seam
        k = p["k0"] - first                               # first film frame of this piece
        when = mmss(cut["segments"][p["i"]]["from"] - t0)
        name = Path(p["take"]).name
        if not p["joins"]:
            jumps += 1
            print(f"{when}  jump    {name}: from {p['prev_end']:.2f} to {p['in']:.2f} s of the take "
                  f"({p['in'] - p['prev_end']:+.2f} s)")
            continue
        here = float(d[k - 1]) if 0 < k <= len(d) else 0.0
        base_ = float(np.median(np.concatenate([d[max(0, k - 6):k - 1], d[k:k + 5]]))) if k > 6 else 0.0
        flag = ""
        if here < 0.25 * base_ and base_ > 1.5:
            flag = "  << picture holds"
        elif here > 3 * base_ and here > 6:
            flag = "  << jerk"
        faults += bool(flag)
        print(f"{when}  smooth  {name}: motion at the seam {here:.1f}, around it {base_:.1f}{flag}")
    print(f"{jumps} designed jump(s) inside a take (viewers see them), {faults} smooth seam(s) that hold or jerk")
    return 1 if faults else 0


def trace(a):
    """Position of every film frame in the take, with a fraction for computed in-between frames."""
    fps = a.fps
    k0 = round(a.t_from * fps)
    f = gray_frames(a.film, 192, 108, max(0.0, k0 / fps - 0.001), a.t_to - a.t_from)
    s = gray_frames(a.take, 192, 108)
    if not len(f) or not len(s):
        stop("no frames read - check the files and the times")
    prev, bad = None, 0
    for i, x in enumerate(f):
        e = ((s - x) ** 2).mean(axis=(1, 2))
        j = int(e.argmin())
        pos = float(j)
        near = [q for q in (j - 1, j + 1) if 0 <= q < len(s)]
        q = min(near, key=lambda z: e[z])
        dist = float(((s[j] - s[q]) ** 2).mean())
        if dist > 1e-6:
            frac = min(max((e[j] - e[q] + dist) / (2 * dist), 0.0), 0.5)   # 0 at j, 1 at q (linear blend model)
            pos = j + frac * (q - j)
        step, flag = "", ""
        if prev is not None:
            step = f"{pos - prev:+.2f}"
            if pos - prev <= 0.05:
                flag = "  << holds" if pos - prev > -0.05 else "  << BACKWARDS"
            elif pos - prev > 1.3:
                flag = "  << skips"
            bad += bool(flag)
        print(f"{(k0 + i) / fps:8.3f} s  take frame {pos:7.2f}  {step}{flag}")
        prev = pos
    print(f"{len(f)} film frames, {bad} flagged (a healthy run has steps between about 0.3 = slow motion and 1.0)")
    return 1 if bad else 0


def video_size(path):
    r = subprocess.run([ffmpeg(), "-i", str(path)], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Video:.*?[ ,](\d{2,5})x(\d{2,5})[ ,\[]", r)
    return (int(m.group(1)), int(m.group(2))) if m else None


def patch(a):
    film = Path(a.film).resolve()
    spec_path = Path(a.patch).resolve()
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        stop(f"cannot read {spec_path.name}: {e}")
    base = spec_path.parent
    if not film.exists():
        stop(f"{film} not found")
    fps = float(spec.get("fps") or video_fps(film) or 24)
    size, n_film = video_size(film), packet_frames(film)
    parts = []
    for i, p in enumerate(spec.get("parts") or []):
        f = base / p.get("file", "")
        if not p.get("file") or not f.exists():
            stop(f'parts[{i}]: file {p.get("file")!r} not found')
        n, first = packet_frames(f), int(p.get("first", 0))
        lo, hi = int(p.get("from", first)), int(p.get("to", first + n))
        if not first <= lo < hi <= first + n:
            stop(f"parts[{i}] {f.name}: frames {lo}..{hi} asked, the piece holds film frames {first}..{first + n} "
                 f"({n} frames)")
        if video_size(f) != size:
            stop(f"parts[{i}] {f.name}: size {video_size(f)} is not the film's {size}")
        pf = video_fps(f)
        if pf and abs(pf - fps) > 0.01:
            stop(f"parts[{i}] {f.name}: {pf:g} fps, the film has {fps:g}")
        parts.append((lo, hi, first, f))
    if not parts:
        stop('"parts" is empty - nothing to replace')
    parts.sort(key=lambda x: x[0])
    for (_l0, h0, _, f0), (l1, _h1, _, f1) in zip(parts, parts[1:]):
        if l1 < h0:
            stop(f"{f0.name} (to {h0}) and {f1.name} (from {l1}) overlap")
    total = int(spec.get("frames") or max(n_film, parts[-1][1]))
    inputs, graph, labels, at = ["-i", str(film)], [], [], 0

    def piece(src, a0, a1):
        graph.append(f"[{src}:v]trim=start_frame={a0}:end_frame={a1},setpts=PTS-STARTPTS,setsar=1[p{len(labels)}]")
        labels.append(f"[p{len(labels)}]")

    for lo, hi, first, f in parts:
        if lo >= total:
            break
        if lo > at:
            if lo > n_film:
                stop(f"film frames {max(at, n_film)}..{lo} come from nowhere: the film has {n_film} frames and no part covers them")
            piece(0, at, lo)
        inputs += ["-i", str(f)]
        piece(len(inputs) // 2 - 1, lo - first, min(hi, total) - first)
        at = min(hi, total)
    if at < total:
        if total > n_film:
            stop(f"film frames {max(at, n_film)}..{total} come from nowhere: the film has {n_film} frames")
        piece(0, at, total)
    graph.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0,setpts=N/{fps:g}/TB[vout]")
    sound = base / spec["sound"] if spec.get("sound") else None
    if sound is not None and not sound.exists():
        stop(f'sound {spec["sound"]!r} not found')
    out = Path(a.out).resolve() if a.out else film.with_name(f"{film.stem}_patched{film.suffix}")
    stem, k = out.stem, 2
    while out.exists():                                   # results never overwrite
        out = out.with_name(f"{stem}_v{k}{out.suffix}")
        k += 1
    script = out.with_name(f".{out.stem}_filter.txt")
    script.write_text(";\n".join(graph), encoding="utf-8")
    tmp = out.with_name(f".tmp.{out.name}")
    cmd = [ffmpeg(), "-v", "error", "-y", *inputs]
    amap = None
    if sound is not None:
        cmd += ["-i", str(sound)]
        amap = f"{len(inputs) // 2}:a:0"
    elif has_audio(film):
        amap = "0:a:0"
    cmd += [script_option(), str(script), "-map", "[vout]"]
    if amap:
        cmd += ["-map", amap, "-af", f"apad=whole_dur={total / fps:.4f}", "-c:a", "aac", "-b:a", "256k"]
    cmd += [*h264(crf=a.crf, preset=a.preset), "-pix_fmt", "yuv420p", "-frames:v", str(total), "-t", f"{total / fps:.4f}", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    script.unlink(missing_ok=True)
    if r.returncode:
        raise SystemExit(f"take_cut: ffmpeg failed:\n{r.stderr[-1500:]}")
    tmp.replace(out)
    got, err = packet_frames(out), check_video(out)
    ok = got == total and not err
    used = sum(min(hi, total) - lo for lo, hi, _, _ in parts if lo < total)
    print(f"{out.name}: {total / fps:.2f} s, {got} of {total} frames {'ok' if got == total else 'FRAME COUNT WRONG'}, "
          f"{used} frames from {len(parts)} pieces, the rest from {film.name}"
          + (f"; sound {sound.name}" if sound else "") + (f"; decode errors: {err[:200]}" if err else ""))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cut", help="cut the film from takes_cut.json")
    c.add_argument("cut")
    c.add_argument("-o", "--out")
    c.add_argument("--from", dest="t_from", type=float, help="only the segments that start from this song second on")
    c.add_argument("--to", dest="t_to", type=float, help="... and before this one")
    c.add_argument("--sound", choices=("song", "takes", "both"), help='default: song when the list names one, else takes')
    c.add_argument("--picture-root", help="folder with the same take paths in another size (upscaled takes)")
    c.add_argument("--size", help="WxH of the film (default: \"size\" of the list)")
    c.add_argument("--rife", action="store_true", help="in-between frames from RIFE instead of ffmpeg minterpolate")
    c.add_argument("--crf", type=int, default=17)
    c.add_argument("--preset", default="medium")
    f = sub.add_parser("freezes", help="frozen frames next to motion")
    f.add_argument("film")
    f.add_argument("--fps", type=float, default=24)
    s = sub.add_parser("seams", help="every seam inside one take")
    s.add_argument("cut")
    s.add_argument("film")
    s.add_argument("--from", dest="t_from", type=float, help="as given to `cut` for this film")
    s.add_argument("--to", dest="t_to", type=float)
    t = sub.add_parser("trace", help="which take frame every film frame shows")
    t.add_argument("film")
    t.add_argument("take")
    t.add_argument("--from", dest="t_from", type=float, required=True, help="film seconds")
    t.add_argument("--to", dest="t_to", type=float, required=True)
    t.add_argument("--fps", type=float, default=24)
    p = sub.add_parser("patch", help="a finished film with some frame ranges replaced by other pieces")
    p.add_argument("film")
    p.add_argument("patch")
    p.add_argument("-o", "--out")
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--preset", default="medium")
    a = ap.parse_args()
    if a.cmd == "cut":
        return cut_film(a)
    if a.cmd == "patch":
        return patch(a)
    if a.cmd == "freezes":
        return 1 if report_freezes(a.film, a.fps) else 0
    if a.cmd == "seams":
        return seams(a)
    return trace(a)


if __name__ == "__main__":
    sys.exit(main())
