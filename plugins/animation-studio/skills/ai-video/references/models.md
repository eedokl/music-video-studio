# Local AI models: what to use for what (measured on an RTX 5060 Ti 16 GB, 48 GB RAM, ComfyUI 0.43)

| job | model | time | notes |
|---|---|---|---|
| still / B-roll | FLUX.1 schnell fp8 | ~9 s per 1280x720 image, load ~2.5 min | invents lettering now and then (screens, boards) - check sheets, use variant 2 |
| lettering in the image | Qwen-Image 2512 fp8 | ~3x FLUX | correct text; reloads ~28 GB per image on machines with 16 GB RAM |
| character start image | Qwen-Image-Edit 2511 fp8 Lightning (4 steps) | ~20-30 s, load ~9 min cold | two refs (face + identity close-up) hold the canon best; one ref + short identity for wide shots |
| character start image / picture edit, **test only** | Qwen-Image 2.1 int8 + Turbo LoRA, 8 steps (`qwen21.py`) | ~15-25 s, load ~2 min | Qwen Research License: research and evaluation only. Comparison below |
| still / character start image, **test only** | FLUX 3 Image Klein distilled int8, 16 steps (`flux3.py`) | ~10 s text only, ~27 s with references, load included | FLUX Kommunity License (non-commercial; pictures commercially under USD 5M revenue), gated download. First comparison below |
| a song from lyrics (German, English, mixed) | MiniMax Music 3 fp16 (`music3.py`) | ~2.4 x the song length warm (3-min song: 7-8 min), load ~1 min | 14.3 GB of files; caption format and findings: `music3.md`; MiniMax-Music3 Community License |
| lyrics on a given melody (cover in another language or style), music without singing | YuE2 3B bf16 (`yue2.py`) | 43-s piece ~45 s, 4:30 song on a score 2.5-3 min | 7.8 GB checkpoint; writes and reads a score (ABC); words less sure than Music 3; `yue2.md`; CC BY-NC 4.0 + individual-creator permission |
| a quick song sketch or jingle (40 s in about 20 s) | ACE Music V1 Flash int8 (`ace_flash.py`, ComfyUI >= 0.49) | 15-25 s per 40-s piece, ~7.5 GB VRAM | 6.9 GB checkpoint; writes and reads a plan (YAML) and a score (ABC); clear German words in the first trial, but duller sound than Music 3 and the file clips; only 40-s pieces tried; `ace-flash.md`; ACE Music v1 Flash Community License |
| a mask of one named figure or thing, in a still or through a take | SAM 3.1 multiplex fp16 (`sam3.py`, ComfyUI >= 0.49) | still ~30 s with loading, then seconds; 192 frames ~1 min | 1.7 GB checkpoint; text prompt of at most 32 tokens ("woman, man, mug"); a thing in the hand counts to the figure; Meta's SAM License - read before a published film uses the masks |
| sung shot (default) | LTX-2.3 22B distilled fp8, ia2v, one stage 1280x704 | ~150 s per 97 frames warm, load ~7 min | sharpest; mouth a bit tame; fast syllables good (r 0.92 in a test), plosives weak |
| held note / climax | Wan2.2-S2V 14B fp8, 20 steps, 832x480 @16 fps | ~11-18 min per 4 s | most expressive mouth; drifts to profile and misses words on runs > 4 s |
| long sung passage (12 s) | InfiniteTalk (480p, 4 chained parts) | ~19 min per 12 s | most even lip hits over long takes, holds the face (`infinitetalk.py`, chained passes) |
| a cut inside one sung passage (6-8 s) | LTX-2.5 distilled GGUF Q4_K_M, one stage 1280x704 (`ltx25.py`) | ~295 s per 8 s, ~39 GB RAM | experimental, set by hand: frontal medium shot or closer after the cut, 3+ seeds (1 of 10 takes usable in the tests); see `multishot.md` |
| a cut inside one sung passage, second shot built from text (~10 s) | MiniMax H3 PRISM dev (`minimax.py --quality dev`, prompt with `[Shot 2] At 00:03.670, the camera cuts to ...`) | ~11 min per 10 s | test engine (licence); one pilot, taken into a film: cut within 2 frames, r 0.97; the face drifts a little after the cut; see `h3-multishot.md` |
| B-roll motion / moving still | LTX-2.3 ia2v with the instrumental | ~110-150 s per clip | real motion instead of Ken Burns; music gives rhythm; crowds: img_compression 42 + "A cinematic scene of" |
| background motion without sound | Wan 2.2 TI2V 5B | ~400 s per 4 s | do not animate characters with it |
| rescue: plosive-heavy line where LTX measures ~0 | HuMo 1.7B (`humo.py`) or MiniMax H3 local (`minimax.py`) | ~130 s / ~42 s per second of video | rejected as default (static face / robotic body) but kept as rescue engines next to an LTX seed; H3 renders >= 124 frames; H3 licence excludes the EU (see below) - HuMo first |
| repair a start image with two mics | `mic_repair.py`: OpenCV fill + FLUX schnell masked refine, else Qwen-Image-Edit | ~10 s (+ model load) | only the masked pixels change in the retouch; canon.py re-check |
| smeared small face in a wide take | LTX-2.3 + Lightricks pixel spatial upscaler IC-LoRA x2 on the face crop, start-image face as anchor (`face_pass.py`) | ~1.6 s per frame (4-6 min per 7-s take) | only the face ellipse changes; LTX-2.5 does not help (same encoder); KEEP / per-frame FLUX detailer / low-denoise v2v compared and weaker |
| depth for parallax | Depth Anything V2 Small | ~1 s per image | Apache-2.0; Base/Large are non-commercial |

Rejected as default (user decision, lip-sync comparison 2026-11-12; HuMo 1.7B and H3 have wrappers as rescue engines): LatentSync and MuseTalk (not usable for singing),
HuMo 1.7B (face too static), HuMo 17B (does not fit 16 GB VRAM: 81 min per step), MiniMax H3 (good lips, robotic
rest, licence excludes the EU - see below), Kandinsky 6 Lite (~40 min per clip, poor B-roll).

MiniMax H3 licence (read 2026-11-28, LICENSE in MiniMaxAI/MiniMax-H3, "MiniMax H3 Community License", dated
2026-08-02): the grant is limited to the "Applicable Territory" = worldwide WITHOUT the EU, the UK, South Korea and
the USA; clause V.4 forbids using the weights "or any of their Outputs" outside it. Commercial use above 20 million
USD yearly revenue needs a separate authorization. So in the EU the local H3 weights (FL2VA and Ref2VA) are not
licensed, test clips included: do not put local H3 takes into a published film. The hosted API was not checked.

MiniMax H3 Ref2VA test (2026-11-28, `experiments/26_h3_ref2va`, node MiniMaxH3ReferenceToVideo, files
diffusion_models/minimax_h3_ref2va_pruned_int8_convrot + loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16; no
start image, two canon reference images + vocals as <Audio 1>, prompt in the six-section format of
docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md; shot s04 "Europe sagt: Wir prüfen das noch.", 124 frames, 1024x576,
seed 31, one seed only, judged from 16-frame strips):
| take | time | r Rhubarb | r loudness (whole clip / while audio runs) | by eye |
|---|---|---|---|---|
| FL2VA Turbo 8 steps (start image) | 242 s | 0.37 | 0.02 / -0.02 | set and figure exact, head and body nearly frozen, keeps mouthing after the vocals end |
| Ref2VA Turbo 4 steps | 158 s | 0.38 | 0.48 / 0.26 | posterised, over-sharpened, dark streak artefacts in the background - not usable |
| Ref2VA full 20 steps (no LoRA) | 570 s | 0.36 | 0.47 / 0.21 | photographic and clean; bob, star clip, one headset on the correct cheek hold; head tilts, eyes move, mouth closes after the line; shoulders still; streak drawn as a wide double streak |
Reading: the robotic body was partly a Turbo/FL2VA effect, reference sheets work without a start image, lip sync is
not better than FL2VA. Not pursued because of the licence.
Follow-up 2026-11-29 (`minimax_ref.py`, `h3-ref2va.md`): the reference vocal alone already sets the mouth timing (a
vocal delayed by 1 s moved the mouth by 1 s); guiding it too (`--audio-mode guide`, a soft audio guide - not a lock) measured the same. Four copies of the
figure in four outfits sing in one shot; a silent track keeps the lips closed in b-roll.
Follow-up 2026-12-12 (`minimax.py --quality dev`, `h3-start-image.md`): the PRISM build also takes a START IMAGE. A
whole music video (42 takes) was remade from the hosted takes' start images, vocal slices and unchanged prompts at
1344x768, ~87 s GPU per second; the user found many scenes close to the hosted originals. `--sound` saves the sound
the model wrote: the given vocal when the clip has room for the line, its own faster singing when it has not.

Lip-sync comparison (r = mouth vs vocals, best lag +-3; A fast syllables / B plosives / C held call):
LTX-2.3 0.92 / -0.03 / -, S2V - / - / 0.53, InfiniteTalk 0.90 / 0.20 / 0.58, HuMo 17B 0.39 / 0.22 / 0.55,
HuMo 1.7B 0.78 / 0.55 / 0.64, MiniMax H3 0.64 / 0.49 / 0.37.
No model closes the lips reliably on short p/b/m sounds.

Qwen-Image-Edit 2511 against Qwen-Image 2.1 Turbo (838 pictures, 230 shots from eight films, 2026-11-28): 2.1 keeps
the person - a stranger's face in 3 of 227 pictures (2511: 32 of 226), one headset on the right cheek in 28 of 29
(2511: 11 of 28), no stranger in 21 wide shots (2511: 10), three people in one picture all recognisable - and it edits
a finished picture more exactly (mic on/off, outfit, background, night: only what was asked changes). 2511 has the
stronger light and colour, more acting and gestures, real profiles and high/low angles, and it really moves the camera
in a finished picture (2.1 leaves the picture almost as it is; the multiple-angles LoRA moves it most but loses the
face). 2.1 with four to seven references paints the person several times - one sheet per person, three references at
most. The bf16 file, the base model with 20-25 steps, cfg 3, 2K, a reference resolution of 1536 and `<image1>` tags
gave no visible gain.
A second run of the same day (872 pictures, 52 shots from seven films) adds three things. Framing: 2.1 keeps the
person in a wide shot but frames tighter than asked - a full-figure wide shot came out medium in 3 of 3, "from behind"
came out frontal in 3 of 3; check the framing on the sheet, a back view always goes to 2511. Prompt: 2511 needs the
character description in the prompt (without it the bob became long hair), 2.1 takes the person from the sheet alone
and gave the same picture with or without it. 2511 adding a headset put a table microphone into the picture as well
in several edits.

FLUX 3 Image Klein distilled against Qwen-Image 2.1 Turbo (four picture pairs, same prompts and seeds, 2026-12-13 -
a first look, not a measurement): Klein is brighter, more saturated and paints more of the set (a cafe with guests and
light where 2.1 left a dark empty room); the face of a sheet character was held by eye in a film still and in a 2D
cartoon (not measured with `face_id.py`). Slips: a raven got hand-like claws on its wings, "laughs" came out as a
smile, a three-quarter view came out frontal, a photo portrait overdoes wrinkles and skin texture (as FLUX.1 schnell
does), a full shot stayed a medium close-up (2.1 did the same), and a painted alley got invented lettering on a wall. Not tested: two or three people, edits of a
finished picture, lettering, back views, more than two references, the undistilled base model (50 steps, cfg 3.5), the
NVFP4 files and BFL's prompt upsampler (Qwen3.5 9B). In the prompt the references are `<ref_image_0>`, `<ref_image_1>`;
`flux3.py` writes them for "image 1", "image 2".

Tried and not taken up - Krea 2 Turbo with the community identity/edit LoRAs (`conradlocke/krea2-identity-edit` V2,
node pack `comfyui-krea2edit`; 247 of the 872 pictures, ~40 s each): the most photographic look and one woman alone
recognised in 44 of 45, back view and over-the-shoulder followed. But two people fail (man + woman recognised in 1 of
15 and 7 of 18; 2.1: 7 and 14), the man drifts from picture to picture (older, a cap or headband at random), two
references at most (no third person), and the LoRAs are free for non-commercial use only. No script in the plugin.

Licences: Qwen-Image 2.1 (model, Turbo LoRA, Comfy-Org files): Qwen Research License - research and evaluation only,
commercial use needs a licence from Qwen; do not use it for a film that is published or sold. FLUX 3 Image Klein: FLUX Kommunity License v1.0 - non-commercial use, plus commercial use of the pictures for users under USD 5M revenue (model card; the licence text was not read in full - read it before a film is published or sold); its text encoder Qwen3-VL 4B is Apache-2.0. LTX-2 Community License (free under USD 10M revenue, AI content must be labelled); Wan, Qwen-Image 2512 and
Qwen-Image-Edit 2511, FLUX schnell, Depth Anything Small: Apache-2.0.

Exact file names, models/ folders and node classes of every workflow: `assets/models.json` (machine override: config
`comfy_models`); `scripts/preflight.py` checks a running ComfyUI against them.
