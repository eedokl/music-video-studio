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
| vocal | the slice of the isolated vocal that the hosted model got, from the take's first frame on, padded with silence to the clip length | laid into the conditioning from frame 0 with `MiniMaxH3AddGuide` in both passes - a soft guide, the sound is still sampled; `--lock` (below) fixes it in the audio latent when a take leaves the vocal |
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

### ForecastCache: a switch, off by default (ComfyUI 0.50.0 or newer)

`--forecast [THRESHOLD]` puts ComfyUI's experimental node `ForecastCache` behind Spark: a model call whose predicted
change stays below the threshold is not computed but forecast from the last computed ones (at most two in a row; the
first 15 % and the last 10 % of the steps are always computed). A bare `--forecast` is 0.2, the node's default.
Measured 2026-12-30 on ComfyUI 0.50.0, `dev`, Spark 20 %, one seed, one run each:

| take | without | 0.1 | 0.2 | 0.35 |
|---|---|---|---|---|
| start image, vocal locked, 124 frames | 186 s | nothing forecast, same file | 152 s (-18 %), SSIM 0.96 | 148 s (-21 %), SSIM 0.95 |
| start image, vocal locked, 192 frames | 225 s | | | 196 s (-13 %), SSIM 0.92 |
| reference mode, context chain, 156 frames | 303 s | | nothing forecast, same file | 290 s (-4 %) |

- Mouth against the vocal stayed the same (r 0.79 without, 0.80 at 0.2, 0.75 at 0.35); faces and hands were clean
  in the crops. A take that sang its own sound without the lock still did (r 0.57 -> 0.51).
- **The time is saved almost only when a step of the second, large pass is forecast** (1 of 4 in the takes above,
  none in the chain take). So the gain differs from take to take and can be nothing.
- The take is another take than the one without (like a neighbouring seed): decide per film, not in the middle of one.
- Not tried: a dance, other seeds, `prod` / `prem`, the one-pass builds. A server without the node renders without
  it and says so. The take's json records `forecast`. Not in night_run jobs and not in `h3_chain.py` yet.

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

## Shot size and faces on `dev` - a recommendation, not a rule

At `dev` (1344x768) a sung face comes out clean when it is about 90 px wide or more; far faces come out soft, and a
take may invent foam, strands or make-up. Measured 2026-12-20/24 on three films with the same model and settings:

| film | shots mostly | face in the start image | raw take |
|---|---|---|---|
| "Drück auf Start" | medium shots | 90-120 px | clean, face pass on few takes |
| "Schrei den Regen an", "Nachtschicht im Spiegel" | medium wide / wide | 33-60 px | soft, face pass on almost every take |

So for sung takes on `dev` a medium shot or closer (face about 1/12 of the picture width, ~110 px at 1344) is the
safe choice. It is only a recommendation: a wide shot is fine when the story wants it, with the face pass planned
(`face_pass.py fix`, ~3-4 min GPU per take) or a higher profile (`prod`, `prem`). Before the take:

```
uv run face_pass.py still start_1344.png [...]     # face widths at take size; "small" = plan the pass or go closer
```

**Recurring characters: reference mode.** A start image alone does not hold a face through a take: in "Nachtschicht
im Spiegel" the takes from start images alone measured 0.0-0.38 against Claudia's reference (a stranger), even
at 110-190 px. Rendered again with `minimax_ref.py` (ref 1 = the start image at 1344, ref 2 = the character's
close face) they measured up to 0.43, and in "Schrei den Regen an" a wide shot went from 0.16 to 0.45. For a character
who comes back across a film, use the reference mode (`h3-ref2va.md`) and measure with `face_id.py`.

**Small face in the start image: go to reference mode straight away.** In a film with real people (52 shots, 2026-12)
two sung shots had faces of 44 and 48 px at 1344 in the start image. The camera came closer during the take, and both
start-image takes showed a stranger (at most 0.33 and 0.29 against the figure's reference). The same shots with
`minimax_ref.py` (ref 1 = the start image, then close pictures of the face) reached 0.65 and 0.79 once the face was
near; while it is tiny it stays vague in both modes. A second seed in start-image mode is not worth the time there.

**The face pass needs to know whose face.** With several people in the picture it used to take the face nearest the
middle; in "Nachtschicht im Spiegel" about 10 of 33 takes got the pass on an extra or a colleague. `face_pass.py fix`
now runs a lead check first (`face_pass.py who` runs it alone over a batch, CPU): the tracked face is compared with
the lead's reference (`--ref`, clip json `lead_ref`, or Subject 1 of a reference-mode take). A better match in the
first frame is tracked instead, and a wrong face stops the pass before any GPU time is spent.
It also stopped a shot in which the lead spins at the start and a second woman stands beside her ("Drop by Drop", 2026-12-29): while
the lead's face was turned away, the tracker had taken the other one. Cure: begin the pass after the spin, at the first frame in which
the lead faces the camera again; the blurred frames before it do not need it.

## How to prompt

**Since 2026-12-13: write the take in MiniMax's own start-image format.** The prose shapes below still play the
action, but in the film nearly half the parts did not keep the vocal; the format did, on every take tried.

```
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] Live-action, cinematic, 35 mm film look with fine grain. The woman and
the man shown in <Picture 1> remain in the sunlit corridor at the old stone fountain, preserving their faces, hair,
clothing, positions and the corridor layout; she has <her marks in words>. The camera pushes in with small amplitude
at slow speed toward his hand and her face. He kneels at the fountain ... Looking at his hand, the woman with a soft
voice (S1) sings: <d>[German] Rinnende Zeit.</d> She closes her lips and both watch the water run away. The man
never sings; his lips remain completely closed.

overall_soundscape: Silence apart from her singing; no ambient sound, no footsteps, no other voices.

non_diegetic_music: N/A
```

- First line + blank line, then the three fields; the action in playing order without times; the camera as type +
  amplitude + speed inside a sentence; who sings as `(S1) sings: <d>[Language] words.</d>`, delivery outside the tag;
  double quotes only for writing that is visible in the picture. Source: docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md
  in MiniMaxAI/MiniMax-H3 (camera word list, voice-over, `<scenetrans>`, `<cutoff>` there). Several shots with a cut inside one take: `h3-multishot.md`.
- `minimax.py` sends such a prompt as written (no " The scene opens exactly on image 1." added).
- **Only the words the clip holds.** A take cut from a longer hosted take must not quote the whole take's lines.
- **A mood word on the voice plays on the whole face.** "with a pleading voice" gave a face close to crying on a
  long held word, "beams ... nods eagerly" a grin through the whole line (2026-12-15, two takes). Describe the voice
  with neutral words ("calm, coaxing") and write the face out: "Her face is earnest and her lips are closed ...
  opening her mouth wide on every word and closing her lips between the phrases ... only then smiles with a closed
  mouth" removed the grin. Not always enough: with "pleading" removed and "her face stays composed, she never
  cries" added, one take was still anguished for a second on the held word - the earlier prose take was kept.
- **A silent person in a group needs more than the closing sentence.** In a shot of four singing women and one man,
  "The man never sings; his lips remain completely closed" at the end did not hold - his mouth was open at 2 s and
  3 s. What held: name him as silent before the singing starts ("The man is a silent listener for the whole video:
  his lips stay pressed together in a closed-mouth smile and he only nods"), limit the singers ("only the four women
  together in one bright female voice (S1) sing: ..."), and give him an action with "his mouth shut".
- **Several people singing one line are one voice:** "the four women together in one bright female voice (S1)
  sing: `<d>`...`</d>`" - sound match r 0.99, all four mouths move (one take, frame strip).

Measured (three takes of the film that had lost the vocal; same start image, vocal slice, seed 31; first pass only,
envelope r of the model's sound against the given vocal; pilot in `scenes/signal_fading/lokal/h3_format_pilot`,
machine-local):

| prompt | take 1 (two words, 4.3 s) | take 2 (two words, 4.6 s) | take 3 (two lines, 6.2 s) |
|---|---|---|---|
| the film's prose prompt | 0.17 | 0.12 | -0.04 |
| prose, sung words in `<d>` instead of quotes | 0.35 | 0.34 | -0.03 |
| prose + the two sound fields at the end | 0.34 | 0.35 | - |
| prose, timeline without its times | 0.14 | 0.16 | - |
| prose, quoted words cut to what the clip holds | - | - | 0.93 |
| **MiniMax's format** (only the words in the clip) | **0.76** | **0.99** | **0.96** |

- Take 3's prompt quoted four lines, its clip held two: Whisper on the model's sound heard all four, squeezed into
  6.5 s. Cutting the quote cured it without any other change.
- Takes 1 and 2 quoted exactly what the clip holds and still sang it at their own time (0.5 s early / 0.6 s late).
  No single piece of the format cured that (`<d>` alone, the sound fields alone, no times: all 0.14-0.35, and a
  changed word or two moves r by that much anyway) - the whole format did. Which part carries it is open; the prose
  prompts also tell the model to "copy audio 1" in an Audio Policy section, which the format does not have.
- One take made in full in the format (both passes, 364 s): r 0.98, figures, place and push-in as in the film's
  take, the mouth moves during the line (0-2.3 s) and is closed after it; in the film's take it was still wide open
  at 2.5 s. One take seen as a frame strip.
- A second take in full (two lines, 158 frames, 518 s): r 0.95, Whisper hears the two lines at the vocal's times.
  Figures hold and no stranger walks in (the film's take had one). Against the format: around 4 s the framing
  shifts and brightens for a moment although the prompt says "holds a static shot", and her palm lands on the map
  left of Europe. Judged on frame strips; the user saw it in motion with the vocal: "lips look right", and the
  flashing light is in the room instead of on the map (the prompt said the light flickers "over both of them").
- Three more takes in full the same day, each seen by the user in motion with the vocal ("lips look right" every
  time): two words after 2.5 s of closed lips (r 0.69, the film's take 0.17); one line over 8 s with the next line
  cut by the end of the clip (0.97 against 0.02); two phrases while she swings round and the camera arcs (0.94
  against 0.15). A line the clip cuts off is written `<d>[German] jetzt halten wir nicht<cutoff></d> as the video
  ends` - the model sang it up to the cut. "Holds a static shot" held for 8 s where the prose prompt's tripod
  sentence had pushed in to a close-up. Do not let the singer turn away during a phrase: "swings round and points
  back at the map" hid her mouth for half a second.
- Whisper on `<out>_model.flac` shows what went wrong when r is low: other words (too many quoted) or the right
  words at another time.

### A whole film in the format (2026-12-15)

A second film written in the format from the start: 32 takes, 187 s, up to five people in a shot, English singing,
candle-lit rooms; `dev`, Spark 20 %, native upscaler, Sol VAE, ComfyUI 0.48.2, one seed (31) for every take.

- **Every sung take kept the vocal at the first seed:** 20 sung takes, sound match r 0.86-1.0, lag at most 10 ms,
  no take made again for its sound. The user saw the cut film in motion with the song and accepted it.
- **Time:** takes of 5-8 s (124-192 frames) took 185-280 s each; 30 takes ran in 1 h 54 min in one night without a
  failure.
- **`mouth.py follows` gives false alarms here.** One close single take read r 0.16-0.30 with three seeds and two
  wordings (lag jumping between -0.33 s and +0.5 s) while its sound match was 0.99 and the lips looked right in
  motion. Three group takes (four or five faces) were not measurable at all. The limit used for the others (r >=
  0.25 within 0.45 s) was chosen by hand, not calibrated: a weak mouth value is a reason to look at the take, not
  to throw it away.
- **`take_motion.py` reads dark close shots as STILL:** 18 of 30 takes, although the frame strips show the written
  action (hands, leaning in, turning). In low-key light judge movement on the strip.

The prose shapes, as the film was made (2026-12-11/12):

Write the take as for a hosted lip-sync model (`sung-takes.md`, prompt-factory): the prompts were not rewritten
for H3, and the action was played. Two shapes were in the film:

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

## A fixed end image (`--end-image`, since 0.97.0)

`minimax.py start.png vocal.wav prompt.txt -o take.mp4 --end-image end.png --quality dev` fixes the last frame as well
(the node's `last_frame`, both passes). Measured on one film of 52 shots (2026-12), about 20 of them made this way at
124 frames: the camera and the light stayed where they belonged, and things that open, light up in rows, tear or form a
shape arrived where they should. Without an end image H3 overexposed such shots or drove the camera into the face.
About 15 % more time (210 instead of 182 s per take).

| Shot | End image |
|---|---|
| stands still, a close shot whose camera drifts away | the start image itself |
| rows of light, an opening box, a paper that tears, smoke that forms a sign | the finished state, made as an edit of the start image or of a reference frame |
| a figure that begins in profile and turns to the front | the front view with the right face - otherwise H3 invents it |
| a camera that swings round a vehicle | the last view; "one single slow even arc, always at the same distance, the whole sleigh visible in every frame" |

- **Making it:** same size and framing as the start image, the face from a close-up. When much changes between start and
  end, do not give the start image to the image model as a reference: it pulls the first state back in.
- **Let the end state arrive before the cut**, then close with "from then on the picture is already exactly the last frame".
- **H3 spreads one movement over the whole take.** A door or an orbit then runs too slowly, however the times are written.
  Render it silent and play it faster with `step_check.py --speed 1.2..2.5`, never slower; a sung take is never retimed.
- **A light at an exact moment, or one that goes out again, does not come from H3** - it comes late (1 s measured) or
  stays on. Render without it and draw it: film-finish `light_points.py` (lamps, glints), `light_sweep.py` (bands),
  `sparkle_swarm.py` (star dust), `screen_wall.py` (screens).
- **What stays off is not named at all**, not even in the costume text: "the fairy lights stay off" switched them on.
  "Glow" paints thick strokes of light; "nothing lights up" with a plain description of the change held.
- **A tiny singing figure in a wide shot:** vocal and face description pull H3 into a portrait, even with an end image.
  Silent track, and only "the one tiny figure in the long red dress ... stays tiny and far away for the whole shot".
- **A distorted mouth** in a shot where nobody has to sing: silent track and "her lips stay closed". A smile after the
  last word needs the vocal muted from the end of that word, or the mouth already forms the next line.
- A continued take: `h3-context-chain.md`, "A fixed end image on a link".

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

Followed up 2026-12-14 (ComfyUI 0.48.2) on the twelve weak takes:
- **Other seeds, checked small first.** Four more seeds per take, first pass only (about 1 min per part): six takes
  rose from 0.15-0.42 to 0.61-0.98 and kept that in the full take (0.60-0.98). Seeds rescue a take whose prompt is
  right; they do nothing for a take whose prompt is wrong (five seeds, all under 0.3).
- **Quote only what sounds in the clip.** One take quoted four lines while its 6 s clip held two: at most 0.24 with
  every seed, 0.90 at once with a timeline prompt that names only the two lines that sound. The same holds for the
  parts of a long take: each part needs its OWN prompt with the words of its own 8 s (word times from Whisper on the
  part's vocal slice), not the take's whole text. With that, second parts went from about 0 to 0.8-0.9.
- Not solved: two first parts of long takes stayed at 0.2-0.5 with timeline prompt and four seeds, and a short line
  (1.5 s in a 5 s clip) sat 0.6 s late with every seed. Cause unknown.
- The small check predicts the full take only roughly: one part measured 0.53 small and 0.17 full with the same seed;
  the others were within 0.1. And a later part depends on the frame it starts from - a new first part can make a
  good second part worse (0.92 -> 0.57). Measure the full take again before it replaces an old one.
- The same seed gives the same picture only within one ComfyUI version.

## The model sings in the silence - the vocal lock (`--lock auto|on|off`)

The audio keyframe guide (`MiniMaxH3AddGuide`) is a soft guide: the model still writes the whole sound and may leave
the vocal. It does so where the clip is silent for long - before a late entry, after a short line: the mouth opens
1 s early, sings a syllable of the next line, or repeats the line. Wording ("nobody sings where audio 1 is silent"),
other seeds and a pink-noise floor under the vocal did not cure it (7 takes of one film).

What cured it: write the given vocal into the audio half of the AV latent and give that half a noise mask of 0, so
the sampler only makes the picture. The H3 latent is a `NestedTensor((video, audio))` and `comfy/samplers.py` takes
a nested `noise_mask`; the plugin's node `H3AudioLockOwn` does it (`assets/comfy_nodes/h3_audio_lock_own.py` - copy
it into ComfyUI's `custom_nodes/` and restart once). It sits in front of BOTH samplers; the guide stays.

**The default is NOT to lock.** Two whole films kept the vocal without it when every take was rendered for its
place with its own prompt (sound match 0.89-1.0 on all 26 measured takes of one of them), a locked take cannot be
judged by its sound any more, and one locked take was worse than its unlocked one. So `minimax.py --quality ...`
runs `--lock auto` (config `h3_lock`, night_run arg `"lock"`):

1. the take is rendered without the lock;
2. if its sound leaves the vocal - `sound_match` r < 0.7, or 0.3 s and more of sound where the vocal is silent
   (`sound_extra` in the json) - it is kept as `<out>_unlocked.mp4/.json/_model.flac` and rendered again locked
   as `<out>.mp4` (json: `audio_lock`, `lock_reason`, `unlocked`). Such a take costs twice the time, the others
   nothing;
3. you compare the two by the mouth (`mouth.py curve` against the vocal, and the strip) and keep the better.

`--lock on` locks at once (a take you already know: a long silence before or after its line), `--lock off` never
locks. Without `--quality` the default is off (the lock was only measured on the two-pass PRISM build). A server
without the node renders unlocked and says so; `--lock on` stops there. `minimax_ref.py` has the same
lock as `--lock on|auto|off`, off by default (`h3-ref2va.md`); its `--audio-mode guide`, called `lock` until 0.72, is
the soft guide.

- One take, same seed and prompt, entry at 2.9 s: without the lock the mouth opens at 2.0 s, with it the mouth is
  shut until the entry. Mouth openness against the vocal's loudness (mouth.py `mouth_curve`), 14 parts of 13 takes
  with the lock against the same takes without: r 0.13 -> 0.67, 0.25 -> 0.80, 0.49 -> 0.68, 0.56 -> 0.68,
  0.39 -> 0.48 (twice), 0.52 -> 0.69; four takes stayed within 0.05; ONE got worse (0.44 -> 0.10) and kept its old
  version. Mean mouth openness in the silences fell to 0.00-0.08 in ten of eleven takes with a silence.
- With the lock the saved model sound IS the given vocal: `sound_match` reads 0.96-1.0 for every take and says
  nothing any more. Judge such takes by the mouth (`mouth_curve` against the vocal, and the strip).
- The lock itself costs no time (124 frames with Spark: 228 s).
- Measuring the mouth fails where the faces are small (wide shot: a face found in 16-42 % of the frames), and with
  two faces `mouth_curve(faces=2)` may follow the one that does not sing - crop to the singer first.

Two rules that came out of the same film:

- **Place a remade take by its vocal, not by the old film's cut list.** A cut list that rescued hosted takes shifts
  and splits them by hand (up to 1.5 s); a take that holds the vocal must sit where its vocal sits in the song.
  Find that position by cross-correlating the take's vocal with the lead-vocal stem, and lay the take as ONE run.
- **Render what the film shows, in one piece.** If the film uses a take from 0.5 s to 8.1 s, render one clip from
  0.5 s (192 frames) instead of part 0 plus a 15-frame tail from a second part; a tail part has almost no vocal
  and sings on its own.

## Against the other local models, same inputs, same film

| | picture | action | figures and place |
|---|---|---|---|
| H3 official start-image model + Turbo LoRA, 1024x576 (~42 s per second) | softer | plays the timeline | hold in most takes; a two-part roof scene drifted in part 2 (dark sky, cartoon-like roofs) |
| LTX-2.5, 1280x704 (~40 s per second) | soft faces | walks and sings, but drops beats (no glance back, an ending not played) | hair streak and clip faint or gone in several takes; the camera pushes in and a second face changes; one part lost both figures |
| **H3 PRISM, two passes, 1344x768 (~87 s per second)** | clearly sharper | plays the timeline | hold almost throughout, the roof scene too |

Judged on frame strips and contact sheets, and the PRISM film by the user in motion with the song. No mouth
measurement was run on these takes.

## What goes wrong

- **A head turned into profile gets an invented nose.** Real people whose references show only the front and
  three-quarter view came out with a nose far too big as soon as the head turned (two shots of one film, 2026-12;
  start-image and reference mode). "Only her eyes glance to the side" made the whole head turn. The take that held had
  no side glance in its text at all and said that the face stays frontal and the nose points straight at the camera;
  its seed was new as well, so how much the sentence alone does is not known. If the story needs the turn, give the
  real profile as a reference and look at that second enlarged. A quick look down is less risky than a turn.
- **Five sample pictures miss a turn of half a second.** The face measurement on five frames looked fine and the take was
  passed on with the big nose in it. Check every take that shows a face with
  `take_check.py <take> --head --strip <folder> --from <s> --to <s>` over the part the cut uses: 16 pictures and the
  turn of the head 8 times per second.
- **What the start image does not show is invented.** A figure in long gloves reached into the picture with a hand that
  was outside the start image - it came bare. Everything that enters later (hand, sleeve, glove, shoes, a second
  person's face) needs its own sentence: what it wears, or that the person stays seen from behind.
- **Levelling the brightness of a take can break it.** H3 takes often begin with a jump in brightness, and a curve that
  pulls the first second to the rest repairs that. Used on every take of a film it spoiled five of them: a burnt-out
  face, reddish skin, a black dog turned violet. Compare raw and levelled side by side for every take, keep the raw one
  when in doubt, and leave it off where the light is meant to change (a lamp comes on, someone steps into the light).
- The mouth opens very wide on stressed syllables in close shots, as H3 does.
- Fine details are weaker than the hosted take's (small props, hands, a display's content).
- One ending drew things the start image does not have: a tripod at the roof edge and a stranger in a doorway. One
  seed per take was made; a second seed is the first thing to try.
- **A camera that moves sideways invents the walls it uncovers.** In one living room three takes with an arc or a
  swing drew things on walls the start image did not show: a framed group photo, and twice several picture frames
  (2026-12, "Advent bei uns zu Haus"). Writing "the walls stay bare, no pictures or frames appear" did not help - a
  take with that sentence still had small frames. What held (one take, second seed): the camera "pushes in with
  small amplitude at slow speed and stays facing the balcony door and the tree. The room stays exactly as in
  <Picture 1>." Rules `h3-arc-shows-new-walls` and `negated-wall-pictures` of the prompt factory.
- **A move through the room changes the room.** A 9 s flight from outside over a balcony into the living room
  (start image only) arrived in another room. Such a move needs both ends: Seedance 2.5 with `--start-image`,
  `--end-image` and the empty room as a reference (480p, 9 s, 27 credits) held the room; make the end image with the
  start image as a reference, or it looks the wrong way. Check its steps with `step_check.py` before the cut.
- **Body words are played literally.** "his ears lifting" made a dog with drop ears raise them; the figure
  description now says what the ears can never do, and the take says "his hanging ears swinging with the movement"
  (rule `ears-move`). The same start image gave a small short-haired dog on a table until the image prompt said how
  big he is and where he stands.
- **Reference mode rebuilds a dark place.** With a dark or narrow background in the start image, reference mode kept the
  face slightly better but invented another concert hall (6 of 42 shots, 2026-12). Start-image mode held hall, light and
  microphone, and the lips followed as well. Dark set: start-image mode; reference mode where the face matters more.
- **A microphone that is not in the prompt disappears** (two takes). If the start image shows one and it should stay,
  name it and its place in the take prompt.
- **The point of a silent take often comes only after second 4.** Render silent takes about 2 s longer than their place
  and move the window in the edit. Sung takes are never moved.
- **Several different animals in the foreground merge** into mixed creatures (rabbit ears plus a beak). Name few animals,
  each with its own place, and check a strip.
- **Cartoon figures, a robot and a hamster can sing in start-image mode** (47-shot animated film, 2026-12). `mouth.py`
  finds no face on them: judge the lips on a strip with a frame every 0.2 s against the words, and say that it was by eye.
- A later part repeats the action (above).
- Small bright coloured things bleach during the take: an orange hair clip turned white from about 3 s on, a mug
  likewise (2026-12-15). Cut before it, or keep such a detail out of the light.
- A face can distort for a second or two in the middle of a take (one take, 2-3.5 s) and recover; a strip of first
  and last frame does not show it - look at every second.
- Right after a long H3 session a first LTX-2.5 clip hung in ComfyUI for 40 minutes at full GPU load; after stopping
  and starting ComfyUI it rendered in 5 minutes. In a run that changes from H3 to another model, restart ComfyUI
  between the models and after any failed take.
