<!-- Building block of the animation-studio plugin - a reference document, NOT a skill (it is not loaded
     into every session). User skills point here. `<plugin>` = the plugin folder, the path that
     the variable CLAUDE_PLUGIN_ROOT stands for in the SKILL.md files. -->
# song-analysis

*Listens to a song for every music-video skill: song project folder, vocal separation (stems or Demucs), beats/bars/accents, word and line times from Whisper aligned to the lyrics and repaired from the vocal tracks, Rhubarb mouth shapes per vocal track, male/female voice track (earshot) and the assignment of who sings when to which figure. Use it through the music-video skills of the plugin, or directly when the user only wants a song's timing, an exposure sheet or a lip-sync track.*

**Run a script of this block:** `uv run "<plugin>/skills/song-analysis/scripts/<script>.py" ...` - the script names in the tables below live in `<plugin>/skills/song-analysis/scripts/`; each script declares its own packages (PEP 723), so no `--with`. A script whose first line says it runs in another interpreter (Blender, gpu_python, tts_python) is started by the scripts that need it.

Everything is measured on **song seconds** and written to `<project>/analysis/`.

## Project folder (`scripts/song_project.py`)

`new_project.py <folder> --song s.mp3 [--lyrics t.txt] [--lead vocals.wav --backing backing.wav] [--from s --to s]
[--lyrics-from "first sung line" --lyrics-to "last sung line"] [--language de|en|auto] [--name ...] [--force]`
creates `song.wav`, `stems/`, `lyrics.txt` and `project.json` (figures, narrator, announcements – each user skill
adds its own keys). An excerpt must come with lyrics trimmed to the sung lines. On an existing project it never
replaces different audio/lyrics silently: it stops, and `--force` replaces them and moves the old `analysis/` to
`analysis.stale-<time>/` (project.json is never overwritten; a new template goes to project.new.json).
Word triggers of all skills go through `song_project.word_matches(word, trigger)`: prefix (default, case-insensitive,
edge punctuation stripped), `"=pro"` exact word, `"re:^verkauf(t)?$"` regex; `"(word"` only calls in brackets.
`song_project.allowed(rule, section)` is the shared `"sections"` / `"not_sections"` filter, `Project.section_at(t)`
the section of a song second, `Project.size` the film frame size (`"size": [w, h]`, default 1280x720).

**Project check** – every build script of the plugin validates project.json first (`P.check("<skill>")`, studio-core
`project_check.py`; by hand: `uv run "<plugin>/skills/studio-core/scripts/project_check.py" <folder>`).
Errors stop the build with exit code 2 and name the key: `"sounds"` must be true/false, one rule or a list of rules
with `"sfx"` + `"word"`/`"at"`/`"every"`/`"marker"`; `"gags"`, `"screen"`, `"steam"`, `"gestures"` lists of objects with
`"word"`; `"transitions"` objects with `"at"` and a known `"kind"`; `"look"` a string; `"fps"` a number; `"size"` two
even whole numbers; `"sections"` objects with `"name"`, numeric `"from"` >= 0 and < `"to"`, unique names (order
and overlaps only warn: build.py sorts and cuts a section at the next one's start). Figures in song projects sing by role (`"voice"`: male / female / announcer – anything else
warns); in talking scenes without a `"recording"` `"voice"` must be a voice of the cast (voice block `assets/cast.json` + project `"voices"`).
Warnings: unknown keys (did-you-mean), rendered `scenes/<section>/` whose frame count or size no longer fits the
section. A new project.json key goes into `SCHEMAS` of `project_check.py`.

## Steps (`scripts/analyze.py <folder> [--redo] [--only 3,5] [--quick]`)

1. lyrics → `lyrics_clean.txt` + `markers.json` ([Chorus], [Verse - Tim], [Spoken - narrator] with line numbers);
   warns when there are more words than can be sung in the excerpt
2. vocals: stems if given, otherwise Demucs (`separate_vocals.py`, GPU lock) → `vocals_lead.wav` (+ `vocals_backing.wav`)
3. `track_read.py`: tempo, beats with bar/beat/downbeat, accents, sections, words and lines (Whisper large-v3 on the
   GPU, small on the CPU; VAD first, retried without VAD when too few words are recognised; `--lang auto` for mixed
   languages) → `song_sheet.json` / `.csv` / `.png`
   3b. `fix_timing.py` repairs word times from the vocal tracks: calls in brackets get the backing stem's level
   bursts, order errors are fixed, a line start cut off by a long gap moves back to its line
   (measured on "Prompts!": mean error 0.38 → 0.21 s)
   3c. when lyric lines collapse onto one time (a repeated final chorus) or fewer than 60 % of the words are
   recognised, `best_words.py` runs automatically (`--no-best` skips it)
   3d. sung word ≠ lyric word (see below)
4. Rhubarb (phonetic, language independent) per vocal track → `lead_mouth.json`, `backing_mouth.json`
5. earshot "a man singing" vs "a woman singing" every 0.5 s → `gender.json` (skipped without earshot)

**Quick look while the GPU is busy** – `analyze.py <folder> --quick [--no-words]`: step 1 (when needed) plus
`quick_info.py` on the CPU only (no Demucs, no GPU lock, `WHISPER_CPU=1`): tempo, beats/bars, accents, rough sections,
loudness every 2 s, loudness jumps ≥ 6 dB (where a chorus or a break starts) and the sung lines with word times
(Whisper `small` int8 on the mix, or on the lead stem from project.json; aligned to the lyrics, without lyrics grouped
at pauses > 0.8 s) → `analysis/quick.json` + a table on the console. It never writes `song_sheet.json`, so the full
run later is not skipped. About 1 min per 3 min of song.

**Sung word ≠ lyric word** (Suno sang "Hey" where the lyrics say "Hi"; the subtitle showed "Hi"):
- `lyric{sung}` in `lyrics.txt` – `Hi{Hey}. Ich bin hier ...`: the sung word goes into `lyrics_clean.txt`, so the
  alignment, `song_sheet.json`, karaoke and subtitles show "Hey". Punctuation outside the braces stays
  (`Hi{Hey},` → `Hey,`); `word{}` = written but not sung; `{Hey!}` alone = sung but not written. All overrides are
  listed in `analysis/sung_words.json`. Run `--redo` (or `--only 1,3`) after editing the lyrics.
- Whisper's word is taken only on request: project.json `"sung_words": "line_start"` replaces a line's FIRST word
  when Whisper heard another plain word there with probability ≥ 0.7 (in the pass whose timing is used – best_words
  passes count) and the line's next word was recognized exactly. The replacement goes into the sheet word (old word
  kept as `"lyric"`), the line text and `lyrics_clean.txt` (`"source": "whisper"` in sung_words.json).
  Decided against doing it by default and mid-line: Whisper mishears sung words far more often than Suno changes
  them, and an unlisted call ("Hey! Hey!" over the lyric words "Out of") would replace real lyrics.
- Without the key such a line start is only reported, with the ready fix:
  `WARNING lyric line 0: sung 'Hey' where the lyrics say 'Hi.' ... write Hi{Hey} in lyrics.txt ...`
  (maschine_dance: track_read heard "hey" with p=0.01, the best_words mix pass "Hey," with p=0.96).

**PyAV pitfall:** faster-whisper 1.2.1 with a newer PyAV fails on a file path ("open() got an unexpected keyword
argument 'metadata_errors'"). Every Whisper call of the plugin passes a 16 kHz float32 numpy array decoded with ffmpeg
(`track_read.load_audio` + soxr / `media.decode`) – never a path; the normal analyze path was never affected.

More tools, mostly used for lyric videos where every letter must hit the voice (see their docstrings):

| Script | Does |
|---|---|
| `best_words.py` | three Whisper passes (full mix, vocals without VAD, vocals with VAD), best pass per line merged in sung order, then `fix_timing` – rescues lines Whisper did not hear (Comfort Zone: 143 → 271 of 300 words). Repeated identical lines keep their sung order: each copy may take the timing of any copy of the same text that fits the order, and a line whose heard words lie in two occurrences keeps only one (before, the "Prompts!" final chorus collapsed: lines 63–69 all at 211.4 s; now 193.6 … 208.1 s, strictly increasing). Passes of a second model: `mix@large-v3`. `--fill --passes mix@large-v3,vocals@large-v3` keeps the sheet and only fills lines NOBODY heard (small Whisper put "Wer wird reich?" and "Der Typ ..." on one start, which cost the bridge a panel; large-v3 separates them) |
| `refine_timing.py` | snaps word starts to the real vocal onsets; a silence ≥ 0.2 s at a word start moves the word behind it; a line's last word is stretched while the voice holds it. `silence_fix()`: words still starting in silence -> the next vocal onset; `repeat_fix()`: sections with the same text that are the same recording a fixed offset apart (choruses of generated songs) get the same word times; `in_silence()` counts words shown before the voice |
| `hits.py` | riff/drum hits and a constant beat grid (`hits`, `big`, `bpm`, `offset`); the autocorrelation tempo is refined on the whole song when another constant grid within ±0.6 BPM fits clearly better (Azure 113.1 → 113.47 BPM, confirmed by librosa's beats: median deviation 67 → 12 ms; `--coarse` = old result); a machine-steady bass drum gives the grid itself (`kick_grid`: straight line through the 40-160 Hz attacks when they cover at least half of all beats - electro song 119.7 → 119.40 BPM, `"grid": "kicks"`; `--no-kicks` = flux grid) |
| `held_notes.py` | candidates for held notes and their measured envelope (`--vocals`); `detect` / `held_words()` finds words held clearly longer than the song's normal word as one sustained note, judged on the voice – also mid-line words whose end Whisper cut short ("Fifteeeen") – `pick_held()` the 2-4 that matter, `extend_held()` moves their ends to where the voice stops |
| `sync_check.py` | word start vs. vocal onset, share of words shown before any voice, comparison with a reference timing |
| `word_onsets.py <stem.wav> [...] --from s --to s [--words "eins zwei drei vier"] [--plot]` | **where exactly each short or whispered word starts** (Whisper is too coarse for words 0.2 s apart): level per 10 ms above 2 kHz (`--highpass 0` for the sung voice), the loudest of several stems, entries = quick rises; `--words` names them, `--plot` shows the curve - read it, keep the window tight. An overlay lights up on the word in the sound, never on the gesture in the picture |
| `align_words.py lead.wav --lyrics lyrics_clean.txt \| --sheet song_sheet.json -o out.json` | **word times by forced alignment**: the known text is laid onto the lead vocal (torchaudio MMS_FA, CPU, about a minute per song), nothing is recognised, so no word is missing. Run it before paid sung takes: Whisper and the stem's loudness took a choir leaking into the lead for the singer and set a line 2 s too early. Lists lines that moved and lines that fit badly (choruses score low even when they are right: listen) |
| `main_beats.py film.wav --drums drums.wav --grid hits.json --cuts cuts.txt -o hops.json` | **on which beats a text may hop**: only hits really heard in the finished sound; per scene the main beat strong, the second strongest smaller, all four alike where the bass is alike; still in drum breaks and quiet passages (`--still`, `--hop` for what the ear decided). Reproduces the hop list of a film the user called perfect, 381 of 381. How to use it: film-finish `references/hud-overlays.md` |
| `time_lag.py REF.wav OTHER.wav [--band low\|voice\|all]` | how one recording lies against another of the same music: the lag in 10 s windows along the song, `steady` or `DRIFTS`, and the speed + delay that lay OTHER on REF. Two uses: a second language version (a newly generated song ran 0.57 % slower with a shorter intro) and **stems against their mix** (downloaded stems started 0.80 s before the project's song file – measure with `--band voice` before comparing anything with a stem). One correlation over a whole drifting song locks wrongly; the windows vote instead |
| `cover_score.py REFERENCE TAKE [TAKE ...] [--group]` | takes of a song sung again on the original's melody (another language) against the original, all as analysed projects with the same number of lyric lines: line starts one to one (median, lines > 1 s / > 2 s, largest section start), words recognised (the original's own rate is the ceiling), with `--group` and earshot whether the choruses are sung by a group, and the **words unclear in every take** - those are replaced in the text. The whole method (score of the original, syllables = notes, echoes as own lines, guidance, one take in five holds the melody): `references/song-cover.md` |

`analyze.py` keeps the raw Whisper words in `analysis/whisper_raw.json`; rows that are only a `(stage direction)`
are not treated as sung lines (calls like "(Hey!)" are kept).

## Who sings (`scripts/voices.py <folder>`)

Writes `assignment.json` (mouth shapes per figure on the song timeline) and `lines.csv` (evidence per lyric line).
Rules: announcements / robotic markers → the `announcer` figure; narrator markers → the narrator; whispered /
spoken lines naming a figure → that figure; male → the `male` figure (narrated sections → narrator); female → the
`female` figure; backing stem → always the *other* figure; `corrections.json` (`from`, `to`, `figure`, `reason`) is
applied last – the listener's ear wins. Held notes are filled so no voice goes without a moving mouth; the script
reports lip-sync gaps ≥ 0.3 s.

## Pitfalls

- Sample rates: always resample properly (44.1 kHz files once drifted 8 % with integer down-sampling).
- Suno stems must come from the same version as the mix – check by correlating the stem sum with the mix.
- Whisper hears short shouted calls and vocoder parts badly; whispered lines cannot be classified male/female.
