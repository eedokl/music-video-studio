# A wall of screens (`screen_wall.py`)

Asked for a wall of fifteen different pictures, a video model invents fifteen strangers. So the wall is rendered empty
and finished takes are put in: every face stays the one it was, and every screen can be exchanged later.

## Order of work

1. **Empty wall:** start image with evenly dark, switched-off screens; the take with a camera that stands still ("the
   camera is locked, all screens stay dark and switched off"). The figure in front may move.
2. **Screens:** `screen_wall.py find take.mp4 -o wall.json --at 1`, look at `wall_find.jpg`, correct the numbers. It looks
   for even areas of one size: switched-off screens only - with pictures already running it finds other even areas
   (cupboard doors). Screens seen at an angle get four corners by hand.
3. **Figure in front:** ai-video `sam3.py video take.mp4 "woman, armchair" --out front --max-objects 2`. Name everything
   that covers a screen. With "woman" alone the clip ran across the back of her chair; `render` now warns about this.
   Single hairs outside the mask are taken from the picture as long as the screen behind is even.
4. **Clips:** fill in `"clips"` (file, start, crop). Small screens need close crops: a face should fill a third of the
   screen. Clips that already run in the film are the best source.
5. `check`, then `render --sheet`. The result is silent and already cut to its place: no lead-in in the clip list.

## Example

```json
{"base": "takes/wall.mp4", "start": 1.2, "seconds": 2.25, "size": [1920, 1080],
 "screens": [[41, 95, 227, 252], [294, 95, 487, 251]],
 "clips": [{"file": "takes/a.mp4", "start": 2.6, "crop": [60, 225, 440]},
           {"file": "takes/b.mp4", "start": 0.1, "crop": [480, 500, 310], "pingpong": 0.9}],
 "front": "front", "on": {"order": "rows", "beats": [0, 0.48, 0.96]}, "look": "tube"}
```

## Measured (2026-12, 15 tube sets, a woman in an armchair in front, 1344x768 -> 1920x1080)

- `find` saw 13 of 15 screens and added the two half-covered ones from the grid; no number was corrected.
- The mask of 124 frames took 38 s on a 16 GB card, the render of 54 frames a few seconds on the CPU.
- Side by side with the version built by hand for the film there was no visible difference in hair, chair and pictures.

Limits: a moving camera is reported, not followed (one screen: `surface_replace.py quad`). Screens that are not evenly
dark lose the hair refinement. The sam3 weights have their own licence (see `sam3.py`).
