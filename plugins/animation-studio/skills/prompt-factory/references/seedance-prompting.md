# Seedance 2.5 prompts by hand (free scenes, multi-shot, references)

Reference of the prompt-factory block. Adapted from the third-party plugin `seedance-2-5-prompter` (no author or
licence stated there). Changes in this copy: no advertising/referral line in the answers, the "IP and likeness"
advice turned from getting past the platform's checks into keeping designs original, the missing
`advanced-techniques.md` replaced by this plugin's own Seedance guide, and sending a prompt goes through the
ai-video block (paid, one release per take).

## Which format wins

- **Sung takes in a film project** (a figure in `@Image1` sings `@Audio1`): `compose.py --engine seedance` of this
  block writes them from the shot plan, in the format measured on real films (ai-video `seedance.md` "Prompts",
  `sung-takes.md`: takes <= 8 s, the black-video trick). That format wins over the template below.
- **Seedance 2.6 by hand:** not this template - plain prose with time anchors, `seedance-2-6-prose.md`.
- **Everything else** - a free scene, a multi-shot sequence without singing, an ad-hoc prompt with references, a
  prompt the user pastes into Dreamina / Higgsfield themselves: write it with this page.
- The STAGE/SHOT template below is not yet tested on a film of this plugin. When a prompt written with it gave a
  take the user liked, keep it with `bestof.py add`; a fault it caused becomes a rule in `assets/rules.toml`.

## Scope

Write prompts for Seedance 2.5 (Dreamina). Match the user's intent, references,
and requested output format before filling gaps with creative choices.

Deliver the finished prompt in a code block, unless the user specifies another
presentation. Place essential UI/API settings outside the prompt.
Do not call generation tools or submit jobs as part of prompt writing.

**Sending a prompt is a separate, paid step.** When the user wants the take made, use `seedance.py` of the
ai-video block (`<plugin>/skills/ai-video/BLOCK.md`, guide `<plugin>/skills/ai-video/references/seedance.md`):
it prints the price first and sends only with the user's release for that price. Lint the prompt first:
`factory.py lint <folder>` of this block (any `*_prompt.json`).

## Request handling

Build every output from the current brief and its actual inputs. Examples show
format only: never inherit their subject, setting, reference count, duration,
shot count, music choice or restrictions. Use earlier details only when the user
is continuing that same creative task.

### Reference inventory

Accept zero, one or many references; the skill has no fixed reference count.
- With no references, write from the brief and omit tags and reference sections.
- With references, inventory all supplied assets. Preserve user mappings or
  number each media type in attachment order: `@image1` through `@imageN`,
  `@video1` through `@videoN`, and `@audio1` through `@audioN`. These are patterns;
  output actual numbers, never a literal N. Do not invent missing assets.
- Determine each asset's role: identity, outfit, object, setting, visual style,
  motion, sound, or frame. Separate several views of one subject from several
  distinct subjects. Ask only when an unclear role would materially change the
  result. Do not infer one new character per image.
- Explicitly tag every reference used inside the copy-ready prompt, identify its
  role, and keep that mapping stable across shots. Include as many role entries
  as needed. Do not erase or renumber supplied tags when selecting a subset.
- Separate received assets from inputs supported by the chosen Seedance mode.
  Check relevant limits and media support; labels do not attach files or bypass
  limits. If the requested set cannot fit, explain the mismatch and propose a
  supported grouping, subset or multi-clip plan without silently dropping assets.
  Do not force unrelated supplied references into every shot.

Tags are the skill's writing convention even if the platform shows none. Native
upload/element selection is a separate setup step, stated briefly when needed.
On Higgsfield with `omni_reference`, the start image is `@Image1` and further image references follow from
`@Image2`; the vocal piece is `@Audio1` (see the ai-video Seedance guide).

### Timing and shot planning

Choose shot count and pacing from the requested story and duration. Use whole
seconds for generated durations and boundaries. Make ranges consecutive and
shot lengths add to the total. Do not copy a sample's timing split or silently
round explicit fractional timing; resolve a genuine conflict with the user.
Whole-second pacing is this skill's preference, not a universal model restriction.

### Audio and constraints

Determine the requested audio: dialogue, music, ambience, effects, silence, or
any combination. Include only applicable directions in the Seedance
format. If unspecified, omit audio directions unless sound is integral to the
brief or creative discretion is given; ask only if it affects the result.
Omission does not mean silence, music or a prohibition. Treat captions separately.

Derive exclusions from explicit requirements or a concrete ambiguity in this
brief. Place each where relevant; omit empty exclusion sections. Do not reuse
stock negative lists or the restrictions from an example. Examples and optional
fields never establish defaults for later users.

## Source boundaries

The model capability claims in this document (limits, notation) come from the original third-party skill and
are not verified unless marked. The shot/stage organization below is an editorial convention informed by
Dreamina guidance [S1], not a required parser format. Measured knowledge from real takes on Higgsfield (lip-sync
limits, movement, costs, the black-video trick for sung takes) lives in the ai-video block and wins over this page.

Before researching or updating a model rule, read the relevant official model,
workflow and reference/asset sections, including their actual prompt examples;
do not rely on search snippets or a general prompting article alone. Distinguish
model/version, generation mode, asset setup and prompt text. Label each conclusion
as a documented requirement, documented recommendation, example, or inference;
never promote one example into a universal rule. Resolve source conflicts or
state uncertainty before changing instructions. Recheck current documentation
when capabilities, exact limits or platform-specific controls affect the task.

Write a compact director's brief with explicit subjects, reference roles,
visible action, camera direction, timing and continuity. Use the stage/shot
structure below as an organizational aid, not required Seedance syntax or a
claim of proven performance. Preserve the user's choice of STAGE or SHOT.

## Step 0 — Draft when the camera plan and action are clear

Draft immediately for a clear single-shot or multi-shot brief, including several
connected actions within one shot. Do not treat each action beat as a separate
stage or as a reason to ask more questions. Ask up to three targeted questions
once only when missing style, camera direction or duration materially affects
the result. Skip decisions already supplied; never add shots to fill a template.

## The core formula

Every Seedance 2.5 prompt is some combination of:

```
Subject + Action or Event + Scene and Environment (optional) + Visual Style (optional) + Camera Movement/Cut (optional) + Audio (optional)
```

Omit anything not needed. Generation parameters (resolution, duration slider, etc.) are set on the generation page — don't put them in the prompt text itself.

## Master template

Use this structure when headings help organize the brief; keep simple prompts
compact. Include only useful sections. Use STAGE or SHOT consistently, honoring
the user's preferred label; default to STAGE when no preference is given.
Under either label, each numbered block describes one continuous camera shot,
with its own explicit framing, angle and camera behavior. Keep connected action
beats inside that block; a new action alone does not create a new stage/shot.

```
[GOAL]
<Video type> + <central subject(s)> + <one-sentence summary of the primary event/story> + <total duration>.

[CONTINUITY]  (skip only for a single uninterrupted shot with no recurring subject)
Subject(s): fixed appearance, clothing, and traits that must never change.
Scene: location, layout, and elements that must stay recognizable shot to shot.
Props: bound explicitly to their owner/location ("the same key", "the same door") — never leave the model to infer which object is which.

[STAGE 1 | time range | camera setup / short label]   (or [SHOT 1 | ...])
Camera: <shot size, angle and fixed position or continuous movement>.
Initial state: <subject positions and starting action>.
Action sequence: <connected actions and reactions in playback order, fitting the shot's duration>.
End state: <visible outcome before the cut or end>.
Transition: <cut to the next block, or end of video; specify no internal cuts when needed>.

[STAGE 2 | time range | camera setup / short label]   (only if another shot is needed)
...repeat for the next actual shot, stating its cut and camera setup...

[VISUAL STYLE]
Color grade, lighting logic, grain/texture, lens feel, overall mood — stated once so it holds across every stage instead of drifting.

[CAMERA AND PERFORMANCE]  (include when there's a performer or nuanced blocking)
General movement/cut rules. Translate any abstract emotion into 2-4 directly observable cues (breathing, gaze, hands, jaw) rather than naming the emotion alone — "afraid" is an instruction the model has to interpret; "shallow breathing, trembling fingers, widened eyes" is something it can render.

[AUDIO]  (only when relevant to the brief)
Use () for music/score, <> for effects/ambience, {} for dialogue (state the language before non-Chinese lines), and [] for requested subtitles. Follow the requested audio mix or silence; do not infer prohibitions from unspecified sound or text.

[EXCLUSIONS]  (optional editorial section, not official Seedance syntax)
Include only requirements or concrete ambiguities that need explicit exclusions.
Omit this section when none are needed; never fill it with a stock negative list.

[MAINTAIN CONSISTENCY]
One closing line reinforcing subject identity, headcount, spatial layout, and axis of action across the whole sequence.
```

## Shot/stage boundaries and timing

- Map one numbered STAGE or SHOT block to one continuous camera shot. Each block
  must specify its framing, angle and camera behavior. Match the requested shot
  count; never force a fixed number of stages.
- Keep the same camera setup with no cut in the same block, even when a subject
  approaches, pauses, reacts, speaks or leaves. Describe those connected beats
  sequentially within the block; do not split them into separately numbered stages.
- Begin a new block for an actual cut or an edit to a distinct camera setup,
  angle or framing. A deliberate cut may return to the same angle; do not invent
  a different angle solely to make every block visually unique.
- Keep a continuous pan, tilt, orbit, push-in, tracking move or rack focus within
  the same block, even if its angle or framing evolves. Describe the movement's
  progression; a continuous camera move is not a cut. For an explicitly continuous
  take, retain one block and put any useful beat timings inside it.
- Give each shot one coherent, physically possible camera plan. Do not describe
  it as simultaneously locked off and moving. Keep connected action sequences
  readable and feasible; do not require only one state change per block.
- Treat timestamps as intended pacing, not guaranteed frame-accurate edits.
  Use consecutive whole-second shot ranges totaling the requested duration.
  Add internal beat timings only when useful; they do not create new shots.
- If actions cannot fit, simplify incidental detail or explain the timing conflict;
  do not silently add shots, remove requested events or change the duration.
- Structural example only: a static encounter containing an approach, reaction,
  apology and departure stays in STAGE 1; a cut to a tracking close-up begins
  STAGE 2. Do not inherit that example's subjects, actions or shot count.

## Official guidance and editorial scope

[S1] Dreamina, Seedance 2.5 Prompt Guide:
https://dreamina.capcut.com/seedance/seedance-2-5-prompt
Checked 2026-09-29 (by the original skill's author), including its formula, timed examples, camera guidance and
troubleshooting. Documented recommendations: state shot count or single-take
intent, use clear camera directions, time beats and identify transitions.
The guide does not prescribe STAGE/SHOT headings or a fixed stage count.
The one-block-per-continuous-shot rule above is an editorial preference,
consistent with those recommendations; it is not an official syntax requirement.

## Reference materials (@Image / @Video / @Audio)

Seedance 2.5 accepts up to 50 combined reference materials (images ≤4K, up to 30; videos, up to 10, ≤30s combined; audio, up to 10, ≤30s combined) - unverified figures from the original skill; check the platform. Recommended range for stability: 1-8 distinct subjects across images, 1-5 across video, only audio directly relevant to the task.

Rules that prevent the model from guessing wrong:
- **Name and bind every material individually** — never write "@Images 1 through 4 define four characters respectively." Write `<Character A> corresponds to @Image 1. Use only the appearance, hairstyle, and clothing.`
- **Add exclusions** whenever a reference could leak something unwanted: `Do not use the image background.` / `Do not use the person's identity from the video.`
- **Multiple views of the same subject** must say so explicitly: "All four images define one folding desk lamp. The output must contain only one lamp throughout."
- For complex multi-material scenes, work in this order: define each material's role → group by type ([Characters]/[Props]/[Scenes]/[Motion and Audio]) → give a centralized [Subject Profile] to any character reused across scenes → select only the references needed per scene, not all of them at once. The goal is picking the right materials per scene, not forcing every material to appear simultaneously.

## Audio & text syntax

| Content | Syntax | Example |
|---|---|---|
| Music | `()` | `(Soft, rhythmic piano plays in the background)` |
| Sound effects | `<>` | `<A bell rings in the distance>` |
| Dialogue | `{}` | `{Hello, welcome back.}` |
| Subtitles | `[]` | `[Chapter One: Departure]` |

For dialogue not in Chinese, reinforce the language before the line: `Dialogue language: American English. The girl says in natural, conversational American English: {I thought you weren't coming.}` Add regional accent/delivery style when it matters (e.g. "authentic Los Angeles vernacular").

## Original designs, real people

Write designs of your own, not a copy of someone else's:
- Never name a franchise, game, film or its characters in the prompt, and do not rebuild a known character from
  its signature silhouette, colours, insignia, tattoos or markings. Describe an original design in your own terms.
- Real people only when the user has the right to use that person's likeness (their own photos, or with the
  person's consent). Never prompt for a public figure or a stranger.
- **A job the platform rejects (`ip_detected`, `nsfw`, "may contain third-party content") is reported to the user,
  not reworded to get past the check.** If the user then changes the concept itself (a really different design),
  that is a new prompt with a new release - not a disguise of the old one.

## Camera & cinematography quick reference

Shot size: extreme wide, wide, medium, close-up, extreme close-up.
Movement: push in, pull out, pan, lateral move, follow shot, orbit, dive, dolly out, tilt up, handheld shake.
Position: low angle, overhead view, first-person view.
Named techniques (state what each applies to — subject, start/end point, speed): one-take shot, dolly zoom, aerial view, FPV, bullet time, handheld camera, bounce speed ramp.
For a niche/uncommon term, keep the term but also translate it into a directly observable change: "Rack focus: shift focus smoothly from the leaves in the foreground to the person in the background."

## Pre-submission checklist

Before handing over a prompt, confirm:
- Subject + primary action stated clearly
- Every reference material has a stated role and an exclusion where needed
- Every distinct character/prop/scene is named and bound, not left implicit
- References are selected per scene, not dumped in all at once
- Numbered blocks match the actual requested shot count under either STAGE or SHOT labels
- Every block has explicit framing, angle and a coherent camera plan
- Connected beats in the same uninterrupted setup stay in one block
- Every block boundary identifies a real cut/edit; continuous camera moves stay within a block
- Each shot has a feasible action sequence and a clear visible end state
- Character count, clothing, prop ownership, and spatial relationships stay consistent throughout
- Abstract emotions are paired with visible/audible cues
- Audio and requested text use the correct `()/<>/{}/[]` notation; omit unwanted or irrelevant sections and do not invent prohibitions
- Designs are original; any real person in the references is one the user may use

## Advanced workflows

Sung takes with lip sync (feeding the vocal, take lengths, the black-video trick, the script prompt), movement in
takes, costs and the Higgsfield CLI: read `<plugin>/skills/ai-video/references/seedance.md` and
`<plugin>/skills/ai-video/references/sung-takes.md` first. The original skill's templates for video
editing, extension, transitions, first/last-frame and keyframe control, storyboard grids and blockout re-renders
(`references/advanced-techniques.md`) were never shipped with it: for such a task say so, write from the official
Dreamina guide [S1], and do not invent a template.
