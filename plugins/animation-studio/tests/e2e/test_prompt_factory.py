"""prompt-factory: rules stop a bad batch, the compiler writes H3 / MAGI / Seedance prompts from a shot plan with set and
look libraries, and the best-of library keeps a proven prompt and finds it again - all on synthetic input, no GPU."""
from common import Test, expect, read_json, script, write_json

FACTORY = script("prompt-factory", "factory.py")
COMPOSE = script("prompt-factory", "compose.py")
BESTOF = script("prompt-factory", "bestof.py")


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


TESTS = [Test("prompt-factory-lint", run_lint, about="factory.py: the rules stop short static takes and a hand at the head"),
         Test("prompt-factory-compose", run_compose,
              about="compose.py: H3 / MAGI / Seedance prompts from a shot plan with set + look libraries; bestof.py add/search")]
