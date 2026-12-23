# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Prompt factory for photoreal AI video: check a shot plan and its prompts against the rules BEFORE a batch runs.

  uv run factory.py lint <inputs...> [--rules R.toml] [--json out.json] [--only id,id] [--quiet-info]
  uv run factory.py checklist <project.json> [--out storyboard_check.md]   # what the storyboard reviewer looks for
  uv run factory.py pilots <project.json>                                   # one pilot shot per kind of shot
  uv run factory.py rules                                                   # list the rules

Inputs for lint (any mix, folders are searched for *.json):
  project.json      claudia-music-video project: "sections" = the shot plan (shot + sequence rules)
  jobs.json         night-run jobs ({"jobs": [...]}): every prompt (prompt rules)
  <take>.json       a take record with "kind" + "prompt" (+ "frames"/"fps"), e.g. ltx.render() side files
  <x>_prompt.json   a bare prompt string (an image prompt)
Exit code 2 when a "stop" rule fires, so a batch script can refuse to start.
"""
import argparse
import json
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = HERE.parent / "assets" / "rules.toml"
CAMERA_SHOTS = HERE.parent / "assets" / "camera_shots.json"
SEV_ORDER = {"stop": 0, "warn": 1, "info": 2}
PROJECT_DEFAULTS = {"takes": "short"}      # claudia-music-video plan.py default (offered to the user as a choice)

VIDEO_KINDS = ("ltx", "s2v", "seedance", "h3", "minimax", "magi", "moving", "lipsync", "infinitetalk", "humo", "multishot")
IMAGE_KINDS = ("flux", "qwen", "image", "still", "start", "edit", "krea", "gpt_image", "relight")
ENGINES = (("ltx25", "ltx25"), ("multishot", "ltx25"), ("ltx", "ltx"), ("seedance", "seedance"), ("minimax", "h3"),
           ("h3", "h3"), ("magi", "magi"), ("s2v", "s2v"), ("qwen21", "qwen21"), ("qwen_edit", "qwen_edit"),
           ("flux", "flux"), ("krea", "krea"), ("infinitetalk", "infinitetalk"), ("humo", "humo"))
MOTION = re.compile(
    r"\b(walks?|walking|steps?|stepping|turns?|turning|leans?|leaning|lifts?|raises?|reaches?|picks? up|puts? down|"
    r"sets? down|hands? over|gives?|takes?|opens?|closes?|sits? down|stands? up|gets? up|kneels?|runs?|dances?|"
    r"dancing|spins?|sways?|swaying|nods?|shakes?|shrugs?|points?|throws?|catches?|pours?|drinks?|eats?|hugs?|"
    r"pulls?|pushes?|climbs?|jumps?|rides?|glides?|strides?|paces?|backs? away|comes? closer|approaches|enters?|"
    r"leaves?|exits?|moves? (to|towards|away|through|across)|push-in|pull-back|pulls back|tracks?|dolly|crane|"
    r"orbits?|pans?|tilts?|drifts?|travels?)\b")
STATIC = re.compile(r"\b(static camera|locked camera|fixed camera|camera does not move|view does not move|tripod)\b")
# Movements of the whole body or through the room - what the eye reads as "something happens". Looks, glances, a
# turned head, a nod, a smile and "stands / sits / holds" are NOT in here: three takes built from those stood still
# (motorcycle scene, 2026-12-13) although each prompt held a movement verb for the old `no_motion` check.
BIG_MOVE = re.compile(
    r"\b(walk(s|ing)?|strides?|striding|runs?|running|sprints?|rush(es)?|hurr(y|ies)|jogs?|march(es|ing)?|"
    r"rides?|riding|drives?|driving|accelerates?|speeds? (up|off|away)|pulls? away|rolls? (forward|away|off)|swerves?|"
    r"skids?|brakes?|leans? (the|hard|into|forward|back|over|out)|ducks?|dodges?|dives?|jumps?|leaps?|climbs?|vaults?|"
    r"spins? around|spins?|whirls?|wheels around|turns? around|swings? (around|round|up|onto)|dances?|dancing|"
    r"throws?|hurls?|tosses|catches|grabs?|snatches|yanks?|drags?|shoves?|pushes|kicks?|slams?|tears?|rips?|"
    r"drops?|lets? [^.,;]{0,20}fall|falls?|tumbles?|stumbles?|staggers?|collapses?|"
    r"stands? up|gets? up|sits? down|kneels?|crouch(es)?|mounts?|jumps? on|climbs? on|gets? on|"
    r"lifts?|hoists?|carries|pours?|hugs?|embraces?|pulls? [^.,;]{0,20}(up|close|along|away)|"
    r"comes? closer|approach(es|ing)|backs? away|steps? (back|forward|aside|out|in|toward|towards)|"
    r"enters?|exits?|leaves? the frame|passes? (close|by|the)|overtakes?|revs?|wheel spins)\b", re.I)
CAMERA_MOVE = re.compile(
    r"\b(push[- ]in|pull[- ]back|pulls back|dolly|dollies|tracks?|tracking|crane|orbits?|arcs?|circles|pans?|panning|"
    r"tilts?|whip|handheld|hand-held|steadicam|follows?|rides alongside|travels?|moves? (in|closer|back|along|with)|"
    r"swings? (in|around|round)|zooms?|rises|sinks|descends)\b", re.I)
TIMELINE = re.compile(r"\b\d+(\.\d+)?\s*(-|–|to)\s*\d+(\.\d+)?\s*s\b|\b\d+(\.\d+)?\s*s:")
WIDE = re.compile(r"\b(wide|full[- ]body|full shot|long shot|total|establishing|from the knees)\b")
GENERATED_DIRS = re.compile(r"(^|[\\/])(ai|takes|_in|out|start|starts|bilder|stills|broll|lipsync|h3|ltx|renders?)[\\/]",
                            re.I)
LIBRARY_DIRS = re.compile(r"(^|[\\/])(refs?|refs_[^\\/]+|characters|figuren|looks?)[\\/]", re.I)
HANDS = re.compile(r"\bhands?\b|\bfingers?\b|\bholds?\b|\bholding\b|\bgrips?\b|\bpockets?\b|\barms? (folded|crossed)\b")


# ------------------------------------------------------------------ loading

def load_rules(path=RULES):
    rules = tomllib.loads(Path(path).read_text(encoding="utf-8"))["rule"]
    ids = [r["id"] for r in rules]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    if dup:
        sys.exit(f"rules: duplicate ids {dup}")
    for r in rules:
        for k in ("id", "scope", "severity", "check", "why", "fix", "source"):
            if k not in r:
                sys.exit(f"rule {r.get('id', '?')}: missing key {k}")
        if r["check"] in ("present", "absent"):
            r["_re"] = re.compile(r["pattern"], re.I)
        if r.get("when"):
            r["_when"] = re.compile(r["when"], re.I | re.S)
        if r["check"] == "custom" and r["fn"] not in CHECKS:
            sys.exit(f"rule {r['id']}: unknown fn {r['fn']}")
    return rules


def engine_of(kind):
    k = (kind or "").lower()
    for key, eng in ENGINES:
        if key in k:
            return eng
    return ""


def classify(kind, prompt):
    k = (kind or "").lower()
    kinds = set()
    if any(v in k for v in VIDEO_KINDS):
        kinds.add("video")
        if "lipsync" in k or "seedance" in k or "s2v" in k or "infinitetalk" in k or "humo" in k or \
                re.search(r"\b(sings?|says?|speaks?)\b", prompt or "", re.I):
            kinds.add("lipsync")
    elif any(v in k for v in IMAGE_KINDS) or not k:
        kinds.add("image")
    return kinds


def job(src, jid, kind, prompt, negative="", seconds=None, refs=(), shot=None):
    return {"src": src, "id": jid, "kind": kind or "", "engine": engine_of(kind), "kinds": classify(kind, prompt),
            "prompt": prompt or "", "negative": negative or "", "seconds": seconds, "refs": list(refs or []),
            "shot": shot}


def load_inputs(paths):
    """-> (jobs, plans) ; plans = [(path, project dict)]"""
    jobs, plans, files = [], [], []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(x for x in p.rglob("*.json") if "replaced" not in x.parts)
        else:
            files.append(p)
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        rel = f.name if len(files) == 1 else str(f)
        if isinstance(d, str):                                     # <x>_prompt.json: a bare image prompt
            jobs.append(job(rel, f.stem, "image", d))
        elif isinstance(d, dict) and isinstance(d.get("sections"), list):
            plans.append((f, d))
        elif isinstance(d, dict) and isinstance(d.get("jobs"), list):
            for j in d["jobs"]:
                a = j.get("args") or {}
                if not isinstance(a, dict) or not a.get("prompt"):
                    continue
                au = a.get("audio") if isinstance(a.get("audio"), dict) else {}
                sec = a.get("seconds") or au.get("dur") or (a["frames"] / a.get("fps", 24) if a.get("frames") else None)
                jobs.append(job(rel, j.get("id", "?"), j.get("kind"), a["prompt"], a.get("negative"), sec,
                                a.get("refs"), shot=str(j.get("id", "")).split("/")[0]))
        elif isinstance(d, dict) and d and all(isinstance(v, dict) for v in d.values()) and \
                any(isinstance(v.get("prompt"), str) for v in d.values()):  # shots.json {id: {prompt, frames, ...}}
            for sid, v in d.items():
                if not isinstance(v.get("prompt"), str):
                    continue
                kind = v.get("engine") or ("h3" if "subject_definitions" in v["prompt"] else "video")
                sec = v.get("seconds") or (v["frames"] / v.get("fps", 24) if v.get("frames") else
                                           (v["end"] - v["start"] if "end" in v and "start" in v else None))
                jobs.append(job(rel, sid, kind, v["prompt"], v.get("negative"), sec, v.get("refs"), shot=sid))
        elif isinstance(d, dict) and d.get("prompt") and isinstance(d.get("prompt"), str):
            fr = d.get("frames")
            sec = fr / d.get("fps", 24) if isinstance(fr, (int, float)) else d.get("seconds_take")
            refs = d.get("refs") or ([d["image"]] if d.get("kind", "").startswith(("qwen", "flux")) and d.get("image")
                                     else [])
            jobs.append(job(rel, f.stem, d.get("kind", "image"), d["prompt"], d.get("negative"), sec, refs))
    return jobs, plans


# ------------------------------------------------------------------ custom checks
# prompt checks: fn(job, params, shot) -> message or None
# shot checks:   fn(section, params) -> message or None
# sequence:      fn(sections, params) -> list of (shot id or "", message)

def long_and_matches(j, p, shot):
    if (j["seconds"] or 0) >= p["min_seconds"] and re.search(p["pattern"], j["prompt"], re.I):
        return f"{j['seconds']:.1f} s take against a black background"


def no_motion(j, p, shot):
    if (j["seconds"] or 0) < p.get("min_seconds", 0):
        return None
    text = re.sub(r"\b(lips?|mouth)\b[^.]*\.", " ", j["prompt"], flags=re.I)   # mouth sentences are not movement
    text = re.sub(r"\b(natural |small |slight )+(head )?movements?\b[^.,]*", " ", text, flags=re.I)
    if not MOTION.search(text):
        return "no movement verb besides the mouth" + (" and a static camera" if STATIC.search(j["prompt"]) else "")


def _direction(prompt):
    """The picture direction of a prompt: without the sound section and without mouth sentences."""
    text = re.sub(r"【Audio Policy】.*?(?=【|$)", " ", prompt, flags=re.S)
    text = re.sub(r"\b(Sound|Audio|SFX)\s*:[^.]*\.", " ", text, flags=re.I)
    return re.sub(r"\b(lips?|mouth)\b[^.,;]*", " ", text, flags=re.I)      # only the mouth clause, not the sentence


def _camera_text(prompt):
    m = re.search(r"【Camera】(.*?)(?=【|$)", prompt, flags=re.S)
    return m.group(1) if m else prompt


def _big_moves(prompt):
    text = _direction(prompt)
    figure = re.sub(r"【Camera】.*?(?=【|$)", " ", text, flags=re.S)       # camera words are counted separately
    return {m.group(0).lower().split()[0][:5] for m in BIG_MOVE.finditer(figure)}


def idle_take(j, p, shot):
    """A locked camera AND too few whole-body movements: the take will stand still."""
    sec = j["seconds"] or 0
    if sec < p.get("min_seconds", 4.0) or not STATIC.search(j["prompt"]):
        return None
    need = max(2, round(sec / p.get("seconds_per_move", 2.5)))
    big = _big_moves(j["prompt"])
    if len(big) < need:
        return (f"locked camera and {len(big)} whole-body movement(s) in {sec:.0f} s (need {need}): "
                + (", ".join(sorted(big)) or "none"))


def motion_budget(j, p, shot):
    """Enough to look at: whole-body movements per second, a camera move or a travelling figure, a timed chain."""
    sec = j["seconds"] or 0
    if sec < p.get("min_seconds", 4.0):
        return None
    big = _big_moves(j["prompt"])
    need = max(2, round(sec / p.get("seconds_per_move", 2.5)))
    cam = _camera_text(_direction(j["prompt"]))
    miss = []
    if len(big) < need:
        miss.append(f"{len(big)} whole-body movement(s) in {sec:.0f} s (need {need})")
    if not CAMERA_MOVE.search(cam) and not STATIC.search(j["prompt"]):
        miss.append("no camera direction at all")
    if sec >= p.get("timeline_from", 5.0) and not TIMELINE.search(j["prompt"]):
        miss.append("no timed chain of actions ('0-1.5 s: ...')")
    return "; ".join(miss) or None


def short_take(j, p, shot):
    s = j["seconds"]
    if s is not None and s < p["min_seconds"]:
        return f"take is {s:.1f} s"


def long_take(j, p, shot):
    s = j["seconds"]
    if s is not None and s > p["max_seconds"]:
        return f"take is {s:.1f} s (max {p['max_seconds']:g})"


def refs_count(j, p, shot):
    if len(j["refs"]) > p["max"]:
        return f"{len(j['refs'])} reference pictures"


def generated_refs(j, p, shot):
    bad = [r for r in j["refs"] if isinstance(r, str) and GENERATED_DIRS.search(r) and not LIBRARY_DIRS.search(r)]
    if bad:
        return "generated picture as reference: " + ", ".join(Path(b).name for b in bad[:3])


def bad_refs(j, p, shot):
    bad = [r for r in j["refs"] if isinstance(r, str) and any(re.search(n, r.replace("\\", "/"), re.I) for n in p["names"])]
    if bad:
        return "known faulty reference: " + ", ".join(Path(b).name for b in bad)


_H3_SPEAKER = re.compile(r"\(S\d+(?:,\s*S\d+)*\)")
_H3_SENTENCE_START = re.compile(r"(?:[.!?]\s|</d>|\[Shot \d+\]|\n)")


def h3_speaker_ids(j, p, shot):
    """Every <d> line needs an ASCII speaker ID (S1) in its own sentence, outside the tag (MiniMax H3 guide 4.4).
    LLM-written drafts often use full-width brackets or drop the ID (T8 enhancer: 28 of 51 drafts)."""
    text = j["prompt"]
    if re.search(r"（\s*S\d+|S\d+\s*）", text):
        return "full-width speaker bracket '（S1）' - write ASCII (S1)"
    if re.search(r"<d>[^<]*\(S\d+\)", text):
        return "speaker ID inside <d>...</d> - put it before the tag"
    if "subject_definitions" in text and re.search(r"<Audio \d+>", text):
        return None              # Ref2VA with reference audio: the audio label binds the voice (our measured form)
    for m in re.finditer(r"<d>", text):
        head = text[:m.start()]
        starts = list(_H3_SENTENCE_START.finditer(head))
        sentence = head[starts[-1].end():] if starts else head
        # "When <Audio 1> reaches the phrase <d>...</d>" points into reference audio: no speaker of its own (ref guide)
        if not _H3_SPEAKER.search(sentence) and not re.search(r"<Audio \d+>", sentence):
            return f"line without speaker ID: '...{sentence[-60:].strip()} <d>'"


def h3_ref_length(j, p, shot):
    """Ref2VA generation: detailed_description is normally 350-500 English words (MiniMax ref guide)."""
    m = re.search(r"detailed_description:\s*(.*?)(?:\n\s*overall_soundscape:|$)", j["prompt"], re.S)
    if not m:
        return None
    body = re.sub(r"<d>.*?</d>", " ", m.group(1), flags=re.S)
    n = len(re.findall(r"[A-Za-z][A-Za-z'-]*", body))
    if n < p["min"]:
        return f"detailed_description has {n} words (guide: {p['min']}-{p['max']})"


def _sid(s):
    return s.get("name") or s.get("id") or "?"


def _ai_shot(s):
    return s.get("technique") in ("lipsync", "moving", "multishot", "dialogue", "s2v") or s.get("engine")


def _people_shot(s):
    return _ai_shot(s) and s.get("technique") != "broll"


def _seconds(s):
    return s["to"] - s["from"] if isinstance(s.get("to"), (int, float)) and isinstance(s.get("from"), (int, float)) \
        else None


def shot_action(s, p):
    if not _people_shot(s) or (_seconds(s) or 99) < p.get("min_seconds", 0):
        return None
    a =(s.get("action") or s.get("motion") or "").strip()
    if len(a.split()) < p["min_words"] or re.fullmatch(r"(she|he|they)? ?(sings?|speaks?|says?)[^,.]*", a, re.I):
        return f"action too thin: {a!r}" if a else "no action"


def shot_hands(s, p):
    if not _people_shot(s) or WIDE.search(s.get("framing", "")):
        return None
    if not HANDS.search(" ".join(str(s.get(k, "")) for k in ("action", "motion", "hands", "idea"))):
        return "no hand position"


def shot_wide_ltx(s, p):
    if s.get("engine", "ltx").startswith("ltx") and WIDE.search(s.get("framing", "")) and _ai_shot(s):
        return f"wide LTX shot ({s.get('framing')}) - face may be under 90 px"


def shot_matches(s, p):
    t = " ".join(str(s.get(k, "")) for k in ("action", "motion", "set", "idea"))
    if re.search(p["pattern"], t, re.I):
        return "matches: " + re.search(p["pattern"], t, re.I).group(0)


def _framing_class(f):
    f = (f or "").lower()
    if WIDE.search(f):
        return "wide"
    if "close" in f:
        return "close"
    if "medium" in f or "waist" in f or "cowboy" in f:
        return "medium"
    return f or "?"


def framing_run(secs, p):
    out, run, prev = [], [], None
    for s in secs + [{}]:
        c = _framing_class(s.get("framing")) if s else None
        if c == prev and c not in ("?", None):
            run.append(s)
        else:
            if len(run) > p["max_run"]:
                out.append((_sid(run[0]), f"{len(run)} {prev} shots in a row ({_sid(run[0])}..{_sid(run[-1])})"))
            run, prev = [s], c
    return out


def framing_share(secs, p):
    c = Counter(_framing_class(s.get("framing")) for s in secs if s.get("framing"))
    n = sum(c.values())
    if n:
        k, v = c.most_common(1)[0]
        if v / n > p["max_share"]:
            return [("", f"{v} of {n} shots are {k} ({v / n:.0%}): " + ", ".join(f"{a} {b}" for a, b in c.most_common()))]
    return []


def static_share(secs, p):
    cams = [s.get("camera", "") for s in secs if s.get("camera") is not None]
    n = len(cams)
    st = sum(1 for c in cams if STATIC.search(c) or c.strip() in ("", "static"))
    if n and st / n > p["max_share"]:
        return [("", f"{st} of {n} shots have a static camera ({st / n:.0%})")]
    return []


def repeated_action(secs, p):
    heads = defaultdict(list)
    for s in secs:
        a = re.sub(r"[^\w\s]", "", (s.get("action") or "").lower()).split()
        if len(a) >= p["words"]:
            heads[" ".join(a[:p["words"]])].append(_sid(s))
    return [(v[0], f"{len(v)} shots start with '{k}': {', '.join(v[:8])}") for k, v in heads.items()
            if len(v) > p["max_repeat"]]


def short_share(items, p):
    secs = [x for x in items if x is not None]
    if len(secs) >= 4:
        short = sum(1 for x in secs if x < p["min_seconds"])
        if short / len(secs) > p["max_share"]:
            return [("", f"{short} of {len(secs)} takes are shorter than {p['min_seconds']:g} s")]
    return []


def _camera_shots():
    return {s["id"]: s for s in json.loads(CAMERA_SHOTS.read_text(encoding="utf-8"))["shots"]}


def camera_shot_unusable(s, p):
    """A named camera shot that does not exist, or that failed in our test."""
    sid = s.get("camera_shot")
    if not sid:
        return None
    shot = _camera_shots().get(sid)
    if not shot:
        return f"no camera shot {sid!r}"
    return f"{sid}: {shot['note']}" if shot["result"] == "fails" else None


def camera_shot_risk(s, p):
    """A named camera shot outside what was tested: with singing, at the wrong size, too short, in another engine."""
    shot = _camera_shots().get(s.get("camera_shot"))
    if not shot or shot["result"] == "fails":
        return None
    out = []
    if s.get("technique") == "lipsync" and not s.get("silent"):
        out.append("sung: " + ("not tested with singing, make a pilot" if shot["sung"] == "try" else "for silent takes only"))
    if shot["id"] == "dolly-zoom" and _framing_class(s.get("framing")) == "medium":
        out.append("waist-up she grows 1.3-1.6x: take it at full length")
    if (_seconds(s) or 99) < p["min_share"] * shot["seconds"]:
        out.append(f"{_seconds(s):.1f} s planned, tested at {shot['seconds']:g} s: the end of the move will be cut off")
    if s.get("engine") and s["engine"] != "h3":
        out.append(f"wording is for H3, not {s['engine']}")
    return f"{shot['id']}: " + "; ".join(out) if out else None


def camera_overuse(secs, p):
    """Too many striking cameras, one of them again and again, or one camera for the whole film."""
    out, known = [], _camera_shots()
    named = [(s, known[s["camera_shot"]]) for s in secs if s.get("camera_shot") in known]
    for sid, n in Counter(k["id"] for _, k in named if k["level"] != "everyday").items():
        if n > (1 if known[sid]["level"] == "rare" else p["max_same"]):
            out.append(("", f"{sid} {n} times in one film"))
    strong = [_sid(s) for s, k in named if k["level"] != "everyday"]
    if len(secs) >= p["min_shots"] and len(strong) / len(secs) > p["max_share"]:
        out.append(("", f"{len(strong)} of {len(secs)} shots have a striking camera: {', '.join(strong[:8])}"))
    cams = Counter((s.get("camera_shot") or s.get("camera") or "").strip().lower() for s in secs)
    cams.pop("", None)
    if len(secs) >= p["min_shots"] and cams:
        cam, n = cams.most_common(1)[0]
        if n / len(secs) > p["max_one_camera"] and not STATIC.search(cam) and cam != "static":
            out.append(("", f"{n} of {len(secs)} shots have the same camera: {cam!r}"))
    return out


CHECKS = {f.__name__: f for f in (long_and_matches, no_motion, idle_take, motion_budget, short_take, long_take, refs_count, generated_refs,
                                  bad_refs, shot_action, shot_hands, shot_wide_ltx, shot_matches, framing_run,
                                  framing_share, static_share, repeated_action, short_share, h3_speaker_ids,
                                  h3_ref_length, camera_shot_unusable, camera_shot_risk, camera_overuse)}


# ------------------------------------------------------------------ running the rules

def applies(rule, j):
    kinds = rule.get("kinds") or ["any"]
    if "any" not in kinds and not (set(kinds) & j["kinds"]):
        return False
    if rule.get("engines") and j["engine"] not in rule["engines"]:
        return False
    if rule.get("_when") and not rule["_when"].search(j["prompt"]):
        return False
    return True


def finding(rule, where, msg):
    return {"rule": rule["id"], "severity": rule["severity"], "where": where, "msg": msg, "why": rule["why"],
            "fix": rule["fix"], "source": rule["source"]}


def lint(jobs, plans, rules):
    found = []
    # "unless_project": {"takes": "short"} switches a rule off when a loaded plan made that choice (user decision)
    rules = [r for r in rules if not (r.get("unless_project") and plans and all(
        all(P.get(k, PROJECT_DEFAULTS.get(k)) == v for k, v in r["unless_project"].items()) for _, P in plans))]
    sec_by_shot = {}
    for _, P in plans:
        for s in P["sections"]:
            sec_by_shot[_sid(s)] = s
    for r in rules:
        if r["scope"] == "prompt":
            for j in jobs:
                if not applies(r, j):
                    continue
                shot = sec_by_shot.get(j["shot"]) if j["shot"] else None
                keys = r.get("unless_key") or []
                if shot and any(shot.get(k) for k in ([keys] if isinstance(keys, str) else keys)):
                    continue
                msg = None
                if r["check"] == "present":
                    m = r["_re"].search(j["prompt"])
                    msg = f"found '{m.group(0)}'" if m else None
                elif r["check"] == "absent":
                    msg = None if r["_re"].search(j["prompt"]) else "missing"
                else:
                    msg = CHECKS[r["fn"]](j, r.get("params", {}), shot)
                if msg:
                    found.append(finding(r, f"{j['src']}:{j['id']}", msg))
        elif r["scope"] == "shot":
            for path, P in plans:
                for s in P["sections"]:
                    msg = CHECKS[r["fn"]](s, r.get("params", {}))
                    if msg:
                        found.append(finding(r, f"{path.name}:{_sid(s)}", msg))
        elif r["scope"] == "sequence":
            for path, P in plans:
                secs = [s for s in P["sections"] if _ai_shot(s)]
                arg = secs
                if r["fn"] == "short_share":
                    arg = [s["to"] - s["from"] for s in secs if "to" in s and "from" in s]
                for sid, msg in CHECKS[r["fn"]](arg, r.get("params", {})):
                    found.append(finding(r, f"{path.name}:{sid or 'plan'}", msg))
            if r["fn"] == "short_share" and jobs:                    # also over loose video takes (no plan)
                vids = [j["seconds"] for j in jobs if "video" in j["kinds"]]
                for sid, msg in CHECKS["short_share"](vids, r.get("params", {})):
                    found.append(finding(r, "takes", msg))
    found.sort(key=lambda f: (SEV_ORDER[f["severity"]], f["rule"], f["where"]))
    return found


def report(found, quiet_info=False, max_per_rule=6):
    by_rule = defaultdict(list)
    for f in found:
        by_rule[f["rule"]].append(f)
    counts = Counter(f["severity"] for f in found)
    print(f"prompt factory: {counts.get('stop', 0)} stop, {counts.get('warn', 0)} warn, {counts.get('info', 0)} info")
    for rid, fs in by_rule.items():
        f0 = fs[0]
        if quiet_info and f0["severity"] == "info":
            continue
        print(f"\n[{f0['severity'].upper()}] {rid}  ({len(fs)}x)")
        print(f"  why: {f0['why']}")
        print(f"  fix: {f0['fix']}")
        for f in fs[:max_per_rule]:
            print(f"   - {f['where']}: {f['msg']}")
        if len(fs) > max_per_rule:
            print(f"   ... and {len(fs) - max_per_rule} more")


# ------------------------------------------------------------------ checklist and pilots

def _cast(s, P):
    w = s.get("who") or P.get("lead") or "claudia"
    return w if isinstance(w, list) else [w]


def checklist(P):
    """Per shot: what the storyboard reviewer must see in the start image."""
    lines = ["# Storyboard check", "",
             "Look at every start image against its lines. Write a finding only where the picture disagrees.",
             "No findings -> go straight to the pilot takes; findings -> show the sheet and the findings to the user.", ""]
    for s in P["sections"]:
        if not _ai_shot(s):
            continue
        if not _people_shot(s):
            lines.append(f"## {_sid(s)}  (b-roll, {s.get('from', '?')}-{s.get('to', '?')} s)")
            lines += [f"- [ ] {c}" for c in (f"subject: {s.get('subject') or s.get('idea') or '?'}",
                                             "no people, no figure walking into the frame",
                                             "no text, letters or logos")] + [""]
            continue
        cast = _cast(s, P)
        chk = [f"exactly {len(cast)} person(s): {', '.join(cast)} - no doubled or extra figure",
               f"framing: {s.get('framing', '?')} (2.1 pulls towards a medium close-up)",
               f"place: {s.get('set_short') or s.get('set') or '?'}",
               f"pose fits the action: {s.get('action') or s.get('motion') or '?'}",
               "hands below the shoulders, no hand in the hair or at the face, no wave",
               "no text, letters or logos; paper and screens blank",
               "faces the same person as the reference (face_id), no drift in age"]
        if "claudia" in cast and P.get("mic", True) is not False and s.get("mic", True) is not False:
            chk.append("ONE thin beige headset on HER right cheek (image left), no cable, no second microphone")
        if s.get("technique") == "lipsync":
            chk.append("mouth closed or neutral in the start image (half-open mouths stay half-open in LTX)")
        lines.append(f"## {_sid(s)}  ({s.get('from', '?')}-{s.get('to', '?')} s, {s.get('engine', 'ltx')})")
        lines += [f"- [ ] {c}" for c in chk] + [""]
    return "\n".join(lines)


def pilots(P):
    groups = defaultdict(list)
    for s in P["sections"]:
        if not _ai_shot(s):
            continue
        key = (s.get("engine", "ltx"), s.get("technique", "?"), _framing_class(s.get("framing")),
               "duo" if len(_cast(s, P)) > 1 else "solo")
        groups[key].append(_sid(s))
    return groups


# ------------------------------------------------------------------ CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("lint")
    a.add_argument("inputs", nargs="+")
    a.add_argument("--rules", default=str(RULES))
    a.add_argument("--json")
    a.add_argument("--only")
    a.add_argument("--quiet-info", action="store_true")
    c = sub.add_parser("checklist")
    c.add_argument("project")
    c.add_argument("--out")
    p = sub.add_parser("pilots")
    p.add_argument("project")
    r = sub.add_parser("rules")
    r.add_argument("--rules", default=str(RULES))
    args = ap.parse_args()

    if args.cmd == "rules":
        for x in load_rules(args.rules):
            print(f"{x['severity']:5} {x['scope']:8} {x['id']:28} {x['source']}")
        return 0
    if args.cmd in ("checklist", "pilots"):
        P = json.loads(Path(args.project).read_text(encoding="utf-8"))
        if args.cmd == "checklist":
            t = checklist(P)
            if args.out:
                Path(args.out).write_text(t, encoding="utf-8")
                print(f"wrote {args.out}")
            else:
                print(t)
        else:
            for (eng, tech, fr, n), ids in pilots(P).items():
                print(f"{eng:9} {tech:10} {fr:7} {n:5} pilot {ids[0]:6} then {len(ids) - 1} more")
        return 0
    rules = load_rules(args.rules)
    if args.only:
        keep = set(args.only.split(","))
        rules = [x for x in rules if x["id"] in keep]
    jobs, plans = load_inputs(args.inputs)
    print(f"read {len(jobs)} prompts, {len(plans)} shot plan(s), {len(rules)} rules")
    found = lint(jobs, plans, rules)
    report(found, args.quiet_info)
    if args.json:
        Path(args.json).write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
    return 2 if any(f["severity"] == "stop" for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
