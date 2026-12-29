# Higgsfield: which model for what, media roles, workflows

A lookup page for the hosted models on Higgsfield that this plugin does not drive with its own script yet.
The sung takes have their own pages: `seedance.md`, `magi2.md`, `muse.md`, `sung-takes.md`. Read this page when a film needs
something those do not cover: a location still, a character sheet, a sound effect, a 3D prop, a fix inside a
finished take, another aspect ratio.

Source: the model catalogue, media roles and workflow notes of the skill `higgsfield-generate` v0.14.0 in
github.com/higgsfield-ai/skills (MIT licence, Higgsfield), checked against the user's CLI 1.2.2 on 2026-12-20
(`model get`, `workflow get`, `generate cost`). The prices below come from `generate cost` on that day. They are
estimates; check again before a job. Nothing on this page has been tried in a film yet, unless a line says so.

**Our rules come first:**

- Every job costs credits. Ask the user before every new generation and name the price from `generate cost`
  first. The source skill says to submit at once without estimating cost. We do not do that.
- A job the service rejects (`nsfw`, `ip_detected`) is reported to the user, never reworded to get past the
  filter. The source skill says "rephrase". We do not do that.
- Prompt length: the source skill says to keep prompts under about 200 tokens. That holds for stills. Sung
  takes use the long script prompts of `sung-takes.md`.
- Sung, lip-synced takes: the model choice of `sung-takes.md` (Wan 3.0, Happy Wan, Seedance with the black-video
  trick), not "Seedance 2.5 for everything".
- Nothing about the account (login, keys, balance) belongs in a project file, a prompt or this plugin.

## Looking things up (free)

The binary and the `@` rule are in `seedance.md` "The CLI". These calls cost nothing:

| call | gives |
|---|---|
| `model list` (`--json`) | every model id with its type (image, video, audio, 3d) - about 160 |
| `model get <id> --json` | parameters with enums and defaults, which media roles the model takes |
| `workflow list` / `workflow get <name> --json` | workflows (draw_to_video, reframe, Cinema Studio ...); these are not in `model list` |
| `generate cost <id> <options>` | the price of exactly that job |
| `generate cost workflow <name> --duration N --resolution R` | the price of a workflow job (not `generate workflow cost`) |

Trust `model list` over memory or this page: a model can be renamed or added. Seedance 2.6 was announced on
2026-12-18 but is not in the list of CLI 1.2.2.

## Models worth knowing for our films

| job | model id | price 2026-12-20 | notes |
|---|---|---|---|
| empty location / set, no people | `soul_location` | 0.12 per image | prompt only, no references; aspect ratios up to 21:9 and 9:21, fixed size per ratio. Before a new location image, check the scene's existing ones (ortsbilder rule) |
| character sheet, face from reference photos, face edit on a photo | `seedream_v5_pro` | 2.5 at 2k | up to 10 image references, `1k`/`1.5k`/`2k`, `remove_bg`, `is_inpaint` + mask |
| general still, lettering, edits, start images | `gpt_image_2_6` | 0.75 at 1k/low, 2 at 2k/high | up to 16 references; `quality` low ... max, `resolution` 1k/2k/4k, `background transparent`. Used for the LGTM start images (`seedance.md`) |
| animated GIF or SVG | `gpt_image_2_6` with `--output_format gif` or `svg` | as above | set the format before the job; a prompt that says "GIF" still gives a PNG. GIF: `--size`, `--frame_count`, `--frame_duration_ms` (default 288x288, 9 frames, 200 ms). SVG takes no references |
| cartoon or drawn characters | `nano_banana_flash` (Nano Banana 2) | 2 at 2k | the id `nano_banana_2` is Nano Banana **Pro**, not 2 |
| sound effect, ambience, foley | `seed_audio` (1.0), `seed_audio_1_5` | 0.1 / 0.08 per job | text to audio, optional `--audio-references` or `--image-references` (not both). 1.5 has `--mode generate\|video_translation\|stem_separation` and `--target_language` (de among them): a dubbed voice track or stems from one audio file. Compare with the sounds from the takes (`film-finish/take_fx.py`) and earshot before using |
| a 3D prop or figure from pictures | `multi_image_to_3d`, `meshy_v7_1_multi_image_to_3d` | 20 / 39.25 per model | 1-4 views of the object -> GLB. Meshy 7.1: `enable_rigging` with `skeleton_template` `blender_rigify_basic` / `mixamo` / ..., `topology quad`, `target_polycount`, `enable_pbr`. Only for a real mesh; a picture that looks 3D is an image job |
| a video in another model's look | `cinematic_studio_video_4_0` (Cinema Studio 4.0) | 35 per 5 s at 720p | modes `t2v` / `omni_reference` / `video_edit` / `video_extension`, camera, lens, light, genre and era presets, sound on by default. Not in `model list`, find it with `workflow get` |
| reference video, edit, extend | `gemini_omni_flash_1_2` | 18 per 8 s at 720p | modes text-to-video / image-to-video / reference-to-video / edit / extend, up to 4k; 16:9 or 9:16 only |
| a singer who dances and gestures to our vocal | `muse_video_2_0` | 8 per 8 s (720p only, 2026-12-26) | up to 20 images, 5 videos, 5 audio files; recipe: `muse.md` |
| for comparison | `seedance_2_5` | 56 per 8 s at 720p | details, cashback and lip-sync limits: `seedance.md` |

**Soul Cinema (`soul_cinematic`, 0.12 per image, 2026-12-23) and light:** say positively where the light comes from ("glowing
in warm gold light") and ask for symmetry where the place has it. Long lists of what stays dark made the picture black
(one concert hall).

Other ids in the list, not profiled here: `kling3_0`, `kling3_0_motion_control`, `veo3_1`, `minimax_h3`,
`minimax_h3_max`, `happy_horse_video`, `happy_wan_prime`, `wan3_0_prime`, `grok_video_v15_lite`, `seedance_2_0`
(the only Seedance with 4K), `minimax_h3_image`, `image_decompose`. Run `model get` before the first job with one.

Not for our films: Marketing Studio (ads, avatars, products), the Virality Predictor (`brain_activity`), Soul ID
training, the brand and website skills of the source repo.

## Media roles

Each model takes a fixed set of media slots; `model get <id>` shows them. A media flag takes a local path (the CLI
uploads it) or an id: an upload id or the id of an earlier job, so a finished take can be the input of the next
job without downloading it. The CLI refuses unknown roles before sending.

| model | slots |
|---|---|
| `seedance_2_5` | `start_image`, `end_image`, `image_references`, `video_references`, `audio_references` (`--mode omni_reference`; `t2v` takes no media) |
| `muse_video_2_0` | `image_references`, `video_references`, `audio_references`; no start slot. Send references (face sheet, costume, empty place), not a finished start picture: `muse.md` step 3 |
| `seedance_2_0` | `image`, `start_image`, `end_image`, `video`, `audio` (audio as a media role, no `--generate-audio`) |
| `cinematic_studio_video_4_0` | `start_image`, `end_image` (omni_reference only), `image_references`, `video_references`, `audio_references` |
| `gemini_omni_flash_1_2` | `start_image`, `end_image`, `image_references`, `video_references`; do not mix frame slots with reference slots |
| `gpt_image_2_6`, `seedream_v5_pro`, `nano_banana_flash` | `image_references` (short form `--image`, repeated) |
| `seed_audio`, `seed_audio_1_5` | `audio_references` or `image_references`; 1.5 also `video_references` |
| `multi_image_to_3d`, Meshy 7.1 | `image_references` (1-4) |
| `soul_location` | none, prompt only |

## Workflows: fixing and reframing finished takes

Workflows are jobs of their own (`generate workflow <name> ... --wait`); the result comes with `generate get <id>`.

**`draw_to_video`** (Draw To Edit): change a finished take from one painted-over frame. Input in CLI 1.2.2:
the take (`--video`), exactly one painted-over frame (`--image`), what should change (`--prompt`), optional
`--resolution`, `--aspect_ratio`, `--generate_audio` (off by default), `--enhancer` (on by default). Price 26
credits for 5 s at 720p. Worth a test where a take is good except for one thing: a wrong sleeve, the headset on
the wrong cheek, Paul's ears standing up. The alternative so far was a new take. Check the result like a new take:
lips, faces, frame steps (`step_check.py`).

The source skill also names `--sketch` and `--timestamp <second>`; `generate workflow draw_to_video --help` of CLI
1.2.2 lists neither (only an untyped `ref_image` object). How the service learns which second the frame belongs to
is untested - find out on the first trial and write it here.

**`reframe`**: the same take in another aspect ratio (`--aspect_ratio 9:16`, required), optional `--resolution`,
`--start-image`, 1-2 `--image` references. Price 99.75 credits for 8 s at 1080p: a whole film in 9:16 this way is
expensive. Crop and track locally first; reframe is for single shots where a crop loses the figure.
