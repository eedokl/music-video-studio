# Edge check – look at every frame of a composite

`skills/video-review/scripts/edge_check.py` of this plugin (run it with `uv run`, see `--help`).

## When

Every composite over AI takes, before it goes into the film:
- a **replaced surface** behind a figure (a white cinema screen, a wall, a sky, a sign board),
- a **keyed / matted figure** over a new background,
- **text on a moving sign** or any overlay that a mask cuts out (film-finish overlays "behind").

Such a composite fails in a few frames only: a fringe of the old surface along an arm, a gap between the mask and the
figure where the old white shows, a smeared edge when the figure moves fast. Stills every second, a contact sheet of
9 frames and "it looked fine when played" all missed them; the user found them.

## Method: every frame, then the worst ones up close

1. **Sheets for all frames** – `edge_check.py sheets VIDEO --box x,y,w,h --surface-mask <mask folder>
   --protect <folders of real white things> -o check/edge`: every frame of the box, 12 per sheet, leftover pixels in
   magenta, the count on each tile; per-frame counts and the worst frames are printed and written to `edge.json`.
   LOOK at every sheet - the numbers only point; magenta on a real white thing (a ledge, an eye highlight, a pearl)
   is a false hit, a thin magenta line along an arm is the defect.
2. **Loupe on the worst** – `edge_check.py loupe RAW NEW [OLD] --frame a,b,c --box ... --zoom 4 --mask <figure
   masks>`: 4-5x, nearest neighbour, raw | old | new side by side, one row per frame, mask outline in green. This shows
   whether the leftover is in the raw take (the mask is too tight), was made by the composite (edge smear) or is fixed
   in the new version. `VIDEO@N` lines up a re-rendered stretch whose frame 0 is film frame N.
3. **Compare raw | old | new after every fix** – the same loupe command with the previous version as OLD; never judge
   a fix from the new version alone (a fix of one arm moved the fringe to the other in one test).
4. `spots` gives the same detection as JSON (frames, boxes, sizes; `--masks-out` writes a mask per frame) for a
   repair pass; `strip` shows one region over many frames (does a fringe flicker or stay?).

## Lessons (schrei_den_regen, white cinema screen replaced behind a singer, 245 frames)

- **A pure-white rule does not see fringes next to skin.** At an arm the leftover is mixed with skin: grey-pink,
  not white. Run a second pass in a band around the figure's edge with a looser rule:
  `--figure <figure masks> --band 6 --band-rule "v>=110,s<=70" --raw RAW` (`--raw`: only pixels the composite left
  as they were in the raw take - keeps the dark new background out).
- **Big white parts are real objects** (a ledge, a sheet of music, a bucket): connected parts larger than
  `--max-blob` (600 px at 1080p) are left out; smaller real white things get a protect mask (sam3.py).
  Remaining false hits on the sheets: tighten `--near` (px from the surface mask) or the box.
- **Warm text on the new surface** is not a leftover: add `rb<=16` to the rule (red minus blue) when the new content
  is cream or yellow, and the eroded inside of the surface mask is never checked.
- **Masks in other numbering**: sam3.py writes 0001.png (1-based), near_masks.py 000001.png (alpha); the lowest
  number is film frame `--mask-start` (default 0). A sam3 run with `--from` starts at its stretch: `DIR@N`.
- A moving camera shifts things out of a fixed box; make the box generous and look at the sheets, not only the counts.
