# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Seedance 2.5 takes on Higgsfield through the higgsfield CLI: hosted, PAID per second, the start image, the prompt
and a piece of the vocal leave the machine. Guide: references/seedance.md.

  uv run seedance.py cost    <work> [take ...]            price of each take (free; nothing is generated)
  uv run seedance.py make    <work> <take>                ONE take: dry run - shows the job and its price
  uv run seedance.py make    <work> <take> --send --confirm-credits 12      really generates it
  uv run seedance.py keep    <work> <take> <n> [--note "why"] [--reject]   mark draft n as the kept one / note a reason
  uv run seedance.py probe   <work> <take> [--slice from:to] [--send --confirm-credits 2]
                                                          does the audio check accept this piece of the vocal? (mini model)
  uv run seedance.py upscale <work> <file ...> [--version standard|pro] [--send --confirm-credits N]
  uv run seedance.py list    <work>                       what was made, kept, rejected

Nothing is sent without BOTH --send and --confirm-credits <the price the dry run printed>: the number is the user's
release for exactly this job. `make` takes one take per call - look at it before the next. A job the service
rejects (status nsfw, ip_detected) is reported and never retried or reworded by this script: tell the user what was
rejected and let them decide (other slice boundaries via "slice", a silent take, another line).
Login, keys and balance stay with the CLI (`higgsfield auth login`, done by the user); this script reads and stores
none of them.

<work>/seedance/takes.json (paths relative to <work>, times in song seconds):
  {"vocals": "stems/vocals.wav", "sheet": "analysis/song_sheet.json", "pre": 0.2, "aspect": "16:9",
   "takes": {"07": {"from": 29.8, "to": 32.9, "image": "ai/start/07.png", "prompt": "The woman in @Image1 sings
                    @Audio1 ... [[30.4]]: she lifts the pot ..."},
             "14b": {"from": 69.5, "to": 72.3, "frame_of": {"take": "seedance/takes/14_d1.mp4", "at": 3.95},
                     "slice": [69.2, 4], "prompt": "..."},
             "18a": {"from": 93.2, "to": 96.0, "image": "ai/start/18.png", "audio": false, "prompt": "..."}}}
  prompt      text or a .txt path; "[[30.4]]" (a song second) becomes the take second ("0.8 s")
  image       the start image = @Image1;  "refs": [more images] = @Image2 ...
  pick        instead of image: the start image picked for this key in <work>/selection.json ("start")
  shot        with top-level "deliver": "ai/seedance" a finished take is also copied to <deliver>/<shot>_<image tag>_d<n>.mp4
              with a clip json (song_start, fps, shot) - the form the take pages and pickers of this plugin read
  frame_of    instead of image: the frame of another take the cut leaves on (a continuation take)
  audio       false = no vocal reference (a silent or acted take)
  slice       [start, seconds]: own boundaries for the piece of the vocal (when the audio check rejects the default)
  sing        only this many seconds of the vocal, then silence up to the take length (a pause stays a pause)
The piece of the vocal starts "pre" seconds before "from" and is always exactly as long as the take (whole seconds,
4 at least): a shorter piece is stretched over the take. With "sheet" the words it runs on into are named in the
prompt. Results: seedance/takes/<take>_d<n>.mp4 (with the model's sound, also saved as <take>_d<n>_model.flac),
the record seedance/log.json, upscaled files under up/.
Machine: config key `higgsfield` (the CLI; the real binary next to the npm shim is used).
"""
import argparse
import json
import math
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

MODEL, MINI = "seedance_2_5", "seedance_2_0_mini"
REJECTED = ("nsfw", "ip_detected")
HARMLESS = "@Image1 sings @Audio1, lip-syncing exactly. Locked camera. No cuts."
EXIT_REFUSED, EXIT_REJECTED = 3, 4


def stop(msg, code=2):
    print("seedance: " + msg, file=sys.stderr)
    raise SystemExit(code)


# ------------------------------------------------------------------ the CLI
def cli():
    """Command list of the higgsfield CLI. The npm shim is a .cmd that mangles prompts of several lines, so the real
    binary next to it is used. A .py path is run with this Python (the e2e tests put a stand-in there)."""
    shim = config.get("higgsfield")
    if not shim:
        stop("the higgsfield CLI was not found - the user installs it (npm i -g @higgsfield/cli), logs in with "
             "`higgsfield auth login`, then: check_tools.py --set higgsfield=<path>")
    p = Path(shim)
    if p.suffix == ".py":
        return [sys.executable, str(p)]
    for real in (p.parent / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe",
                 p.parent / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf"):
        if real.exists():
            return [str(real)]
    return [shim]


def hf(work, *args):
    r = subprocess.run([*cli(), *[str(a) for a in args]], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(work))
    return r.returncode, (r.stdout + r.stderr).strip()


def price(work, args):
    """Credits of a job from `generate cost` (free), or None when the CLI gives no number."""
    code, out = hf(work, "generate", "cost", *args)
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*credits", out)
    return (float(m.group(1)) if m and code == 0 else None), out


def job_result(out):
    """(status, job id, result url) from the JSON a `generate create --json` prints."""
    try:
        data = json.loads(out[out.index("["):] if out.lstrip().startswith("[") else out[out.index("{"):])
        first = data[0] if isinstance(data, list) else data
        return first.get("status"), first.get("id"), first.get("result_url")
    except (ValueError, IndexError, AttributeError):
        g = lambda k: (re.search(rf'"{k}":\s*"([^"]+)"', out) or [None, None])[1]   # noqa: E731
        return g("status"), g("id"), g("result_url")


# ------------------------------------------------------------------ the record
class Work:
    def __init__(self, folder):
        self.dir = Path(folder).resolve()
        self.sd = self.dir / "seedance"
        f = self.sd / "takes.json"
        if not f.exists():
            stop(f"{f} not found - see the format in `seedance.py --help`")
        try:
            self.cfg = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            stop(f"{f.name}: {e}")
        self.takes = self.cfg.get("takes") or {}
        self.logf = self.sd / "log.json"

    def take(self, tid):
        if tid not in self.takes:
            stop(f'take "{tid}" is not in seedance/takes.json (known: {", ".join(sorted(self.takes)) or "none"})')
        return self.takes[tid]

    def log(self):
        return json.loads(self.logf.read_text(encoding="utf-8")) if self.logf.exists() else []

    def add(self, entry):
        rec = self.log()
        rec.append(entry)
        tmp = self.logf.with_name(self.logf.name + ".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.logf)

    def save(self, rec):
        self.logf.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")

    def rel(self, p):
        return Path(p).resolve().relative_to(self.dir).as_posix()


def ffmpeg(*args):
    subprocess.run([config.need("ffmpeg"), "-v", "error", "-y", *[str(a) for a in args]], check=True)


# ------------------------------------------------------------------ one take -> the job
def model_sound(mp4):
    """The sound the model delivered inside the take, also as <take>_model.flac (as minimax.py / minimax_ref.py do).
    -> the flac, or None when the file has no sound track. Never fails a paid take."""
    flac = Path(mp4).with_name(Path(mp4).stem + "_model.flac")
    r = subprocess.run([config.need("ffmpeg"), "-v", "error", "-y", "-i", str(mp4), "-vn", "-c:a", "flac", str(flac)],
                       capture_output=True)
    if r.returncode or not flac.exists() or flac.stat().st_size < 1000:
        flac.unlink(missing_ok=True)
        return None
    return flac


def build(w, tid, write=True):
    """(CLI options of the job, facts for the record). Writes the prompt file, the piece of the vocal and - for a
    continuation take - the start frame. Costs nothing."""
    s = w.take(tid)
    for k in ("from", "to", "prompt"):
        if k not in s:
            stop(f'take "{tid}": "{k}" is missing')
    with_audio = s.get("audio", True)
    pre = float(w.cfg.get("pre", 0.2)) if with_audio else 0.0
    start = max(0.0, s["from"] - pre)
    duration = max(4, math.ceil(s["to"] - start - 1e-6))
    own_slice = "slice" in s
    if own_slice:
        start, duration = float(s["slice"][0]), int(s["slice"][1])
    if duration > 15:
        stop(f'take "{tid}" would be {duration} s long - Seedance takes are 4 to 15 s, and sung ones drift beyond about 8 s')
    text = s["prompt"]
    if text.endswith(".txt") and (w.dir / text).exists():
        text = (w.dir / text).read_text(encoding="utf-8").strip()
    text = re.sub(r"\[\[([0-9.]+)\]\]", lambda m: f"{max(0.0, float(m.group(1)) - start):.1f} s", text)
    notes = []
    if with_audio and duration > 8:
        notes.append(f"{duration} s with singing: beyond about 8 s the lip sync drifts - one line per take is safer")
    words = []
    sheet = w.cfg.get("sheet")
    if with_audio and sheet and (w.dir / sheet).exists():
        words = json.loads((w.dir / sheet).read_text(encoding="utf-8")).get("words", [])
    if with_audio and words and "sing" not in s:
        before = " ".join(x["word"] for x in words if start - 0.05 <= x["t"] < s["from"] - 0.25)
        after = " ".join(x["word"] for x in words if s["to"] - 0.05 <= x["t"] < start + duration - 0.15)
        if own_slice and before:
            text += ("\n\n@Audio1 begins with the end of the line before; from 0.0 s the same singer lip-syncs these "
                     f'words first: "{before}"')
        if after:           # the piece fills the whole take, so the mouth needs something true to do there
            text += (f"\n\nAfter that, from {s['to'] - start:.1f} s, @Audio1 runs on and the same singer keeps "
                     f'lip-syncing the next words exactly in time while the action simply continues: "{after}"')
    elif with_audio and duration - (s["to"] - start) > 0.5 and "sing" not in s:
        notes.append('the piece of the vocal runs on past "to" (it must fill the take) - name the words it runs into '
                     'in the prompt, or give "sheet" so they are added')
    pf = w.sd / "prompts" / f"{tid}.json"
    image = s.get("image")
    if "frame_of" in s:
        image = f"seedance/start/{tid}.png"
    elif not image and s.get("pick"):
        sel = w.dir / "selection.json"
        sj = json.loads(sel.read_text(encoding="utf-8")) if sel.exists() else {}
        image = dict(sj.get("start") or {}, **((sj.get("manual") or {}).get("start") or {})).get(s["pick"])
        if not image:
            stop(f'take "{tid}": no start image is picked for "{s["pick"]}" yet (selection.json) - make and pick the '
                 "start images first")
    if not image:
        stop(f'take "{tid}": "image" (the start image), "pick" or "frame_of" is missing')
    opts = [MODEL, "--mode", "omni_reference", "--prompt", f"@{w.rel(pf)}", "--duration", str(duration),
            "--resolution", "720p", "--aspect_ratio", w.cfg.get("aspect", "16:9"), "--generate_audio", "true",
            "--draft", "true", "--start-image", image]
    for ref in s.get("refs", []):
        opts += ["--image-references", ref]
    wav = w.sd / "audio" / f"{tid}.wav"
    if with_audio:
        if not w.cfg.get("vocals") or not (w.dir / w.cfg["vocals"]).exists():
            stop(f'take "{tid}" sings, but "vocals" (the isolated lead vocal) is missing in seedance/takes.json')
        opts += ["--audio-references", w.rel(wav)]
    if write:
        for d in (pf.parent, wav.parent, w.sd / "start", w.sd / "takes"):
            d.mkdir(parents=True, exist_ok=True)
        # a value that starts with "@" is read by the CLI as a JSON file - and prompts start with "@Image1"
        pf.write_text(json.dumps(text, ensure_ascii=False), encoding="utf-8")
        if "frame_of" in s:
            src = w.dir / s["frame_of"]["take"]
            if not src.exists():
                stop(f'take "{tid}": frame_of take {s["frame_of"]["take"]} not found')
            ffmpeg("-ss", s["frame_of"]["at"], "-i", src, "-frames:v", "1", "-update", "1", w.dir / image)
        elif not (w.dir / image).exists():
            stop(f'take "{tid}": start image {image} not found')
        if with_audio:
            sing = float(s.get("sing", duration))
            ffmpeg("-ss", f"{start:.3f}", "-t", f"{sing:.3f}", "-i", w.dir / w.cfg["vocals"], "-af",
                   f"apad=whole_dur={duration}", "-ar", "44100", "-ac", "2", wav)
    return opts, {"slice_from": round(start, 3), "duration": duration, "audio": bool(with_audio), "image": image}, notes, text


def deliver(w, tid, n, info, src, text, job):
    """Copy a finished take to the project's take folder with the clip json the plugin's pickers read."""
    s, folder = w.take(tid), w.cfg.get("deliver")
    if not folder or not s.get("shot"):
        return None
    tag = Path(info["image"]).stem.split("_")[-1]
    out = w.dir / folder / f"{s['shot']}_{tag}_d{n}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(Path(src).read_bytes())
    flac = model_sound(out)
    meta = {"kind": "seedance", "fps": 24, **({"model_sound": flac.name} if flac else {}), "delay_frames": 0, "song_start": info["slice_from"],
            "lead_in": round(s["from"] - info["slice_from"], 3), "shot": s["shot"], "image": info["image"],
            "prompt": text, "job_id": job}
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return w.rel(out)


def release(a, credits, what):
    """True when the user's release covers exactly this job; prints the dry run otherwise."""
    if credits is None:
        stop(f"the CLI gave no price for {what} - nothing is sent without a price", EXIT_REFUSED)
    if not a.send:
        print(f"DRY RUN - nothing was sent. {what}: {credits:g} credits.\n"
              f"Ask the user; with their OK run again with:  --send --confirm-credits {credits:g}")
        return False
    if a.confirm_credits is None or abs(a.confirm_credits - credits) > 0.005:
        stop(f"{what} costs {credits:g} credits, --confirm-credits says "
             f"{'nothing' if a.confirm_credits is None else format(a.confirm_credits, 'g')} - not sent. The number is "
             "the user's release for exactly this price.", EXIT_REFUSED)
    return True


def create(w, opts, timeout="30m"):
    code, out = hf(w.dir, "generate", "create", *opts, "--wait", "--wait-timeout", timeout, "--wait-interval", "10s",
                   "--json")
    status, job, url = job_result(out)
    if code != 0 and not status:
        return "failed", None, None, out[-300:]
    return status or "?", job, url, ""


def report_rejected(status, what):
    print(f"REJECTED: {what} ended with status \"{status}\". The service gives no reason; a rejected job is refunded.\n"
          "Not retried and not reworded. Tell the user what was rejected. What helped before: other boundaries for the "
          'piece of the vocal ("slice", try them with `probe`), a silent take for the line ("audio": false).')


# ------------------------------------------------------------------ commands
def cmd_cost(a):
    w = Work(a.work)
    total = 0.0
    for tid in a.takes or sorted(w.takes):
        opts, info, notes, _ = build(w, tid)
        c, out = price(w.dir, opts)
        print(f"{tid:8s} {info['duration']:2d} s  {'%g credits' % c if c is not None else 'no price: ' + out[-120:]}")
        for n in notes:
            print(f"         note: {n}")
        total += c or 0
    print(f"total {total:g} credits (drafts at 480p; nothing was generated)")


def cmd_make(a):
    w = Work(a.work)
    opts, info, notes, text = build(w, a.take)
    c, _ = price(w.dir, opts)
    n = 1 + sum(1 for r in w.log() if r.get("take") == a.take and r.get("kind", "take") == "take")
    print(f"take {a.take} draft {n}: {info['duration']} s, vocal from {info['slice_from']} s"
          + ("" if info["audio"] else " (no audio reference)"))
    for x in notes:
        print(f"   note: {x}")
    if a.show_prompt or not a.send:
        print("--- prompt ---\n" + text + "\n--------------")
    if not release(a, c, f"take {a.take}"):
        return 0
    t0 = time.time()
    status, job, url, err = create(w, opts)
    entry = {"kind": "take", "take": a.take, "n": n, **info, "credits": c, "status": status, "job_id": job,
             "seconds": round(time.time() - t0)}
    if url:
        f = w.sd / "takes" / f"{a.take}_d{n}.mp4"
        urllib.request.urlretrieve(url, f)
        entry["file"] = w.rel(f)
        flac = model_sound(f)
        if flac:
            entry["model_sound"] = w.rel(flac)
        d = deliver(w, a.take, n, info, f, text, job)
        if d:
            entry["delivered"] = d
            print(f"   also as {d} (for the takes page and the pick)")
    if err:
        entry["error"] = err
    w.add(entry)
    if status in REJECTED:
        report_rejected(status, f"take {a.take}")
        return EXIT_REJECTED
    if not url:
        stop(f"take {a.take}: status {status}, no file. {err}", 1)
    print(f"{entry['file']}  ({status}, {c:g} credits)\nLook at it before the next take: the mouth against the vocal, "
          "repeated words, props, the microphone. Then `keep`, or `keep --reject --note`.")
    return 0


def cmd_keep(a):
    w = Work(a.work)
    rec, hit = w.log(), False
    for r in rec:
        if r.get("kind", "take") == "take" and r.get("take") == a.take:
            if r.get("n") == a.n:
                hit = True
                r["keep"] = not a.reject
                if a.note:
                    r["note"] = a.note
            elif not a.reject and r.get("keep"):
                del r["keep"]                             # one kept draft per take
    if not hit:
        stop(f"no draft {a.n} of take {a.take} in seedance/log.json")
    w.save(rec)
    print(f"take {a.take} draft {a.n}: {'rejected' if a.reject else 'kept'}" + (f" - {a.note}" if a.note else ""))


def cmd_probe(a):
    w = Work(a.work)
    s = w.take(a.take)
    _, info, _, _ = build(w, a.take)
    f0 = info["slice_from"]
    f1 = f0 + 4
    if a.slice:
        f0, f1 = (float(x) for x in a.slice.split(":"))
    if not 1.0 <= f1 - f0 <= 4.0:
        stop("a probe piece is 1 to 4 s long")
    d = w.sd / "probe"
    d.mkdir(parents=True, exist_ok=True)
    tag = f"{a.take}_{f0:.2f}_{f1:.2f}".replace(".", "p")
    wav, pf = d / f"{tag}.wav", d / f"{tag}.json"
    ffmpeg("-ss", f"{f0:.3f}", "-t", f"{f1 - f0:.3f}", "-i", w.dir / w.cfg["vocals"], "-ar", "44100", "-ac", "2", wav)
    pf.write_text(json.dumps(HARMLESS), encoding="utf-8")
    image = f"seedance/start/{a.take}.png" if "frame_of" in s else s["image"]
    opts = [MINI, "--prompt", f"@{w.rel(pf)}", "--duration", "4", "--resolution", "480p", "--aspect_ratio",
            w.cfg.get("aspect", "16:9"), "--generate_audio", "true", "--start-image", image,
            "--audio-references", w.rel(wav)]
    c, _ = price(w.dir, opts)
    print(f"probe take {a.take}: vocal {f0:.2f}-{f1:.2f} s with a harmless prompt on the mini model "
          "(a rejected probe is refunded, a passing one is charged)")
    if not release(a, c, f"probe {a.take} {f0:.2f}-{f1:.2f}"):
        return 0
    status, job, url, err = create(w, opts, "20m")
    w.add({"kind": "probe", "take": a.take, "from": f0, "to": f1, "status": status, "job_id": job, "credits": c})
    if status in REJECTED:
        print(f"probe {f0:.2f}-{f1:.2f} s: REJECTED ({status}) - this piece of the vocal does not pass the audio check")
        return EXIT_REJECTED
    print(f"probe {f0:.2f}-{f1:.2f} s: {status}" + (f" {err}" if err else "")
          + " - passes on the mini model (the 2.5 model can still reject it)")
    return 0


def cmd_upscale(a):
    w = Work(a.work)
    by_file = {r.get("file"): r.get("job_id") for r in w.log() if r.get("file") and r.get("job_id")}
    jobs, total = [], 0.0
    for f in a.files:
        rel = w.rel(w.dir / f)
        if not (w.dir / rel).exists():
            stop(f"{rel} not found")
        out = w.dir / "up" / rel
        if out.exists():
            print(f"{rel}: already upscaled")
            continue
        # a take made here is passed by its job id (no upload)
        opts = ["bytedance_video_upscale", "--video-references", by_file.get(rel, rel), "--resolution", a.resolution,
                "--model_version", a.version, "--preset", "aigc", "--fps", "24"]
        c, _ = price(w.dir, opts)
        if c is None:
            stop(f"the CLI gave no price for the upscale of {rel} - nothing is sent without a price", EXIT_REFUSED)
        print(f"{rel}: {c:g} credits")
        total += c
        jobs.append((rel, out, opts, c))
    if not jobs:
        return 0
    if not release(a, round(total, 2), f"upscale of {len(jobs)} file(s) to {a.resolution} ({a.version})"):
        return 0
    bad = 0
    for rel, out, opts, c in jobs:
        status, job, url, err = create(w, opts, "40m")
        if url:
            out.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(url, out)
        else:
            bad += 1
        w.add({"kind": "upscale", "source": rel, "file": w.rel(out) if url else None, "status": status, "job_id": job,
               "credits": c, **({"error": err} if err else {})})
        print(f"{rel}: {status}" + ("" if url else f" - no file {err}"), flush=True)
    return 1 if bad else 0


def cmd_list(a):
    w = Work(a.work)
    rec = w.log()
    spent = sum(r.get("credits") or 0 for r in rec if r.get("status") not in REJECTED + ("failed",))
    for r in rec:
        if r.get("kind", "take") == "take":
            mark = {True: "KEPT", False: "rejected"}.get(r.get("keep"), "")
            print(f"take {r['take']:8s} d{r['n']}  {r['status']:12s} {r.get('file', '-'):34s} {mark} {r.get('note', '')}")
        elif r["kind"] == "probe":
            print(f"probe {r['take']:7s} {r['from']:.2f}-{r['to']:.2f} s  {r['status']}")
        else:
            print(f"upscale {r['source']}  {r['status']}")
    open_ = [t for t in sorted(w.takes) if not any(r.get("take") == t and r.get("keep") for r in rec)]
    print(f"{len(rec)} job(s), about {spent:g} credits charged by this folder's jobs; takes without a kept draft: "
          f"{', '.join(open_) or 'none'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def paid(p):
        p.add_argument("--send", action="store_true", help="really send (PAID; image, prompt and vocal leave the machine)")
        p.add_argument("--confirm-credits", type=float, help="the price the dry run printed = the user's release")

    c = sub.add_parser("cost")
    c.add_argument("work")
    c.add_argument("takes", nargs="*")
    m = sub.add_parser("make")
    m.add_argument("work")
    m.add_argument("take", help="ONE take per call")
    m.add_argument("--show-prompt", action="store_true")
    paid(m)
    k = sub.add_parser("keep")
    k.add_argument("work")
    k.add_argument("take")
    k.add_argument("n", type=int)
    k.add_argument("--note")
    k.add_argument("--reject", action="store_true")
    p = sub.add_parser("probe")
    p.add_argument("work")
    p.add_argument("take")
    p.add_argument("--slice", help="from:to in song seconds (default: the first 4 s of the take's piece)")
    paid(p)
    u = sub.add_parser("upscale")
    u.add_argument("work")
    u.add_argument("files", nargs="+")
    u.add_argument("--version", choices=("standard", "pro"), default="standard")
    u.add_argument("--resolution", default="1080p")
    paid(u)
    ls = sub.add_parser("list")
    ls.add_argument("work")
    a = ap.parse_args()
    return {"cost": cmd_cost, "make": cmd_make, "keep": cmd_keep, "probe": cmd_probe, "upscale": cmd_upscale,
            "list": cmd_list}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
