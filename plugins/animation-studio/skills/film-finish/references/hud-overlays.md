# Overlays and a HUD that move with the song

A music video whose story is told by drawn pieces over untouched takes: year numbers, stamps, posters, dialog
boxes, and a heads-up display (status line, band scale, reception panel, ticker). This page holds what one
4-minute film taught (2026-12, about thirty notes of the user on overlays alone). The pieces were drawn in
Python (Pillow) as PNG sequences and laid over the cut with ffmpeg; the rules hold for any overlay pass.

You judged these on stills and measured frames, not in motion and not with sound. Say so when you hand over.

## Two passes, and what each costs

- **Pass 1: pieces that sit in the picture** (labels, stamps, posters), each a cached PNG sequence.
  **Pass 2: the HUD**, drawn fresh per frame over the result of pass 1. A change to the HUD then costs only
  pass 2 (4 minutes for 4 minutes of film instead of 15). Tell the user which pass a wish touches.
- **A cache that is only checked by frame count goes stale.** After a change to how a piece looks, its cache
  had to be deleted by hand, and it was forgotten more than once. Key every cache by a hash of the drawing
  function's source and its parameters.
- Never delete a cache while a pass is reading it.

## The pulse on the beat

- **Measure the hits, do not trust the grid.** Take the onsets from the drum and percussion stems (spectral
  flux, a local maximum within about 0.16 s). The beat grid is only a filler where no hit was measured within a
  bar. A clap section has no kick: the pulse must land on the claps, so percussion counts as a hit. Onsets
  measured on the full mix were too muddy to use.
- **Subtle means small and soft.** What passed after four rounds: 1.3 % scale about the piece's centre, 2 %
  brightness, one lead-in frame at 45 % of the hit, decay over about half a second. What felt "too much" was
  not the scale: brightness jumped 8 % within one frame, which reads as a flash. Measure the mean brightness of
  a piece across a hit before you argue about the amount.
- **A fast run keeps pulsing.** Where hits follow within 0.3 s, do not skip them: raise the strength a little
  on each following hit and let the one before decay more slowly.
- **Exceptions are a list, not a habit.** A window with text to read and the film's title do not pulse. For a
  piece with a still part (a title above a pulsing form) keep a line above which nothing moves.
- **Small meters may pulse harder** than pictures: the five reception bars took 9 % in height.

## A lyric line that hops

Taken to "perfect" by the user on "Let Me Do That for You" (2026-12-28) after four refused versions. What was refused:

| version | why it felt wrong |
|---|---|
| hop on the grid and on the first sung word | two sources at once, twice as fast as the ear counts |
| drum breaks filled with hops | nothing is heard there |
| only beats 2+4 | right places, too rare: people nod along to the second strongest beat too |
| all beats equally strong | no main beat |

- **Orient on the main beat of each scene and measure it in the finished sound**: song-analysis `main_beats.py` (main beat 0.8,
  second strongest 0.48, all four alike where the bass is alike). Quiet scenes and drum breaks stand still.
- One source only: no extra hop on the first word of a line, and the hop is not multiplied with the line's fade-in.
- After any change of the music (bars repeated, cut) cut the drum stem the same way and measure again.
- Show a short piece with sound before the whole film is built; compare the new film with the last one frame by frame.

## An overlay on an event in the picture

A label, slider or stamp that belongs to something in the picture follows the PICTURE, not the beat: find the frame (finger
snap, lever, sunrise) and put the change on it; let a slider follow the measured angle of the lever. Small and at the edge, never
the words that are sung at that moment, and gone with its scene. Better on a real surface (table, sign, board) than over
the picture. Even a board that seems to stand still can sway by a few pixels: track it, or the print floats.

## Every layer counts frames the same way

ffmpeg shows frame k of an overlay sequence that starts at t0 on film frame `floor(t0 * fps) + k`. A layer that
rounds to the nearest frame instead pulses one frame late: the user saw a stamp "bump a little later" than the
year beside it. Measure it (peak frame of both pieces at one hit) instead of reasoning about it, and use the
same expression in every layer.

## Drawing

- **Rotated pieces need supersampling.** Rotating a finished piece with bicubic resampling left stair steps on
  a poster and a shipping label. Scale up 3 x with a transparent margin, rotate, scale down with Lanczos.
- **A word that changes its meaning beats a stamp.** A poster line that scrambles letter by letter into its
  opposite ("for ever" becomes the year it was switched off) replaced a rubber stamp and was liked better;
  only the letters that differ scramble.
- **Keep the rejected look as a function** (the neon sign next to the poster) until the film is final.
- When a design is not liked, show about ten small proposals on one sheet before building one.

## A HUD that does something

Status words alone ("searching", "no service") left two stretches of the film bare. Each state got an action:

- a generation change is an event in the reception panel (old name, arrow, new name sliding in for about a
  beat) instead of a label that simply differs;
- "searching" moves the marker up and down the band scale past named bands, and one bar runs through the meter;
- "no service" counts cells down: a row of boxes goes out one by one, without names of companies or places;
- after the song's last word the one bar that came back beats like a heart, once a second, not on the beat.

Rules that came with them:

- **Check what covers the panel at that time.** A year label lay on the reception panel for four seconds; the
  event had to wait until it was gone. Keep a list of covered areas per time span and plan events against it.
- **Look at the frames of a small effect.** The first heartbeat grew the bar by a few pixels for two frames
  and could not be seen; it needed nearly three times the height, a slower decay and a soft glow.
- At the very end the panel fades with the end title; a HUD that stays alone on the last frame looks forgotten.

## Words on the screen are claims

- **Check every fact before it is styled.** A poster said "from 1998" for a network that started years later
  in the film's country; the line was dropped.
- A line that reads like a statement about a real company is rewritten or dropped. An employer the user wants
  kept out is not named, and not paraphrased closely enough to be found either.

## Checks before "done"

- **Every take at the target size, or stop.** The cut script fell back to the 720p take wherever the upscaled
  file was missing and only printed a line, which a `tail` cut off. Four takes went through three film
  versions that way. A missing upscale is an error (exit 2), or the list of fallbacks is the last thing printed.
- **Look past every cut point.** The last take was used for 12.3 of its 14.2 s; the smile the user hoped for
  began in the first frame that was not used. For the last shot and every reaction shot, sheet the unused
  rest of the take before the cut is called final.
- **A film may outlast its song.** Holding the last picture 1.4 s into silence was the user's choice; every
  layer that ends "at the song's end" (end title, fades, lying words) has to move with the film's end. Derive
  such times from the film's length.
- **Compare the effects with the sound.** A cue list of every stamp, pop and switch against earshot's timeline:
  82 % had a sound within 100 ms. Show the misses with their offsets and let the user decide; here all stayed.
- Upscaled takes can come back two or three frames short. Compare frame counts with what the cut needs.
