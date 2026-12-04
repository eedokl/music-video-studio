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
| `action` | `"walks to the counter, sets the mug down, turns back to her"` | movement, repeated poses |
| `set`, `set_short` | place text | checklist |
| `look` | look name | light sentence (prompts) |
| `wave`, `mic` | `true` / `false` | switch rules off on purpose |
| `hands` **new** | `"both hands around the mug"` | hand position (otherwise looked for in `action`) |

Project keys read: `takes` (`short` / `long` / `mixed`; missing = `short`, the plan.py default), `lead`, `mic`.

## Writing a shot that holds

- **Action is a chain with an end**, from the first to the last frame: path, prop, end pose. Not "sings into the
  camera", not "natural small movements".
- **Movement through the room** comes from staging: camera fixed, figure smaller in the first frame, the text
  describes the path (ai-video `references/ltx-vs-h3.md`).
- **Hands have a place** below the shoulders; never a hand in the hair or at the face.
- **Vary** size, angle and start pose from shot to shot; check the start-image sheet for repeats.
- **One place, one master picture**; singles of the same place are cut from it, not prompted anew.
- **References are originals** from the character library, never a picture made in this project.
- **Length**: plan + 1.5-2 s reserve per take; the user's standard for action shots is 6-9 s.
