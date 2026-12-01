# End credits for a film "after a true story": text roll beside real photos in a frame

Found on one music video (2026-12) whose characters were the game avatars of a real couple. The user wanted the
credits in split screen like the "Prompts!" credits (`credits.py`): text rolling on the left, the real photos on
the right in an ornament frame matching the game, all made on the machine. `credits.py` does the text roll and
scene windows; this page is about the pieces it does not have.

## Privacy first

- **No real names and no exact dates** (wedding, birth) in the credits - the user asked for this before
  publishing. The characters are credited by their role ("the healer", "the mage"), the writer by their public
  handle.
- Which photos are shown, and whether any of them may leave the machine, is the user's decision per photo.
- Mark AI content (the plugin rule) - also "the photos at the end are real".

## The frame

- **Local FLUX.1 schnell on black** gave the best frame of three styles (procedural relief in numpy, a round rune
  ring, FLUX): prompt "ornate fantasy game UI picture frame, gold and navy enamel, gems, empty black centre,
  on pure black background". Two or three seeds, the user picks.
- **Cut it out:** alpha from luminance (black = transparent); the photo hole = the dark connected region at the
  centre (scipy `label` on "dark", the component under the centre pixel, dilated by ~5 px so no black seam
  remains). Crop the frame to its alpha bounding box before sizing - FLUX leaves a wide black margin.
- **Title plate** the same way (FLUX nameplate on black), the title on it in code: a serif bold (Goudy Old Style
  Bold when the game font is missing), vertical gold gradient, dark outline, small shadow. Check every glyph
  exists in the font ("·" did not - use commas).

## The photos

- Cover-crop each photo into the hole with a chosen centre and a slow zoom (1.0 -> 1.07), 12-frame crossfades.
- A still that should live: an animated version of ONE photo (image-to-video, "keep faces exactly, extremely
  slow push-in") - only with the user's OK to upload that photo; drop its frozen last frames.
- **Game to real:** each photo first as a painted twin with the avatars in the same pose (image model with the
  character sheets + the pose as text, no photo uploaded), then a **light wave** reveals the real photo: a
  diagonal band (u = 0.72 x + 0.28 y) moves across in ~1.1 s, real photo behind it (soft edge 0.10), gold glow
  band + a few sparks mixed with screen blending. Painted ~1 s, wave ~1.1 s, rest real. A plain crossfade would
  show two half faces; the wave tolerates poses that do not match exactly.
- A moving photo (the animated one) starts only after the wave has passed.

## Timing

- First frames: the film's last picture dissolves into the credits (20 frames).
- The roll ends with its last line centred when the music ends; then fade out.
- A post-credits scene follows with a direct 1-s dissolve, not after black.
