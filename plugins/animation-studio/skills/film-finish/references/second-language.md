# A second language on a finished film

How to put another language version of the song on a film whose mouths follow the first one. Learned on a
4-minute film with photoreal singing takes (German picture, English song): the first try was one global shift, the
last version was the German film with seven frame ranges replaced. Everything below is in that order because each
step showed what the one before could not do.

**What to promise the user:** the timing can be brought to about 0.15 s in the sung parts; the mouth *shapes* stay
those of the first language. Close-ups of slow lines carry that least. Say so before starting.

## 1. Write the other lyrics for the mouths

The translation is written line by line against the first version, not freely:
- the same number of syllables per line, stresses on the same beats;
- the same or a close vowel at every line end and on held notes (*Haus/raus → house/out*, *zehn → ten*,
  *gern/lern' → turn/learn*), lip-closing sounds where the first version has them (*Mahlzeit → mealtime*);
- a spelled-out title is spelled so that the song model pronounces the same syllables (*El-Ge-Te-Em → El-Gee-Tee-Em*);
- names the model would read in the other language are written by sound (*Uwe → Oo-veh*);
- word plays are rebuilt, not translated (*gelöst / gelöscht → solved / dissolved*).
Where meaning and mouth pull apart, the mouth wins on line ends and held notes, the meaning everywhere else.
Generate the other version as a **cover** of the first song (same arrangement and tempo as far as the song model
allows), never as a new song from the style text: only a cover keeps melody and entries.

## 2. Measure before anything is built

`song-analysis/scripts/time_lag.py first.wav other.wav` of this plugin: the lag in 10 s windows along the song.
A cover does not run parallel either. Measured: 0.57 % slower with a shorter intro – 2.30 s ahead in the first
verse, 1.17 s in the last chorus, and half a second lost inside a half-time bridge.
- `steady` → one shift is enough: `second_audio.py --song other.wav --language en`.
- `DRIFTS` → `second_audio.py ... --tempo auto`. The other version is resampled by the measured amount (0.6 % =
  10 cent) and shifted; it is still not cut. One shift alone left 0.4–0.9 s in the last minute.
- "still not steady" names the worst window: a passage whose tempo differs. Look at that passage in step 4.
The same tool checks **stems against their mix**: downloaded stems started 0.80 s before the song file of the
project. Any comparison that uses a stem (voice against voice, `sync_check.py`) is wrong by that much until the stem
is measured against the mix (`--band voice`).

When the other version is longer than the film, its ending is cut off; hold the last picture that long
(`take_cut.py patch` with `"frames"`), or the song stops in the middle of its last bar.

## 3. What no shift repairs: spoken parts

An announcement, a spoken intro or outro, an interjection sits freely on the music. In the measured film the
manager's sentences came 2–3 s earlier in the other version and had pauses the first one did not have. Options, in
the order tried:
1. **Re-cut the spoken shots.** Where the lips speak inside a take: `voice/scripts/take_speech.py measure take.mp4`
   (level and Whisper on the take's own sound – a hosted video model speaks the line again, so its sound is the lip
   track). Lay every sentence of the take on the sentence of the other version; stretch the pauses between
   sentences, not the sentences. Up to about x1.5 on a speaking mouth and x2.3 on a held pose passed with soft RIFE
   retimes; a still pause can be run through fast.
2. **Change the order.** The other version's outro had the announcement right after the last shout and then 8 s of
   music; the two silent shots that stood before the announcement went behind it.
3. **New takes** for the spoken shots with the other voice as lip reference – the clean answer when the sentences
   differ too much.

## 4. What no shift repairs: phrasing

Analyse the other version as its own song project (new_project.py + analyze.py with the other lyrics), then
`language_check.py --project <film project> --other <other project> --language en`. It compares the word times of
both versions in film seconds and lists the lines to look at. The four kinds, each found by the viewer first:

| What the viewer sees | Cause | What helped |
|---|---|---|
| the mouth sings before the voice, for several shots | the other singer phrases a half verse 0.5–0.9 s later | move those shots later at natural speed; a silent shot before them runs longer |
| the voice starts and the mouth is shut | a pick-up held long (the chorus's first word 0.8 s early) | cut to the singing shot earlier, hold its first word softly |
| the mouth stays open and nothing is heard | a last note that is shorter | cut away earlier |
| a mouth movement too many | a pause where the first version holds a word, or a re-timed shot whose first syllable now comes before the voice | hold that syllable over the word; a pause the take does not have needs a new take |

Word times of sung lines are good to about 0.15 s. Treat the list as places to look, then look: a frame strip at
6–12 pictures per second of the shot, the mouth cropped. On the measured film the list had 13 clear and 13 slight
lines of 57; of the three places the viewer named afterwards one was clear, one slight and one missing – there the
first version's own word times were wrong. Repair the first version's song sheet before trusting the comparison,
and do not read "not listed" as "in sync": show the user the film and ask where it looks wrong.

## 5. Written text in the picture

Chat bubbles, notes, labels and the credit line are in the first language and burnt into the finished film. For
the other version the shots that carry text are cut again **without** the layer and the layer is drawn again with
the other texts. This is cheap only if the layer is a step of its own over a clean picture and its texts come
from one table – keep it that way in every film that may get a second language.

## 6. Build it as a patch of the finished film

Do not cut the film a second time. `take_cut.py patch film.mp4 patch.json` takes the finished film and replaces
frame ranges by pieces (the re-cut intro and outro, the moved shots, the shots with the other texts) and gives it
the other sound track.
- Cut each piece with `take_cut.py cut` on the film's own frame grid: first "from" and last "to" are
  `round(seconds * fps) / fps` of the film, then the piece has exactly the frames it replaces.
- A piece that starts or ends inside a shot must show the same take frames as the film there. Check it: compare
  one frame on each side of every seam with the film (PSNR above 40 dB), not by eye.
- Sound effects that belong to a moved shot move with it.
- When the first-language film gets a new version, only the base film changes: the patch is run again
  (minutes), provided the takes inside the pieces did not change.

## 7. Small things

- A whispered or spoken aside gets its own line in the other language at the same place and level; measure the
  place and the peak level of the original in the first sound track. Asked for a whisper, a voice model often speaks
  softly instead: of eight tries one was a whisper. A whisper has almost no energy at 80–300 Hz (8–12 % against
  47–69 % for a soft voice) – measure it, and have speech recognition confirm the words.
- The other song is usually louder or softer than the first; bring it to the first one's level so the sound
  effects keep their balance.
- Tell the user which of the remaining faults are mouth shapes (not repairable by timing) and which are timing.

## A version that runs parallel from the start

A newly generated song has to be laid on the film afterwards (above). A **cover on the original's melody** - the
melody as a score, the translated lines sung on its notes - keeps the sections and line starts of the original:
median 0.34 s, one line of 59 more than 2 s off, on the song measured. How to make and pick such a take:
`song-analysis/references/song-cover.md` of this plugin.
