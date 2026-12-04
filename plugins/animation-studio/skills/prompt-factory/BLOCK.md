# prompt-factory - shots right the first time (photoreal AI video)

Building block, not a skill. Scope today: photoreal AI video (claudia-music-video, ai-video engines LTX / H3 /
Seedance / MAGI, Qwen / FLUX start images) - there GPU time is what a wrong method costs. 2D / bricks later.

A prompt is not typed freely. It comes from a **shot plan** (project.json `"sections"`, see
`references/shot-spec.md`), goes through **rules** (`assets/rules.toml`), and the start images are checked against
a **storyboard checklist** before one take runs. Then one pilot per kind of shot, then the batch
(CONVENTIONS "Before a long run").

```
shot plan  ->  prompts (claudia.py / jobs.py; engine dialects)  ->  factory.py lint  ->  start images
           ->  storyboard check (checklist)  ->  pilots  ->  night run
```

## Commands

`F` = `skills/prompt-factory/scripts/factory.py` of this plugin; run it with `uv run` (stdlib only).

```
uv run F lint <proj>/project.json <proj>/jobs.json   # shot + sequence + prompt rules; exit 2 on a stop rule
uv run F lint <folder>                               # any *.json: take records, *_prompt.json, shots.json
uv run F checklist <proj>/project.json --out <proj>/storyboard_check.md
uv run F pilots <proj>/project.json                  # one pilot shot per (engine, technique, size, solo/duo)
uv run F rules                                       # list the rules with their source
```

## The gate (user decision 2026-12-04)

1. Plan the shots (`plan.py` / brief). Run `lint`. **Stop** findings are fixed before anything renders; **warn**
   findings are read and either fixed or kept on purpose (say which in the report); **info** is a hint.
2. Render the start images only (`night_run.py --phases flux,qwen_edit`), make the sheet (ai-video `sheets.py`).
3. Write `checklist`, then look at every start image against its lines yourself (and `face_id` / `canon.py`
   numbers where they exist). Write down only what disagrees.
4. **No finding: go on to the pilots without asking.** Findings: show the sheet + the findings to the user and fix
   them first. The storyboard is not shown when it is clean.
5. One pilot take per line of `pilots` - compare it with the user's reference film (e.g. "Too Much to Carry");
   then the batch through the watchdog.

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

- Prompt compiler from the shot plan for H3 / Seedance / MAGI (claudia.py composes LTX and Qwen prompts today).
- Set library (one master picture per place, singles cut from it - ai-video `master_crops.py`) and look library as
  their own files.
- An automatic storyboard reviewer; today Claude reads the sheet against the checklist.
- A best-of library of winning prompts per kind of shot.
