<!-- Building block of the animation-studio plugin - a reference document, NOT a skill (it is not loaded
     into every session). User skills point here. `<plugin>` = the plugin folder, the path that
     the variable CLAUDE_PLUGIN_ROOT stands for in the SKILL.md files. -->
# voice – spoken lines with a fixed voice per character

*Text-to-speech with a fixed voice per character (Tim, Lia, the Computer, a narrator, or new characters described in project.json), Qwen3-TTS voice design + cloning from a reference sample so a character always sounds the same, Piper and Windows speech as fallbacks, ElevenLabs as an optional cloud engine, a Whisper check that the audio really says the script (with automatic retakes), pitch/effect post-processing. Used by talking-character and any skill that needs spoken lines.*

**Run a script of this block:** `uv run "<plugin>/skills/voice/scripts/<script>.py" ...` - the script names in the tables below live in `<plugin>/skills/voice/scripts/`; each script declares its own packages (PEP 723), so no `--with`. A script whose first line says it runs in another interpreter (Blender, gpu_python, tts_python) is started by the scripts that need it.

Scripts: `<plugin>/skills/voice/scripts/` – run with
`uv run "<plugin>/skills/voice/scripts/voice.py" ...`

| file | what |
|---|---|
| `voice.py` | API + CLI: `speak()` (item key `"direction"` = a directed line), `cast()`, `design()`, `hear()`, `spoken()`, `dialogue()`; `say`, `design`, `pick`, `list`, `tempo`, `dialogue` |
| `tempo.py` | pitch-neutral tempo change of a spoken line to fit a slot: pauses > 0.40 s → 0.30 s (only when it must get shorter), ffmpeg atempo with a factor clamped to 0.80–1.35 (`fits: false` when the clamp hit), optional tail silence and words-per-minute cap, Whisper word times re-mapped. CLI `voice.py tempo line.wav -o fit.wav --slot 2.4` (or `--factor 1.08`), `voice.py say ... --slot 2.4`; API: item keys `"slot"` / `"tempo"` / `"tail"` in `speak()` → result gets `"tempo": {factor, before, after, fits}` |
| `tts_worker.py` | runs inside the Qwen3-TTS venv (`tts_python`), started by voice.py; takes the GPU lock |
| `fish_worker.py` | runs inside the fish-speech venv (`fish_python`), started by voice.py for the engine `fish`; takes the GPU lock |
| `hear.py` | Whisper check + word times (GPU python or uv/CPU); Whisper takes the GPU lock itself |
| `take_speech.py measure\|fit` | sound follows picture: lays a clean spoken line where a video take speaks it (a model like Seedance speaks the audio reference again with its own pauses). `fit plan.json`: per shot the take, its window, the line and its text with "|" between the pieces -> one wav per shot, every piece at the take's start, tempo within 0.9-1.15 (CLIPPED is reported); `"at"` / `"cuts"` set a piece by hand |
| `assets/cast.json` | the cast: engine, English voice description, sample sentence, reference, fallbacks, fx presets |
| `assets/voices/<who>.wav` | the reference samples (the fixed voices) of the bundled characters |

## Engines (first available wins: the entry's engine, then its `fallback` list)

| engine | quality | needs (config keys, `check_tools.py --set key=value`) |
|---|---|---|
| `qwen` – Qwen3-TTS 1.7B (VoiceDesign + Base) | natural, expressive; the final choice for character voices | `tts_python` = python.exe of a venv with `qwen-tts` and CUDA torch (`uv venv; uv pip install qwen-tts torch --index-url https://download.pytorch.org/whl/cu128`); models download to `hf_home` (~2 x 4 GB) |
| `fish` – fish-speech S2-Pro (optional, opt-in) | natural; plays stage tags written into the line (`[whisper]`, `[sigh]`, `[laughing]`); slow on 16 GB; weights for non-commercial use only | `fish_python` = python.exe of the fish-speech venv, weights in `<repo>/checkpoints/s2-pro`; `fish_speech` = the repository folder when it is not the venv's parent. Notes: "Stage tags in the line" below |
| `piper` – Piper ONNX voices (CPU) | clear, a bit flat, deterministic, instant | `piper` = piper executable (`pip install piper-tts`), `piper_voices` = folder with `<model>.onnx` + `.onnx.json` (e.g. de_DE-thorsten-high) |
| `elevenlabs` – ElevenLabs cloud TTS (optional, opt-in) | very natural, many languages; costs credits; the line text leaves the machine | env `ELEVENLABS_API_KEY` only (never in a file, never printed) + per figure `{"engine": "elevenlabs", "voice_id": "...", "model": "eleven_multilingual_v2"}`. Ask the user before using it; designed/library voices only, never a clone of a real person. Notes: "ElevenLabs in practice" below |
| `system` – Windows System.Speech (SSML) | robotic, instant, always there on Windows | nothing |

Force one with `--engine` or the environment variable `TTS_ENGINE=system`.

## Fixed voice per character (Qwen)

1. **Describe, never clone a real person.** The cast describes age, timbre and temperament in English
   (`design`) plus one or two sentences in the film language (`sample_text`).
2. **Reference once:** `voice.py design <who> --n 3 [--project .]` makes candidates `voices/<who>_k.wav` with
   VoiceDesign, writes `voices/candidates.json` (Whisper score, pitch, length) and takes the clearest as
   `voices/<who>.wav`. Let the user listen; `voice.py pick <who> <k> [--to skill]` changes the choice.
   Without a reference, the first `speak()` designs one automatically (2 candidates) into the project.
   The plugin ships the chosen references of tim, lia and computer only (no candidate takes); the narrator and new
   characters get their reference designed on first use (needs Qwen3-TTS; otherwise the fallback engines speak).
3. **Every line is cloned** from that reference with the Base model (seeded: same seed = same take). The project
   folder's `voices/<who>.wav` wins over the skill's; the skill ships tim, lia and computer.

## A direction per line (livelier speech)

A clone of the neutral reference says every line the same way - in a dialogue that sounded "choppy, badly stressed,
artificial". Give the line a direction, in English: item key `"direction"` in `speak()` or
`voice.py say oliver "Und du?" --direction "Amused counterattack, strong stress on the last word." -o line.wav`.
Qwen VoiceDesign then speaks the line itself (the character's `design` + "natural conversation" + the direction);
the reference sample is not used, so the entry needs a `design`.

- The voice is designed anew for every line and wanders (one man: 103-168 Hz over six lines). One seed per character
  keeps it closer. The result carries `pitch_hz`; lines more than 15 % off the character's median are reported
  (`pitch_outlier`) - one such line was taken for another speaker.
- Fix for an outlier: another seed or direction, or speak it with the sentence before it as ONE item and split at
  the pause (word times in the result).
- A direction names the attitude and, where needed, the stressed word. "A short firm instruction" came out as an
  announcement; "said to him in passing, a person talking, not an announcement" did not.
- Between two turns of a dialogue leave ~0.25 s, not the 0.6-0.8 s of read-aloud lines.

## Stage tags in the line (fish-speech S2-Pro, local, opt-in)

Qwen stays the standard for character voices. The engine `fish` is the extra option for the lines that need a sound
or a manner inside them - a sigh before the sentence, a laugh in the middle - which Qwen has no tag for:
`voice.py say claudia "[sigh] Na gut. [laughing] Das war deine Idee." -o line.wav --engine fish`, or per character
`{"engine": "fish", "fallback": [{"engine": "qwen"}]}`. It clones the same reference sample (`voices/<who>.wav` +
`sample_text`) as Qwen, so one character can speak most lines with Qwen and single lines with fish.

- **Tags** go into the text in square brackets, in English as the model card writes them: `[whisper]`, `[sigh]`,
  `[laughing]`, `[excited]`, `[angry]`, `[pause]`, also free ones (`[whisper in small voice]`). For this engine the
  brackets stay in the prompt; the Whisper check compares the words without them. Every other engine drops them.
- **Measured once (2026-12, nine German lines, two seeds each, a calm dry reference voice):** Whisper heard all 18
  takes word for word. The tags act: the line with `[sigh]` and `[laughing]` ran 7.9-8.5 s against 5.0 s for the
  same words from Qwen, the `[whisper]` takes were 2-5 dB quieter at the same length. How strong a tag comes out
  is for the ear - a clone stays close to the manner of its reference. Make two seeds and let the user listen
  before a tag is promised.
- **The clone sat lower than its reference** (150-185 Hz median against 209 Hz; Qwen's clones of the same sample
  167-245 Hz) and spoke short lines faster (5-6 syllables per second). In a film that mixes both engines for one
  character, compare such a line with its neighbours by ear.
- **Install** (ask first, 11 GB): `git clone https://github.com/fishaudio/fish-speech`, in it
  `uv sync --python 3.12 --extra cu128` and `hf download fishaudio/s2-pro --local-dir checkpoints/s2-pro`, then
  `check_tools.py --set fish_python=<repo>/.venv/Scripts/python.exe`. The project's documentation names Linux and
  WSL only; it ran natively on Windows.
- **Memory and time on a 16 GB card:** 18.4 GB at the peak - on Windows it runs by spilling into main memory, at 4.5
  to 6 s of computing per second of speech and about 200 s to load. Good for single lines, not for a whole script.
  The worker loads the model once for all lines of a `speak()` call: pass them together.
- **Licence:** the S2-Pro weights are under the Fish Audio Research License - no commercial use without a written
  licence from Fish Audio. Tell the user before such a line goes into a film that is published commercially. The
  newer Drama 3 (Community License) needs 48 GB of video memory; its int4 build measured 57 GB when served and has
  no CPU mode - not an option on 16 GB.
- German is second tier in the model card (first: Japanese, English, Chinese).

## A whole dialogue as one take (ElevenLabs, cloud, opt-in)

`voice.py dialogue turns.json -o take.mp3 --project . [--split lines/] [--dry-run]` sends all turns as ONE request
(Text to Dialogue, model `eleven_v3`): the model plays the exchange with its own pauses; stage tags go into the text
in square brackets (`"[deadpan] ..."`). `turns.json`: `[{"who", "text", "name"}]`, every speaker's entry needs a
`voice_id`. `take.json` gets the time of every turn; `--split` writes one wav per turn with the pauses inside, so the
pieces played back to back are the take. Same rules as the engine: key from `ELEVENLABS_API_KEY` only, ask the user
first, library or designed voices only. In the one comparison so far the user preferred the local directed voices.

## ElevenLabs in practice (cloud, opt-in)

From the sketch "Schalter eins" (2026-11): two library voices for a German dialogue, a title tune and two effects.

- **`eleven_v3` with a direction in square brackets** (`"[deadpan, brisk] Schalter eins. ... Mittagessen."`) and
  `"language_code": "de"` in the request. "..." gives a pause the line can be cut at.
- **One word alone gets the accent of the voice's home language**: an English library voice said the German
  "Seins." with a sharp English s, while the same word inside a sentence was German. Speak a short sentence that
  contains the word ("Meins? Nein. Seins.") and cut the word out. The user still heard it: for a film whose lines are
  single words, choose a voice that is native in the language.
- **Whisper cannot check a single word** ("Seins" was heard as "Signs", and a reading without the final s passed).
  Accept one-word lines by ear only; a missing final consonant shows as missing level above 4.5 kHz at the word's end.
- The `mp3_44100_192` output format is refused on the starter plan (HTTP 403): use `mp3_44100_128`.
- A voice from there and a local Qwen voice in the same film: match the level of every line to the line it replaces.
- **Music** (`POST /v1/music`, model `music_v1`, `music_length_ms`, `force_instrumental`): a 14 s title tune from a
  prompt that names the instruments, the turn in the middle and the ending. It came out about 8 dB quieter than
  the speech, and the last second was a silent ring-out - measure before cutting an outro from it. Offer two tunes.
- **Too many requests at once**: five effects sent in parallel got HTTP 429 on one of them. Send two or three at
  a time; `voice.py` waits and retries a 429 by itself (3, 8, 20 s).
- **Shouted set calls** ("Fourteen, take two!" for an outtake clapperboard): `eleven_v3`, "[shouting]" in front,
  one fixed voice for every call, and keep the text to the number and the take - longer calls ran 2-3.8 s and
  made every outtake drag. film-finish `outtake_reel.py` takes the wav as `call`.
- **`eleven_v4`: tags are delivery, not story.** A tag of one to three delivery adjectives ("[dry, patient, weary]",
  "[grave, serious]") is played. A tag that tells a situation ("like saying it for the hundredth time", "as if that
  settles it", "then a pause") made the model speak the line twice or double a word - 6 of 33 lines of one film
  (2026-12). Put the situation into the choice of adjective. After every batch compare each line with its text
  (Whisper); doubled text = simpler tag and a new seed. A one-word line ("Strom.") is cut by Whisper word times.
- Tags in the language of the line worked ("[laut, amtlich] Einsteigen bitte!" with `"language_code": "de"`, one
  line, checked once) - no need to switch to English for the tag.
- **A loudspeaker line is spoken clean** and gets its loudspeaker in the mix (film-finish `film_sound.py`
  `"pa": true`), not from a tag: the same clean file then also serves a close shot.
- **Effects are cut to the picture, not ordered to length.** An "epic" level-up sound came as 4.5 s and was too
  long for a lettering that fades in: keep the attack (0.8 s full), fade it out by 1.5 s. Ask for the character
  ("deep timpani, rising shimmer, brass chord"), then trim. A creature roar measured as a low rumble rather than a
  roar - say so to the user, the measurement cannot tell whether it works.
- **Check every effect with earshot**: studio-core `ear.py match <file> "<what it should be>"` ("does this sound like a bonk?")
  before laying it; re-generate with a plainer description when it fails.
- **Sound effects** (`POST /v1/sound-generation`): one effect per request, described as a sound, not as a scene
  ("a heavy clawed paw slams on a stone floor, one dull thud, short"). Lay it at the frame of the event.
- The key comes from the environment of that one process only - never printed, never written into a project. Only
  the texts and prompts are sent.

## Post-processing and the Whisper check

Each line: `pitch` (factor, tempo kept), `fx` (`screen`, `radio`, `small` or any ffmpeg filter), silence trimmed,
level normalised (-20 dBFS RMS, peak -1 dB), 44.1 kHz mono. Then Whisper (large-v3 on the GPU, small on the CPU)
transcribes it: `score` = text similarity, `words` = the script words with times (also for misheard words).
Qwen, fish and ElevenLabs lines under 0.8 are taken again (up to 2 retakes, best take wins); piper/system lines are only flagged.
Numbers are compared without their spelling (Whisper writes "neunzig Prozent" as "90 %").
Stage directions in brackets are removed before speaking (the engine `fish` keeps the square ones as tags); `project.json "pronounce": {"Tokanami": "Tokka-nahmi"}`
fixes pronunciations without changing the subtitles.

## Project overrides

```json
"voices": {
  "pip":  {"engine": "system", "voice": "Hedda", "pitch": 1.23},
  "oma":  {"engine": "qwen", "design": "An old woman around eighty with a warm, slightly shaky voice ...",
           "sample_text": "Na, mein Junge, hast du schon gegessen?", "fallback": [{"engine": "system", "voice": "Hedda", "pitch": 0.9}]}
}
```
`voice.py list --project .` shows the engine each character gets and whether its reference exists.
