# The same song in another language, sung on the original's melody

A film cut to a song needs the second language version to run **parallel** to the first: same sections at the same
seconds, lines starting where the mouths open. A song generated anew from translated lyrics does not do that (see
`film-finish/references/second-language.md`: one ran 0.57 % slower with a shorter intro; a second one here lost a
whole verse length and ended 23 s early). A **cover on the original's melody** does: the melody is written out as a
score, and a song model sings the translated words on those notes.

Learned on one song (4:29, English → German, 59 lines, 70 BPM), about 35 takes, measured with
`skills/song-analysis/scripts/cover_score.py` of this plugin. Numbers below are from that song.

| | first cover take | kept take | the original |
|---|---|---|---|
| line starts against the original (median) | 0.28 s | 0.34 s | – |
| lines more than 2 s off | 2 | 1 | – |
| words recognised (Whisper large on the separated vocal) | 83 % | 93 % | 93 % |
| chorus sung by a group (`--group`, choruses minus verses) | −0.003 | +0.037 | +0.029 |

## What it takes

- **The original as a file from the user** (never rip a reference's sound track) and its lyrics, line by line.
- **A melody score of the original.** Used here: SheetSage2 (`m-a-p/SheetSage2`, melody-only ABC with section labels;
  about 30 s per song on the GPU). Licence CC BY-NC 4.0 – non-commercial; it is not part of this plugin.
- **A song model that sings lyrics on a given score.** Used here: YuE2 in ComfyUI, run by `ai-video/yue2.py` of this
  plugin: `--abc score.abc --mode melody --cfg 1.4 --temperature 0.8` + lyrics + style line (`ai-video/references/yue2.md`).
  About 3 minutes per take of a 4:30 song.
  MiniMax Music 3 (`ai-video/music3.py`) takes no score and cannot do this.
- Each take analysed like any song: `new_project.py` + `analyze.py --only 1,2,3` with the translated lyrics, the
  original once the same way. Then `cover_score.py <original> <take> ...`.

## The order that worked

1. **Analyse the original fully** (`analyze.py --only 1,2,3`): section starts and line starts are the target.
2. **Transcribe it to a score and repair the score by hand:**
   - The section labels were wrong (pre-choruses and the third verse merged into "verse", on another song bridge and
     verse swapped). Relabel in a copy: put each label at the 4-bar group nearest the measured section start.
   - The transcription can contain **phrases nobody sings as lead** (backing echoes written into the vocal line): in
     the outro it had five phrases where three lines are sung. The model sings the text straight through the first
     phrases and ends 4–7 s early. Replace the surplus phrases with rests (compare phrase starts with the line
     starts of the analysis: bar length = 60 / BPM × beats per bar).
   - The tempo of the quick analysis can be the double value (143.6 for 70 BPM) – take the score's.
3. **Translate to the notes, not to the meaning alone.** Count the notes of each line in the score and give the
   translated line that many syllables. Lines with fewer syllables than notes did not get clearer, and one such take
   ran away from the melody. Four syllables on three notes stayed unclear in every take ("Spuren verwischt" on
   "covered tracks"); three ("Gut versteckt") were recognised in every take.
4. **Write echoes as lines of their own.** An echo in parentheses at the end of a line – `... die folgen (die folgen)` –
   was never sung as an echo; the model put the NEXT line on the echo's notes, and everything after it came 4 s
   early. As its own line without parentheses it sat within 0.5 s.
5. **Have the text read by someone who did not write it** (a fresh agent with both lyrics and the rule "a
   replacement has exactly the same number of syllables"). It found three lines a listener would stumble over and
   five small ones (a preterite nobody says, "Zeit kaufen", a pronoun without a referent) that the author – busy
   counting syllables – had passed. Recognition by Whisper says a word is audible, not that the sentence is German.
6. **Render seeds and measure.** With one text and one setting about **one take in five** keeps the melody over the
   whole song; the others drift from some section on (3–10 s early by the end) or skip a gap. No setting cured
   that – plan five to ten takes per text version and pick by the numbers.
7. **Replace only what is unclear in every take** (`cover_score.py` prints that list for takes of one text), with
   the same number of syllables, and render again. Three rounds took the words from 83 % to 93 %.

## Settings (YuE2, melody mode)

| | measured |
|---|---|
| guidance for style and lyrics (`cfg_scale`), 1.0 = off | 1.0: 83 % words, no group chorus. **1.3–1.4: 88–94 %, group chorus.** 1.6: clearest words in single takes but the voice runs ahead of the melody (24 of 59 lines > 2 s) |
| `temperature` | 1.0 → 0.8–0.85 at the same guidance: fewer lines off. Kept: guidance 1.4, temperature 0.8 |
| style line | "clear diction, every word intelligible, solo voice in the verses, choruses sung by a group of four women together, stacked vocal harmonies and gang vocals in every chorus" – with guidance off the group chorus came by chance of the seed, with guidance on in most takes |
| length | ask for a little more than the original (285 s for 269 s); the model ends with the score |
| section tags in the lyrics | the same tags as the score's labels, in the same order; the outro lines stay in the last chorus block when the score has no sung notes under "outro". An `[Outro]` tag before the last lines did not move them and cost the timing of the verse before |

## What does not help

- **Another word for the first word of a line.** "Schloss", "Wusste", "Nur", "Doch", "Und" at a line start stayed
  unclear whatever replaced them ("Nahm", "Hörte" read no better): the entry is swallowed, not the word.
- **A freer, shorter text** (fewer syllables than notes): no gain in clear words, risk of drift.
- **Judging takes with the quick analysis.** Whisper small on the mix put a verse 19 s off on a weak take; the full
  analysis (separated vocal, Whisper large) gave the true lines. The quick pass is still a useful second listener
  for the kept take: it read 89 % on the full mix (original 92 %, first take 61 %).

## When the last lines are early and no new take is possible

Cut the separated vocal in the breath before the early line, put the rest back later, and mix it over
`song − vocal`. Shift by whole bars: of the shifts near the wanted one, take the one at which the accompaniment
under the moved lines is most like the accompaniment they were sung over (chroma match) – 3.5 s (two bars) for a
wanted 4.1 s. It brought two lines from 4 s early to within 0.9 s and 1.8 s. It works on a separated stem, so listen
to the cut; a newly sung take with the repaired text and score (steps 2 and 4) replaced it the same day.

## Honest limits

- All figures are measurements (Whisper words, earshot group-against-solo similarity). Nobody listened inside the
  run: whether the chorus sounds like four voices and whether the lines sing naturally is for the user's ears.
- One song, one language pair, one model. The one-in-five rate and the guidance window are from this song.
- A line the original sings in two parts with a pause ("What comes – after we are gone") was sung in one piece and
  starts 4.5 s later, ending with the original. Splitting the line in the text did not fix it.
- A published song made this way is marked as machine-generated, and the licences of the score model and the song
  model apply to the result.
