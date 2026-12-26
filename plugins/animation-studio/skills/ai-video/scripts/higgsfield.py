"""What the scripts for hosted models on Higgsfield share (seedance.py, muse.py): calling the higgsfield CLI, the price,
the user's release for exactly one price, the plan and the record of a work folder, keep / upscale / list.
Only imported. What belongs to one model (its options, limits, prompt, the piece of the vocal) stays in that script.

Everything sent from here is PAID and leaves the machine: a script calls `create` only after `release` said yes.
Login, keys and balance stay with the CLI; nothing here reads or stores them.
"""
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import config

REJECTED = ("nsfw", "ip_detected")
EXIT_REFUSED, EXIT_REJECTED = 3, 4


def stop(msg, code=2):
    print(f"{Path(sys.argv[0]).stem}: {msg}", file=sys.stderr)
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
    """<work>/<SUB>/takes.json (the plan) and log.json (what was made). Each model script sets SUB."""
    SUB = ""

    def __init__(self, folder):
        self.dir = Path(folder).resolve()
        self.sd = self.dir / self.SUB
        f = self.sd / "takes.json"
        if not f.exists():
            stop(f"{f} not found - see the format in `{Path(sys.argv[0]).stem}.py --help`")
        try:
            self.cfg = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            stop(f"{f.name}: {e}")
        self.takes = self.cfg.get("takes") or {}
        self.logf = self.sd / "log.json"

    def take(self, tid):
        if tid not in self.takes:
            stop(f'take "{tid}" is not in {self.SUB}/takes.json (known: {", ".join(sorted(self.takes)) or "none"})')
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


# ------------------------------------------------------------------ the release and the job
def paid(p):
    p.add_argument("--send", action="store_true", help="really send (PAID; image, prompt and vocal leave the machine)")
    p.add_argument("--confirm-credits", type=float, help="the price the dry run printed = the user's release")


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


# ------------------------------------------------------------------ the commands every model has
def cmd_keep(a, W):
    w = W(a.work)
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
        stop(f"no draft {a.n} of take {a.take} in {w.rel(w.logf)}")
    w.save(rec)
    print(f"take {a.take} draft {a.n}: {'rejected' if a.reject else 'kept'}" + (f" - {a.note}" if a.note else ""))


def cmd_upscale(a, W):
    w = W(a.work)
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


def cmd_list(a, W):
    w = W(a.work)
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


def record_commands(sub, W):
    """Adds the commands that are the same for every model: keep, upscale, list."""
    k = sub.add_parser("keep")
    k.set_defaults(run=lambda a: cmd_keep(a, W))
    k.add_argument("work")
    k.add_argument("take")
    k.add_argument("n", type=int)
    k.add_argument("--note")
    k.add_argument("--reject", action="store_true")
    u = sub.add_parser("upscale")
    u.set_defaults(run=lambda a: cmd_upscale(a, W))
    u.add_argument("work")
    u.add_argument("files", nargs="+")
    u.add_argument("--version", choices=("standard", "pro"), default="standard")
    u.add_argument("--resolution", default="1080p")
    paid(u)
    ls = sub.add_parser("list")
    ls.set_defaults(run=lambda a: cmd_list(a, W))
    ls.add_argument("work")
