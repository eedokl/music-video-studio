# Replacing a surface in a finished take (`surface_replace.py`)

A finished AI take shows a white cinema screen, a dark monitor or a green blackboard, and the film needs its own
content there: a film or silent-film intertitles on the screen, text on the monitor, chalk handwriting on the board -
with the people in front staying in front. A video model cannot be told *what* is on such a surface at which frame;
generate the shot with the surface empty and fill it afterwards with `skills/film-finish/scripts/surface_replace.py`
of this plugin. The method comes from a real music video (2026-12: cinema screen with an orchestra and a singer in
front, a blackboard, a monitor) and kept every rule that fixed an artefact there.

## Three modes

| Mode | Surface found by | Content | Figures in front |
|---|---|---|---|
| `screen` | masks per frame (SAM 3.1 + BiRefNet matte) | picture, video or `--cards` (silent-film intertitles on word times), **projected** | masks + colour rules, un-mixing at the edges |
| `quad` | colour per frame (`--find dark\|bright\|green\|hsv:...`), followed as a quad | picture / video warped in, or `--text` lines (monitor) | the colour test itself + `--occluder` masks |
| `chalk` | colour (default green board, still camera) | handwriting written stroke by stroke on the word times of `--words` | the colour test + `--occluder` masks |

```
uv run surface_replace.py screen take.mp4 out.mp4 --surface masks/screen --figure masks/woman --matte masks/matte \
       --protect masks/notes --protect masks/pearls:9 --fast masks/can --cards cards.json --at 80.71 --edge-bottom
uv run surface_replace.py quad take.mp4 out.mp4 --find dark --start-quad 686,462,1054,462,1054,668,686,668 \
       --text "Dieses Video|wurde mit KI|erzeugt." --cursor --occluder masks/woman
uv run surface_replace.py chalk take.mp4 out.mp4 --words words.json --at 90.92
```

Always first a part: `--frames a:b` renders frames a..b-1 only (the file has b-a frames; tracking still starts at 0),
and `--sheet s.png` puts input above result for four frames of it. An existing output is never overwritten without
`--replace`. The take's sound is copied (cut to the range).

## Masks for `screen`

Make them with ai-video `sam3.py video take.mp4 "<thing>" --out masks/<name>` (one folder per thing, `0001.png` =
frame 0, grey) and the matte with ai-video `near_masks.py --frames take.mp4 --out masks/matte --kind matte`
(`000001.png`, RGBA, alpha = in front). Both numberings and both formats (grey or alpha) are read; `--mask-offset K`
when the masks start at frame K (`sam3.py --from`).

- `--surface`: the FREE screen ("cinema screen", "white screen") - required.
- `--figure`: the main person in front ("woman"): her arm/hand edges get the un-mixing rules.
- `--matte`: everything in front, soft edges: hair, chairs, instruments.
- `--protect DIR[:px]`: every WHITE thing in front of the screen - sheet music, pearls (grow them: `:9`), a bucket,
  a white beak. Without it the gap rules turn them into screen content.
- `--fast DIR`: a thing that moves fast (a swinging tin can): the screen is smeared into its motion blur; close to
  it half-bright pixels count as screen. It is protected too.

## The method (screen)

1. **Projection, not paste.** `out = in*(1-a) + content * clip(in/220, 0, 1.12) * a`: the content replaces the
   screen white in proportion to its brightness, so the screen's own light fall-off, shadows on it and the motion
   blur of everything in front stay; edges of things in front (a tin can, a hose, a chair) stay clean without a
   white seam.
2. **Lead the mask up to the figures.** The surface mask grows a few pixels over bright, not warm pixels; small calm
   see-throughs as bright as the screen nearby (chair backs, between arm and body) are added; pale pixels close to
   the matte and warm mixed pixels right outside the (too fat) figure mask count as screen.
3. **Soft-edge un-mixing** with the matte: the screen white inside an edge pixel is taken out
   (`in - a*white`) and replaced by content.
4. **Last repair:** whatever is still screen white in the raw picture AND in the result, near the screen and
   outside the matte and the protected things, becomes content.
5. **Fringe rule:** 1-3 px at a figure that are brighter than its inside, and half-projected pixels through which
   white still shows, are pulled to the figure's inside colour mixed with the content.
6. **Arm/hand un-mixing:** in a band around the figure mask the figure share alpha is computed from the colour (the
   pixel lies on the line screen white -> nearest inside colour of skin or dress) and the white is replaced by
   content; pixels that are clearly skin get their raw colour back (never brighter than the inside next to them);
   pure white gaps inside the figure mask below the head (fingers, between arm and dress) become content.
7. **`--edge-bottom`:** the screen's straight bottom edge above a ledge is measured per frame (line through the lowest
   screen points, refined on the raw picture per column, smoothed over time); above it every free bright pixel is
   content, below it the ledge gets its own pixels back.

The content is placed with a quad: `--place track` (default: found by colour in frame 0, followed by the wall around
it, pulled to its measured top-left corner), `still`, `mask` (fitted to the surface mask per frame) or 8 numbers.
Thresholds are named and listed with `--tune help`; defaults are the values of the real film at 1920x1080.

## Lessons

- **SAM and BiRefNet masks are 1-2 px too fat and hard.** Pasting into the surface mask leaves a white seam around
  every figure; shrinking the figure mask instead makes arms thin. Only the un-mixing rules (3, 5, 6) give clean
  edges - keep them on.
- **Protect white objects.** Sheet music, pearls, a white bucket look exactly like screen white to every gap rule.
  Give each one a SAM mask with `--protect`, small ones grown (`:9`).
- **Skin is warm and bright.** A white test that excludes warm pixels (to keep skin) also misses the mixed
  skin/screen pixels at an arm: that is why the arm band is un-mixed by colour line, not by a white threshold. When
  you check a result, count whitish pixels WITHOUT a warmth exclusion.
- **The bottom edge must be measured per frame.** The camera moves, the lens bends the edge a little, and the mask's
  lower border lies a few pixels deep in the ledge below; a fixed or mask-only edge leaves white or grey fringes
  there. `--edge-bottom` measures it in every frame on the raw picture.
- **Check every frame on sheets**, not a few stills: leftovers can sit in single frames where an arm moves. Use
  video-review `edge_check.py` (magenta sheets of all frames and a loupe on the edges) on the output, and compare
  with the input above it (`--sheet`).
- Intertitles: the words appear when they are sung (`--cards` + word times, `--at` = song second of the take's first
  frame); the old-film flicker, grain and frame jitter are drawn per frame from `--seed`, so a part render shows the
  same frames as the whole render.
- Chalk: a word is written letter by letter (<= 0.1 s a letter, `--tune letter_s=...`), each letter along its shape
  from the top left, done before the next word starts; before the next page a sponge wipes from the left and leaves a
  haze. The chalk grain is seeded by `--seed` + page.

## Cross-check on the real film (2026-12-19)

Rebuilt with the plugin script from the film's own masks and compared with the film's version: screen frames 60-79
and 200-219 (intertitles, singer, orchestra, tin can) - identical edges, differences only from the per-frame jitter
and grain of the card; monitor frames 0-39 and board frames 20-43 (chalk) - no pixel more than 40/255 apart.
