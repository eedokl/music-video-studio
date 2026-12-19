# MiniMax Music 3: a song from a caption and lyrics

`music3.py` of this block makes a whole song on the machine: up to 6 minutes, 44.1 kHz stereo, sung in German,
English or both. (Lyrics on a given melody, or music without singing: `yue2.md`. A quick sketch in seconds: `ace-flash.md`.) It takes two texts: a **caption** (how the song sounds) and the **lyrics** (what is sung, with
section tags). This page says how to write both. Measured on an RTX 5060 Ti 16 GB with ComfyUI 0.43.

```
uv run "<plugin>/skills/ai-video/scripts/music3.py" --caption caption.txt --lyrics lyrics.txt -o songs/take_s1 --mp3
```

| | |
|---|---|
| model files | Comfy-Org/MiniMax-Music-3 on Hugging Face, 14.3 GB (names in `assets/models.json`); ComfyUI needs the core nodes `MiniMaxMusic3TextEncode` and `EmptyMiniMaxMusic3LatentAudio` (`preflight.py --kinds music3` checks both) |
| time | ~2.4 x the song length once loaded: 64 s song 150 s, 3-minute song 7-8 minutes; loading about a minute |
| length | the model ends the song where the lyrics end; `--max-seconds` is only an upper limit (max. 360) |
| trial first | `--first 4` sings the first four sections only (about a minute of song in 2-3 minutes) - judge voice and style there before the whole song |
| seeds | another `--seed` is another performance of the same song (melody, voice colour); `--variants 2` makes two |
| where it runs | on the machine only: MiniMax's hosted Music 3 API has taken no new users since 2026-08-20 |
| licence | MiniMax-Music3 Community License: free commercial use below 20 million USD yearly revenue; a commercial product shows the name "MiniMax-Music3"; **a published song is marked as machine-generated** (credits, description). The licence does not say who owns the song |

## The caption

Three headings in this order, English prose under each: **Global Metadata**, **Vocal Details**, **Arrangement**.
The model was trained on captions of this shape; MiniMax's own demo captions are 4,000-5,000 characters long and use
the same sub-headings every time. Ours, in the order the model expects:

```
Global Metadata
Basic Attributes: bpm is 96. key is G, and scale is minor. German Pop Rap / Dancehall Pop.
Global Emotional Progression: how the mood moves from the first section to the last.
Application Scenarios & Imagery: where the song plays, what one sees (a few concrete pictures).
Sonics & Production Profile: bass, drums, mids, how dry or wide the vocal sits, how loud and clean.
Vocal Details
Vocal Gender & Timbre: Singer A (Female). Timbre, register, the language of the lyrics.
Vocal Style: flow and phrasing per kind of section (verse, chorus, bridge).
Harmony/Backing Vocals: where they are absent, where they stack.
Vocal FX: reverb, saturation, filters - and on which sections.
Arrangement
Instrument Lifecycle Description (Primary/Secondary Layering):
Primary: the instruments that carry verses and choruses, and where each enters and leaves.
Secondary: what is added in single sections (intro, bridge, final chorus).
Groove & Foundation Progression: the drum pattern, where the beat stops, halves, comes back.
Embellishments, Textures & Spatial FX: risers, drops, crackle, silences.
```

What to put in:

- **Tempo, key, genre first**, in the plain form `bpm is 96. key is G, and scale is minor.` Take them from the song
  idea; a key nobody asked for may be left out.
- **One singer, named once** (`Singer A (Female)`), with timbre and register. Every demo song has one singer.
- **The arrangement as a timeline**: for each section of the lyrics, what enters, what leaves, what changes. This is
  where directions go that other song models read from the lyric tags ("the beat stops for the spoken interlude",
  "half-time bridge on sub bass and organ", "the final chorus adds a higher trumpet line").
- **Say which language the lyrics are in** and that the words are pronounced clearly.
- Nothing from the lyrics themselves: no quoted lines, no title.

**Short or long?** A short caption (the three headings with two or three sentences each, ~700 characters) and a long
one in the full outline (~3,900 characters) both sang the whole German text of the same song. The long one gave the
arrangement more room: 207 s instead of 180 s for the same lyrics, with a real break between the sections. Start a
trial with a short caption, write the long one for the song that is kept.

**Help with the caption:** MiniMax publishes an agent skill that writes such captions from a short description and
1,000 example captions: `music-caption-rewriter` in <https://github.com/MiniMax-AI/MiniMax-Music3> (folder
`skills/`). It is not part of this plugin (that repository carries no licence for redistributing the skill);
install it on your own machine with `npx skills add MiniMax-AI/MiniMax-Music3 --skill music-caption-rewriter`.
When it is installed, let it write the caption and check the result against the list above.

## The lyrics

```
[Intro]
Moin in die Runde!

[Verse]
Der Chef kommt von der Messe, grinst wie'n Honigkuchenpferd,
...

[Chorus]
...
```

- **Plain section tags** on their own line: `[Intro]`, `[Verse]`, `[Pre-Chorus]`, `[Chorus]`, `[Post-Chorus]`,
  `[Bridge]`, `[Outro]`, `[Instrumental]`, `[Solo]`. No numbers needed. ComfyUI lowercases the tags and puts
  `[start]` in front itself.
- Descriptive tags occur in MiniMax's demos (`[Sad Intro]`, `[Guitar Solo]`, `[Long Instrumental Break]`,
  `[Spoken]`, `[Final Chorus – Ad-libs Layered]`) - short ones. Long director tags as written for other song models
  (`[Verse 1 - rap, laid-back MC, offbeat groove]`) are reduced with `--plain-tags`; their content goes into the
  caption's Arrangement.
- **Ad-libs and echoes in round brackets** inside the line: `Wir sind raus (raus, raus)`.
- One sung line per text line, an empty line between sections. An instrumental piece: lyrics `[Instrumental]`.
- A section without text (`[Instrumental]` between a chorus and a bridge) becomes a short break of a few seconds, not a
  long solo. For a longer one say so in the caption.

## What the tests showed (German and mixed lyrics)

- **The text is sung complete and in order.** A German song of 57 lines (491 words, three verses, three choruses,
  bridge, two spoken interludes, spoken intro and outro) came out whole in both takes; Whisper heard every line.
  A German rap of 76 lines (619 words, 3:25) too, with every chorus repeat.
- **Rap works**, fast lines included. A verse made of spelled abbreviations ("Ka-Pe-I, Er-O-I, das Em-Vau-Pe ...")
  was performed letter by letter as written.
- **Single words slip** - two or three per song, and the same ones in both takes of a song: "Tests" was sung as
  "Tats", "Qualität" with a wrong first sound, "Excel-Makro" as "Extra-Makro"; the name "Uwe" was missed in
  all three songs. Check a kept song word by word (song-analysis `analyze.py` aligns the sung words to the lyrics;
  read the lines it could not place) and re-roll with another seed, or respell the word.
- **Write abbreviations the way they should sound.** "El-Ge-Te-Em" was sung as four German letters; "KI" came out
  as the English word "key" (write "Ka-I").
- **German and English in one song work**: a verse in German with an English chorus line ("Europe twenty thirty
  one - are we still alive?") was sung in both languages without an accent break. A rare proper name
  ("Berlaymont-Haus") was slurred - spell such names the way they sound.
- **Songs come out shorter than from Suno**: 3:00-3:27 for lyrics that Suno turned into 4:07. Nothing is missing;
  intro, breaks and outro are shorter. A longer song needs more sections in the lyrics (`[Instrumental]`, a repeated
  chorus) - `--max-seconds` does not stretch it.
- **The style follows the caption, not a reference song.** The same lyrics with the style text of another song model
  give a recognisably different song. There is no "sounds like this track" input.
- **One voice performs everything.** A caption asked for a female lead, a spoken male manager voice in intro and
  outro and a flat robot voice in two interludes. The lines are performed at their place, but by the lead: measured
  on the separated vocals, the "manager" speaks at the lead's pitch (176 Hz in one take, 256 Hz in the other - no
  male voice) and the "robot" moves over 3-6 semitones instead of staying flat. The pitch also wanders from section
  to section (176 Hz in a verse, 260-270 Hz in the chorus and the outro of the same take). Every demo song has one
  singer. For a second person or a robot, speak those lines with the voice block and mix them over an
  `[Instrumental]` section - do not expect a duet.

## After the song

A song made here is used like any supplied song: `new_project.py <folder> --song songs/take_s1.flac --lyrics
lyrics.txt` (song-analysis block), then the music-video skill. The lyrics file for the project is the one without
section directions in the tags; `<out>.json` holds the caption, the lyrics as sent and the seed, so a take can be
made again.
