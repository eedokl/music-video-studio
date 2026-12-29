# Text on a carried sign (sign_text.py)

AI video models cannot write a sign: ask for "KEINE KUNST" on a board and the letters come out as scribbles that
change every frame. Generate the take with a **blank** board instead (a plain wooden sign, one colour, no writing)
and paint the text on afterwards with `skills/film-finish/scripts/sign_text.py` of this plugin. It follows the board
while it is carried, swings, tilts, falls and slides out of the picture. Proven on "Schrei den Regen" (2026-12): one
sign in four shots, among them a board that falls to the ground and leaves the frame at the bottom.

## Usage

```
uv run sign_text.py take.mp4 take_sign_v1.mp4 --text KEINE --text KUNST --seed 540,705 --start 5 --sheet sheet.png
```

| option | what |
|---|---|
| `--text LINE` | one line of the sign; repeat for more lines |
| `--seed x,y` | the board's centre on the start frame (default: the largest board-coloured patch) |
| `--box x0,y0,x1,y1` | a box on the board on the start frame: seed point AND colour range learned from it (10-90 % of the box, widened) - for boards that are not the default wood brown |
| `--start N` | frame where the tracking starts (default: first of `--frames`, else 0); pick a frame where the board is fully visible and sharp |
| `--hsv-lo / --hsv-hi h,s,v` | board colour range in OpenCV HSV (h 0-179); default `9,95,36` .. `19,205,180` = weathered brown wood |
| `--mode corners` | (default) four corners per frame: perspective, tilt, falling, a corner outside the picture |
| `--mode rect` | upright board (tilt < 12 deg) held by a figure whose claws / feathers / hands touch it: very calm path, extrapolated when the board runs out at the bottom |
| `--mode turn` | board turning on a string: rotated rectangle per frame, ends at the bottom edge |
| `--font`, `--px`, `--fill` | font file or installed name (default Segoe Print Bold, a painted hand; no downloads); letter size on the 800 px canvas, default as large as fits `--fill` 0.8 of the board |
| `--ink r,g,b`, `--opacity`, `--grain` | paint colour (default chalk white 230,220,196), 0.85, brush unevenness (0 = even; 0.28 = dry brush) |
| `--strike 0` | strike a line out by hand (two restless strokes) |
| `--smear` | smear the text along the board's motion (fast swings where the board itself is blurred) |
| `--frames a:b` | text only on frames a..b (0-based, both included); the rest of the take stays untouched |
| `--matte DIR --matte-offset N` | occluder mattes: ai-video `sam3.py video ... --alpha` (white + alpha) or `near_masks.py` / grey masks; file k (sorted, `0001.png ...`) = take frame N + k. The text disappears under hands and claws |
| `--check` | draw the tracked board (yellow, red dot = text top-left) and the frame number instead of text |
| `--mess a:b` | print the corners of these frames: raw, deviation from the neighbours, after the repairs, what was rebuilt |
| `--sheet png` | 6x4 contact sheet over the frames with text |
| `--replace` | overwrite an existing output (otherwise refused) |

The take's sound is copied; encoding through studio-core `encoding.h264` (crf 14).

## Method

1. **Find** the board per frame by colour (HSV range, small specks removed). From the start frame the tracker walks
   forward and backward and takes the patch that joins the previous one (close to its centre, similar area; a patch
   that runs out of the picture may shrink). Plank joints are closed; claws, strings and hands in other colours stay
   holes in the patch, so the text is never painted over them.
2. **Corners**: the patch's convex hull simplified to four points. The order (top-left, top-right, bottom-right,
   bottom-left) is fixed on the start frame and handed on to the nearest arrangement in the next frame - the text
   turns with a falling board instead of flipping by 90 degrees.
3. **Corner outside the picture**: the found point is only where the frame edge cuts the board. It is rebuilt from
   the other three corners as a parallelogram plus the offset (perspective) of the nearest frame in which that corner
   was seen. When two corners are outside, nothing is rebuilt and the run prints a WARNING with the frames.
4. **Outliers**: a corner more than 14 px (at 1080 lines, `--outlier`) off the interpolation between its good
   neighbouring frames (gap at most 8 frames) is a mis-detection (motion blur in the fall) and is interpolated.
5. **Smoothing**: median 3 + Gauss 1 frame per corner coordinate; at the ends of the take the motion is continued, so
   a board still falling at the last frame is not held back.
6. **Paint**: the text is set on a flat canvas with the board's aspect, warped onto the four corners, blurred like
   the board (0.5 + 0.6 % of its width), multiplied by the eroded board patch and the matte. Its colour is the ink
   times (0.45 + 1.6 x the blurred brightness of the board): grain, joints, wet spots and shadows show through, the
   letters cross the plank joints darker, as paint does. When the tracking ends before the take, the text fades out
   over 6 frames.

## Lessons

- **A sign that seems to stand still still needs tracking.** Two signs beside a printer swung by up to 6 px; the print stood
  still and the user saw it at once.
- **Hang the text on the surface, not on the outline.** While a sign is being raised its upper edge is outside the picture and
  has to be guessed; in the frame in which it came into view the word jumped 6 px to the right, and the user saw it at once ("Drop by Drop",
  2026-12-29). Cure: rectify the board per frame with the outline corners, then align the PAPER itself (creases, stains, torn edge) to
  one sharp reference frame (OpenCV ECC on the high-passed picture, affine, chained over the frame before and older ones; hands and parts
  outside the picture masked). The error at the jump fell from 6 to 1.4 px, afterwards mostly below 0.1. `sign_text.py` does NOT do this, it
  follows the outline; the film used its own scripts.
- **Check it with a second method**: optical flow of points on the bare board against the step of the track, frame by frame. Points on
  a hand in front of the board give nonsense there, so look at those frames. A slow-motion before / after pair shows the user the result.
- **Paint after enlarging**, on the finished 1080p piece, so that the upscaler does not redraw the letters. A painted sign must not
  give away a line that comes later in the film: the other signs stayed blank.
- **Look at the whole path of the sign, also when it falls or leaves the picture.** In "Schrei den Regen" a corner
  slid out at the bottom while the board fell: the "corner" found there was the edge point, the text squeezed and
  jumped for four frames. Nobody saw it on the stills of the calm part. Check `--sheet` over the full text range, run
  `--check` once, and read the run's last lines: "corners rebuilt at the frame edge", "outlier corners replaced" and
  "largest corner step between frames" (look at that frame in particular).
- `--mess a:b` around a suspicious frame shows a raw corner deviation of 50-60 px where the edge cut the board -
  normal there, as long as the repaired corners run smoothly.
- The text must look **painted on, not pasted**: it follows the planks and the light, the wood shows through
  (opacity 0.85, brightness-driven colour), never a flat white overlay. A dry brush (`--grain 0.28`) suits a
  hand-painted protest sign; keep it 0 for chalk or stencil.
- Choose the start frame where the board is whole, sharp and not covered; the corner order is set there.
- A board seen edge-on carries no readable text: in `rect`/`turn` mode nothing is painted on a board narrower than
  `--min-width` (70 px at 1080 lines); in corners mode cut the text range with `--frames`.
- Plank joints darker than the colour range split the board into single planks (the text then sits on one plank,
  tiny): `--check` shows it at once. `--box` widens the range far down in brightness for this reason; with
  `--hsv-lo` lower the V value yourself.
- The colour range must not catch a neighbour of the same brown (a rust-red plumage, a yellow coat): check `--check`
  at the frames where the board touches them; narrow `--hsv-lo/--hsv-hi` or use `--box`.

## Tested

- e2e `tests/e2e/test_sign_text.py`: synthetic take (brown board with joints on a busy background, moves, turns 26
  degrees, falls until its lower right corner is 60 px outside the picture; a grey claw on its edge; a still brown
  patch elsewhere): text on every frame, > 99.9 % of the text pixels inside the true board, frame-to-frame overlap of
  the lettering in board coordinates >= 0.91, drift <= 0.8 px also while the corner is outside (without the corner
  rebuild: overlap 0.53, drift 18.5 px), nothing over the claw, matte and `--frames` respected, sound kept, no
  overwrite.
- Real take "Schrei den Regen" 16_S17 (1920x1080, 168 frames, board falls and leaves the picture from frame 124):
  frames 96-167 against the film's own version: text-pixel overlap 0.97 (median), centroid within 0.4 px, mean pixel
  difference <= 0.81/255; only the last frame differs a little (0.81 overlap, 1.1 px) because the ends now continue
  the motion.
