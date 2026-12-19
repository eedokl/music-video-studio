# ACE Music V1 Flash: the fast song model

`ace_flash.py` of this block makes a song or an instrumental on the machine with ACE Music V1 Flash. It is the third
local song model beside MiniMax Music 3 (`music3.md`) and YuE2 (`yue2.md`), and the fast one: 40 seconds of music in
about 20 seconds. Like YuE2 it works in steps that can be taken apart – it writes a **plan** (tempo, key, metre and
its own longer caption, as YAML) and a **score** (ABC), then sings and plays them. Both are text files.

| you want | take |
|---|---|
| many quick sketches of a song idea, a chorus to judge words and tempo, a jingle | ACE Music Flash (`ace_flash.py`) |
| the song that goes into the film, sung complete, mixed sound | MiniMax Music 3 (`music3.py`) |
| lyrics on a given melody, a cover on the original's score | YuE2 (`yue2.py --abc`) |
| quick music without singing | ACE Music Flash with no lyrics (one trial), or YuE2 `--instrumental` |

```
uv run "<plugin>/skills/ai-video/scripts/ace_flash.py" --caption "German indie pop, female vocal, warm, mid tempo, acoustic guitar and soft drums. German-language lyrics." --lyrics lyrics.txt -o songs/idea_s1 --mp3
```

It needs ComfyUI 0.49 or newer (core nodes `AceMusicFlashGenerateABC`, `TextEncodeAceMusicFlash`,
`EmptyAceMusicFlashLatentAudio`; `preflight.py --kinds ace_flash` checks them and the model file).

| | |
|---|---|
| model file | one checkpoint in `checkpoints`: `ace_music_v1_flash_int8_convrot.safetensors` (6.9 GB, from Comfy-Org on Hugging Face; the name is in ComfyUI's template `audio_ace_music_flash`) |
| time | measured on an RTX 5060 Ti 16 GB, ComfyUI 0.49.3: a 40-s piece in 15-25 s when run as one graph; `ace_flash.py` plans first and then sings (two calls), which took 30 s + 22 s on the first run with loading. About 7.5 GB of VRAM |
| length | `--max-seconds` is an upper limit (default 240, the node allows 600); the song can end earlier. **Only 40-s pieces were made so far** – a whole song is untried |
| seeds | another `--seed` is another plan, score and performance; `--variants 3` makes three |
| repeatable | the same caption, lyrics, score, plan and seed gave the same file bit for bit |
| licence | ACE Music v1 Flash Community License: commercial use is free below 500,000 USD yearly revenue; a product that shows the music names "ACE Music" with a link to acemusic.ai; no music-generation service built on it; outputs are not for training other models. Read the licence itself before a release |

## What it did in the first trial (2026-12-19, four pieces of 40 s)

- **Words**: a German verse and chorus were sung complete and correct with both seeds (checked with Whisper
  large-v3). MiniMax Music 3 on the same text was much less clear in that trial. Without the score (`--no-score`)
  one word came out wrong ("Kreise" for "Gleise") – keep the score on when the words matter.
- **Sound**: duller and noisier than Music 3 and too hot. Measured on one piece: -11.7 LUFS against -15.6, noise floor
  -32 dBFS against -38, true peak +0.8 dBTP – **the file clips**. `ace_flash.py` measures the peak, writes it into
  the json and says by how much to turn the file down. An A/B by ear model (earshot) put Music 3 clearly nearer to
  "professionally mixed".
- **Tempo**: the plan chose 167 bpm for "mid tempo". Say the tempo as a number in the caption, or edit the plan.
- **German** is not named on the model card (it says 30 languages); it worked in this one trial.

So far this is one trial with one caption style. Treat the table above as a first reading, not as settled.

## Plan and score by hand

```
uv run ace_flash.py --caption caption.txt --lyrics lyrics.txt --plan-only -o songs/idea
   -> songs/idea.abc, songs/idea.plan.yaml        read them, change tempo, key or notes
uv run ace_flash.py --caption caption.txt --lyrics lyrics.txt --abc songs/idea.abc --plan songs/idea.plan.yaml -o songs/idea_b
```

The plan looks like this (the caption inside it is the model's own, longer wording of yours):

```
bpm: 167
caption: A bright and optimistic indie-pop track driven by a steady acoustic guitar ...
duration: 40
keyscale: G major
timesignature: 4
```

A given score and plan with the same seed reproduce the song exactly; a changed plan or score has not been tried
yet – listen before trusting it.

## Not in the plugin

ComfyUI's development branch has a node that renders ACE Flash's codes through YuE2
(`YuE2EncodeAceMusicFlashAudioCodes`), which is said to give the better sound of YuE2 with ACE's speed in writing.
It is in no released ComfyUI version up to 0.49.3 and was not tested.
