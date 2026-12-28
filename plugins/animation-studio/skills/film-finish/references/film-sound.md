# Sound and last cut of a dialogue film

A film of spoken AI takes (no song timeline) gets its music, atmosphere and accents after the cut, from one cue
sheet: `film_sound.py`. This page holds what a 9-minute series film taught (2026-12, about forty notes of the user
on cut and sound) - read it before the first mix, not after the first notes.

You cannot hear. Every level here is measured; say so when you hand over a mix, and name the places you could only
measure (a roar that reads as a rumble, a song whose own arrangement has a break).

## The one rule: nothing may sound cut

The user liked the music and still sent ten notes - every one of them was a jump. "It should stay harmonic and
not sound cut."

- **One uncut piece with level points, not two pieces.** A chase song that has to make room for a quiet moment
  goes down in a slow ramp and comes back (`points`); cutting it and starting it again is heard at once.
- **Ramps are long.** Going down to nearly silent in 3 s was reported twice as a jump; 7 s down, with the next
  motif already coming in 2.5 s before the cut, passed. Fades of beds: 2.5-6 s. Only a hit that belongs to the
  picture (a door, a spell) may arrive fast.
- **Music starts before the picture that needs it.** A cue that sets in on a cut "feels like a jump" - begin it
  10-15 s earlier, very low, in the scene before.
- **A piece that ends at a scene change is carried over the cut** (fade out 4-6 s into the next scene), or it
  simply keeps playing lower. "Too loud until 6:16 and gone at 6:17" is the typical note.
- **A song that is playing is never cut inside.** Choose the place in the song (`src`) so that its own ending
  falls where the scene ends; let its real outro ring out in black after the last picture (`tail`).
- **Swap levels slowly.** When a motif must win over an atmosphere (a love motif over a market), raise the one
  and lower the other with 3 s ramps, never by a switch.
- When a stem simply stops (a strings stem that is silent after its last bar), ring it out with `echo_tail`.
- Run the jump check after every change (`film_sound.py --check-only`): more than 10 dB within 0.5 s on a bed.
  It finds the cut pieces; it does not find a harmonic clash - one song at a time on the music tracks.

## A score from what the series already has

- The series' song is the score: its stems give quiet versions of the same tune (keyboard alone for night
  scenes, strings for wonder, the glockenspiel as the couple's motif). A motif that stands for something appears
  only where that thing is on screen - the user took it out of two scenes where it only decorated.
- Dialogue stays untouched at 0 dB; beds lie at about -24 (a chase) to -31 dB RMS (under talk) and duck 3-7 dB
  under speech with a slow curve (0.9 s). Atmosphere that is inside a take's own sound cannot be lowered - say so.
- A scene may stay without music on purpose (the joke with the smoke alarm) - but then say that it is on
  purpose; the user asked twice whether the silence was a mistake.

## A song made longer for the picture

- Repeat only bars in which the whole band plays through and the chords are the same; measure where drums and bass play first. A
  drum hit, a pause, a dip and a rise at the seam were each refused by ear.
- Keep everything at its normal level: no ducking and no lift to hide the seam.
- Play the new seam as a short piece of its own before it goes into the film. Stems, word times, cuts and text layers behind it
  move by exactly the added length.
- A cut after a musical pause sits on the return of the band: measure the level, not only the beat grid.

## Accents

- **Measure the frame, then place the sound.** A fire crackle 7 s before the spell that lights the fire was the
  worst note of the mix. Find the frame where the light changes (mean brightness or colour of the region per
  frame) and lay fire, alarm, door and spell sounds from it; end them where the picture ends them.
- A sound the scene is about (the smoke alarm) is loud: peak -7 dB, not a polite -20.
- Reward sounds are short. A level-up fanfare of 4 s was "epic but too long": the full sound for 0.8 s, faded out
  by 1.5 s, exactly where the lettering fades in; the second, smaller lettering gets a softer, shorter copy.
- Loudspeaker lines and shop music get `"pa": true`. An announcement ("All aboard!") and the door warning beeps
  tell the viewer that time is running - the user asked for both; invented lines still need the user's yes.
- Simple signals (beeps, a chime) are written as code; they are exact and need no file.

## Cut notes that came back, and their fixes

- **Stray frames at a cut.** One or two frames of the next angle before or after a cut (a flash of two frontal
  faces) come from takes that were generated as several angles. Look at the three frames on both sides of every
  cut on a sheet before a version goes out; `take_cut.py seams` finds most of them.
- **The end of an AI take stands still.** Walkers come to a halt in the last second because the take runs into
  its end image. Cut before the slowing begins - the "running feeling" stays. Also cut before a figure only
  *starts* a move that the next shot does not continue (a jump).
- **Let the word finish.** A cut on the last consonant swallows it ("Raid" lost its d): end the piece two or
  three frames after the sound has decayed, checked on the wave, not on the lip.
- **Text burnt into a take is part of the take.** A re-cut from the raw take lost the "Level 1" lettering the
  earlier version had as an overlay. Keep overlays as files and name the piece with them in the cut list.
- Hard cuts are the rule; a dissolve only where the user asks (here: two places of a change of place and time).
- A film that ends on a song: the picture fades in 1.5 s, the song's outro plays in 5-7 s of black.

## Opening and ending of an episode

- **Prologue instead of a flashback.** A flashback cut into the middle of a scene stopped the scene. The same
  material works as a "previously" prologue: `page_flip.py` (comic pages flipping faster and faster, the last one
  comes alive, the camera pushes into the first frame of the film).
- **Title** over the first shot after the push, before the story's first event: the small line ("EPISODE 5") at
  the top, the title at the bottom - a title in the middle covered the heads.
- **Card** between the last scene and the epilogue: `text_card.py` in a face of the film's world, not the default
  font.
- **Stinger** after the last scene: black for about a second, one picture that pays off a running joke (a car
  under a heap of parking tickets), a slow three-dimensional move over it (toon-2d multiplane from one image and
  its depth map - start the move a few frames in when the edge shows a dark bar), a hard cut to black. The closing
  motif of the music may begin on the stinger and end in the black. For a title sting on music: `sting.py`.
- Generated pictures for a stinger: no brand badge, no readable plate, no real place name - cover them.
