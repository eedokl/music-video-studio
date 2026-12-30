# A video as motion reference: Blender blockout -> H3 or LTX

An unrendered scene (grey boxes, a mannequin, a camera path) can lead an AI take: the reference video gives camera,
layout and movement, a start image gives the look. Scripts: `blockout_ref.py` (depth video out of Blender),
`video_ref.py` (the take, three engines), `pose_match.py` (does the figure move like the reference?).
Measured 2026-12-24/25 on two shots, 1344 wide, 5.2 s, seed 31, 16 GB card. **One take per cell, one seed** - read
the numbers as a direction, not as a proof. H3 is a test engine (`models.md`).

## What each engine follows

Shot A: a slow camera move towards a large rigid space station, exact depth from Blender.

| engine (`video_ref.py --engine`) | station off by, mean / worst | what happened to the look | time |
|---|---|---|---|
| `h3` (reference-to-video) | 6.4 / 8.7 px | kept: hull, planet, a burning star with filaments | 463 s |
| `h3-control` (Fun ControlNet) | 5.1 / 7.9 px | the star became a smooth ball | 205 s |
| `ltx` (LTX-2.3 Union-Control LoRA) | 2.8 / 4.1 px | star became a ball, black space turned grey | 162 s |
| (a still picture, for scale) | 31.7 / 62.2 px | | |

Shot B: a woman walking through a colonnade, camera travelling and swinging round to her profile. Reference: boxes and
a capsule mannequin with an IK walk.

| engine and reference | camera, columns, props | steps | time |
|---|---|---|---|
| `h3`, grey depth | follow | 9 of 9; legs exact for 2.3 s (r 0.98-0.99), then the OTHER leg in front to the end (r -0.8) | 723 s |
| `h3`, depth with red right / blue left limbs | follow | 8 of 9; no sudden swap, slower steps that drift apart from about 1.8 s and end on the other leg | 713 s |
| **`h3-control`, grey depth** | follow, columns closest; one small block at the end left out, one column got a dark stain | **9 of 9, legs and arms right to the end (r 0.85-1.0)**, ankles 23 px off instead of 88 | 290 s |
| `h3-control`, OpenPose skeleton (black ground) | invented: columns and props elsewhere | 9 of 9, right to the end (r 0.88-1.0) | 305 s |

The skeleton take is spoilt: its lines came out as white piping on jacket and trousers and as bright strokes on the
face. Face, hair and clothes stayed the same woman in the other three takes (looked at, not measured).

**So:** a rough blockout directs camera, set and the place of a body in every engine. The timing of the limbs is only an
idea to H3 reference-to-video (right for about two seconds, then on its own); the ControlNet with the depth video holds
it. A dance: next section. Not tried: hands on objects, steps on the beat of a song.

## A dance: the Motion Transfer LoRA (`--engine h3-motion`)

Measured 2026-12-29 on one 5.2 s dance (stamps, a hand to the heart, a jump into a full turn, a wide landing), a lit
plain mannequin from Blender as reference, seed 31, one take each. Legs and arms: correlation with the TRUE joints from
Blender. Face: `face_id.py` median over 11 pictures and how many reach 0.40; the face is about 62 px wide.

| take | legs / arms | delay | face | time |
|---|---|---|---|---|
| `h3` | -0.22 / -0.14 (same moves, own order) | - | 0.25, 0 | 666 s |
| `h3-motion`, start image only | 0.99 / 0.93 | 0 frames | 0.09, 0: another woman, mouth moving | 605 s |
| **`h3-motion --face`** | **1.00 / 0.94** | 0 frames | 0.25, 0; mouth mostly closed | 648 s |
| `h3-motion`, then the face pass | as above | | 0.44, 7 | + 202 s |
| **`h3-motion --face`, then the face pass** | as above | | **0.62, 9** | + 177 s |

`h3-control` was not tried on this dance. The way:

```
uv run video_ref.py dance.mp4 --start start.png --face face.jpg --engine h3-motion --prompt "The woman dances alone ..." -o take.mp4
uv run face_pass.py anchor take.mp4 --ref face.jpg          # paints the face onto the first crop; look at the picture
uv run face_pass.py fix take.mp4 --tracker solo --anchor face_pass/take/anchor_v2.png --person "a woman with a black bob, blue eyes"
```

- The reference is a LIT video of the movement, not a depth video (only that was tried). The start image gives person,
  clothes and place; it is not pinned, its pose need not be frame 0.
- `--face`: ONE large front picture of the face, not a sheet with many small ones.
- Both face-pass options are needed: the normal trackers lost the jumping face, and the start image does not show the
  pose of frame 0 (r 0.58), so the pass would have taken the take's wrong face as its anchor.
- Left over: 2-4 smeared pictures at the fastest moments, a short one-eyed blink near the start. Look at every frame there.
- `pose_match.py` mixes up left and right on a faceless mannequin (it reported r -0.97 for a take that followed). Compare
  with the joints exported from Blender, or look at the strip.
- Not tried: other seeds, a phone video of a real person, two dancers, singing.

## Another person in a finished take: the Character Swap LoRA (tested, not built in)

ComfyUI's template `video_minimax_h3_character_swap` (templates 0.11.145) replaces one person of a take by the
character of a portrait; set, camera and movement come from the video. It is the reference mode with one more file:
`MiniMaxH3ReferenceToVideo` with the take as `<Video 1>` (`ref_videos`) and the portrait as `<Picture 1>`, the plain
Ref2VA int8 model, one pass, and the LoRA `h3_character_swap_v1.5.safetensors` at strength 1.0 (155 MB,
huggingface.co/akatz-ai/MiniMax-H3-Character-Swap-LoRA, folder `loras`; licence of H3 - a test engine). No new node:
it runs on ComfyUI 0.49.3 too. **`video_ref.py` has no engine for it yet** - it is the opposite of `h3-motion`, which
makes a NEW take and takes only the movement.

One trial (2026-12-30): a singer with a hand microphone in half profile before an audience, 5 s, 848x480, 124 frames,
no context windows, no upscale; prompt "Replace the singer in <Video 1> with the woman in <Picture 1>. Match her face
... Keep the dress and the microphone from the video. Follow the source performance ... Preserve the hall ...".

| | 20 steps (res_multistep / simple) | Turbo LoRA, 4 steps |
|---|---|---|
| time, VRAM | 930 s, 15.6 GB | 247 s, 15.6 GB |
| face_id against the portrait (source take: 0.05) | 0.29-0.46, mean 0.37 | 0.20-0.39, mean 0.29 |

- Kept: hall, lights, audience, camera, posture, the hand gesture, microphone and dress. Taken from the portrait:
  hair cut, the coloured streak, the hair clip.
- **The face goes only half the way**: clearly away from the source, but below `face_id`'s stranger line (0.40) on
  a face of 70-110 px in profile. Plan a face pass (`face_pass.py`) or a larger picture.
- **The sound is written anew** - a sung take loses its song. For singing the vocal would have to be locked
  (`--lock`), which was not tried.
- Not tried: 1344x768, the latent upscale, the PRISM build with Spark, two people, a cut inside the take (the LoRA's
  card wants one continuous shot of 4-15 s at 24 fps).

## Which one to take

- **A dance or a gesture that must be exact: `h3-motion --face` + face pass.** About 14 min for 5 s.
- **A figure whose movement counts: `h3-control` with the depth video.** Also the fastest H3 way (~5 min).
- **A set or an object with rich detail that must keep its look, or a figure that simply passes by: `h3`.**
- Never feed a drawn skeleton: the depth of a capsule mannequin does the same job and leaves no lines.
- `ltx` when outlines matter most, or the take is to be published and H3 may not be used.

## The way from Blender to the take

1. **Blockout.** Real sizes, the final camera, boxes for the set, a mannequin of capsules. At least 5.2 s (124 frames
   at 24 fps); nothing is stretched. No materials, no light.
2. **Reference video**: `blender -b scene.blend --python skills/ai-video/scripts/blockout_ref.py -- <folder>`. Exact
   depth with ONE grey scale for the whole clip: normalising every frame by itself makes the picture pump. About 1 s
   per frame on the CPU, no GPU. A real clip instead of a blockout needs an estimated depth video.
3. **Start image = frame 0 of the blockout in the final look.** Render frame 0 as a lit clay picture and let
   Qwen-Image-Edit 2511 turn it into a photo ("keep the pose, the camera and every column exactly where they are").
   About 20 s; pose and columns stayed almost exactly in place, 4 of 4 variants could be used. A finished render works
   just as well. Lay it over the clay frame before the take: what is off here is off in the whole take.
   For a place that carries many shots, model it once and take all start images from it: `blender-set.md`.
4. **Prompt** (below), then `video_ref.py <folder> --start start.png --prompt p.txt -o take.mp4 --dry-run`, then for real.
5. **Check**: `take_check.py`, `take_motion.py`; with a figure `pose_match.py take.mp4 --ref clay.mp4`.

## How the H3 take is wired

Standard `dev` profile of `minimax_ref.py` (PRISM, two passes). The start image is the ONLY reference picture and is
also pinned on frame 0 with `MiniMaxH3AddGuide`, in both passes. The reference video goes into `ref_videos` - half size
in the first pass, full size in the second. For `h3-control` the video goes through `MiniMaxH3FunControlNetApply` on the
model of both passes instead, strength 1.0 over all steps.

Prompt for `h3`, in the usual six parts; the two lines that make the difference:

```
subject_definitions:
<Picture 1> is the opening frame of the shot: ...
<Video 1> is a grey depth map of the same shot: bright is near, dark is far. It gives only the movement of the body,
the camera movement and the position of the columns, not their look.

retention_analysis:
<Picture 1>: fully_copy - the first frame, the face, hair and clothes, the place, the colours and the light.
<Video 1>: motion and layout reference - every step, the camera path and the columns passing by are followed frame by
frame; its grey look is not used.
```

Then describe the same movement in words. With coloured limbs add which colour is which side and that the colours never
appear in the picture (none leaked). For `h3-control` leave out both `<Video 1>` lines; for `ltx` write plain prose.

## Coloured limbs

`blockout_ref.py --right REGEX --left REGEX` draws the limbs red and blue over their depth: in plain grey the two legs
look the same when they cross, and that is where the swap came. With `h3` it cured the sudden swap, not the timing; for
exact steps `h3-control` in plain grey was better. Colours with `h3-control`: not tried.

## Measuring a walk

The total correlation hides a swap: exact in the first half and opposite in the second half gives about 0. Look at the
windows of `pose_match.py`. Check the detector on the lit blockout itself first (here 7-15 px from the true joints).

## Reported by others, not tested here

From <https://ai-muninn.com/en/blog/dance-depth-h3-palace-rtx5090> (a real dance re-staged with an estimated depth
video, RTX 5090, one seed per case), which arrived at the same wiring:
- a second reference picture (character on a WHITE background) turned the set white from 1.5 to 5.25 s; without it the
  set held. So no figure sheet next to the start image - the figure has to be in the start image;
- the author also found that the motion follows roughly, arm angles and reach are off;
- the ControlNet at strength 0.7 up to 80 % of the steps drifted (extra turns, other clothes, other background) - ours
  at 1.0 over all steps, with the start image pinned, did not;
- one take at 768 x 1376 went black after 3 s, another seed was fine: `take_check.py` over the whole length;
- do not name the look of the source clip, not even in a negative prompt.

## Open

Several seeds per case, strengths below 1.0, extra pinned pictures in the middle of a take, two figures, singing
under a reference video (the takes here are silent).
