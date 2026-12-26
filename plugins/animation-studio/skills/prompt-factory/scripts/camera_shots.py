# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""The camera toolbox: 30 named shots for MiniMax H3 with tested wording and our result (assets/camera_shots.json).

  uv run camera_shots.py list [--need shock] [--sung]   # by what the scene needs: result, take length, limits
  uv run camera_shots.py show <id>                      # opening framing, camera text, slots, note, example clip

In a shot plan: "camera_shot": "<id>" (+ "camera_slots": {"NAME": "..."} for the shots that ask for them); compose.py
then writes the framing and the camera of the H3 prompt. Which one to choose: references/camera-toolbox.md.
"edits" in the same file = effects cut together from several takes (split screens): listed and shown here, never a
"camera_shot" of one take.
Example clips: config key camera_examples = folder with <id>.mp4 or <id>_*.mp4 (optional).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import _studio
_studio.use()
import config  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "assets" / "camera_shots.json"
SLOT = re.compile(r"\{(\w+)\}")


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def shots():
    return {s["id"]: s for s in load()["shots"]}


def edits():
    return {e["id"]: e for e in load().get("edits", [])}


def pick(value, size):
    """A framing / text that differs by size: the asked size, else the first (recommended) one."""
    return value.get(size) or next(iter(value.values())) if isinstance(value, dict) else value


def size_of(shot, size):
    """The size the shot opens in: the plan's when the recipe has a version for it, else the recipe's own."""
    return size if isinstance(shot["framing"], dict) and size in shot["framing"] else shot["size"]


def missing_slots(shot, slots):
    return [k for k in shot.get("slots", {}) if not str((slots or {}).get(k, "")).strip()]


def fill(text, person, slots):
    v = {"S": "<Subject 1>", "S2": "<Subject 2>", **(slots or {})}
    for k in ("subj", "poss", "obj"):
        v[k] = person[k]
        v[k.capitalize()] = person[k][:1].upper() + person[k][1:]
    return SLOT.sub(lambda m: str(v[m.group(1)]).strip().rstrip("."), text)


def example(sid):
    folder = config.get("camera_examples")
    if not folder or not Path(folder).is_dir():
        return None
    return next(iter([*Path(folder).glob(f"{sid}.mp4"), *sorted(Path(folder).glob(f"{sid}_*.mp4"))]), None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--need", help="only shots for this need (shock, place, power, inside ...)")
    p.add_argument("--sung", action="store_true", help="only shots worth a pilot with singing")
    p = sub.add_parser("show")
    p.add_argument("id")
    a = ap.parse_args()
    data, all_shots = load(), shots()
    if a.cmd == "show" and a.id in edits():
        e = edits()[a.id]
        print(f"{e['id']} - {e['name']}: {e['what']}\nmade in the edit from {e['takes']} takes; use: {e['level']} "
              f"({data['levels'][e['level']]}); {e['seconds']:g} s\n")
        for i, step in enumerate(e["how"], 1):
            print(f"{i}. {step}")
        print(f"\nnote: {e['note']}")
        return
    if a.cmd == "show":
        s = all_shots.get(a.id)
        if not s:
            sys.exit(f"no camera shot {a.id!r}; known: {', '.join([*all_shots, *edits()])}")
        print(f"{s['id']} - {s['name']}: {s['what']}\nresult: {s['result']} ({data['results'][s['result']]})\n"
              f"use: {s['level']} ({data['levels'][s['level']]}); sung: {data['sung'][s['sung']]}; {s['seconds']:g} s")
        for k in ("framing", "text"):
            for size, t in (s[k].items() if isinstance(s[k], dict) else [("", s[k])]):
                print(f"\n{k}{' (' + size + ')' if size else ''}: {t or '-'}")
        for k, v in s.get("slots", {}).items():
            print(f"slot {k}: e.g. {v}")
        if s["note"]:
            print(f"\nnote: {s['note']}")
        if example(a.id):
            print(f"example: {example(a.id)}")
        return
    if a.need and a.need not in data["needs"]:
        sys.exit(f"no need {a.need!r}; known: {', '.join(data['needs'])}")
    for need, label in data["needs"].items():
        rows = [s for s in all_shots.values() if need in s["needs"] and (not a.sung or s["sung"] == "try")]
        if (a.need and need != a.need) or not rows:
            continue
        print(f"\n{need} - {label}")
        for s in rows:
            print(f"  {s['id']:17s} {s['result']:11s} {s['level']:9s} {s['seconds']:g} s  {s['what']}")
    rows = [e for e in edits().values() if not a.need or a.need in e["needs"]]
    if rows and not a.sung:
        print("\nmade in the edit from several takes (no camera_shot)")
        for e in rows:
            print(f"  {e['id']:24s} {e['takes']} takes  {e['level']:9s} {e['seconds']:g} s  {e['what']}")
    bad = [s["id"] for s in all_shots.values() if s["result"] == "fails"]
    print(f"\nnot usable: {', '.join(bad)}\n'works' = one take each, silent. show <id> for the wording and the limits.")


if __name__ == "__main__":
    main()
