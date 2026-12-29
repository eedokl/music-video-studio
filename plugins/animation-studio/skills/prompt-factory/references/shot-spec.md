# The shot plan the factory reads

The shot spec is the claudia-music-video project.json `"sections"` entry - no second format. The factory reads these
keys; the ones marked **new** are optional and only read by the factory and the storyboard checklist.

| key | example | used for |
|---|---|---|
| `name` | `"s07"` | shot id |
| `from`, `to` | `21.5`, `28.0` | length (song seconds) - short-take rules, action rule from 4 s on |
| `technique` | `lipsync` / `moving` / `broll` / `multishot` | people vs b-roll checks |
| `engine` | `ltx` / `ltx25` / `h3` / `seedance` / `magi` | engine rules, pilots |
| `who` | `"claudia"` / `["oliver", "claudia_v2"]` | number of people on the checklist, headset line |
| `framing` | `"medium shot"` / `"wide shot"` | size variety, small-face hint, model routing |
| `camera` | `"very slow push-in"` / `"static camera"` | static-camera share |
| `camera_shot` **new** | `"snorricam"` | H3: a named camera with tested wording, replaces `camera` and the framing sentence (`camera-toolbox.md`) |
| `camera_slots` **new** | `{"BACKGROUND": "the tall towers"}` | what that camera needs to know (`camera_shots.py show <id>`) |
| `action` | `"walks to the counter, sets the mug down, turns back to her"` | movement, repeated poses |
| `set`, `set_short` | a set-library name (`"server_room"`) or free place text | place + light + master in compose, checklist |
| `look` | a look-library name (`"painted_storybook"`) or a claudia look | style sentence (compose), light sentence |
| `line` / `sing` | the sung words | sung vs silent, `<d>` / `@Audio1` / MAGI words |
| `sing_after` **new** | `"Until the"` / `""` | words sung between the cut and the end of the take (default: from `analysis/song_sheet.json` or the plan's `sheet`; `""` = nothing is sung there) |
| `wardrobe` | `"a grey blazer over a white top"` | outfit (else the character's, else the brief's) |
| `wave`, `mic` | `true` / `false` | switch rules off on purpose |
| `hands` **new** | `"both hands around the mug"` | hand position (otherwise looked for in `action`) |
| `language` **new** | `"de"` | the shot's language when it differs from the project's |
| `copies` **new** | `["a black turtleneck", "a white lab coat"]` | H3: copies of one figure, one outfit each (with `refs`, one look picture each) |
| `refs` | picture paths | reference pictures (else the characters' first refs) |
| `start_image` | `"start/s07.png"` | Seedance / MAGI start image (else the set's `master`) |
| `lead_in` **new** | `1.6` | seconds generated before the cut (default 0.5; a door already open at the cut) |
| `framing_text` **new** | own framing sentence | replaces the picture-edges sentence |
| `timeline` | `[[0.0, 1.2, "she turns"], ...]` | beats with take seconds |

Project keys read: `takes` (`short` / `long` / `mixed`; missing = `short`, the plan.py default), `lead`, `mic`,
`language`, `characters`, `character_refs`, `brief.wardrobe`, and **new** `sets` / `looks` (inline items) and
`set_library` / `look_library` / `bestof_library` (folders).

## Writing a shot that holds

- **Action is a chain with an end**, from the first to the last frame: path, prop, end pose. Not "sings into the
  camera", not "natural small movements".
- **Movement through the room** comes from staging: camera fixed, figure smaller in the first frame, the text
  describes the path (ai-video `references/ltx-vs-h3.md`).
- **Hands have a place** below the shoulders; never a hand in the hair or at the face.
- **Vary** size, angle and start pose from shot to shot; check the start-image sheet for repeats.
- **One place, one master picture**; singles of the same place are cut from it, not prompted anew.
- **References are originals** from the character library, never a picture made in this project.
- **Length**: plan + 1.5-2 s reserve per take (Muse Video 2: about 0.5 s, its end does not freeze), with the words sung in the reserve (`sing_after`, or from the sheet); the user's standard for action shots is 6-9 s.
