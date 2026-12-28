# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==4.13.0.92"]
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
  per shot also: "frames", "seed", "refs" (instead of the shared ones), "places" (pictures of the place, appended
  after the refs: a shot that changes the place gets TWO, the place it starts in and the place it arrives at),
  "end_image" (a picture the take ends on; it is also appended to the refs - h3-context-chain.md).

  "handover": "latent"      (chain key) hand the held frames over as the locked latent of the shot before instead of as
                            pictures ("guide", minimax_ref.py --handover); every take then keeps its latents
  "drop": 17                with it: the last 17 frames of a shot that is continued are left out and drawn again (not
                            after a shot with an end_image: the film would never show that picture)
  Without "handover" a new chain uses latent + drop 17; a chain that already has takes goes on as those were made
  (takes from before this default: guide).

A sung chain (optional keys of the chain):
  "vocal": "vocals.wav"     the vocal stem of the whole song. Every shot gets its own slice, cut where the shot really
                            starts: a context shot 22 frames before the end of the shot before, so the held frames hear
                            the same words again. A slice without a voice is rendered silent ("sung": true/false on a
                            shot decides by hand). The prompt must name <Audio 1>; --dry-run prints every start.
  "song": "song.wav"        the mix, laid under the joined film
  "song_start": 0.0         where in the song the chain starts
  "audio_mode": "ref", "lock": "on"      as in minimax_ref.py

Checks after every take (numbers and limits: chain_check.py):
  "check": {"cut": 0.25, "motion": 23, "tries": 3}    a hard cut inside the take or a hectic camera = the take is set
                            aside and rendered again with the next seed; if none passes, the calmest one without a cut
                            is kept and reported. "check": false = measure and report only.
  "approve": 2              how many takes may be waiting for a look. A fault that no number shows (somebody appears out
                            of nothing, walks through glass) costs every later take, so the run stops there and writes
                            <out>_so_far.mp4; look at check/<name>_sheet.jpg, then --approve NAME and start it again.

Takes go to <chain dir>/takes/<name>.mp4 (+ .json, _tail.mkv = lossless last 22 frames, check/<name>_sheet.jpg).
A take that exists is kept. To redo one, use --redo NAME: the old take is moved to takes/alt/<name>_vN first,
and every following "context" shot is redone too (it started from the old frames) unless --keep-next.
The film: the shots joined, every context shot without its first 22 frames; <out>.seams.json lists the seams.

Usage:
  uv run h3_chain.py chain.json [--dry-run]           # check prompts + plan, render missing shots, join
  uv run h3_chain.py chain.json --redo s3 [--keep-next]
  uv run h3_chain.py chain.json --approve s3 [--approve s4]   # looked at and good; then renders on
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
import chain_check  # noqa: E402
import minimax_ref  # noqa: E402
from media import decode, ffmpeg  # noqa: E402

C = minimax_ref.CONTEXT_FRAMES
MODES = ("shot", "context")
END_WORDS = re.compile(r"\b(ends|arrives|settles|comes to rest|stops|stands still|centered|slows down)\b", re.I)
CHECK = {"cut": chain_check.CUT, "motion": chain_check.HECTIC, "tries": 3}
VOICE = 0.01            # RMS of 20 ms of the vocal stem (-40 dB): a voice sounds
VOICE_MIN = 0.8         # seconds of voice that make a shot a sung one (a last breath of the line before had 0.36)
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
        s["places"] = [str(base / r) for r in s.get("places", [])]
        s["refs"] += s["places"]
        if s.get("end_image"):
            s["end_image"] = str(base / s["end_image"])
            if not Path(s["end_image"]).is_file():
                raise SystemExit(f"{path}: shot {s['name']}: end_image {s['end_image']} not found")
            if s["end_image"] not in s["refs"]:
                s["refs"].append(s["end_image"])
        if len(s["refs"]) > 9:
            raise SystemExit(f"{path}: shot {s['name']} has {len(s['refs'])} pictures, H3 takes 9")
        s["frames"] = minimax_ref.align(s.get("frames", c.get("frames", 156)))
        s["seed"] = s.get("seed", c.get("seed", 31))
    c["base"], c["shots"] = base, shots
    c["out"] = base / c.get("out", "multishot.mp4")
    for key in ("vocal", "song"):
        if c.get(key):
            c[key] = base / c[key]
            if not c[key].is_file():
                raise SystemExit(f"{path}: {key} {c[key]} not found")
    k = c.get("check", {})
    c["check"] = None if k is False else {**CHECK, **(k if isinstance(k, dict) else {})}
    if c["check"] and int(c["check"]["tries"]) < 1:
        raise SystemExit(f"{path}: check.tries must be 1 or more")
    if c.get("approve") is not None and (c["approve"] is True or int(c["approve"]) < 1):
        raise SystemExit(f"{path}: approve = how many takes may wait for a look, 1 or more")
    if "handover" not in c:
        c["handover"], drop = default_handover(c)
        c.setdefault("drop", drop)
    c["drop"] = int(c.get("drop", 0))
    if c["handover"] not in minimax_ref.HANDOVERS or c["drop"] not in minimax_ref.DROPS:
        raise SystemExit(f"{path}: handover {c['handover']!r} / drop {c['drop']}: one of {minimax_ref.HANDOVERS} / "
                         f"{minimax_ref.DROPS}")
    if c["drop"] and c["handover"] != "latent":
        raise SystemExit(f"{path}: drop needs \"handover\": \"latent\"")
    for i, s in enumerate(shots):           # frames of the shot before that are left out and drawn again by this one
        s["drop"] = c["drop"] if s["mode"] == "context" and not shots[i - 1].get("end_image") else 0
    schedule(c)
    return c


def default_handover(c):
    """(handover, drop) of a chain that does not say: the new default, or what its takes (set-aside ones too) used."""
    takes, seen = c["base"] / "takes", False
    for s in c["shots"]:
        n = s["name"]
        for mp4 in [takes / f"{n}.mp4", *(takes / "alt").glob(f"{n}_v*.mp4")]:
            if not mp4.exists():
                continue
            seen = True
            meta = minimax_ref.clips.read_meta(mp4) if mp4.with_suffix(".json").exists() else {}
            if meta.get("chain_handover"):
                return meta["chain_handover"], int(meta.get("chain_drop", 0))
    return ("guide", 0) if seen else ("latent", 17)


def back(s):
    """Frames a context shot starts before the end of the take before it."""
    return C + s["drop"] if s["mode"] == "context" else 0


def used(shots, k, n):
    """(first frame, end frame) of shot k in the film: without the held frames, without the dropped end."""
    nxt = shots[k + 1] if k + 1 < len(shots) else None
    return C if shots[k]["mode"] == "context" else 0, n - (nxt["drop"] if nxt else 0)


def frames_of(c, s):
    """Frames of the finished take, else the planned ones."""
    mp4 = take_path(c, s)
    meta = minimax_ref.clips.read_meta(mp4) if mp4.exists() and mp4.with_suffix(".json").exists() else {}
    return meta.get("frames") or s["frames"]


def schedule(c):
    """s["start"]: where in the song the take of every shot starts, from the real lengths of the takes before it;
    s["sung"]: does the vocal stem sound in it."""
    t = float(c.get("song_start", 0.0))
    if c.get("vocal") and "voice" not in c:
        a = decode(c["vocal"], 16000)
        n = len(a) // 320
        c["voice"] = (a[:n * 320].reshape(n, 320).astype("float64") ** 2).mean(1) ** 0.5 > VOICE
    for s in c["shots"]:
        s["start"] = t - back(s) / minimax_ref.FPS
        end = s["start"] + s["frames"] / minimax_ref.FPS
        if "voice" in c:
            heard = c["voice"][int(max(0.0, s["start"]) * 50):int(end * 50)].sum() / 50
            s["sung_now"] = bool(s.get("sung", heard >= VOICE_MIN))
        else:
            s["sung_now"] = False
        t = s["start"] + frames_of(c, s) / minimax_ref.FPS


def vocal_slice(c, s):
    """The vocal of one shot -> audio/<name>.wav, padded to the length of the take."""
    dst = c["base"] / "audio" / f"{s['name']}.wav"
    dst.parent.mkdir(exist_ok=True)
    dur = s["frames"] / minimax_ref.FPS
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-ss", f"{s['start']:.4f}", "-i", str(c["vocal"]), "-af",
                    f"apad=whole_dur={dur:.4f}", "-t", f"{dur:.4f}", "-ac", "2", "-ar", "48000", str(dst)], check=True)
    return dst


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
        if s["sung_now"] and "<Audio 1>" not in t:
            warn.append(f"{n}: sung (song {s['start']:.2f} s) but the prompt does not name <Audio 1>")
        if not s["sung_now"] and "<Audio 1>" in t:
            warn.append(f"{n}: the prompt names <Audio 1>, but the shot gets no vocal")
        top = max((int(x) for x in re.findall(r"<Picture (\d+)>", t)), default=0)
        if top > len(s["refs"]):
            warn.append(f"{n}: <Picture {top}> in the prompt, but only {len(s['refs'])} pictures")
        before = shots[i - 1]["places"] if i else []
        if s["mode"] == "context" and before and s["places"] and s["places"][0] != before[-1]:
            warn.append(f"{n}: starts in {Path(before[-1]).name} but its first place picture is "
                        f"{Path(s['places'][0]).name} - give the starting place first, then the new one (with the new "
                        "one alone H3 cuts straight to it)")
        if s["mode"] == "context" and s["frames"] < 124:
            warn.append(f"{n}: {s['frames']} frames - a context shot adds only {s['frames'] - back(s)} of them to the film")
    if len(shots) > 4 and not c.get("approve"):
        warn.append(f"chain: {len(shots)} shots without \"approve\" - a fault nobody looked at is built into every "
                    "later take")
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
        if f.is_file() and (f.stem == mp4.stem or f.stem.startswith((mp4.stem + "_", mp4.stem + "."))):
            os.replace(f, alt / f.name.replace(mp4.stem, f"{mp4.stem}_v{v}", 1))
    return v


def bring_back(mp4, v):
    """The set-aside version v becomes the current take again."""
    for f in (mp4.parent / "alt").glob(f"{mp4.stem}_v{v}*"):
        rest = f.name[len(f"{mp4.stem}_v{v}"):]
        if rest[:1] in (".", "_"):
            os.replace(f, mp4.parent / (mp4.stem + rest))


def ok_file(c, s):
    return take_path(c, s).with_suffix(".ok")


def waiting(c, upto):
    """Names of the finished takes before shot `upto` that nobody has approved yet."""
    return [s["name"] for s in c["shots"][:upto] if take_path(c, s).exists() and not ok_file(c, s).exists()]


def measure(c, s, prev):
    mp4 = take_path(c, s)
    r = chain_check.measure(mp4)
    chain_check.sheet(mp4, c["base"] / "check" / f"{s['name']}_sheet.jpg", prev if s["mode"] == "context" else None)
    return r


def render_one(c, s, prev):
    """One shot; with "check" a take with a cut inside or a hectic camera is set aside and tried with the next seed."""
    mp4, lim = take_path(c, s), c["check"]
    tries = int(lim["tries"]) if lim else 1
    audio = vocal_slice(c, s) if s["sung_now"] else None
    tried = []
    for seed in range(s["seed"], s["seed"] + tries):
        if mp4.exists():
            tried[-1]["v"] = keep_old(mp4)
        print(f"=== {s['name']} ({s['mode']}, {s['frames']} frames, seed {seed}, song {s['start']:.3f} s, "
              f"{'sung' if audio else 'silent'})", flush=True)
        minimax_ref.render(s["refs"], s["prompt_text"], mp4, quality=c.get("quality", "dev"), frames=s["frames"],
                           seed=seed, context=prev if s["mode"] == "context" else None, audio=audio,
                           mode=c.get("audio_mode", "ref") if audio else None,
                           lock=c.get("lock", "on") if audio else "off", end_image=s.get("end_image"),
                           handover=c["handover"], drop=s["drop"],
                           keep_latent=c["handover"] == "latent",
                           meta={"chain_mode": s["mode"], "chain_shot": s["name"], "song_start": round(s["start"], 4),
                                 "chain_handover": c["handover"], "chain_drop": c["drop"]})
        r = measure(c, s, prev)
        faults = chain_check.faults(r, lim["cut"], lim["motion"]) if lim else []
        print(f"{s['name']} seed {seed}: {chain_check.line(r)} - {'; '.join(faults) or 'ok'}", flush=True)
        if not faults:
            return
        tried.append({"seed": seed, "cut": r["cut"] > lim["cut"], "motion": r["motion"]})
    best = min(tried, key=lambda x: (x["cut"], x["motion"]))
    if best is not tried[-1]:
        keep_old(mp4)
        bring_back(mp4, best["v"])
        measure(c, s, prev)
    print(f"WARN {s['name']}: no seed passed the check, kept seed {best['seed']}", flush=True)


def render(c, names_to_do):
    """Returns True when every shot is there, False when the run stopped for a look."""
    prev = None
    for i, s in enumerate(c["shots"]):
        mp4 = take_path(c, s)
        if s["name"] in names_to_do or not mp4.exists():
            if s["mode"] == "context" and not prev.exists():
                raise SystemExit(f"{s['name']}: needs {prev.name} first")
            w = waiting(c, i)
            if c.get("approve") and len(w) >= int(c["approve"]):
                print(f"STOP before {s['name']}: look at check/<name>_sheet.jpg of {', '.join(w)}, then "
                      f"--approve {w[0]} (good) or --redo {w[0]}", flush=True)
                return False
            schedule(c)                                          # the takes before it have their real length now
            render_one(c, s, prev)
        prev = mp4
    return True


def join(c, shots=None, out=None):
    """Shots in order; a context shot loses its first C frames (they repeat the end of the shot before)."""
    ins, parts, seams, t = [], [], [], 0.0
    shots, out = shots or c["shots"], out or c["out"]
    for k, s in enumerate(shots):
        mp4 = take_path(c, s)
        n = frames_of(c, s)
        ins += ["-i", str(mp4)]
        a, b = used(shots, k, n)
        parts.append(f"[{k}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[v{k}]")
        if k:
            seams.append({"at": round(t, 3), "into": s["name"], "mode": s["mode"]})
        t += (b - a) / minimax_ref.FPS
    f = ";".join(parts) + ";" + "".join(f"[v{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[o]"
    tmp = out.with_name(out.stem + ".encoding" + out.suffix)
    snd = []
    if c.get("song"):
        ins += ["-ss", f"{float(c.get('song_start', 0.0)):.4f}", "-i", str(c["song"])]
        snd = ["-map", f"{len(parts)}:a", "-c:a", "aac", "-b:a", "320k", "-t", f"{t:.4f}"]
    subprocess.run([ffmpeg(), "-y", "-v", "error", *ins, "-filter_complex", f, "-map", "[o]", *snd, "-c:v", "libx264",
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
    ap.add_argument("--approve", action="append", default=[], metavar="NAME",
                    help="this take was looked at and is good (takes/NAME.ok); the run goes on")
    ap.add_argument("--join-only", action="store_true", help="only join the existing takes")
    ap.add_argument("--dry-run", action="store_true", help="check the prompts and print the plan, render nothing")
    a = ap.parse_args()
    c = load(a.chain)
    names = [s["name"] for s in c["shots"]]
    for r in a.redo:
        if r not in names:
            raise SystemExit(f"--redo {r}: no such shot ({', '.join(names)})")
    for r in a.approve:
        s = next((s for s in c["shots"] if s["name"] == r), None)
        if s is None or not take_path(c, s).exists():
            raise SystemExit(f"--approve {r}: no such take")
    both = set(a.approve) & set(a.redo)
    if both:
        raise SystemExit(f"--approve and --redo for the same shot: {', '.join(sorted(both))}")
    for w in check(c):
        print("WARN", w, flush=True)
    todo = set(a.redo)
    if a.redo and not a.keep_next:
        start = min(names.index(r) for r in a.redo)
        for s in c["shots"][start + 1:]:
            if s["mode"] != "context":
                break
            todo.add(s["name"])
    plan = [{"name": s["name"], "mode": s["mode"], "frames": s["frames"], "seed": s["seed"], "drop": s["drop"],
             "song_start": round(s["start"], 3), "sung": s["sung_now"], "end_image": s.get("end_image"),
             "render": s["name"] in todo or not take_path(c, s).exists()} for s in c["shots"]]
    est = sum(minimax_ref.estimate(p["frames"], quality=c.get("quality", "dev"), spark=20) for p in plan if p["render"])
    film = sum(b - a for a, b in (used(plan, k, p["frames"]) for k, p in enumerate(plan))) / minimax_ref.FPS
    print(json.dumps({"handover": c["handover"], "drop": c["drop"], "shots": plan, "film_seconds": round(film, 2), "estimate_s": est}, indent=1), flush=True)
    if a.dry_run:
        return
    for r in a.approve:
        (c["base"] / "takes" / f"{r}.ok").touch()
    if not a.join_only:
        for s in c["shots"]:
            if s["name"] in todo and take_path(c, s).exists():
                print(f"{s['name']}: old take kept as takes/alt/{s['name']}_v{keep_old(take_path(c, s))}.mp4")
        if not render(c, todo):
            done = []
            for s in c["shots"]:
                if not take_path(c, s).exists():
                    break
                done.append(s)
            out, _, t = join(c, done, c["out"].with_name(c["out"].stem + "_so_far" + c["out"].suffix))
            print(f"-> {out} ({t:.2f} s so far, {len(done)} of {len(c['shots'])} shots)")
            return 3
    out, seams, t = join(c)
    print(f"-> {out} ({t:.2f} s; seams at {', '.join(str(x['at']) for x in seams) or '-'})")


if __name__ == "__main__":
    sys.exit(main())
