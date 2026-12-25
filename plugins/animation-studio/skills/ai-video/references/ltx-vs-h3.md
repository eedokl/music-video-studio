# LTX-2.3 against MiniMax H3 (PRISM build): movement, small faces, a second stage for LTX

Measured 2026-11-30 on shots of one film (a figure in a dark server room, 4.7-8 s, 16 GB card): eleven LTX takes
against the H3 takes of the same shots. LTX got the first shown frame of the H3 take as its start image and the same
action text in prose, so only the model and its way of working differ. One to three seeds per question, judged on
frame strips, face cut-outs and the mouth measure - findings, not statistics. Licence: H3 is a test engine (EU
excluded, `models.md`); LTX may be published.

## Where the movement comes from

Not from the model. With the same staging LTX moves the figure as much as H3:

| what was thought | what the takes showed |
|---|---|
| H3 moves more than LTX | same start pose, same action text: LTX walks her up to the camera, turns her round, lets her use a prop - like H3 |
| earlier LTX films were stiff because of LTX | the film "Du bist die Maschine" (38 LTX takes of 6-9 s) already had walking and dancing; but the figure stays the same size at the same place in the frame, the camera travels with her - a walk on a treadmill |
| "more action in the prompt" is the lever | action prompts were used before; what changed is the staging |

The staging that gives travel through the room, for either model:
- camera fixed, figure SMALL in the room in the first frame (LTX: in the start image), not a frontal medium shot;
- the text describes a path and its end ("walks to the door, holds the card to the reader, turns her head back"),
  one chain of actions, 6-8 s;
- no "the camera tracks back with her" unless a treadmill walk is wanted.

## What each model does better

| | LTX-2.3 (start image) | H3 / PRISM (reference pictures, no start image) |
|---|---|---|
| render time, 5-8 s take | 1-3 min (1024x576, one stage) | 7-12 min (`dev`), 21-60 min (`prod`) |
| follows the action text | mostly; took the door handle instead of the card reader in one take, walked out of a shot that said "does not turn away" in one of three | played the chain as written in the takes made |
| camera | pushes in although the text says static, in several takes | stays put |
| face identity | holds when the start image shows the face frontally; a start image in profile gave a stranger's face when she turned | holds - the reference pictures are seen all the time |
| several copies of one figure | carries four singing figures from a start image; in one of two seeds two figures merged at the end | four clean figures in different outfits from four look pictures |
| lips in a close-up | weak when the start image has the mouth slightly open (half-open, little articulation; r 0.0-0.2) | clear mouth shapes; the measure stays low for both models, judge by eye |
| spoken dialogue, 2-4 people in one shot | both get ONE mixed audio track; LTX has no way to bind a voice to a face - in a medium shot with 2-4 people ("Ausgeloggt" 1.3-2.2, 8 shots) mouths moved only rarely; LTX-2.5 instead cuts to a close-up of the second speaker by itself (`multishot.md`) | each line is bound in the prompt to `<Subject N>` = `<Picture N>` with its exact words (`<Subject 1> says: <d>[German] ...</d>`, "speak in the order written below") - mouths moved clearly in the same 8 shots |
| needs per shot | one start image (a set-up to make and check) | prompt + the look pictures of the film |

## Small faces: the limit and three remedies for LTX

A face under ~90 px (at 1024 px picture width) lies on 1-3 cells of LTX's latent grid: warped, half-closed, uneven
eyes. The staging above puts the figure small in the frame, so it hits this limit: 51 px at the door, 63 px in a row
of four (`face_pass.py measure`).

| remedy | cost | result on these shots |
|---|---|---|
| second stage for the whole picture (below), first stage at 1024x576 | +2-3 min | eyes formed, small props readable; still uneven or half-closed eyes here and there; not H3's level |
| second stage with the first stage at 640x352 (the template's half size) | +0.5 min | sharper but the faces stay distorted - the first stage decides, the second only refines |
| `face_pass.py fix` (one face per take) | 4-5 min | a 36-44 px face came out with clear, even eyes, also where she turns to the camera; a little more make-up; leaves near faces alone |
| larger figure in the frame | - | above ~120 px the face needs nothing |

Second stage and face pass together: not tried. The face pass needs `"audio"` in the clip json (night_run writes it;
a clip from `ltx.render()` called directly has none - add the vocal path).

## The second stage for LTX (not in `ltx.py` yet)

As in ComfyUI's template `video_ltx2_3_ia2v`, on top of the workflow of `ltx.py` (node numbers of `ltx.workflow`):

1. stage 1 unchanged (8 distilled steps) -> `LTXVSeparateAVLatent` (node 55)
2. `LatentUpscaleModelLoader` (file in `latent_upscale_models/`) + `LTXVLatentUpsampler(samples = video latent,
   upscale_model, vae)` -> the video latent at twice the size
3. the start image scaled to the doubled size -> `LTXVPreprocess` -> `LTXVImgToVideoInplace(strength 1.0)` on the
   enlarged latent
4. the audio latent of stage 1 with `SetLatentNoiseMask` 0 (kept fixed) -> `LTXVConcatAVLatent`
5. `SamplerCustomAdvanced`, same guider and euler, `ManualSigmas "0.85, 0.7250, 0.4219, 0.0"`, new noise ->
   `LTXVSeparateAVLatent` -> decode

Measured on a 113-frame take: 640x352 -> 1280x704 in 91 s, 1024x576 -> 2048x1152 in 193-224 s; both fitted in 16 GB.
Upscaler file: `ltx-2.3-spatial-upscaler-x2-1.1.safetensors` (Lightricks/LTX-2.3 on Hugging Face, 996 MB). The
LTX-2.5 file `ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0` gave the same picture on the same seed - the remaining
eye faults come from stage 1, not from the upscaler. ComfyUI lists a new file in that folder without a restart.

## Choosing

- H3 / PRISM: several copies of a figure in different outfits, shots without a fitting start image, a fixed camera
  with an exact chain of actions, small faces - where it may be used.
- Dialogue with several people in one shot: H3 plays the shot; LTX only for a close-up of ONE speaker (start image with a closed mouth, 3 seeds) cut in as a reverse shot, or LTX-2.5 with a cut per speaker. Do not give LTX a two-/four-shot with one mixed dialogue track and expect lips. The audio track H3 gets decides its lips (speech from 1 s, 0.5 s turns, no untexted sounds): `spoken-dialogue.md`.
- LTX: anything that is published, fast variants, shots with a good frontal start image; for small faces add the
  second stage (whole picture) or the face pass (one figure).
- A Blender blockout or depth video leads the take: LTX follows outlines closest, H3 keeps the look best -
  `video-reference.md`.
- Open: a fair lip test (start image with a closed mouth, three seeds per model), a whole section cut with both
  models, LTX at the same output size as H3.
