# MAGI-2 on Higgsfield: silent and sung takes, two worlds in one film

A hosted model on the same CLI as Seedance (`references/seedance.md`: binary, `@file` prompts, `generate cost`
first). Found on one whole music video (4:40, about 50 takes, 2026-12): a love story told in two worlds - a
painted game world and a realistic "real life" - with real photos in the end credits.

**Every job costs credits. Ask the user before every generation and name the price** (`generate cost` is free).
Measured: MAGI-2 2.5 credits per second (a 6-s take = 15), GPT Image 2.6 start image 1 credit (16:9, 1k, medium).
`--duration` is a whole number of seconds up to 30; the file is a little longer (7 -> 7.12 s, 8 -> 8.08 s,
12 -> 12.24 s at 25 fps). A start image (`--start-image`, `--end-image`) cannot be combined with
`--image-references`: put the look into the start image (GPT Image 2.6 with the references) instead.

## Takes

- **Silent take** = start image + prompt (`--start-image`). **Sung take** = start image as `--image-references`
  plus the shot's vocal as audio ("sings ALL the vocals of audio 1 in German, at their exact timing: "...""),
  the words written out in the prompt.
- **The last 0.3-0.4 s of every take freeze.** Never show them; plan every take 1.5-2 s longer than its place.
- **Hidden cuts:** a take can jump back to the wide shot inside (seen at frame 92 of a 6-s take). Look at a frame strip of every
  take (or `mouth.motion_check()`, which reports hidden cuts) and cap the take before the jump.
- **"One continuous shot, no cuts"** in the prompt helped on the takes that had cut by themselves before.
- **Two worlds, two looks in every prompt:** one sentence for the painted world (oil/gouache brush strokes,
  storybook light) and one for the real world (35 mm, shallow depth of field, film grain). Characters of the
  painted world come from two character sheets (image references); the start images are GPT Image 2.6 with those
  sheets + the pose as text.
- **MAGI's own sound** (`--generate_audio true`) brought music into a take whose prompt said "no music, no
  speech". Check every take's sound with earshot (`describe`) and replace it by an ambience (ElevenLabs effect
  or a recording) where it does not fit.
- Outtakes, a blooper reel and an epilogue into the real world made with MAGI: film-finish
  `references/series-film.md` ("Outtakes", "Epilogue").
- **A real photo is uploaded only with the user's explicit OK for that photo.** A painted twin of a real photo
  works without any upload: character sheets + the pose and place described in words (4 of 4 usable, 1 credit each).

## Placing sung takes: sound against sound

MAGI returns the vocal it was given, shifted - per take between -1.27 and +1.05 s, never the same twice. The offset
is measured by correlating the onsets of the take's own sound with the shot's vocal stem (song-analysis
`time_lag.py` does the same for whole songs); the take is then laid at shot start minus the offset, the song fixed.

The mouth was checked against this on 22 sung takes (MediaPipe mouth openness):

| question | result |
|---|---|
| does the mouth follow the take's own sound? (`mouth.py follows`) | yes in 13 of 19 takes with a face (within +-0.15 s) - so the sound offset is the mouth offset |
| can the mouth alone, against the song, find the offset? | no: correlations 0.2-0.5 with flat peaks (repeated syllables, held notes); on one take the mouth said -0.17 s, the sound -1.20 s, and the user heard the sound offset as right |
| where does it fail completely? | small painted faces, profiles: no face in 3 takes, 29 % frames in one |

So: **place by sound, use the mouth only as a flag.** `mouth.py follows` marks takes as "weak" (the mouth does not
follow the take's own sound - 6 of 19 here); those are the takes to re-make if the lips matter.

## Doubled frames: work on 24-fps copies

Higgsfield delivers MAGI-2 (and Seedance) takes at 25 fps although the model renders 24: one frame per second is a
copy (raw frame 24, 49, 74, ...; now and then one earlier). Pans stutter once a second. Run `scripts/drop_doubles.py
<project>/takes` once after every download - it writes `takes24/<name>.mp4` (one frame shorter per second, sound
copied) and `doubles.json`; cut the film from `takes24/`. Sung takes lose the sync of their copied sound, so measure
their offset on the copy, or use `--middle` (`<name>_m.mp4`: same length, the double replaced by the mean of its
neighbours) where a take's length is fixed. A small `auswahl.json`-style map {shot: file} per project says which
version a shot uses, so a re-made take replaces one entry, not the cut script.

## A take with more action: continue from one of its own frames

To liven up an existing silent shot (a calm flight -> a dive through an ice canyon):

1. Pick the frame where the new action should begin (from the 24-fps copy) and save it as the start image.
2. New MAGI take from it: style sentence first ("keep the painterly style of image 1 in every frame ... do not turn it
   into 3D"), "keep the rider and the mount exactly as in image 1", "one continuous shot, no cuts", then the action
   with a clear **end goal** (here: climb out of the canyon towards the moon) so the take does not wander.
3. Drop its doubles, then join: old take up to the start frame + new take from its first frame - the seam is invisible
   because the new take starts on that very frame.
4. If a fixed event follows (a sung line), shorten the OLD part, not the new one: here 0.4 s of the old take were
   kept instead of the planned 2 s so the climb to the moon stayed in. The last 0.4 s (freeze) are never used.

Cost: one 7-s take = 17.5 credits; ask first.

## Filling gaps in the cut

- A silent take that ends a little early before a fixed sung take: stretch THAT take softly with RIFE in-between
  frames (film-finish `take_cut.py` `"mode": "soft_rife"`) (only with the user's OK, never sung takes) instead of a black gap - 0.96 speed was invisible.
- A short cutaway (another take, 0.6-0.9 s) laid over a seam hides a jump; only where the user asks.
- Hard cuts by default; dissolves only where the user wants them. Where one is wanted and the take goes wrong
  at its end (eyes, hands), start the dissolve at the defect and let the take run on underneath
  (series-film.md "Hiding a defect").

## What the cut sends back (dialogue film, 2026-12)

Seen on finished MAGI-2 and Seedance takes in the cut, not compared between the models:

- **A moving take runs into its end.** Walkers slow down and stand in the last second, most with an end image.
  Say that they are still moving when the take ends, give no end image, plan the take 1.5-2 s longer and cut
  before the slowing.
- **One action per take, and name how it ends.** A figure that starts a new move in the last second (gets ready
  to jump) cannot be cut to the next shot.
- **Several angles in one take** leave one or two stray frames at each change - check every change on a sheet.
- **Spoken takes with a quiet background.** Noise inside the take's sound stays as loud as the line; the place's
  atmosphere is laid in the mix. The sound of a word rings longer than the lips show - set cut points on the wave.
- **No lettering in the take.** Titles and game lettering ("Level 1") are overlays kept as files.

The prompt factory checks the first four (`walk-runs-into-its-end`, `new-move-at-the-end`, `angle-change-in-take`,
`dialogue-in-loud-place`); the cut side is in film-finish `references/film-sound.md`.

## What the cut sends back (HUD music video, 2026-12)

- **A reaction asked for "at the end" comes in the last two seconds**, right before the frozen frames. A
  smile that closes the film began at 12.3 s of a 14.2 s take and was first cut away. Say when it starts
  ("after about eight seconds she begins to smile") or plan the take long enough to hold it, and sheet the
  unused rest of every take before the cut is final.
- **A door has a hinge side.** A door opened against the hinges and the handle of the start image and had to
  be retouched frame by frame. Put hinge side, handle side and the direction it swings into the start image
  and the prompt.
- **Plan the upscale with the shot.** Takes of hosted models that arrive at 720p are upscaled before the cut,
  as a step of the shot plan; a cut that falls back to the small take hides the gap.

The prompt factory checks the first two (`reaction-only-at-the-end`, `door-without-hinge-side`); the cut side is
in film-finish `references/hud-overlays.md`.

## Small pieces that worked

- **A spoken line in the game world** ("Where is X?"): first built as a game-style speech bubble (dark translucent
  box, gold rim, tail to the speaker). The user then preferred **words that appear one after another, like in the
  lyric video**: white serif text with a dark rim, no box, placed beside the speaker's head (not over another face).
  Each word comes in **when the lips move in the existing take** - measure the mouth (MediaPipe openness, or look at a
  frame strip) and lay the words on it; never generate a new take just to move the lips. All words fade out together
  0.25 s before the shot ends. Keep the bubble as a switch (`SPRECH=blase`-style env) in case the user wants it back.
- **Drop lines the picture or the song already tells:** a head shake needs no "No, sorry"; "I am the raid leader"
  was sung anyway. Ask which lines can go before styling them.
- **Post-credits scene:** the credits dissolve straight (1 s) into it - the user found a black pause before it too
  long. A synthesized campfire crackle was rated only weakly as "crackling" by earshot; ask for a real recording.

Two speakers in ONE take (spoken dialogue, tested once 2026-12-05): worked - each figure moved its lips only on its own
lines; keep MAGI's returned sound. Details: `spoken-dialogue.md`.
