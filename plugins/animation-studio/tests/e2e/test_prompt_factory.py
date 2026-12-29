"""prompt-factory: rules stop a bad batch, the compiler writes H3 / MAGI / Seedance prompts from a shot plan with set and
look libraries, and the best-of library keeps a proven prompt and finds it again - all on synthetic input, no GPU."""
from common import Test, expect, read_json, script, write_json

FACTORY = script("prompt-factory", "factory.py")
COMPOSE = script("prompt-factory", "compose.py")
BESTOF = script("prompt-factory", "bestof.py")
CAMERAS = script("prompt-factory", "camera_shots.py")
CATALOG = script("prompt-factory", "scene_catalog.py")


def run_lint(ctx):
    takes = ctx.dir / "takes"
    for i in range(6):                                # the Ausgeloggt V1 pattern: short talking takes, static camera
        write_json(takes / f"t{i}.json", {"kind": "ltx_lipsync", "fps": 24, "frames": 49 + 8 * i,
                                         "prompt": "A small kitchen, warm light. The man speaks in German: \"Hallo.\" "
                                                   "Natural small movements, static camera."})
    write_json(takes / "still_prompt.json", "A young woman pushes her hair back with her hand in a kitchen.")
    r = ctx.uv(FACTORY, "lint", takes, check=False)
    expect(r.returncode == 2, f"lint must stop (exit 2), got {r.returncode}:\n{r.stdout[-800:]}")
    for rule in ("seq-short-takes", "nothing-moves", "take-too-short", "hand-at-head", "young-reads-teenage"):
        expect(rule in r.stdout, f"rule {rule} did not fire:\n{r.stdout[-1500:]}")
    good = ctx.dir / "good"
    write_json(good / "t.json", {"kind": "ltx_lipsync", "fps": 24, "frames": 177,
                                 "prompt": "A small kitchen, warm lamp light from the left. She walks to the counter, sets "
                                           "the mug down and turns back to him while she sings \"Hallo\"."})
    r = ctx.uv(FACTORY, "lint", good)
    expect("0 stop" in r.stdout, f"a good take must pass:\n{r.stdout}")
    ctx.note("lint: short static takes + hand at the head stop (exit 2), a 7 s take with action passes")


def run_compose(ctx):
    sets, looks, best = ctx.dir / "sets", ctx.dir / "looks", ctx.dir / "bestof"
    write_json(sets / "lab" / "set.json", {
        "place": "a white test lab: exactly one steel table in the middle, exactly one window on the image-left wall",
        "near": "a white test lab, the window out of focus behind", "light": "cool daylight from the window"})
    write_json(looks / "painted" / "look.json", {"world": "painted", "video": "Painterly storybook illustration."})
    env = {"ANIMATION_STUDIO_SET_LIBRARY": str(sets), "ANIMATION_STUDIO_LOOK_LIBRARY": str(looks),
           "ANIMATION_STUDIO_BESTOF_LIBRARY": str(best), "ANIMATION_STUDIO_CHARACTER_LIBRARY": str(ctx.dir / "none")}
    proj = ctx.dir / "proj"
    write_json(proj / "project.json", {
        "name": "factory test", "language": "en", "lead": "claudia", "character_refs": ["refs/lead.png"],
        "brief": {"wardrobe": "a grey blazer over a white top"},
        "characters": {"pip": {"pronoun": "he", "full": "a small robot with a round blue head", "far": "a small blue robot",
                               "refs": ["refs/pip.png"]}},
        "sections": [
            {"name": "s01", "from": 1.0, "to": 7.5, "technique": "lipsync", "engine": "h3", "framing": "close-up",
             "camera": "static camera", "set": "lab", "line": "We keep the lights on",
             "action": "she looks at the window, then turns to the camera and sings the line"},
            {"name": "s02", "from": 7.5, "to": 13.0, "technique": "moving", "engine": "magi", "who": "pip",
             "framing": "wide shot", "camera": "slow push-in", "set": "lab", "look": "painted",
             "action": "the robot rolls to the table, lifts a cup and puts it down again", "start_image": "start/s02.png"},
            {"name": "s03", "from": 13.0, "to": 19.0, "technique": "lipsync", "engine": "seedance", "framing": "medium shot",
             "camera": "handheld camera that tracks backward in front of her", "set": "lab",   # a locked camera with one
             "line": "Until the morning comes", "language": "de",              # movement is stopped (locked-camera-idle-figure)
             "action": "she walks to the table and puts both hands flat on it"}]})
    r = ctx.uv(COMPOSE, proj / "project.json", env=env)
    out = read_json(proj / "factory_prompts.json")
    h3, magi, sd = out["s01"]["prompt"], out["s02"]["prompt"], out["s03"]["prompt"]
    expect(h3.startswith("subject_definitions:") and "non_diegetic_music:" in h3 and "<Audio 1>" in h3
           and "<d>[English] We keep the lights on</d>" in h3 and "the window out of focus behind" in h3
           and "from the top of her hair to her chin" in h3 and "tripod" not in h3 and "Cool daylight" in h3,
           f"H3 prompt:\n{h3}")
    expect(magi.startswith("Keep the painterly") and "One continuous shot, no cuts." in magi
           and "Nobody speaks or sings." in magi and "exactly one steel table" in magi
           and isinstance(out["s02"]["seconds"], int) and out["s02"]["seconds"] == 8, f"MAGI prompt / length:\n{out['s02']}")
    expect("@Audio1" in sd and "Until the morning comes" in sd and "cool daylight from the window" in sd
           and out["s03"]["seconds"] <= 8.0, f"Seedance prompt / length:\n{out['s03']}")
    expect("0 stop" in r.stdout, f"the composed prompts must pass the rules:\n{r.stdout}")
    ctx.note(f"compose: h3 {len(h3)} chars, magi {out['s02']['seconds']} s, seedance {out['s03']['seconds']} s, 0 stop")

    # the reserve after the cut is sung too: its words come from the sheet or the shot, unknown ones are reported
    expect(r.stdout.count("words sung there are unknown") == 2, f"two sung shots without a sheet need a note each:\n{r.stdout}")
    plan = read_json(proj / "project.json")
    plan["sections"][2]["sing_after"] = ""                          # said by hand: nothing is sung there
    write_json(proj / "project.json", plan)
    words = [("We", 1.1), ("keep", 1.6), ("on", 5.0), ("Until", 7.6), ("the", 8.2), ("morning", 8.65), ("comes", 9.4)]
    write_json(proj / "analysis" / "song_sheet.json", {"words": [{"word": w, "t": t, "end": t + 0.3} for w, t in words]})
    r = ctx.uv(COMPOSE, proj / "project.json", env=env)
    out = read_json(proj / "factory_prompts.json")                  # s01: cut at 7.5, the take ends at 8.7
    expect("<d>[English] We keep the lights on Until the</d>" in out["s01"]["prompt"]
           and out["s01"]["sung_after_cut"] == "Until the" and out["s03"]["sung_after_cut"] == ""
           and "words sung there are unknown" not in r.stdout, f"words of the reserve:\n{out['s01']}\n{r.stdout}")

    # best-of: keep s02 (a still from the start image) and find it by its action
    (proj / "start").mkdir(exist_ok=True)
    ctx.ff("-f", "lavfi", "-i", "color=c=blue:s=640x360", "-frames:v", "1", proj / "start" / "s02.png")
    write_json(proj / "selection.json", {"start": {"s02": "start/s02.png"}})
    ctx.uv(BESTOF, "add", proj, "--shot", "s02", "--why", "the robot played the chain as written", env=env)
    entry = read_json(best / "magi" / "proj_s02" / "entry.json")
    expect(entry["by"] == "user" and entry["prompt"] == magi and (best / "magi" / "proj_s02" / "still.jpg").exists(),
           f"best-of entry: {entry}")
    r = ctx.uv(BESTOF, "search", "--text", "robot lifts the cup", env=env)
    expect("proj/s02" in r.stdout and "1 found" in r.stdout, f"best-of search:\n{r.stdout}")
    ctx.note("best-of: entry with still kept and found again by its action words")


def run_h3_rules(ctx):
    """H3 speaker IDs and the scene catalogue: a line without (S1) and a full-width ID are found, MiniMax's own form
    passes; the catalogue lists, finds and prints our profiles without any third-party clone configured."""
    jobs = ctx.dir / "h3"
    base = ("integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium shot of a kitchen. "
            "{who} places a cup on the table and says: <d>[English] First one of the morning.</d>\n\n"
            "overall_soundscape: A cup clinks on wood.\n\nnon_diegetic_music: N/A")
    write_json(jobs / "bad.json", {"kind": "h3", "engine": "h3", "prompt": base.format(who="The baker")})
    write_json(jobs / "wide.json", {"kind": "h3", "engine": "h3", "prompt": base.format(who="The baker （S1）")})
    write_json(jobs / "good.json", {"kind": "h3", "engine": "h3",
                                    "prompt": base.format(who="The baker with a raspy voice (S1)")})
    r = ctx.uv(FACTORY, "lint", jobs, check=False)
    lines = [l for l in r.stdout.splitlines() if "h3-speaker-id" in l or "bad.json" in l or "wide.json" in l
             or "good.json" in l]
    expect("line without speaker ID" in r.stdout and "full-width" in r.stdout,
           f"h3-speaker-id must report the missing and the full-width ID:\n{r.stdout[-1500:]}")
    expect(not any("good.json" in l and "speaker" in l for l in lines), f"the official form must pass:\n{r.stdout}")
    env = {"ANIMATION_STUDIO_H3_CASE_CATALOG": str(ctx.dir / "no_clone")}
    r = ctx.uv(CATALOG, "list", "--fit", "high", env=env)
    expect("music-video" in r.stdout and "dance-continuity" in r.stdout, f"list --fit high:\n{r.stdout}")
    r = ctx.uv(CATALOG, "search", "squash", env=env)
    expect("animation-short-3d" in r.stdout, f"search squash:\n{r.stdout}")
    r = ctx.uv(CATALOG, "snippet", "music-video", env=env)
    expect("Scene profile:" in r.stdout and "never inside a sung vowel" in r.stdout, f"snippet:\n{r.stdout}")
    ctx.note("h3-speaker-id finds a missing and a full-width ID, passes (S1); scene_catalog list/search/snippet work")


def run_cameras(ctx):
    """The camera toolbox: every usable recipe composes to an H3 prompt with no gap left, missing slots and the failed
    shot stop, and the plan rules find overuse, singing and the wrong size."""
    env = {"ANIMATION_STUDIO_CHARACTER_LIBRARY": str(ctx.dir / "none"), "ANIMATION_STUDIO_CAMERA_EXAMPLES": ""}
    data = read_json(CAMERAS.parent.parent / "assets" / "camera_shots.json")
    expect(len(data["shots"]) == 30, f"30 shots expected, {len(data['shots'])} found")
    r = ctx.uv(CAMERAS, "list", env=env)
    gone = [s["id"] for s in data["shots"] if s["id"] not in r.stdout]
    expect(not gone, f"list leaves out {gone}")
    page = (CAMERAS.parent.parent / "references" / "camera-toolbox.md").read_text(encoding="utf-8")
    gone = [s["id"] for s in data["shots"] if s["id"] not in page]
    expect(not gone, f"camera-toolbox.md leaves out {gone}")
    for e in data["edits"]:
        expect(e["id"] in r.stdout and e["id"] in page, f"{e['id']} is missing in list or camera-toolbox.md")
        expect("made in the edit" in ctx.uv(CAMERAS, "show", e["id"], env=env).stdout, f"show {e['id']}")
    base = {"name": "camera test", "language": "en", "lead": "ann", "takes": "long", "characters": {
        "ann": {"pronoun": "she", "full": "a tall woman with short red hair", "far": "a tall woman", "wardrobe": "a blue coat",
                "refs": ["refs/ann.png"]},
        "ben": {"pronoun": "he", "full": "a man with a grey beard", "far": "a bearded man", "wardrobe": "a green coat",
                "refs": ["refs/ben.png"]}}}

    def shot(i, sid, **kw):
        return {"name": f"s{i:02d}", "from": i * 9.0, "to": i * 9.0 + 8.5, "technique": "moving", "engine": "h3",
                "who": "ann", "framing": "wide shot", "set": "a city roof with towers", "camera_shot": sid,
                "action": "she looks up, turns her head and lets both hands sink", **kw}
    usable = [s for s in data["shots"] if s["result"] != "fails"]
    write_json(ctx.dir / "all" / "project.json", {**base, "sections": [
        shot(i, s["id"], camera_slots=s.get("slots", {}), who=["ann", "ben"] if s.get("cast") == 2 else "ann")
        for i, s in enumerate(usable)]})
    r = ctx.uv(COMPOSE, ctx.dir / "all" / "project.json", env=env, check=False)
    expect("motion-budget" not in r.stdout, f"a named camera must not ask for more body movement:\n{r.stdout}")
    out = read_json(ctx.dir / "all" / "factory_prompts.json")
    import re
    for i, s in enumerate(usable):
        p = out[f"s{i:02d}"]["prompt"]
        expect(not re.search(r"\{\w+\}", p) and "tripod" not in p, f"{s['id']}: gap or tripod in\n{p}")
        expect(("no cuts" in p) != bool(s.get("cuts")), f"{s['id']}: cut sentence\n{p}")
        for v in s.get("slots", {}).values():
            expect(v.rstrip(".") in p, f"{s['id']}: slot text {v!r} is missing\n{p}")
    write_json(ctx.dir / "close" / "project.json", {**base, "sections": [
        shot(1, "dolly-zoom", framing="close-up", camera_slots={"BACKGROUND": "the towers"},
             wardrobe="a white top and black boots")]})
    r = ctx.uv(COMPOSE, ctx.dir / "close" / "project.json", "--show", "s01", env=env)
    expect("head and shoulders stay pinned" in r.stdout and "shoes-outside-the-frame" in r.stdout,
           f"close dolly zoom with boots:\n{r.stdout}")
    for name, kw, word in (("gap", {"sid": "dolly-zoom"}, "BACKGROUND"), ("fail", {"sid": "dolly-zoom-telephoto"}, "DO NOT USE"),
                           ("typo", {"sid": "dolly-zom"}, "no camera shot"), ("edit", {"sid": "split-panels-stop"}, "made in the edit"), ("solo", {"sid": "rack-focus",
                            "camera_slots": {"FAR_ACTION": "reads"}}, "2 people")):
        write_json(ctx.dir / name / "project.json", {**base, "sections": [shot(1, **kw)]})
        r = ctx.uv(COMPOSE, ctx.dir / name / "project.json", env=env, check=False)
        expect(r.returncode != 0 and word in r.stdout + r.stderr, f"{name} must stop with {word!r}:\n{r.stdout}{r.stderr}")
    r = ctx.uv(FACTORY, "lint", ctx.dir / "fail" / "project.json", env=env, check=False)
    expect(r.returncode == 2 and "camera-shot-unusable" in r.stdout, f"lint must stop the failed shot:\n{r.stdout}")
    write_json(ctx.dir / "much" / "project.json", {**base, "sections": [
        *[shot(i, "snorricam") for i in range(3)], shot(3, "dolly-zoom", framing="medium shot"),
        shot(4, "low-angle-hero", technique="lipsync", line="la"), *[shot(i, None) for i in (5, 6)]]})
    r = ctx.uv(FACTORY, "lint", ctx.dir / "much" / "project.json", env=env, check=False)
    for word in ("snorricam 3 times", "4 of 7 shots have a striking camera", "waist-up", "not tested with singing"):
        expect(word in r.stdout, f"lint must report {word!r}:\n{r.stdout}")
    ctx.note("camera toolbox: 29 recipes compose without a gap, 5 bad plans stop, overuse / singing / size are reported")


TESTS = [Test("prompt-factory-cameras", run_cameras, about="camera_shots.py, \"camera_shot\" in compose.py, camera rules"),
         Test("prompt-factory-lint", run_lint, about="factory.py: the rules stop short static takes and a hand at the head"),
         Test("prompt-factory-compose", run_compose,
              about="compose.py: H3 / MAGI / Seedance prompts from a shot plan with set + look libraries; bestof.py add/search"),
         Test("prompt-factory-h3-rules", run_h3_rules,
              about="factory.py h3-speaker-id on base-mode prompts; scene_catalog.py list/search/snippet")]
