# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Prompt compiler: shot plan (project.json "sections") + character / set / look libraries -> engine prompts.

  uv run compose.py <project.json> [--engine h3|seedance|magi] [--only s01,s02] [--out factory_prompts.json]
                    [--show s07] [--no-lint]

Writes <project>/factory_prompts.json: {shot: {engine, prompt, negative, refs, start_image, seconds, take_from,
audio, set, look}} and runs the factory rules over it (exit 2 on a stop finding). The engine of a shot is its
"engine" key (h3 / seedance / magi); --engine sets it for every shot without one. LTX and Qwen prompts stay with
claudia-music-video (jobs.py) - the factory checks them, it does not write them.

The dialects are the ones the films found (ai-video references):
  h3        six sections (subject_definitions ... non_diegetic_music), one place text word for word per set,
            framing as picture edges, the camera said positively, sung words as <d>[Language] text</d>
  seedance  claudia-music-video's Seedance builder (who sings @Audio1, framing, character in full, beats, who is
            silent), with the place and light from the set library
  magi      the style sentence first, one continuous shot, the action with an end, "sings ALL the vocals of
            audio 1 ... at their exact timing", whole seconds <= 30

A take runs on after the cut (the reserve). The vocal runs on there too, so the prompt names those words as well: from
the measured words of the song sheet ("sheet" of the plan, default analysis/song_sheet.json) or the shot's "sing_after"
("" = nothing is sung there). Without either, a sung shot gets a note: lips without words make the reserve useless.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import _studio
_studio.use("claudia-music-video")
import camera_shots # noqa: E402
import claudia      # noqa: E402  (characters, canon texts, Seedance builder)
import factory      # noqa: E402
import libraries    # noqa: E402

LEAD = 0.5           # seconds generated before the cut (the take starts this early)
TAIL = 1.2           # seconds generated after the cut (MAGI freezes its last 0.4 s; reserve for the edit)
RESERVE = {"seedance": (0.5, 0.5)}   # Seedance lip sync holds up to ~8 s: a smaller reserve
LANGS = {"de": "German", "en": "English", "fr": "French", "es": "Spanish", "it": "Italian"}
PHOTO_VIDEO = ("The target video is a photographic 35mm film music-video shot, shallow depth of field, fine film "
               "grain, natural skin, realistic motion.")
PAINTED_KEEP = ("Keep the painterly hand-painted storybook style of image 1 in every frame (oil and gouache "
                "brushstrokes, canvas texture); do not turn it into 3D or photo.")
NEG_VIDEO = "text, letters, words, subtitles, captions, watermark, logo, scene cut, sudden scene change"

# framing as picture edges (h3-ref2va.md: shot-size words flip, named edges hold)
FRAMES = {
    "close": "A tight frontal close-up: {poss} face fills the picture from the top of {poss} hair to {poss} chin, only "
             "the tops of {poss} shoulders at the lower edge.",
    "medium": "A frontal medium shot: {subj} is seen from the waist up, {poss} head in the upper third of the picture.",
    "wide": "A frontal full-length shot: {poss} whole figure from the top of {poss} head to {poss} feet fills almost "
            "the full height of the picture, with a little floor below {poss} feet.",
}
GROUP_FRAMES = {
    "close": "A frontal shot of their heads and shoulders side by side, filling the picture.",
    "medium": "A frontal medium shot of all of them from the waist up, side by side.",
    "wide": "A frontal full-length shot: all of them from head to feet, a little floor below their feet.",
}
PREP = re.compile(r"(in|at|on|inside|outside|right|by|near|under|behind|in front)\b", re.I)
STILL_CAMERA = "The framing is exactly the same in every frame, from the first to the last."


def cap(t):
    t = (t or "").strip()
    return t[:1].upper() + t[1:]


def end(t):
    t = (t or "").strip()
    return t if not t or t[-1] in ".!?" else t + "."


# ------------------------------------------------------------------ context of one shot

def cast(P, s):
    if s.get("copies"):                               # several copies of one figure, one outfit (+ look picture) each
        one = cast(P, {k: v for k, v in s.items() if k not in ("copies", "refs")})[0]
        refs = s.get("refs") or []
        return [dict(one, wardrobe=w, refs=[refs[i]] if i < len(refs) else one.get("refs", [])[:1])
                for i, w in enumerate(s["copies"])]
    c = claudia.cast_of(s)
    if c is None:                                     # the built-in Claudia with her stage microphone
        refs = P.get("character_refs") or []
        c = [{"name": "claudia", "noun": "woman", "subj": "she", "poss": "her", "obj": "her",
              "full": claudia.ID_FULL, "far": claudia.ID_FAR, "video": claudia.ID_VIDEO,
              "keep": "face, hair, single orange streak, star clip and the one headset microphone on her right cheek",
              "refs": refs if isinstance(refs, list) else [refs]}]
    out = []
    for x in c:
        x = dict(x)
        x["wardrobe"] = s.get("wardrobe") or x.get("wardrobe") or (P.get("brief") or {}).get("wardrobe") or ""
        x["text"] = x["full"] + claudia._opts(x, s)
        out.append(x)
    return out


def reserve_words(P, s, base, end):
    """The words sung between the cut and the end of the take. None = unknown (no sheet, no "sing_after")."""
    if "sing_after" in s:
        return str(s["sing_after"]).strip()
    f = base / P.get("sheet", "analysis/song_sheet.json")
    if "to" not in s or not f.is_file():
        return None
    words = json.loads(f.read_text(encoding="utf-8")).get("words") or []
    return " ".join(w["word"].strip() for w in words if s["to"] - 0.05 <= w["t"] < end - 0.15) if words else None


def context(P, s, base, engine):
    who = cast(P, s)
    set_item = libraries.resolve("set", s.get("set"), P, base)
    look_item = libraries.resolve("look", s.get("look"), P, base)
    place = (set_item or {}).get("place") or s.get("set") or s.get("set_short") or ""
    near = (set_item or {}).get("near") or place
    light = (set_item or {}).get("light") or (look_item or {}).get("light") or ""
    sung = s.get("technique") not in ("broll", "moving") and not s.get("silent") and bool(s.get("sing") or s.get("line"))
    words = re.sub(r"\s+", " ", re.sub(r"[\"„“”]", "", s.get("sing") or s.get("line") or "")).strip()
    plan = (s["to"] - s["from"]) if "to" in s and "from" in s else 6.0
    lead = float(s.get("lead_in", RESERVE.get(engine, (LEAD, TAIL))[0]))
    secs = plan + lead + RESERVE.get(engine, (LEAD, TAIL))[1]
    if engine == "magi":
        secs = min(30, math.ceil(secs))
    after = reserve_words(P, s, base, s.get("from", 0) - lead + secs) if sung else ""
    if after:
        words = f"{words} {re.sub(chr(34), '', after)}"
    return {"s": s, "sid": factory._sid(s), "engine": engine, "who": who, "set": set_item, "look": look_item,
            "place": place, "near": near, "light": light, "objects": (set_item or {}).get("objects") or [],
            "sung": sung, "words": words.rstrip(",;:."), "lang": LANGS.get(str(s.get("language") or P.get("language", "en"))[:2], "English"),
            "after": after, "plan": plan, "seconds": round(secs, 2), "take_from": round(s.get("from", 0) - lead, 3),
            "size": factory._framing_class(s.get("framing")), "world": (look_item or {}).get("world", "photo")}


def framing_sentence(c):
    fr = c["s"].get("framing") or ""
    if c.get("shot"):                                # a named camera shot opens in its own tested framing
        return camera_shots.fill(camera_shots.pick(c["shot"]["framing"], c["size"]), c["who"][0], c["s"].get("camera_slots"))
    if c["s"].get("framing_text"):                    # the shot's own wording wins
        return end(c["s"]["framing_text"])
    a = c["who"][0]
    table = GROUP_FRAMES if len(c["who"]) > 1 else FRAMES
    edges = re.search(r"\b(from the|up|to (the|his|her) (feet|knees|chin)|fills|waist|thighs|knees|chest)\b",
                      re.sub(r"close[- ]up", "", fr, flags=re.I), re.I)
    if c["size"] in table and not edges and len(fr.split()) <= 3:      # a bare size: say it as picture edges
        return table[c["size"]].format(subj=a["subj"], poss=a["poss"])
    return end(cap(fr)) if fr else ""                # the plan already names the edges - keep its words


def camera_sentence(c):
    if c.get("shot"):
        return camera_shots.fill(camera_shots.pick(c["shot"]["text"], c["size"]), c["who"][0], c["s"].get("camera_slots"))
    cam = c["s"].get("camera") or "static camera"
    if factory.STATIC.search(cam) or cam.strip().lower() in ("static", "static camera"):
        return STILL_CAMERA                          # positive, and never names the camera as an object
    return end(cap(cam))


def action_text(c):
    s = c["s"]
    if s.get("timeline"):                             # [[t0, t1, action], ...] seconds from the shot start
        return " ".join(f"At {float(t0) + LEAD:.1f} s {str(act).strip().rstrip('.')}." for t0, _t1, act in s["timeline"])
    t = end(cap(s.get("action") or s.get("motion") or ""))
    if s.get("hands"):
        t += " " + end(cap(s["hands"]))
    return t


# ------------------------------------------------------------------ dialects

def named_shot(c):
    """"camera_shot" of the plan -> its recipe (assets/camera_shots.json); stops on a gap the prompt would show."""
    sid = c["s"].get("camera_shot")
    if not sid:
        return None
    shot = camera_shots.shots().get(sid)
    if sid in camera_shots.edits():
        raise SystemExit(f"shot {c['sid']}: {sid} is made in the edit from several takes - plan each take as its own shot "
                         f"(camera_shots.py show {sid})")
    if not shot:
        raise SystemExit(f"shot {c['sid']}: no camera shot {sid!r} (camera_shots.py list)")
    if shot["result"] == "fails":
        raise SystemExit(f"shot {c['sid']}: camera shot {sid} - {shot['note']}")
    gaps = camera_shots.missing_slots(shot, c["s"].get("camera_slots"))
    if gaps:
        raise SystemExit(f"shot {c['sid']}: camera shot {sid} needs \"camera_slots\": " + ", ".join(
            f"{k} (e.g. {shot['slots'][k]!r})" for k in gaps))
    if len(c["who"]) < shot.get("cast", 1):
        raise SystemExit(f"shot {c['sid']}: camera shot {sid} needs {shot['cast']} people in \"who\"")
    return shot


def h3_prompt(c):
    c["shot"] = named_shot(c)
    if c["shot"]:
        c["size"] = camera_shots.size_of(c["shot"], c["size"])
    who, n = c["who"], len(c["who"])
    noun = who[0]["noun"]
    pics, subj_lines, keep_lines = [], [], []
    for i, a in enumerate(who, 1):
        refs = a.get("refs") or []
        pics.append(refs[0] if refs else None)
        subj_lines.append(f"<Subject {i}> is the {a['noun']} in <Picture {i}>, {a['text']}"
                          + (f", wearing {a['wardrobe']}" if a["wardrobe"] else "") + ".")
        keep_lines.append(f"<Subject {i}> (appears in [Shot 1]): fully_preserved - {a['poss']} {a.get('keep', 'face and hair')}"
                          f" and {a['poss']} complete outfit from <Picture {i}> are retained; the environment is new.")
    if n > 1 and len({a["name"] for a in who}) == 1:
        subj_lines.append(f"All subjects are identical copies of the same {noun} with the same face and hair; only "
                          "their clothes differ.")
    if n == 1 and c["size"] == "close" and len(who[0].get("refs") or []) > 1:   # a close-up gets its face picture too
        pics.append(who[0]["refs"][1])
        subj_lines.append(f"<Picture 2> shows the face of <Subject 1> in close-up; use it for the face only.")
    names = " and ".join(f"<Subject {i}>" for i in range(1, n + 1))
    voice = "female" if who[0]["subj"] == "she" else "male"
    if c["sung"]:
        aud = f"<Audio 1> is a sung {voice} vocal in {c['lang']}, reused as the target video's vocal track."
        verb = ("sing" if n > 1 else "sings") + " the line from <Audio 1>, lip-synced"
        line = (f" The sung words are <d>[{c['lang']}] {c['words']}</d> Every mouth that sings forms the syllables "
                "clearly." + (" They sing it together in unison." if n > 1 else ""))
        copy, sound, tag = ("<Audio 1>: fully_copy - <Audio 1> is reused 1:1 as the complete final audio track.",
                            "Only the sung vocal of <Audio 1>.", "[reference generation + audio reuse]")
    else:
        aud, verb, copy, tag = "", ("sing" if n > 1 else "sings") + " nothing; a silent action shot", "", \
            "[reference generation]"
        line = " Nobody speaks or sings; all lips stay closed for the whole shot."
        sound = "Silence; no voice, no music."
    people = (f"There is exactly one {noun} in the shot." if n == 1 else
              f"Exactly {n} people, from image left to image right: {names}. There are no other people.")
    if c["shot"] and "people" in c["shot"]:          # panels, a crowd, somebody who is not in the picture yet
        people = c["shot"]["people"]
    cuts = bool(c["shot"] and c["shot"].get("cuts"))
    place = c["near"] if c["size"] == "close" and not c["shot"] else c["place"]
    objects = " ".join(end(o) for o in c["objects"]) if c["size"] != "close" else ""
    style = (c["look"] or {}).get("video") or PHOTO_VIDEO
    shot = " ".join(x for x in (f"[Shot 1] The place is {place.rstrip('.')}.", objects, end(cap(c["light"])), people,
                                framing_sentence(c), camera_sentence(c), action_text(c)) if x) + line + \
        ("" if cuts else " One continuous shot, no cuts.")
    short_place = re.split(r"[:;]", c["place"])[0].strip()
    parts = ["subject_definitions:", *subj_lines, aud, "", "summary:",
             f"{tag} {'A quick montage' if cuts else 'One continuous shot'} {short_place if PREP.match(short_place) else 'in ' + short_place}: "
             f"{names} {verb}.", "", "retention_analysis:", *keep_lines,
             copy, "", "detailed_description:", style, shot, "", "overall_soundscape:", sound, "",
             "non_diegetic_music:", "N/A"]
    return "\n".join(p for p in parts if p is not None), [p for p in pics if p]


def seedance_prompt(c, P):
    s = dict(c["s"])
    place = (c["near"] if c["size"] == "close" else c["place"]).rstrip(". ")
    s["set_short"] = place + (f", {c['light'].rstrip('. ')}" if c["light"] else "")
    wardrobe = c["who"][0]["wardrobe"] or "plain everyday clothes"
    p = claudia.seedance_prompt(s, wardrobe, c["words"] if c["sung"] else "")
    if not c["sung"]:
        p = re.sub(r"^.*?sings @Audio1[^\n]*\n\n", "", p, flags=re.S)
        p = p.replace("Only she sings.", "Nobody speaks or sings; all lips stay closed.") \
             .replace("Only he sings.", "Nobody speaks or sings; all lips stay closed.")
    refs = [r for a in c["who"] for r in (a.get("refs") or [])[:1]]
    return p, refs


def magi_prompt(c):
    look = c["look"] or {}
    style = look.get("keep_style") or (PAINTED_KEEP if c["world"] == "painted" else look.get("video") or PHOTO_VIDEO)
    who = c["who"]
    a = who[0]
    names = " and ".join(f"the {x['noun']} with {x['far'].split(' with ', 1)[-1]}" if " with " in x["far"] else x["far"]
                         for x in who)
    parts = [style, "One continuous shot, no cuts.",
             end(cap(c["near"] if c["size"] == "close" else c["place"])), end(cap(c["light"])),
             f"Keep {names} exactly as in image 1.", framing_sentence(c), camera_sentence(c), action_text(c)]
    if c["sung"]:
        subj = cap(a["subj"])
        parts.append(f"{subj} sings ALL the vocals of audio 1 in {c['lang']}, at their exact timing: \"{c['words']}\". "
                     "Lips match every sung syllable of audio 1 exactly, mouth opening clearly on the vowels; natural "
                     f"lively body movement and gestures. {subj} is the only singer.")
        if c["lang"] != "English":
            parts.append(f"The lyrics are {c['lang'].upper()}; {a['subj']} sings exactly these words and nothing else, "
                         "no English, no humming, no extra syllables.")
    else:
        parts.append("Nobody speaks or sings.")
    return " ".join(p for p in parts if p), []


def compose_shot(P, s, base, engine):
    c = context(P, s, base, engine)
    if engine == "h3":
        prompt, refs = h3_prompt(c)
    elif engine == "seedance":
        prompt, refs = seedance_prompt(c, P)
    elif engine == "magi":
        prompt, refs = magi_prompt(c)
    else:
        raise SystemExit(f"shot {c['sid']}: engine {engine!r} - compose.py writes h3, seedance and magi prompts")
    neg = ", ".join(x for x in (NEG_VIDEO, (c["set"] or {}).get("negative"), (c["look"] or {}).get("negative"),
                                *[a.get("negative") for a in c["who"]]) if x)
    start = s.get("start_image") or (c["set"] or {}).get("master") if engine in ("seedance", "magi") else None
    rec = {"engine": engine, "prompt": prompt, "negative": neg, "refs": s.get("refs") or refs,
           "start_image": start, "seconds": c["seconds"], "take_from": c["take_from"],
           "audio": {"from": c["take_from"], "dur": c["seconds"]} if c["sung"] else None,
           "sung_after_cut": c["after"] or "",
           "set": (c["set"] or {}).get("_name"), "look": (c["look"] or {}).get("_name")}
    notes = [f"{a['name']} has no wardrobe (shot / character / brief)" for a in c["who"] if not a["wardrobe"]]
    if c["after"] is None:
        notes.append("the take runs on after the cut, but the words sung there are unknown - give the plan a \"sheet\" "
                     "or the shot \"sing_after\"; otherwise the lips are wrong there and the reserve cannot be used")
    if s.get("set") and not c["set"] and len(str(s["set"]).split()) <= 3:
        notes.append(f"set \"{s['set']}\" is not in the set library - used as free text")
    if s.get("look") and not c["look"]:
        notes.append(f"look \"{s['look']}\" is not in the look library - default style used")
    if engine in ("seedance", "magi") and not start:
        notes.append("no start image (shot \"start_image\" or the set's master picture)")
    if s.get("camera_shot") and engine != "h3":
        notes.append("\"camera_shot\" is tested wording for H3 only - this engine uses the shot's \"camera\"")
    for n in notes:
        print(f"note {c['sid']}: {n}")
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--engine", choices=["h3", "seedance", "magi"])
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--show", help="print the prompt of these shots")
    ap.add_argument("--no-lint", action="store_true")
    a = ap.parse_args()
    pj = Path(a.project)
    P = json.loads(pj.read_text(encoding="utf-8"))
    base = pj.parent
    claudia.setup(P)
    errs = []
    for kind in ("set", "look"):
        for name in (P.get(kind + "s") or {}):
            item = libraries.resolve(kind, name, P, base)
            errs += libraries.check_item(kind, item) if item else []
    for e in errs:
        print("library:", e)
    only = set(a.only.split(",")) if a.only else None
    out = {}
    for s in P["sections"]:
        sid = factory._sid(s)
        eng = s.get("engine") if s.get("engine") in ("h3", "seedance", "magi") else a.engine
        if not eng or (only and sid not in only) or s.get("technique") in ("still", "title"):
            continue
        out[sid] = compose_shot(P, s, base, eng)
    if not out:
        sys.exit("no shot with engine h3 / seedance / magi (set the shot's \"engine\" or pass --engine)")
    dest = Path(a.out) if a.out else base / "factory_prompts.json"
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {dest} ({len(out)} shots)")
    for sid in (a.show.split(",") if a.show else []):
        if sid in out:
            print(f"\n----- {sid} ({out[sid]['engine']}, {out[sid]['seconds']} s, refs {out[sid]['refs']})\n"
                  f"{out[sid]['prompt']}")
    if a.no_lint:
        return 0
    rules = factory.load_rules()
    jobs, _ = factory.load_inputs([str(dest)])
    found = factory.lint(jobs, [(pj, P)], rules)
    factory.report(found, quiet_info=True)
    return 2 if any(f["severity"] == "stop" for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
