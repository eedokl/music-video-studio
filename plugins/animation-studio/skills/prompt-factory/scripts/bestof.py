# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Best-of library: proven prompts with a still, to look up before writing a new shot.

  uv run bestof.py add <project dir> --shot s07 --why "the walk to the door played as written" [--by user]
  uv run bestof.py harvest <project dir> [--all] [--why "..."]   # the shots the user picked by hand (or all picks)
  uv run bestof.py search [--engine h3] [--kind lipsync] [--text "walks to the door"] [-n 5]
  uv run bestof.py list

Library folder: config bestof_library (check_tools.py --set bestof_library=<folder>) or project.json
"bestof_library". One entry = <library>/<engine>/<project>_<shot>/entry.json + still.jpg:
  {engine, technique, framing, camera, action, set, look, people, project, shot, prompt, start_prompt, why, by,
   date, still}
"by": "user" = the user picked or praised it, "standard" = a shot of a film the user named as the standard,
"auto" = only picked by the measures. Search ranks user > standard > auto.

Read the matching entries (prompt + still) before writing the action of a new shot of that kind; they are examples
of wording that worked, not templates - the new shot still comes from its own song line.
"""
import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import _studio
_studio.use()
import libraries    # noqa: E402  (factory is imported in lint_entry)

RANK = {"user": 0, "standard": 1, "auto": 2}
STOP = set("a an the and or of to in on at with her his she he it is are into from by as for their them they".split())


def lib_dir(P=None, base=None):
    dirs = libraries.library_dirs("bestof", P, base)
    if not dirs:
        sys.exit("no best-of library - check_tools.py --set bestof_library=<folder> or project.json \"bestof_library\"")
    return dirs[0]


def _json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ reading a finished project

def project_shots(proj):
    """{shot: {spec..., prompt, start_prompt, engine}} from whatever the project has."""
    proj = Path(proj)
    out = {}
    P = _json(proj / "project.json") or {}
    for s in P.get("sections") or []:
        sid = s.get("name") or s.get("id")
        if sid:
            out[sid] = {"engine": s.get("engine") or "ltx", "technique": s.get("technique"), "framing": s.get("framing"),
                        "camera": s.get("camera"), "action": s.get("action") or s.get("motion") or s.get("subject"),
                        "set": s.get("set_short") or s.get("set"), "look": s.get("look"),
                        "people": 0 if s.get("technique") == "broll" else
                        (len(s["who"]) if isinstance(s.get("who"), list) else 1), "idea": s.get("idea")}
    for sid, v in (_json(proj / "prompts.json") or {}).items():          # claudia-music-video
        if sid in out and isinstance(v, dict):
            out[sid]["prompt"] = v.get("lipsync") or v.get("moving") or v.get("seedance") or v.get("multishot")
            out[sid]["start_prompt"] = v.get("start_image") or v.get("still")
    for sid, v in (_json(proj / "factory_prompts.json") or {}).items():  # prompt-factory compose.py
        out.setdefault(sid, {}).update(engine=v.get("engine"), prompt=v.get("prompt"))
    shots = _json(proj / "shots.json")
    if isinstance(shots, dict):                                          # H3 films (shots.json {id: {prompt, ...}})
        for sid, v in shots.items():
            if isinstance(v, dict) and isinstance(v.get("prompt"), str):
                d = out.setdefault(sid, {})
                d.setdefault("engine", "h3" if "subject_definitions" in v["prompt"] else "video")
                d.setdefault("technique", v.get("kind"))
                d.setdefault("people", len(v.get("who") or []))
                d.setdefault("set", v.get("set"))
                d["prompt"] = v["prompt"]
                m = re.search(r"detailed_description:.*?\[Shot 1\](.*?)(?:\n\n|$)", v["prompt"], re.S)
                shot = m.group(1).strip() if m else ""
                place = re.match(r"The place is (.*?)\.\s+(?=[A-Z<])", shot, re.S)
                if place:
                    d["set"] = place.group(1)[:300]
                    shot = shot[place.end():]
                d.setdefault("action", shot[:700])
    return out


def picks(proj, everything=False):
    """{shot: (by, still or clip path)} - hand picks of the user, or every pick with --all."""
    proj = Path(proj)
    sel = _json(proj / "selection.json") or {}
    out = {}
    manual = sel.get("manual") or {}
    hand = set(manual.get("clip") or {}) | set(manual.get("start") or {}) | set(manual.get("broll") or {})
    clips = sel.get("clip") or {}
    flagged = {sid for sid, v in clips.items() if isinstance(v, dict) and v.get("manual")}
    if clips and len(hand | flagged) > 0.8 * len(clips):
        # the takes page stores a choice for every shot once the user has used it (claudia lessons) - no real signal
        print(f"note: {len(hand | flagged)} of {len(clips)} shots count as hand picks - treated as measured picks")
        hand, flagged = set(), set()
    for sid, v in clips.items():
        by = "user" if sid in hand or sid in flagged else "auto"
        if by == "auto" and not everything:
            continue
        still = (sel.get("start") or {}).get(sid) or (sel.get("broll") or {}).get(sid)
        clip = v.get("file") if isinstance(v, dict) else None
        out[sid] = (by, still, clip)
    if not sel.get("clip") and everything:                               # other formats: every shot of the film
        for sid in project_shots(proj):
            out.setdefault(sid, ("standard", (sel.get("start") or {}).get(sid) or (sel.get("broll") or {}).get(sid),
                                 None))
    return out


def lint_entry(spec):
    """(stop, warn) findings of the factory rules on the entry's prompt - a best-of entry must pass them."""
    import factory
    j = factory.job("bestof", "x", spec.get("engine") or "video", spec.get("prompt") or "")
    found = factory.lint([j], [], [r for r in factory.load_rules() if r["scope"] == "prompt"])
    return ([f["rule"] for f in found if f["severity"] == "stop"], [f["rule"] for f in found if f["severity"] == "warn"])


def make_still(dest, proj, still=None, clip=None):
    """still.jpg (480 px wide) from the picked start image, or the middle frame of the picked clip."""
    src = None
    for cand in (still, clip):
        if cand and (Path(proj) / cand).exists():
            src = Path(proj) / cand
            break
    if src is None:                                  # no pick recorded: the shot's newest take in takes/ or ai/
        sid = dest.parent.name.split("_")[-1]
        found = [f for d in ("takes", "ai") for f in sorted((Path(proj) / d).rglob(f"{sid}_*.mp4"))
                 if (Path(proj) / d).is_dir()]
        found.sort(key=lambda f: (0 if "prod" in f.parts else 1, -f.stat().st_mtime))
        src = found[0] if found else None
    if src is None:
        return None
    try:
        import config
        ff = config.get("ffmpeg")
    except (ImportError, SystemExit):
        ff = None
    if not ff:
        if src.suffix.lower() in (".png", ".jpg", ".jpeg"):
            shutil.copy2(src, dest.with_suffix(src.suffix.lower()))
            return dest.with_suffix(src.suffix.lower()).name
        return None
    args = [ff, "-v", "error", "-y"]
    if src.suffix.lower() in (".mp4", ".mov", ".webm"):
        args += ["-ss", "1.5"]
    args += ["-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", str(dest)]
    r = subprocess.run(args, capture_output=True)
    return dest.name if r.returncode == 0 and dest.exists() else None


def add_entry(lib, proj, sid, spec, by, why, still=None, clip=None):
    proj = Path(proj)
    eng = re.sub(r"[^\w]+", "_", str(spec.get("engine") or "video").lower())
    d = Path(lib) / eng / f"{proj.name}_{sid}"
    d.mkdir(parents=True, exist_ok=True)
    entry = {k: spec.get(k) for k in ("engine", "technique", "framing", "camera", "action", "set", "look", "people",
                                      "idea", "prompt", "start_prompt") if spec.get(k) not in (None, "")}
    entry.update(project=proj.name, shot=sid, why=why, by=by, date=datetime.date.today().isoformat())
    s = make_still(d / "still.jpg", proj, still, clip)
    if s:
        entry["still"] = s
    (d / "entry.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return d


# ------------------------------------------------------------------ search

def entries(lib):
    out = []
    for f in sorted(Path(lib).glob("*/*/entry.json")):
        e = _json(f)
        if e:
            e["_dir"] = str(f.parent)
            out.append(e)
    return out


def words(t):
    return {re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w
            for w in re.findall(r"[a-zäöüß]+", (t or "").lower()) if w not in STOP and len(w) > 2}


def search(lib, engine=None, kind=None, text=None, n=5):
    want = words(text)
    scored = []
    for e in entries(lib):
        if engine and e.get("engine") != engine:
            continue
        if kind and kind not in (str(e.get("technique")), str(e.get("framing"))):
            continue
        have = words(" ".join(str(e.get(k, "")) for k in ("action", "framing", "camera", "idea", "set", "why")))
        overlap = len(want & have) if want else 0
        if want and not overlap:
            continue
        scored.append((-overlap, RANK.get(e.get("by"), 3), e.get("project", ""), e))
    return [x[3] for x in sorted(scored, key=lambda x: x[:3])[:n]]


def show(e, long=False):
    still = Path(e["_dir"]) / e["still"] if e.get("still") else None
    print(f"\n[{e.get('by')}] {e.get('engine')} {e.get('technique') or ''} {e.get('framing') or ''} - "
          f"{e.get('project')}/{e.get('shot')}")
    if e.get("why"):
        print(f"  why: {e['why']}")
    if e.get("action"):
        print(f"  action: {e['action'][:300]}")
    if still:
        print(f"  still: {still}")
    if long and e.get("prompt"):
        print("  prompt:\n    " + e["prompt"].replace("\n", "\n    "))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("project")
    a.add_argument("--shot", required=True)
    a.add_argument("--why", required=True)
    a.add_argument("--by", default="user", choices=list(RANK))
    a.add_argument("--still")
    h = sub.add_parser("harvest")
    h.add_argument("project")
    h.add_argument("--all", action="store_true", help="every picked shot, not only the hand picks")
    h.add_argument("--by", choices=list(RANK), help="override the rank (e.g. standard for the user's standard film)")
    h.add_argument("--why", default="")
    s = sub.add_parser("search")
    s.add_argument("--engine")
    s.add_argument("--kind")
    s.add_argument("--text")
    s.add_argument("-n", type=int, default=5)
    s.add_argument("--prompt", action="store_true", help="print the whole prompts")
    sub.add_parser("list")
    args = ap.parse_args()
    lib = lib_dir()

    if args.cmd == "list":
        es = entries(lib)
        for e in es:
            print(f"{e.get('by'):8} {e.get('engine'):9} {str(e.get('technique')):9} {e.get('project')}/{e.get('shot')}")
        print(f"{len(es)} entries in {lib}")
        return 0
    if args.cmd == "search":
        found = search(lib, args.engine, args.kind, args.text, args.n)
        for e in found:
            show(e, args.prompt)
        print(f"\n{len(found)} found")
        return 0
    shots = project_shots(args.project)
    if args.cmd == "add":
        if args.shot not in shots or not shots[args.shot].get("prompt"):
            sys.exit(f"shot {args.shot}: no prompt found in {args.project} (prompts.json, factory_prompts.json, "
                     "shots.json)")
        stop, warn = lint_entry(shots[args.shot])
        if stop:
            sys.exit(f"shot {args.shot}: its prompt breaks factory rules {stop} - fix the prompt before keeping it")
        if warn:
            print(f"note: factory warnings on this prompt: {warn}")
        pk = picks(args.project, everything=True).get(args.shot, (args.by, None, None))
        d = add_entry(lib, args.project, args.shot, shots[args.shot], args.by, args.why, args.still or pk[1], pk[2])
        print(f"added {d}")
        return 0
    n, skipped = 0, {}
    for sid, (by, still, clip) in picks(args.project, args.all).items():
        spec = shots.get(sid)
        if not spec or not spec.get("prompt"):
            continue
        stop, warn = lint_entry(spec)
        if stop or warn:                              # an example must not teach a known fault
            for r in stop + warn:
                skipped[r] = skipped.get(r, 0) + 1
            continue
        add_entry(lib, args.project, sid, spec, args.by or by, args.why, still, clip)
        n += 1
    print(f"harvested {n} shots of {Path(args.project).name} into {lib}"
          + (f"; left out (factory findings): {skipped}" if skipped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
