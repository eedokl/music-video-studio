# Light, dust and tone per shot, made in code

A video model is good at people, cloth and rooms and bad at events that need an exact moment. So the take is rendered
without them and they are laid over it. All of this came from one film rebuilt shot by shot with MiniMax H3 (2026-12).

| Wanted | What H3 did | Tool |
|---|---|---|
| lamps on a dress go on at 0.5 s | 1 s late | `light_points.py`, `points` |
| a seal glows up and goes dark again | kept glowing | `light_points.py` on the still, `glints` + `push` |
| a band of light crosses the picture | opaque neon tube, wrong speed | `light_sweep.py` |
| star dust turns one dress into another | equal dots, rings, thick strokes | `sparkle_swarm.py` |
| one picture or many clips on a wall of screens | invents lamps and strangers | `screen_wall.py` (`screen-wall.md`) |
| the tones of the shot next to it | darker, more colourful, harder | `match_take.py` |

## Order of work

1. Render the take **without** the effect and do not mention it, not even as "stays off" (`h3-start-image.md`,
   "A fixed end image").
2. Watch the take and note the times **in the take**. H3 plays an event 0.2-0.6 s away from the time in the prompt.
3. Place the effect on single frames with `--at S`, then render with `--sheet`.
4. `match_take.py` first, light and dust after it: a curve over finished lights changes their colour.

## Lamps (`light_points.py`)

- The picture with the lamps on must have the framing of the take. The end image of the take is ideal.
- Draw the `zone` tight around the object: bright skin, snow or jewellery outside it stays out.
- Use the piece up to the moment where the take shows lamps of its own, or they double.
- "the body moved further than max_shift" means that the shift could not be measured in those frames. Look at them;
  a figure that turns or walks towards the camera cannot be followed by a shift.

## Dust (`sparkle_swarm.py`)

- Read the path off a dense strip (every 0.15 s): a swarm lives from fast turns, not from an even line.
- Let the `edge` run exactly with the change in the take. The swarm leads by one or two frames.
- Thick strokes of light in the take itself cannot be covered. Render the take again without the word "glow".

## Tone (`match_take.py`)

- Start images as well: correct them before the video model sees them, the take inherits the look.
- Leave burned-in text out with `--box`. The two parts must show the same moment, with about the same things in view.
- 75 % is the default: the full curve copies differences that belong to the content.
- Look at the shot raw and corrected. A shot in which a lamp goes on or somebody steps into the light stays raw, or is
  compared only up to that moment.

## Lyrics in the picture

Whisper puts the first word of a line into the pause before it. Measure line starts on the isolated lead voice
(song-analysis `refine_timing.py`), check line ends by eye, and let no line begin before the one before it is gone.
