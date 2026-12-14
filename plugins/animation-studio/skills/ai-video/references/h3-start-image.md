# MiniMax H3 PRISM with a start image: a hosted model's sung take, remade locally

`scripts/minimax.py --quality dev` - start image + the take's vocal + the prompt as it was written for the hosted
model. Found 2026-12-11/12 on one finished music video (42 takes, 259 s, two people in most shots, German singing):
every take the cut uses was made again locally from the same three inputs. The user's verdict on the PRISM film, seen
in motion: "many scenes are close to the Wan 3.0 original"; small details are worse here and there, and a few faults
remain that another seed may cure (not tried). **Licence first:** the local H3 weights, PRISM included, are not licensed
in the EU, the UK, the USA and South Korea, outputs included (`models.md`) - a comparison and test engine, not for a
published film there.

So H3 has two local ways in: reference pictures and a written scene (`minimax_ref.py`, `h3-ref2va.md`) and, with this
page, a start image.

## What goes in

| input | what it is | notes |
|---|---|---|
| start image | the start picture the hosted take was made from; if the take does not open on it, the take's own first frame | compare a 64x36 grey copy of the picture with the take's first frame (correlation >= 0.9 = same picture); 15 of 42 takes needed their own first frame |
| vocal | the slice of the isolated vocal that the hosted model got, from the take's first frame on, padded with silence to the clip length | anchored at frame 0 with `MiniMaxH3AddGuide` and never denoised, in both passes |
| silent take | faint pink noise (amplitude 0.0005) instead of a vocal | never digital zero (`spoken-dialogue.md`); lips stayed closed |
| prompt | the hosted model's prompt, word for word, plus " The scene opens exactly on image 1." | only the handles are renamed, see below |

Nothing else: no second reference picture, no negative prompt, no LoRA.

## The model and the two passes

- Model file: `PRISM_DMAD_PDMD_w6a8_g32.safetensors` (role `minimax_h3_prism`), the community few-step build the
  reference-picture profiles use. It is published as a Ref2VA build, but its tensors have the same names and shapes as
  the official start-image model (932 tensors, compared from the file headers), and it loads into the start-image
  workflow: node `MiniMaxH3ImageToVideo` with `first_frame`, then `MiniMaxH3AddGuide` for the vocal.
- No Turbo LoRA, sampler euler, 8 steps at the small size; the video latent enlarged x2 by the H3 latent upscaler
  (`H3LatentUpscaleOwn`, role `h3_latent_upscaler`); 4 refining steps at the final size with the start image and the
  vocal anchored again. Profiles as in `minimax_ref.py`: `dev` 672x384 -> 1344x768 (the one the film was made with),
  `prod` 960x544 -> 1920x1088, `prem` 1024x576 -> 2048x1152 (both untested with a start image).
- Lengths: at least 124 frames, 4n; 192 frames = 8 s is what a long part uses. 24 fps, the clip has no sound.
- Time on a 16 GB card at `dev`: about 87 s GPU per second of video (632 s for 175 frames, 689 s for 192; a 124-frame
  part 358 s). The whole film - 42 takes in 51 parts, 330 s generated - ran 7 h 36 min without one failed take.
- Needed on the machine: the three things the quality profiles of `minimax_ref.py` need (`h3-ref2va.md`);
  `preflight.py minimax_h3_2p` names what is missing.

```
uv run minimax.py start.png vocal_slice.wav prompt.txt -o take.mp4 --quality dev --frames 192 --seed 31
```
night_run.py: kind `minimax_h3` with `"quality": "dev"` in the job's args.

### Spark Attention: the default with a profile (since 0.68.0)

With `--quality` the takes are sampled with Spark Attention (ComfyUI node `BlockSparseAttention`, method `spark-attn`,
20 % of the attention blocks kept, both passes, no dense warm-up). It needs ComfyUI 0.48.2 or newer; on an older server
`minimax.py` says so and renders dense. Measured 2026-12-14 on `dev`, same seed, same prompt, 16 GB card:

| take | dense | Spark 20 % | picture against dense | sound match |
|---|---|---|---|---|
| 124 frames (5.2 s) | 361 s | 213 s | 36.2 dB - the same take | r 0.98 / 0.98 |
| 362 frames (15.1 s), one piece | 2007 s | 568 s | 27.4 dB - same action, gestures and timing differ | r 0.98 / 0.98 |

- The gain grows with the length, and so does the distance from the dense take: a long Spark take is its own take,
  as if from another seed. The user saw both pairs side by side in motion and accepted Spark as the default
  (2026-12-14). To rebuild one particular dense take exactly, render dense.
- A 15 s sung line fits a 16 GB card in one piece (RAM peak about 36 GB) and stays silent where the vocal pauses.
  The context windows of ComfyUI (`MiniMaxH3ContextWindows`) are not needed for it and were worse: the model wrote
  its own sound into the pauses (sound match r 0.41 / 0.58).
- 10 % instead of 20 %: 204 s instead of 213 s at 124 frames, 34.5 dB - not worth it. Densities above 20 % and a
  dense warm-up are not measured (`start_percent` 0.25 gave the bit-identical take at 124 frames).
- Density: `--spark PCT`, in a night_run job `"spark": 30`, for the machine config key `h3_spark`. Dense as before:
  `--no-spark`, `"spark": 0`, or `h3_spark` = `off`. The take's json records `spark`.
- `minimax_ref.py` (reference pictures) has the same default and the same switches since 0.68.1 - built in, but
  no take with reference pictures has been measured with Spark yet. The one-pass builds are dense unless `--spark`
  is given (not measured here; the Spark paper reports about 2x with the 8-step LoRA).

### Native latent upscaler and Sol-H3 VAE (since 0.69.0, both with a fallback)

- **Latent upscaler:** between the two passes the latent is enlarged by ComfyUI's own nodes
  (`LatentUpscaleModelLoader` + `MiniMaxH3LatentUpscaleWithModel`, 3D model, role `h3_latent_upscaler_native`) when
  the running server has both nodes and the model file; otherwise by the plugin's node `H3LatentUpscaleOwn` as
  before, with a line that says why. Measured equal (39.3 dB, 353 s against 361 s) - the gain is one custom node
  less to keep alive, not speed or quality. `--upscaler auto|native|own`, config `h3_upscaler`, night_run
  `"upscaler"`.
- **Sol-H3 video VAE** (role `minimax_h3_sol_vae`): decodes the finished take when ComfyUI has the file - 124
  frames at 1344x768 in about 19 s instead of 31 s, 39.8 dB against the standard VAE, mouths and teeth alike in
  crops (stills only). The start image / reference pictures are still encoded with the standard VAE; only the last
  decode changes. Without the file the standard VAE decodes as before. `--vae auto|sol|std`, config `h3_vae`,
  night_run `"vae"`.
- The take's json records `upscaler` and `vae`. Both hold for `minimax_ref.py` too.

### Tried and not taken (2026-12-14, ComfyUI 0.48.2, `dev`, 124 frames)

- **TriPRISM-TurboFusion** (another few-step build, with `MiniMaxH3SigmaShift` 12 / 3): works - sound match r 0.99,
  mouth curve r 0.98 against PRISM, face and start image hold - but no gain: 369 s against 361 s, skin softer and
  freckles paler. PRISM stays.
- **2D latent upscaler model**: fails in the loader of ComfyUI 0.48.2 - not testable.
- **Context windows** (`MiniMaxH3ContextWindows`) for long lines: see above - not needed, and worse.

## How to prompt

Write the take as for a hosted lip-sync model (`sung-takes.md`, prompt-factory): the prompts were not rewritten
for H3, and that is the finding. Two shapes were in the film and both were played:

1. **Script prompt in titled sections** - Audio Policy, Generation Goal, Reference Asset Roles, Subject, Performance
   Timeline, Camera, Core Requirements. The timeline in seconds carries it:
   `0-0.5s: lips closed; she sits on the edge of the console ...` /
   `0.5-4.3s: she sings "<line>", her lips forming each word exactly when it sounds in audio 1; she pushes herself off
   the console, stands up and takes two slow steps towards the camera ...` /
   `4.3-5.9s: she sings "<line>" ...; she stops and glances back at his small oscilloscope ...`.
   The pilot take played all four beats in this order, glance back included.
2. **One paragraph** - "Image 1 shows the first frame. The woman performs in perfect lip sync with the given audio
   track while maintaining the exact appearance of both people from image 1 ... She sings in German: "<line>" ...
   Camera on a tripod, framing of image 1, no camera movement. ... Beats: <action>; <action>; <action>. She is the only
   singer; his lips stay closed. One continuous shot, no cuts."

What the prompt must say, because the plugin adds only the opening sentence when a profile is used:
- who sings, in which language, and the sung words in quotes;
- that the other person never sings and keeps the lips closed;
- the camera (tripod and framing of image 1, or the one move);
- that everything stays as in image 1: faces, hair, clothes, room; the figure's marks named once more in words
  (hair, streak, clip and on which side of the picture);
- "one continuous shot, no cuts".

Handles: `@Image1` -> `image 1`, `@Audio1` -> `audio 1`; a hosted work-around such as "the audio track of video 1
(a black video that only carries her vocals ...)" -> `the given audio track`. A sentence about an `image 2` that is
not given did no visible harm in the film, but leave it out.

## Takes longer than 8 s

Made in parts of 8 s every 7.5 s: part k gets the vocal from 7.5 k s on, and its start image is the frame at 7.5 s
(frame 180) of the part before - the model's own picture, so the cut between parts is seamless in place and pose.
Limit: every part got the whole prompt, so a later part plays the written action again from its beginning (he puts
the phone into the box a second time). Where the cut shows more than a second of a later part, write that part its
own prompt with only the beats that are left (not tried). Never use the last 0.4 s of a part.

## The sound the model writes - a lip check for every take

H3 makes picture and sound together, and its mouths follow ITS sound. Some takes of every run do not fit the song;
this is the cheapest way to find them. `minimax.py` decodes the audio half of the sampled
latent (`LTXVSeparateAVLatent` -> `VAEDecodeAudio` with the H3 audio VAE) into `<out>_model.flac` for every local take (switch off with `--no-sound`) and writes `sound_match`
into the take's json: the correlation of the two loudness envelopes at lag 0 (`r`), the best one within +-0.6 s and
its lag. A take under 0.5 is printed as a warning. Measured
2026-12-12 on one take (two sung lines, 7.3 s, seed 31; word times from Whisper small, loudness envelope in 10 ms
steps against the given vocal):

| what the model got | its sound | envelope r | word times against the given vocal |
|---|---|---|---|
| vocal anchored, clip as long as the lines (175 frames), two passes | the given vocal, passed through the audio VAE | 0.91 (best lag -10 ms) | within 0.06 s, one word 0.3 s off where Whisper heard another word |
| the same, first pass only | the same | 0.89 | the same |
| vocal anchored, clip of 124 frames = 5.2 s for lines that need 5.9 s | the model sang the lines ITSELF, squeezed into the clip | 0.16 | up to 1.1 s early ("zögern" at 0.84 s instead of 1.94 s) |
| no vocal at all (no `MiniMaxH3AddGuide`) | its own voice singing the quoted lines after the prompt's timeline | 0.23 | 0.5-0.9 s off |

What follows:
- With the vocal anchored and room for the whole line the model keeps the vocal; the lips then belong to the song.
- **A clip shorter than the sung line makes the model re-sing it faster, and the mouths follow that** - such a take
  cannot be lip-synced by sliding. Make the clip at least as long as the last sung word plus 0.5 s, or cut the quoted
  line in the prompt to what the clip holds.
- The model's sound is a check that needs no eyes: envelope r of `<out>_model.flac` against the given slice around
  0.9 = the take sang the song; around 0.2 = it sang something of its own, make it again. One take measured - a
  threshold in between is not known.
- Without a vocal the model's own singing is not the song (other voice, other timing): no use for a music video, but
  it is how a spoken or sung shot without any audio file would get sound and matching lips.
- The same seed gives the same picture again (the take made a second time was identical frame by frame, PSNR
  infinite), so the sound of a finished take can be fetched later by rendering it again.
- The first pass alone already tells (r 0.89 against 0.91 after both passes, at a fifth of the time): a batch can be
  checked small before the full takes are made.

The whole film measured the same day (33 sung takes, 40 parts, first pass only, same inputs and seed as the film):
18 parts at 0.74-0.99, 4 at 0.54-0.65, 18 under 0.45 - so nearly half the parts did not keep the vocal, although the
film looks close to its hosted original. Not yet compared with the picture take by take; read it like this:
- Four of the low parts are tails of long takes with 1-2 s of singing in a 5 s clip: too little to measure.
- Four low takes rise to 0.45-0.6 when the sound is slid by about half a second (`best_r` far above `r`, `lag_ms`
  near +-500): the line is sung, but late or early. Same remedy as a wrong take: another seed.
- The rest sit under 0.3 at every lag: the model sang on its own. Make these again with other seeds and keep the
  seed with the highest r.

## Against the other local models, same inputs, same film

| | picture | action | figures and place |
|---|---|---|---|
| H3 official start-image model + Turbo LoRA, 1024x576 (~42 s per second) | softer | plays the timeline | hold in most takes; a two-part roof scene drifted in part 2 (dark sky, cartoon-like roofs) |
| LTX-2.5, 1280x704 (~40 s per second) | soft faces | walks and sings, but drops beats (no glance back, an ending not played) | hair streak and clip faint or gone in several takes; the camera pushes in and a second face changes; one part lost both figures |
| **H3 PRISM, two passes, 1344x768 (~87 s per second)** | clearly sharper | plays the timeline | hold almost throughout, the roof scene too |

Judged on frame strips and contact sheets, and the PRISM film by the user in motion with the song. No mouth
measurement was run on these takes.

## What goes wrong

- The mouth opens very wide on stressed syllables in close shots, as H3 does.
- Fine details are weaker than the hosted take's (small props, hands, a display's content).
- One ending drew things the start image does not have: a tripod at the roof edge and a stranger in a doorway. One
  seed per take was made; a second seed is the first thing to try.
- A later part repeats the action (above).
- Right after a long H3 session a first LTX-2.5 clip hung in ComfyUI for 40 minutes at full GPU load; after stopping
  and starting ComfyUI it rendered in 5 minutes. In a run that changes from H3 to another model, restart ComfyUI
  between the models and after any failed take.
