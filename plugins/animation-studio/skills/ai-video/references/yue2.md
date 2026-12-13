# YuE2: a song on a score

`yue2.py` of this block makes a song on the machine with YuE2. Unlike MiniMax Music 3 (`music3.md`) the model works
in two steps that can be taken apart: it **writes a score** (ABC text: a vocal line, an instrument line, chords,
section labels) and then **sings and plays that score**. The score is a text file – it can be read, edited, or come
from somewhere else. That is what YuE2 is for in this plugin:

| you want | take |
|---|---|
| a new song from lyrics and a style, sung complete, German rap, long songs | MiniMax Music 3 (`music3.py`) |
| the **same song in another language on the original's melody** | YuE2 with the original's score (`--abc`, `--mode melody`) – `song-analysis/references/song-cover.md` |
| **music without any singing** (a chase, a title theme, a bed under dialogue) | YuE2 `--instrumental` |
| a melody you want to decide or correct note by note | YuE2: `--plan-only`, edit the score, `--abc` |
| a quick sung idea (a chorus in under a minute) | YuE2 |

```
uv run "<plugin>/skills/ai-video/scripts/yue2.py" --style "German, upbeat electro pop, male lead vocal, 136 BPM" --lyrics lyrics.txt -o songs/take_s1 --mp3
```

Measured on an RTX 5060 Ti 16 GB with ComfyUI's core nodes (`YuE2GenerateABC`, `YuE2GenerateMusic`,
`EmptyYuE2LatentAudio`; `preflight.py --kinds yue2` checks them and the model file).

| | |
|---|---|
| model file | Comfy-Org/YuE2 on Hugging Face, one checkpoint in `checkpoints`: `yue2_3b_bf16.safetensors` (7.8 GB, default) or `yue2_3b_int8_convrot.safetensors` (4 GB, `--model int8`) |
| time, bf16 | a 43-s verse and chorus: score 22 s + music 22 s. A 2-minute instrumental: score 26–58 s + music 44–48 s. A 4:30 song on a given score: 2.3–3 minutes. Well under the song's length |
| time, int8 | the same 43-s piece: score 6 s + music 10 s |
| ComfyUI or the YuE2 repository | the same piece took 287 s with the model's own command-line kit and about 45 s in ComfyUI – the plugin uses ComfyUI only |
| length | the model ends with the score; `--max-seconds` is an upper limit. For a cover ask for a little more than the original (285 s for 269 s) |
| seeds | with a new plan another `--seed` is another melody; on a given score (`--abc`) it is another performance of the same melody |
| licence | weights CC BY-NC 4.0 **plus a permission for individual creators**: a person may publish, sell and license what they make; a company needs a commercial licence from the authors. Naming YuE2 is asked for, not required. The plugin marks every song as machine-generated in `<out>.json` – say so when it is published |

## The style line

One line of comma-separated English tags – no headings, no prose (that is Music 3's caption). In this order it
worked: language, genre and mood, the voices, the instruments, tempo.

```
German, upbeat electro pop with funk guitar and handclaps, energetic male lead vocal, female backing vocals answering in call and response, dance energy, catchy shouted hooks, 136 BPM
```

- **Name the language first** (`German, ...`).
- **Voices are described here**, and with guidance on (`--cfg 1.3`–`1.4`) the model follows it in most takes: "solo
  voice in the verses, choruses sung by a group of four women together, stacked vocal harmonies and gang vocals in
  every chorus" gave a group chorus; with guidance off it came by chance of the seed.
- **For clear words say so**: "clear diction, every word intelligible".
- A tempo in the line sets the score's tempo (the plan writes it as `Q:1/4=130` – close to the 136 asked for, not
  exact). On a given score the score's tempo counts.

## The lyrics

Section tags on their own line, one sung line per text line, an empty line between sections – as for Music 3.

- **The tags become the score's section labels** (`% verse`, `% chorus`). With a given score use the same tags as its
  labels, in the same order.
- **Echoes in round brackets are not reliable.** In a new song `Nur noch mehr Prompts (Prompts!)` was sometimes sung
  as an echo and sometimes swallowed. On a given score an echo in brackets was never sung as an echo: the model put
  the next line on its notes and everything after came early. There, write an echo as a line of its own.
- **Words slip more than with Music 3.** In a German chorus Whisper heard "Props" for "Prompts" and "Gebüh" for
  "GPU"; one line of seven was replaced. Spell abbreviations the way they sound, and check a kept take word by word
  (song-analysis `analyze.py`). Guidance 1.3–1.4 and temperature 0.8 raised the recognised words of a whole song from
  83 % to 88–94 %.
- **Syllables and notes.** On a given score a line needs as many syllables as the melody has notes for it – the whole
  method is in `song-analysis/references/song-cover.md`.

## The score

`--plan-only` writes `<out>.abc` and stops. It looks like this:

```
X:1
M:4/4
L:1/16
Q:1/4=130
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Dm
% intro
V: Vocal
z8z2f2e2d2|"Dm"d4a4"Bb"z4"C"z2g2-|...
V: Ins
Z4|
% chorus
...
```

- Two voices: `Vocal` (what is sung) and `Ins` (the instrumental melody). Chord names in quotes sit in the vocal
  line. `% name` starts a section. `z` is a rest, `Z4` four bars of rest.
- **Mode `full`** plans melody and chords, **`melody`** the melody only – the mode for a score that comes from a
  transcription of another song. **`off`** uses no score.
- Edit a copy, then `--abc edited.abc`. What repaired a transcribed score: section labels moved to the right bars,
  phrases nobody sings as lead replaced by rests (`song-cover.md`, step 2).
- A phrase in the vocal line is sung; with no words left for it the model sings the next line early or invents
  syllables. Vocal notes and lyric lines have to match.

## One melody, other styles

A score holds the melody, not the sound. The same score with another style line gives the song in another genre:

- **A known tune, newly produced.** A public-domain melody written out by hand as a score (chorus of 16 bars, an
  instrument-only intro, `% intro` / `% chorus` / `% outro`) was sung as electro pop and as deep house, 44 s each in
  10-40 s per take. **The tempo is the score's `Q:` line** - a copy with `Q:1/4=150` instead of 120 is the faster
  version; name the same tempo and the key in the style line.
- **A whole song in five genres.** One 4:18 song (59 lines, score from a transcription, 70 BPM) was sung on its
  melody as house, acoustic ballad, synthwave, rock and dark synth pop, with a female or a male lead named in the
  style. Nine takes measured against the original with `cover_score.py`; one more came back 1 s long (render it
  again):

  | style | takes that kept the melody (at most 5 of 59 lines more than 2 s off) | words recognised |
  |---|---|---|
  | synthwave | 2 of 2 (0 and 1 lines off) | 89-90 % |
  | dark synth pop | 2 of 3 | 86-92 % |
  | house | 1 of 1 measured | 87 % |
  | acoustic ballad | 0 of 2 (21 and 59 lines off) | 88-90 % |
  | rock | 0 of 1 (30 lines off) | 90 % |

  The words were as clear in the takes that drifted as in those that held - clear words say nothing about the
  timing. In this song the styles with a steady electronic pulse held the melody and the two with live-sounding
  drums did not; that is five against three takes, a hint and no rule. About 2.5 minutes per take.

## Music without singing

Asking for it in words does not work: **without a score** (`--mode off`) the style "Instrumental, ... no vocals"
with empty lyrics still sang – Whisper wrote down five lines of invented English.

What works is to leave nothing to sing. `--instrumental` does three things:

1. plans a score as usual (the plan contains a vocal line – 153 vocal notes in the test),
2. moves every vocal note into the instrument line (same pitch, start and length; where both lines sound at once the
   vocal note wins) and keeps the chords,
3. sends only the score's section tags as lyrics (`[Intro]`, `[Verse]`, ...) and adds "Instrumental, ... no vocals,
   no singing, no choir, no spoken words" to the style.

The tune the model planned for the voice is then played by an instrument. A planned score with tags-only lyrics but
the vocal line left in place also came out without recognisable words in one take – but its vocal notes are still
there to be sung, so do not rely on it.

Step 2 uses `instrumentalize.py` from the YuE2 repository's own agent skill (Apache-2.0,
`skills/yue2-music/instrumental/scripts` in <https://github.com/multimodal-art-projection/YuE>). It is not part of
this plugin: download the repository and set `check_tools.py --set yue2_tools=<that scripts folder>`.

## Settings

| option | default | measured |
|---|---|---|
| `--cfg` (guidance for style and lyrics while singing) | off (1.0) | 1.3–1.4: clearer words, the voices of the style line. 1.6: clearest words in single takes, but the voice runs ahead of a given melody |
| `--temperature` | 1.0 | 0.8–0.85 at the same guidance: fewer lines off a given melody. Kept for covers: `--cfg 1.4 --temperature 0.8` |
| `--steps` | 32 | the template's value; not varied |
| `--model` | bf16 | int8 is three times faster; in its one test take Whisper recognised only the verse, not the chorus. Take bf16 for anything kept |

On a given score only some takes keep the melody over a whole song: about one in five on the first song covered,
five of nine on the second (see the table above). Plan five to ten seeds and pick by measurement
(`song-analysis/scripts/cover_score.py`).

## Honest limits

- The figures come from five test series: one 43-s German verse and chorus, one 2-minute big-band instrumental
  (three variants, one seed each), about 35 cover takes of one 4:30 song, ten style takes of a second song and seven
  takes of a 44-s jingle. The int8 remark rests on one take.
- "No words recognised" in the instrumentals is Whisper's reading. Nobody listened inside the runs – whether a
  wordless voice hums somewhere is for the user's ears.
- Every song of several minutes was sung on a given score. No complete new song with a score planned by the model
  was made here; for that Music 3 is the tested way.
- The licence note above is a short reading of the model's licence file, not legal advice; a company reads the file
  itself.

## After the song

As with Music 3: `new_project.py <folder> --song songs/take_s1.flac --lyrics lyrics.txt` (song-analysis block), then
the music-video skill. `<out>.json` holds style, lyrics as sent, seed and settings; with `<out>.abc` a take can be
made again or sung again on the same melody with another seed.
