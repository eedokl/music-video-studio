# MiniMax H3 reference-to-video: several copies of one figure, sung to the real vocal

`scripts/minimax_ref.py` - a shot from a written description and reference pictures, without a start image.
Studied 2026-11-29 on a published music video made this way (50 shots of 3-12 s, one desktop GPU) and repeated
locally on one sung line. **Licence first:** the local H3 weights are not licensed in the EU, the UK, the USA and
South Korea, outputs included (`models.md`). Use it to learn and compare; LTX stays the engine of a published film.

## What the method is

1. Song first: isolated vocal, word times (`song-analysis`), one shot per lyric line.
2. Per look ONE reference picture of the figure (knees up, neutral, plain background - `qwen_edit.py`, ~35 s each).
3. Per shot a prompt + the reference pictures it needs + its slice of the vocal. Nothing starts from a first frame, so
   every shot is a new set-up of the same described room.
4. Shots between the lines are generated with a silent track, so nobody mouths the song.
5. Cut frame-exact to the lines, lyric text drawn in code (`film-finish/code_cut.py`), upscale last.

## The three kinds of shot that carry such a film

| shot | references | audio mode | measured here (124 frames, 1024x576, 20 steps) |
|---|---|---|---|
| solo close-up, frontal, static camera | face picture + streak close-up | `ref` or `guide` | 580-620 s; figure, clip, one headset on the correct cheek hold |
| row of four copies in four outfits, hips up | four look pictures, `<Subject 1..4>` | `ref` or `guide` | 735 s; all four mouths move together on the vocal, outfits exact; small canon details slip (see below) |
| silent b-roll (walks, handles a prop) | one look picture + close-up | `silence` | 590 s; lips stay closed, the described action is played in order |

A wall of sixteen is four four-figure shots as a 2x2 split in the edit, not one generation.

## Quality profiles (`--quality`)

Resolution is set by the size the shot is GENERATED at, not by an upscaler afterwards. Measured 2026-11-29 on one
shot (four figures in a row, 5.2 s, seed 31, 16 GB card; every variant fitted, ComfyUI pages the model). The profiles
use the community few-step build PRISM DMAD PDMD (8 steps, euler) and two passes: small first pass -> video latent
enlarged x2 by the community H3 latent upscaler -> 4 refining steps at the final size, audio latent passed through.

| profile | sizes | time for 5.2 s | small faces at 1080p | use |
|---|---|---|---|---|
| `dev` | 672x384 -> 1344x768 | ~7 min | clearly better than one pass at 1024x576, eyes still soft | try ideas, check movement and lips |
| `prod` | 960x544 -> 1920x1088, scheduler beta57, pass 2 denoise 0.4 | ~21 min | crisp: eyes, freckles, small props hold | production default |
| `prod-h` | as `prod`, scheduler simple, denoise 0.5 | ~21 min | as crisp, skin a little harder | flavour of prod |
| `prem` | 1024x576 -> 2048x1152 | ~25 min | as crisp as prod | premium (room for a crop) |

Compared and not made a profile:
- one pass 1024x576 (5 min): soft, the outer faces of a row smear;
- one pass 1344x768 (11 min): like `dev`, slower;
- FlashVSR+ x2 on a small take (+2 min): cleaner edges but waxy skin, a star-shaped clip became a blob - an upscaler
  does not bring back a face that was generated too small;
- original H3 weights, 20 steps, 1344x768 (28 min): softer than PRISM at the same size and 2.5x slower;
- scheduler beta57 or full-size reference pictures (`ref_image_size` max) at 1024x576: no real gain.
The first-pass size changes the composition even with the same seed: a `dev` take is a different take than `prod`,
so approve the shot idea in `dev` and pick the seed again in `prod`.
A whole film of ~50 shots (335 s generated): about 8 h in `dev`, about 23 h in `prod`.

What the profiles need on the machine (preflight.py names what is missing; the plugin ships none of the weights):
- `diffusion_models/PRISM_DMAD_PDMD_w6a8_g32.safetensors` (Hugging Face KalponicStudio/PRISM-H3-Video-Ojon, 15.9 GB,
  a W6A8 quantization of the PRISM merge of two community fine-tunes; licence of the source models, so the H3 limits
  apply);
- `latent_upscale_models/minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors` (Hugging Face
  LBH-123-AI/Minimax_h3_latent_Upscaler, 691 MB, weights Apache-2.0) in ComfyUI's OWN models folder unless the
  machine's extra_model_paths maps `latent_upscale_models`;
- the loader node: copy `assets/comfy_nodes/h3_latent_upscale_own.py` into ComfyUI's `custom_nodes/` and restart
  ComfyUI once. It is our own re-write of the upscaler's 3D network (the weights load with strict=True); the
  upscaler's own node pack is not needed. Newer ComfyUI versions may bring a built-in node for this file (unverified).

**Spark Attention (since 0.68.1):** with a profile the takes are sampled with Spark Attention at 20 %, as in
`minimax.py` (`h3-start-image.md` has the measurements: with a start image 0.6 of the dense time at 5 s, 0.28 at
15 s, the long take like another seed). The times in the table above are dense ones. With reference pictures it is
built in but not measured yet - compare the first take against a dense one (`--no-spark`) before a batch.
`--spark PCT` sets the density; `--no-spark` or config `h3_spark` = `off` renders dense; a ComfyUI older than
0.48.2 renders dense by itself.

**ForecastCache (switch `--forecast [0.2]`, off by default, ComfyUI 0.50.0 or newer):** forecasts model calls instead
of computing them, see `h3-start-image.md`. With reference pictures it was measured on one chain take only: 0.2
forecast nothing, 0.35 saved 4 %. Not worth switching on here until a take shows more.

**Latent upscaler and VAE (since 0.69.0):** as in `minimax.py` - ComfyUI's own latent-upscaler nodes when the server
has them, else the plugin's node (`--upscaler auto|native|own`); the Sol-H3 video VAE for the final decode when its
file is there, else the standard VAE (`--vae auto|sol|std`). Details in `h3-start-image.md`.

## Audio: reference or guide

- `ref`: the vocal is `<Audio 1>`. The model "reuses" it and the mouth follows its timing: with one second of
  silence put before the vocal, the whole mouth curve moved about one second later.
- `guide` (called `lock` until 0.72; the old name is still accepted): the same vocal is also laid into the
  conditioning from frame 0 with `MiniMaxH3AddGuide`. This is a SOFT guide, not a lock: the audio half of the joint
  latent is still sampled from noise, and the model can leave the vocal - measured later on the start-image engine,
  where takes with a long silence sang on their own (`h3-start-image.md`, "The model sings in the silence"). On
  the same line and seed the mouth curve was nearly the same as with `ref` (r mouth/loudness 0.29 guided, 0.32
  reference only). One line, one seed: no proof that the guide is worth it for the picture. Its use: the sound H3
  writes into the clip is usually the given vocal - check `sound_match`.
- The real lock is `--lock on|auto|off` (the vocal written into the audio latent with noise mask 0, node
  `H3AudioLockOwn`, the same as `minimax.py --lock`; measured in `h3-start-image.md`). Here the default is **off**:
  a film made with this engine, one line per shot and 0.5 s of lead-in, did not need it. Use `--lock on` for a shot
  with a long silence before or after its line; `--lock auto` (render unlocked, lock only when the sound leaves the
  vocal) fits mode `guide` - in mode `ref` the sound match is lower by nature and auto would lock takes that are
  fine. Silent b-roll is never locked.
  Measured 2026-12-15 on one sung 8 s shot (dev, mode `guide`, same seed with and without): the lock ran in both
  passes and cost no time (253 s each); the picture stayed nearly the same; the unlocked take already had a sound
  match of 1.0, so `auto` would not have locked it. Mouth against the vocal r 0.34 locked / 0.22 unlocked, and the
  unlocked mouth was open in the last 0.7 s after the line, the locked one shut. One shot: an indication, no proof.
- Loudness correlation stays low (0.2-0.45) although the timing follows: H3 plays its own mouth shapes on the right
  syllables. Judge by eye on a face strip, as always.
- **The model's own sound is kept.** `minimax_ref.py` decodes the audio half of the sampled latent into
  `<out>_model.flac` for every take (as `minimax.py` does, `h3-start-image.md`; switch off with `--no-sound`) and,
  with a vocal, writes `sound_match` into the take's json. Measured on one spoken 5.2 s take in mode `ref`
  (dev profile): r 0.63 at lag 0, 0.81 at -30 ms - the given line spoken again, less exact than the start-image
  engine with its audio anchor (0.99 on one take). The mp4 itself stays without a sound track.
- The vocal slice may be shorter than the clip; the mouth closes after the line.

## Prompt

Six sections as in MiniMax's reference prompt guide (docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md in MiniMaxAI/MiniMax-H3):
`subject_definitions`, `summary`, `retention_analysis`, `detailed_description`, `overall_soundscape`,
`non_diegetic_music`.

- One line per figure: `<Subject 2> is the woman in <Picture 2>, <identity text>, wearing <outfit>.` Pictures are
  numbered in the order of `--ref`.
- Copies of one figure: say so ("identical copies of the same woman; only their clothes differ") and name the order
  "from image left to image right". Add "Exactly four women ... There are no other people."
- Sung line: `<Audio 1> is ...` in the definitions, `fully_copy` in the retention analysis, and the line itself in
  the description as `<d>[German] text</d>`; for a group "all four sing it together in unison".
- Silent shot: no `<Audio>` line, "Her lips stay closed for the whole shot; she does not speak or sing",
  soundscape "Silence; no voice, no music".
- Give each figure one small own movement (tilt, shrug, sway); without it a row stands like a photo.
- Length: MiniMax's reference guide puts `detailed_description` of a generated clip at about 350-500 English words,
  spread over the shots by what happens in each (one shot is no reason to be short; words inside `<d>` do not
  count). Our Ausgeloggt prompts had about 160 - untested whether longer is better; prompt-factory rule
  `h3-ref-description-short` reports it as info.
- A speaking figure that is not tied to an `<Audio n>` reference gets a speaker ID: `<Subject 2> (S1) says, <d>...`.
- Scene profiles (music video, 3D animation, dance, drama ...) for the writer: prompt-factory
  `references/h3-scene-profiles.md` and `scene_catalog.py`.

Reference VIDEOS (`ref_videos`, a blockout that leads camera and layout): `video-reference.md`.

## Continuity between shots (nothing starts from a first frame, so nothing is carried over)

For one continuous take instead of separate set-ups, chain the shots: each continues the last 22 frames of the
one before (`minimax_ref.py --context`, `h3_chain.py`, `h3-context-chain.md`).

Every reference-to-video shot is a new set-up from text. Two faults came up at once in the first cut of a rebuilt
film (2026-11-30): the figure walked away from a door in shot 1 and stood at it again in shot 2, and a wide shot grew
a second door with a second card reader. Read off the reference film frame by frame (one frame every 1.4 s), this is
what keeps a section together:

- **One anchor place per section, shot frontally.** The figure stands at one spot (in front of the door; at one
  desk; behind one glass wall) for the whole verse. Close-up, medium shot and the two-shot are all taken from the
  same side of the same spot.
- **The camera moves, not the figure**, when the next shot plays at the same spot. An opening "walk towards the
  camera" became a camera move towards the figure standing still.
- **A shot ends in the pose the next one starts in** (turned to the reader -> head back to the camera -> sings).
- **One place text per set, word for word in every prompt of that set**, with the objects on fixed sides and
  counted: "exactly one closed steel door in the middle of the back wall; exactly one key-card reader on the wall
  just to the image right of the door frame; there is no second door and no second reader".
- **A second figure works at the same objects** (closes that door, uses that reader), back to the camera, "never
  turns round and does not sing".
- **A second place only where the song needs it** (two lines at a desk with a chart), and rows of several figures in
  a neutral part of the room without the anchor object.

Close-ups that open wide and push in: three "static close-up" shots began as a wide shot and travelled in, which
would have repeated the opening camera move three times. What was tried, in order:
1. a face close-up cut from the look picture as second reference + "the camera does not move, she does not walk"
   - still pushed in;
2. a place text that names only what is near (the door out of focus behind her) instead of the whole room - began
   closer, still pushed in, and the door looked different from the wide shots;
3. only the face close-up as reference - still pushed in;
4. the sentence said positively ("Locked-off camera on a tripod: the framing is exactly the same in every frame")
   AND another seed - held. Seed and wording were changed together, so which one did it is open; with the same
   wording and seed a second close-up still closed in from waist-up to close-up.
So: write what should be, never what should not; give a close-up only the close-up reference; and count on needing
a second seed. A push-in that starts in the framing the shot before ended in is no jump and can stay.

More continuity findings from the full dev run of that film (51 takes, 2026-11-30):
- **An object's state at the start of a shot is not obeyed.** "The door stands wide open" still began with the door
  shut and swinging open during the first second, in every take, also with "from the first frame to the last ...
  motionless". What worked: start the take 1.6 s before the cut instead of 0.5 s (per-shot lead-in), so the opening
  falls before the cut. Three of four takes were then open at the cut; the fourth needed another seed.
- **Named camera moves with tested wording** (dolly zoom, snorricam, crane, whip pan ...): prompt-factory
  `references/camera-toolbox.md`.
- **Do not name the camera as an object.** "Locked-off camera on a tripod" in a shot through glass drew a tripod and
  two hands as a reflection in front of the figure. Without the tripod the reflection stayed, because the place text
  said "a glass wall between her and the camera, with faint reflections". Described as "perfectly clean, clear
  glass" with no camera in the sentence, the tripod went; a faint pair of hands remained.
- **Small lamps, glints, star dust are drawn in code as well**: film-finish `light_points.py`, `sparkle_swarm.py`.
- **A moving light is drawn in code, not generated.** "A column of light glides across the picture" came out as a
  hard, opaque white neon tube that hid the figure and crossed twice as fast as asked. The reference's light is
  half-transparent and lights what it passes. Generated the shot without the light and laid a soft band over it in the
  cut (multiply on bright surfaces + faint screen haze, linear path and timing per shot): exact speed, exact look.
  Tool: film-finish `light_sweep.py` (path and brightness keyframes, flat-topped band, song-time keyframes with
  `--at`). Prompting it better is worth a try only when "roughly like this" is enough: no wording sets WHERE the
  light is at which frame or how it swells and fades, and every attempt costs a whole GPU take.
- **Do not fix the speed of a generated light by playing the take faster.** The light crossed in 4.4 s instead of 2 s,
  and the take was played 2.42x faster (the figure stood still, so only the light showed it) - a stop-gap that the
  code light replaced completely.
- **Framing words can flip.** A "static frontal wide shot ... full figure" came out as a face close-up twice (two
  seeds); "the whole glass chamber seen from about ten metres away, she stands at its back wall" came out far too wide.
  What held: "a static frontal full-length shot ...: her whole figure from the top of her head to her feet fills
  almost the full height of the picture, ... a little floor below her feet and the ceiling light panels just above".
- **Close-up wording that held** (after a "close-up" came out as a medium shot): "a tight static frontal close-up
  ...: her face fills the picture from the top of her hair to her chin, only the tops of her shoulders at the lower
  edge" - again the picture edges named, not the shot size.
- **Match a reference light by measuring it - every frame, past the cut**: video-review `ref_light.py measure`
  (column brightness minus a per-shot baseline -> centre, width, lift per frame, cuts, speed fit, keyframes that
  `light_sweep.py` reads as they are); `ref_light.py compare` checks the rebuild with the same numbers.
  Keyframes read off every 0.4 s made a sweep that sped up and slowed down three-fold; frame by frame the reference
  band moved perfectly evenly (0.23 picture widths/s, from 0.93 to 0.39 in 2.3 s, a flat-topped band 6 % wide,
  +95..150 of 255). Both reference lights "stopped in the middle of the picture" only because the cut came there -
  so measure across the cut before calling that a fault. The second light was another kind: a warm soft band that
  swells over a second, drifts only a little (0.34 -> 0.47) and fades slowly in place until the cut - it needs a
  brightness curve (`amp`), not just a path.
- **Moving a cut without a new take**: when a cut moves later (here 0.3-1.3 s, to make room for a light), lip sync
  stays if the take is entered later instead of regenerated: per-shot lead-in = new cut time - the take's song start
  (the take's own `song_start`). Only works while the take is long enough after the new cut.
- **Reference pictures leak their props**: a look picture with a loose headset cable puts that cable into every shot.

Not solved: a chart on a monitor that had grown to full height in one shot started empty again in the next ("already
full", "a still picture that does not animate" both failed).

Check continuity on the dev profile first (8 frames per take in one strip, shots in film order under each other) and
cut the section with sound before any prod take is rendered: every continuity fault above was found in dev.
The plan script of that film, as a worked example: `scenes/too_much_video/pipeline/plan.py` (machine-local).

## What goes wrong

- Reference mode does not protect against an invented profile: a "glance to the side" turned the head and the nose grew.
  Details, the wording that held and the dense check (`take_check.py --head --strip`): `h3-start-image.md` "What goes wrong".
- Wide rows lose small canon details: three of four copies had the headset boom on the wrong or on both cheeks and
  the hair streak faded. Close-ups hold them. Check every take with a face strip; plan canon-critical lines as solos.
- A reference picture carries its own details into the shot (a clip drawn too far forward stays there).
- The 4-step Turbo LoRA posterises - 20 steps without LoRA.
- Lengths: 17k+5 frames (124, 141, ... 362); the node rounds up, cut the rest away.
- Enlarging the latent with stock nodes (bicubic) between two passes drew thin line scribbles over the picture -
  the second pass needs the trained latent upscaler (quality profiles above).
- The PRISM build moves more than the original weights (head, hair, wide mouth) and looks glossier, with a wider
  hair streak; whole-body action written as timed beats (walk towards the camera, hold a card to a reader, leave
  through a door one after another) was played as written at the first try in five of five pilot shots.
- "Native Audio Lock" in community workflows is a custom node that patches the model to denoise video only; here
  the stock `MiniMaxH3AddGuide` audio guide is used, which does not lock. The plugin's own lock (`--lock`, both
  engines, measured in `h3-start-image.md`) works through the latent's noise mask instead.
- Look pictures from Qwen-Image-Edit drew a second headset boom until the prompt said which cheek carries the one
  boom AND that the other cheek is bare; make three variants per look and pick by eye.
