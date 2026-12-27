# prompt-factory - shots right the first time (photoreal AI video)

Building block, not a skill. Scope today: photoreal AI video (claudia-music-video, ai-video engines LTX / H3 /
Seedance / MAGI, Qwen / FLUX start images) - there GPU time is what a wrong method costs. 2D / bricks later.

A prompt is not typed freely. It comes from a **shot plan** (project.json `"sections"`, see
`references/shot-spec.md`) and the **libraries** (characters, sets, looks), is written by the engine's **dialect**,
goes through **rules** (`assets/rules.toml`), and the start images are checked against a **storyboard checklist**
before one take runs. Then one pilot per kind of shot, then the batch (CONVENTIONS "Before a long run").

```
best-of examples -> shot plan -> compose.py (h3 / seedance / magi) or jobs.py (ltx / qwen) -> factory.py lint
                 -> start images -> storyboard check (checklist) -> pilots -> night run -> bestof.py add
```

## Commands

Scripts in `skills/prompt-factory/scripts/` of this plugin; run them with `uv run` (stdlib only).

```
uv run bestof.py search --engine h3 --text "walks to the door"     # proven wording + still, before writing
uv run compose.py <proj>/project.json [--engine h3|seedance|magi] [--show s07]   # -> factory_prompts.json + lint
uv run factory.py lint <proj>/project.json <proj>/jobs.json   # shot + sequence + prompt rules; exit 2 on a stop
uv run factory.py lint <folder>                               # any *.json: take records, *_prompt.json, shots.json
uv run factory.py checklist <proj>/project.json --out <proj>/storyboard_check.md
uv run factory.py pilots <proj>/project.json                  # one pilot per (engine, technique, size, solo/duo)
uv run factory.py rules                                       # the rules with their source
uv run scene_catalog.py serve --open                          # H3 scene profiles + template catalogue page (references/h3-scene-profiles.md)
uv run scene_catalog.py snippet <id>                          # one profile's rules for the prompt writer
uv run camera_shots.py list [--need shock] [--sung]           # the camera toolbox: 30 named shots + 2 split screens made in the edit, by what the moment needs
uv run camera_shots.py show <id>                              # tested wording, slots, limits
uv run bestof.py add <proj> --shot s07 --why "..."            # keep a shot the user praised
uv run bestof.py harvest <proj> [--all --by standard]         # hand picks of a film (all shots of a standard film)
```

## The gate (user decision 2026-12-04)

0. **Choose the cameras** with `references/camera-toolbox.md` before the shot list is written: what the moment needs,
   then the camera, with a reason (`"camera_shot"` on the shot; H3 wording, tested once each).
1. Look up `bestof.py search` for the kinds of shot the film needs; write the plan's actions in that spirit (from
   this song, not copied). Run `compose.py` (hosted / H3 engines) or `jobs.py` (LTX), then `lint`. **Stop**
   findings are fixed before anything renders; **warn** findings are read and fixed or kept on purpose (say which
   in the report); **info** is a hint.
2. Render the start images only (`night_run.py --phases flux,qwen_edit`), make the sheet (ai-video `sheets.py`).
3. Write `checklist`, then look at every start image against its lines yourself (and `face_id` / `canon.py`
   numbers where they exist). Write down only what disagrees.
4. **No finding: go on to the pilots without asking.** Findings: show the sheet + the findings to the user and fix
   them first. The storyboard is not shown when it is clean.
5. One pilot take per line of `pilots` - measure it with ai-video `take_motion.py` and `take_check.py` (with `--head --strip` when it shows a face; a take that reads STILL goes back to
   the prompt, not to the user) and compare it with the user's reference film (e.g. "Too Much to Carry");
   then the batch through the watchdog. Hosted engines (Seedance, MAGI) cost credits: name the price and ask first.
6. After the film: `bestof.py add` for the shots the user liked (with the reason in their words).

## Compiler (compose.py)

The dialects the films found (ai-video `references/h3-ref2va.md`, `seedance.md`, `magi2.md`):

| engine | shape |
|---|---|
| `h3` | six sections; one `<Subject n>` line per figure with identity + outfit; `<Audio 1>` + `fully_copy` when sung; `[Shot 1]` = place text word for word (the set's `near` text for close-ups), counted objects, light, "exactly N", framing as picture edges, the camera said positively (never "tripod"), the action chain, `<d>[Language] words</d>` |
| `seedance` | claudia-music-video's builder: who in `@Image1` sings `@Audio1` with the words, framing + camera, place + light from the set, the character in full, the beats, who is silent; reserve 0.5 + 0.5 s so takes stay <= 8 s |
| `magi` | the look's style sentence first (painted world: "keep the painterly style of image 1 ..."), one continuous shot, place, light, "keep <figures> exactly as in image 1", framing, camera, action with its end, "sings ALL the vocals of audio 1 in <Language>, at their exact timing" (+ the language guard for non-English); whole seconds <= 30 |

LTX and Qwen prompts stay with claudia-music-video (`jobs.py`); the factory checks them. Take length = plan +
0.5 s before + 1.2 s after the cut (`"lead_in"` per shot). Characters come from claudia-music-video
(`project.json "characters"`, the character library, built-in Claudia); `"copies"` = several copies of one figure.

Prompts by hand - a free Seedance scene, a multi-shot sequence without singing, an ad-hoc prompt with
references (STAGE/SHOT template, reference tags, `() <> {} []` audio notation, checklist):
`references/seedance-prompting.md`. Seedance 2.6 by hand (plain prose with time anchors, two example prompts):
`references/seedance-2-6-prose.md`. For sung takes in a film the `seedance` dialect above wins.
Muse Video 2 has no dialect here: write its prompt by hand with the template in ai-video `references/muse.md`
(`muse.py cost` notes the known traps).

## Libraries

Like the character library: a folder per item, found through the project key or the machine config
(`check_tools.py --set set_library=<folder> look_library=<folder> bestof_library=<folder>`).

- **set** `<name>/set.json`: `place` (word for word, objects on fixed sides and counted, "there is no second ..."),
  `near` (what a close-up sees), `light` (must contain "light"), `objects`, `anchor`, `master` (one master picture
  of the place: singles of the same place are cut from it, ai-video `master_crops.py`), `negative`.
- **look** `<name>/look.json`: `world` (photo / painted), `video` (style sentence), `keep_style` (MAGI / painted),
  `still` (start-image style), `light`, `negative`.
- A shot's `"set"` / `"look"` naming an item uses it; any other text stays free text. Inline: project.json
  `"sets"` / `"looks"`, `{"library": true, ...}` to override single keys.
- **best-of** `<engine>/<project>_<shot>/entry.json + still.jpg`: the prompt, the shot spec, why, by whom
  (`user` > `standard` > `auto`). Harvest and add refuse prompts that break a factory rule - an example must not
  teach a known fault. The takes page marks every shot as a hand pick once used; then harvest treats them as
  measured picks (only `--all` takes them).

## Rules are data

`assets/rules.toml` - every rule names what it catches, **why** (the film it was learned on), the **fix** and its
**source**. A lesson from a new film becomes a rule here (not only a note in a lessons file): add a `[[rule]]` with
a regex (`check = "present"` / `"absent"`) or a small named function in `factory.py` (`check = "custom"`).
Severity `stop` only for faults that cost a whole batch; a choice the user made switches a rule off with
`unless_project` (e.g. `takes = "short"`) or `unless_key` on the shot (e.g. `"wave": true`).

Checked against real projects (2026-12-04):

| project | result | what it found |
|---|---|---|
| Ausgeloggt V1 (rejected) | exit 2 | 48 of 64 takes under 4 s, all 64 "static camera" with no movement |
| Das Warum (hand-in-hair complaint) | exit 2 | "hand through his hair" in 98 prompts, the reference with the hand, 'sings softly' (mumble), 10 shots open with 'he leans a', 65 % close-ups |
| Du bist die Maschine | 0 stop | the waves the user later had removed, black background on long takes |
| Too Much to Carry (the user's standard) | 0 stop | one deliberately still shot, liquids hints |

`claudia.check` (canon: microphone, streak, "young") and the direction hints of `jobs.py` stay where they are;
the factory adds the method rules (length, movement, references, model routing, sequence variety) and works on any
project's json, not only claudia-music-video's.

## Not built yet

- An automatic storyboard reviewer; today Claude reads the sheet against the checklist.
- Harvest of films with their own take scripts (Mangar & Lichti's MAGI `takes.py`): add single shots by hand.
- Set master pictures made by the factory itself (today: a picked start image named as `master`).
