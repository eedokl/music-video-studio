# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Seamless multi-shot with MiniMax H3: a long continuous take built from several reference-to-video shots, each
"context" shot continuing the last 22 frames (~0.9 s) of the shot before (minimax_ref.py --context). The world can
change completely inside a shot (street -> sunflower field -> desert), the seams cannot be seen, and the length is
unlimited because the GPU only ever holds one shot. Method, prompt rules and the pilot: references/h3-context-chain.md.
**Test engine**: the H3 licence excludes the EU, UK, USA and South Korea, outputs included (references/models.md).

The chain is one JSON file (paths relative to it):
  {"refs": ["refs/face_sheet.jpg", "refs/close.jpg"],      <Picture 1..n> in every shot (identity only)
   "quality": "dev", "seed": 31, "frames": 156,              defaults for every shot (frames -> next 17k+5)
   "out": "multishot.mp4",
   "shots": [{"name": "s1", "prompt": "prompts/s1.txt"},                       first shot: a new set-up
             {"name": "s2", "prompt": "prompts/s2.txt", "mode": "context"},    continues s1
             {"name": "s3", "prompt": "prompts/s3.txt", "mode": "shot"},       a hard cut to a new set-up
             ...]}
  per shot also: "frames", "seed", "refs" (instead of the shared ones).

Takes go to <chain dir>/takes/<name>.mp4 (+ .json, _tail.mkv = lossless last 22 frames, check/<name>_strip.jpg).
A take that exists is kept. To redo one, use --redo NAME: the old take is moved to takes/alt/<name>_vN first,
and every following "context" shot is redone too (it started from the old frames) unless --keep-next.
The film: the shots joined, every context shot without its first 22 frames; <out>.seams.json lists the seams.

Usage:
  uv run h3_chain.py chain.json [--dry-run]           # check prompts + plan, render missing shots, join
  uv run h3_chain.py chain.json --redo s3 [--keep-next]
  uv run h3_chain.py chain.json --join-only
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import minimax_ref  # noqa: E402
from media import ffmpeg  # noqa: E402

C = minimax_ref.CONTEXT_FRAMES
MODES = ("shot", "context")
END_WORDS = re.compile(r"\b(ends|arrives|settles|comes to rest|stops|stands still|centered|slows down)\b", re.I)
SAME_WORDS = re.compile(r"\b(the same (woman|man|person|place|scene|room)|as before|as in the previous)\b", re.I)


def load(path):
    path = Path(path)
    c = json.loads(path.read_text(encoding="utf-8"))
    base = path.parent
    shots = c.get("shots") or []
    if not shots:
        raise SystemExit(f"{path}: no shots")
    names = set()
    for i, s in enumerate(shots):
        s.setdefault("name", f"s{i + 1}")
        if s["name"] in names:
            raise SystemExit(f"{path}: shot name {s['name']} twice")
        names.add(s["name"])
        s["mode"] = s.get("mode", "shot" if i == 0 else "context")
        if s["mode"] not in MODES:
            raise SystemExit(f"{path}: shot {s['name']} mode {s['mode']!r} - one of {', '.join(MODES)}")
        if i == 0 and s["mode"] == "context":
            raise SystemExit(f"{path}: the first shot has nothing to continue - mode 'shot'")
        p = base / s["prompt"]
        s["prompt_text"] = p.read_text(encoding="utf-8") if p.is_file() else s["prompt"]
        s["refs"] = [str(base / r) for r in (s.get("refs") or c.get("refs") or [])]
        if not s["refs"]:
            raise SystemExit(f"{path}: shot {s['name']} has no reference pictures")
        s["frames"] = minimax_ref.align(s.get("frames", c.get("frames", 156)))
        s["seed"] = s.get("seed", c.get("seed", 31))
    c["base"], c["shots"] = base, shots
    c["out"] = base / c.get("out", "multishot.mp4")
    return c


def check(c):
    """Prompt rules of a context chain (references/h3-context-chain.md). Returns a list of warnings."""
    warn, shots = [], c["shots"]
    for i, s in enumerate(shots):
        t, n = s["prompt_text"], s["name"]
        nxt = shots[i + 1] if i + 1 < len(shots) else None
        if "subject_definitions" not in t:
            warn.append(f"{n}: no subject_definitions - every shot must define its figures in full (the model "
                        "does not see the other prompts)")
        if SAME_WORDS.search(t):
            warn.append(f"{n}: '{SAME_WORDS.search(t).group(0)}' - describe identity and place again, the model "
                        "cannot see the shot before")
        if s["mode"] == "context" and not re.search(r"\bkeeps?\b", t, re.I):
            warn.append(f"{n}: context shot without a hold - open with 'the camera keeps the direction and framing "
                        "it arrived with, she keeps ...' and change nothing before ~2 s")
        if nxt and nxt["mode"] == "context":
            tail = t[-600:]
            m = END_WORDS.search(tail)
            if m:
                warn.append(f"{n}: '{m.group(0)}' near the end, but {nxt['name']} continues it - end in motion")
        if s["mode"] == "context" and s["frames"] < 124:
            warn.append(f"{n}: {s['frames']} frames - a context shot spends {C} of them on the hold")
    return warn


def take_path(c, s):
    return c["base"] / "takes" / f"{s['name']}.mp4"


def keep_old(mp4):
    """Move a take and its side files to takes/alt/<name>_vN (never overwrite a take)."""
    alt = mp4.parent / "alt"
    alt.mkdir(exist_ok=True)
    v = 1
    while (alt / f"{mp4.stem}_v{v}.mp4").exists():
        v += 1
    for f in mp4.parent.glob(mp4.stem + "*"):
        if f.is_file() and (f.stem == mp4.stem or f.stem.startswith(mp4.stem + "_")):
            os.replace(f, alt / f.name.replace(mp4.stem, f"{mp4.stem}_v{v}", 1))
    return v


def strip(mp4, dst, every=20):
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(mp4), "-vf",
                    f"select='not(mod(n\\,{every}))',scale=448:-1,tile=4x2", "-frames:v", "1", str(dst)], check=True)
    return dst


def render(c, names_to_do):
    prev = None
    for s in c["shots"]:
        mp4 = take_path(c, s)
        if s["name"] in names_to_do or not mp4.exists():
            ctx = prev if s["mode"] == "context" else None
            if ctx and not ctx.exists():
                raise SystemExit(f"{s['name']}: needs {ctx.name} first")
            print(f"=== {s['name']} ({s['mode']}, {s['frames']} frames, seed {s['seed']})", flush=True)
            minimax_ref.render(s["refs"], s["prompt_text"], mp4, quality=c.get("quality", "dev"), frames=s["frames"],
                               seed=s["seed"], context=ctx, meta={"chain_mode": s["mode"], "chain_shot": s["name"]})
            strip(mp4, c["base"] / "check" / f"{s['name']}_strip.jpg")
        prev = mp4


def join(c):
    """Shots in order; a context shot loses its first C frames (they repeat the end of the shot before)."""
    ins, parts, seams, t = [], [], [], 0.0
    for k, s in enumerate(c["shots"]):
        mp4 = take_path(c, s)
        n = minimax_ref.clips.read_meta(mp4).get("frames") if (mp4.with_suffix(".json")).exists() else None
        ins += ["-i", str(mp4)]
        cut = C if s["mode"] == "context" else 0
        parts.append(f"[{k}:v]trim=start_frame={cut},setpts=PTS-STARTPTS[v{k}]")
        if k:
            seams.append({"at": round(t, 3), "into": s["name"], "mode": s["mode"]})
        t += ((n or 0) - cut) / minimax_ref.FPS
    f = ";".join(parts) + ";" + "".join(f"[v{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[o]"
    out = c["out"]
    tmp = out.with_name(out.stem + ".encoding" + out.suffix)
    subprocess.run([ffmpeg(), "-y", "-v", "error", *ins, "-filter_complex", f, "-map", "[o]", "-c:v", "libx264",
                    "-crf", "15", "-pix_fmt", "yuv420p", str(tmp)], check=True)
    os.replace(tmp, out)
    out.with_suffix(".seams.json").write_text(json.dumps({"seconds": round(t, 3), "seams": seams}, indent=1),
                                              encoding="utf-8")
    return out, seams, t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chain", help="chain JSON (see above)")
    ap.add_argument("--redo", action="append", default=[], metavar="NAME",
                    help="render this shot again (old take -> takes/alt/); following context shots too")
    ap.add_argument("--keep-next", action="store_true",
                    help="with --redo: keep the following context shots (their seam will jump)")
    ap.add_argument("--join-only", action="store_true", help="only join the existing takes")
    ap.add_argument("--dry-run", action="store_true", help="check the prompts and print the plan, render nothing")
    a = ap.parse_args()
    c = load(a.chain)
    names = [s["name"] for s in c["shots"]]
    for r in a.redo:
        if r not in names:
            raise SystemExit(f"--redo {r}: no such shot ({', '.join(names)})")
    for w in check(c):
        print("WARN", w, flush=True)
    todo = set(a.redo)
    if a.redo and not a.keep_next:
        start = min(names.index(r) for r in a.redo)
        for s in c["shots"][start + 1:]:
            if s["mode"] != "context":
                break
            todo.add(s["name"])
    plan = [{"name": s["name"], "mode": s["mode"], "frames": s["frames"], "seed": s["seed"],
             "render": s["name"] in todo or not take_path(c, s).exists()} for s in c["shots"]]
    est = sum(minimax_ref.estimate(p["frames"], quality=c.get("quality", "dev"), spark=20) for p in plan if p["render"])
    film = sum(p["frames"] - (C if p["mode"] == "context" else 0) for p in plan) / minimax_ref.FPS
    print(json.dumps({"shots": plan, "film_seconds": round(film, 2), "estimate_s": est}, indent=1), flush=True)
    if a.dry_run:
        return
    if not a.join_only:
        for s in c["shots"]:
            if s["name"] in todo and take_path(c, s).exists():
                print(f"{s['name']}: old take kept as takes/alt/{s['name']}_v{keep_old(take_path(c, s))}.mp4")
        render(c, todo)
    out, seams, t = join(c)
    print(f"-> {out} ({t:.2f} s; seams at {', '.join(str(x['at']) for x in seams) or '-'})")


if __name__ == "__main__":
    sys.exit(main())
