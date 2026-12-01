# MAGI-2 on Higgsfield: silent and sung takes, two worlds in one film

A hosted model on the same CLI as Seedance (`references/seedance.md`: binary, `@file` prompts, `generate cost`
first). Found on one whole music video (4:40, about 50 takes, 2026-12): a love story told in two worlds - a
painted game world and a realistic "real life" - with real photos in the end credits.

**Every job costs credits. Ask the user before every generation and name the price** (`generate cost` is free).
Measured: MAGI-2 2.5 credits per second (a 6-s take = 15), GPT Image 2.6 start image 1 credit (16:9, 1k, medium).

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

## Filling gaps in the cut

- A silent take that ends a little early before a fixed sung take: stretch THAT take softly with RIFE in-between
  frames (film-finish `take_cut.py` `"mode": "soft_rife"`) (only with the user's OK, never sung takes) instead of a black gap - 0.96 speed was invisible.
- A short cutaway (another take, 0.6-0.9 s) laid over a seam hides a jump; only where the user asks.
- Hard cuts by default; dissolves only where the user wants them.

## Two small pieces that worked

- **A spoken line in the game world** ("Where is X?") as a game-style speech bubble over the shot: dark
  translucent box, thin gold rim, white serif text, tail to the speaker's head; fades 0.2 s in / 0.25 s out, held
  for the whole shot minus 0.4 s at each end. An overlay, never in the picture prompt.
- **Post-credits scene:** the credits dissolve straight (1 s) into it - the user found a black pause before it too
  long. A synthesized campfire crackle was rated only weakly as "crackling" by earshot; ask for a real recording.
