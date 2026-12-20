# Seedance 2.5 on Higgsfield: sung takes from a start image and a piece of the vocal

A hosted model, paid per second in credits. It makes takes that the models on the machine do not reach: full
body, walking, props, a second person, a moving camera - with the character singing. It does not keep time as
exactly as an audio-anchored local model, so the film is made in the cut: short takes, each placed by ear and eye,
slow spots stretched softly (`take_cut.py` of the film-finish block). Found on one whole film (4 min, 51 takes,
2026-11-28); the numbers below are from that film.

**Every job costs credits. Ask the user before every new generation - an image, a take, a probe, an upscale -
and name the price first. One take, look at it, then the next: never a run over many takes without a release.**
Nothing about the account (login, keys, balance) belongs in a project file, a prompt or this plugin.

**In this plugin:** `seedance.py` of this block makes the takes from `<work>/seedance/takes.json` (`cost`, `make`,
`keep`, `probe`, `upscale`, `list`). `make` takes one take and is a dry run that prints the job and its price; it
sends only with `--send --confirm-credits <that price>`. In claudia-music-video a shot gets it with
`"engine": "seedance"`. The rest of this page is what the script cannot know for you.

## The CLI

`@higgsfield/cli` (npm, global). The user logs in once with `higgsfield auth login` and picks the workspace.

- **Call the real binary from a script**: `<npm root -g>/@higgsfield/cli/vendor/hf.exe` (find it next to the
  `higgsfield` shim: `<shim folder>/node_modules/@higgsfield/cli/vendor/`). The `.cmd` shim goes through cmd.exe,
  which mangles a prompt of several lines.
- **A value that starts with `@` is read as a JSON file.** Prompts start with `@Image1`, so every prompt is written
  to a file as one JSON string (`json.dumps(text)`) and passed as `--prompt @takes/01_prompt.json`. Paths are
  relative to the folder the CLI runs in.
- `generate cost <model> <the same options>` is free and gives the price of exactly that job.
  `generate create <model> ... --wait --wait-timeout 30m --wait-interval 10s --json` waits and prints the job as
  JSON: `status`, `id`, `result_url` (download it at once).
- Unlimited plans do not apply through the CLI: every job is charged.

```
hf generate create seedance_2_5 --mode omni_reference --prompt @takes/07_prompt.json --duration 4
   --resolution 720p --aspect_ratio 16:9 --generate_audio true --draft true
   --start-image start/07.png --audio-references audio/07_voc.wav
```

With `omni_reference` the start image is `@Image1` in the prompt, further `--image-references` are `@Image2`, ...;
the piece of the vocal is `@Audio1`.
`--end-image <path or id>` (omni_reference only) fixes the last frame as well. A 12 s morph chain from a close-up
start image (face -> dog -> other dog -> face, then a pull-back to a wider end image) followed both images and a
prompt with second marks on the first try (2026-12-06); the changes came as soft glowing dissolves, not as
shape-morphs.

## What it costs

| Job | Credits |
|---|---|
| Seedance 2.5 draft (`--draft true`; comes out at 480p whatever `--resolution` says) | 3 per second |
| Seedance 2.5 at 480p, no draft (`--resolution 480p`) | 3 per second - the same price as a draft |
| Seedance 2.5 at 720p, no draft | 7 per second |
| Seedance 2.5 at 1080p, no draft | 16 per second |
| a draft made final (`--draft_job_id <id>`) | 16 per second: **always 1080p (or 4K)** - there is no 720p final of a draft, the server overwrites the request |
| `seedance_2_0_mini`, 4 s at 480p | 2 per take (for probing the audio check) |
| GPT Image 2.6 (`gpt_image_2_6`), one start image | 2 (`--batch_size 2` charges two jobs, `--wait` returns one) |
| `bytedance_video_upscale` to 1080p, standard | about 0.2 per second (pro: about 2 per second) |

`generate cost` shows the price of a final only when `--draft_job_id` is part of the estimate. Durations are whole
seconds, 4 at least.

**The route that paid off: draft at 480p, then the upscale.** Draft + final is 19 credits per second; draft + upscale
is 3.2. The upscale (`--video-references <job id or file> --resolution 1080p --model_version standard --preset aigc
--fps 24`) returned the same number of frames at 1918x1080; a take made on Higgsfield is passed by its job id (no
upload). The pro version hardened the skin and made the character look older - compare both on one take before
choosing. A fresh 720p job instead of the draft is a new random take, not a better copy of the draft.
Cut the film from the drafts first; upscale only the takes the cut uses, then cut the same list again from the
upscaled files (`take_cut.py --picture-root`).

## Lip sync

Since 2026-12: with the vocal as the sound track of a black video, passed as a video reference, Seedance kept
our vocal in place. That trick, the script prompt and the choice between Seedance, Wan 3.0 and Happy Wan are in
`references/sung-takes.md`. What follows describes Seedance with the vocal as a plain audio reference.

Seedance does not play the reference: it **sings it again** into its own sound track, and the mouth follows that
track. So the take is in time only as far as the new performance is.

- **The piece of the vocal is exactly as long as the take.** A shorter piece is stretched over the take: 2.4 s of
  singing in a 4 s take put the last word 1.3 s late. Let the piece run on into the next words, name those words in
  the prompt ("after that @Audio1 runs on and she keeps lip-syncing: ..."), and cut before them. With that, 4 s
  takes came out exact to under 0.1 s.
- **One lyric line per take.** Two-line takes of 6-8 s stuttered or repeated words in the second half.
- **Up to about 8 s is safe.** 7 s: exact. 14 s: a constant 0.67 s early (usable: slide it in the cut). 15 s: drifts
  by 0.3-0.9 s - unusable. Takes of 4-6 s still come 0.2-0.4 s early or late (constant); about one in four needs
  another take.
- **Long held words and pauses are sung too fast** ("raus", "Polonaise", a rest between two sentences; whole slow or
  spoken passages are compressed). Fix it in the cut with a soft speed change: the piece enters and leaves at normal
  speed and is slowest in the middle. A hard switch to slow motion reads as a stop.
- Start the piece about 0.2 s before the first word, so a take that comes early still has it.
- A line that never syncs (three tries): let the character be silent and give the eye something else to do, or
  split the line into two takes. A dedicated 4 s take for just the flagged words, started from a frame of the running
  take, came out exact where a slow-down looked bad - but it can also look worse than the soft slow-down: show both.
- Measure on the **picture**: the mouth curve of the take (`mouth.py curve`) against the level of the vocal, per take.
  Comparing sound tracks alone (speech recognition on the take against the song) cannot see a picture that runs
  ahead. Word stamps on held notes are unreliable. Viewers see 0.3 s: do not pass such a take as "usable".
- In slow passages the mouth leads the take's own sound by about 0.3 s: place the picture 0.3 s later there.

## Cashback (offer until 2027-01-01 00:00 UTC)

Checked 2026-12-05 on the user's account: a Seedance 2.5 video paid with plan credits returns "Seedance 2.5 Cashback
Credits" - 50 % on monthly plans, 80 % on Plus/Pro annual, 100 % on Ultra/Max/Team/Scale annual. Takes sent through
the CLI earn it (24 credits spent, 24 back) and the CLI spends it by itself when it covers the whole video (the plan
balance stayed untouched).

- Earning: 480p, 720p, 1080p - not 4K, not a failed video, not a video paid with cashback, bonus seconds or unlimited.
- Spending: only whole Seedance 2.5 videos at **480p or 1080p**; never 720p, Draft, Flash, Edit, Extend, other models
  (MAGI-2), images or the upscale. It never pays part of a video. Cancelling the plan freezes it.
- So during the offer: take normal 480p takes instead of drafts (same price, and cashback can pay the rerolls), or
  spend the cashback on 1080p takes of shots with fast movement or near faces. `account status` shows only the plan
  credits; the cashback balance is in the app (Credits card).
- Whether bought credit packs earn is not stated. The numbers are the user's to decide - ask before every job as usual.
- Confirmed again 2026-12-06: two plain CLI takes (`generate create seedance_2_5 --resolution 480p`, 12 s, no flag)
  left the plan credits in `account status` unchanged; the user saw the cashback drop by 36 per take in the app.
  Higgsfield's own wording: when the cashback covers the whole video it pays first, and the "Free with cashback"
  switch next to Generate turns on (switched off in the app, the video is paid with credits). Check it the same way:
  plan credits before and after the first take, the cashback balance read by the user.

## Spoken scenes (a sketch, a dialogue)

Found on the sketch "Schalter eins" (2026-11, 21 takes, 69 s, two people and a dragon in a cave). A spoken line as
`@Audio1` is treated like a sung one: Seedance **speaks it again**, and with its own timing.

A Seedance 2.6 scene with the dialogue written in the prompt (no `@Audio1`) is written as prose with time anchors:
prompt-factory `references/seedance-2-6-prose.md`.

- **The take does not keep the line's timing.** Silence in front of the line is ignored; speech began 1-3 s into
  the take. Pauses between two sentences came out longer than in the line. The words themselves were kept.
- **So the sound follows the picture.** Do not cut the takes to an approved sound track: measure where each take
  speaks, cut the clean line at its pauses and lay every sentence where the take has it - voice block
  `take_speech.py` (`measure`, `fit`). The shot is a window of the take; the sound track is built from the fitted
  shot files afterwards. The length of the film is known only after the takes are in.
- Tempo changes of the clean line stay within 0.9-1.15. At 1.3 the user heard the voice as sped up; speak such a
  line again with a brisker direction instead.
- **A single needs a strict framing sentence** ("Close-up of her head and shoulders, she fills the frame; nothing
  else of the room is seen") and no props or people outside the frame in the prompt - otherwise the take reframes
  (she sat alone on a bench in a wide shot). A start image is followed loosely as soon as the prompt describes
  things the image does not show.
- **A two-shot with one speaker works**: name who speaks `@Audio1` and write that the other one listens with closed
  lips. A reaction of the listener at the end of the take is acted every time: end the shot before it if the next
  shot shows the same reaction (the user saw him "surprised twice").
- **Walking**: from a start image cut at the waist the two glided; a gait prompt did not help. A start image
  with the whole body and the feet on the ground gave steps.
- **Hands**: look at every finger in the start image. A bent finger in the image stays for the whole take.
- **Several speakers in ONE take work** (two tests 2026-12-05, 8 s at 480p). Two men from two reference pictures:
  each spoke only his own lines. Four people on an escalator from one start image, three of them speaking one after
  the other: every line came from the right mouth, the fourth stayed silent, and the action (she turns and rides
  backwards, the other grabs her sleeve) was played as written. Prompt: describe each person by look and place in the
  image, give every line in quotes with who says it, in order; "whoever is not speaking keeps the lips closed",
  "<the silent one> never speaks". The audio is the lines joined, speech from 0.5 s, near-silent noise in the pauses,
  exactly as long as the take.
- **It speaks slower than the lines given**: 5.9 s of speech with two 0.45 s pauses filled 7.8 s of an 8 s take; a
  second line began 1.3 s later than in the input. Plan about 5 s of speech for an 8 s take.
- **It can change a word**: "Elementar" came back as "Elemental". Run Whisper on every returned track and compare
  word by word, then repair the sound instead of buying the take again (below).
- **Framing from reference pictures alone is its own choice** (a full-body wide shot although the prompt said "hips
  up"; a bow hid a hooded face for the whole first line). For lips that must be seen give a start image with the
  faces near and free, and write no bow or turn-away over a line.
- **Faults of the start image are played for 8 s.** A ceiling panel above a head travelled up the escalator with him,
  legs that sank into the steps in the still stayed sunk, a torso twisted against the hips stayed twisted at the
  start. Check every start image for geometry (feet on the ground, what hangs above heads, body twist) as for
  fingers, and repair or regenerate it before the take.
- No frozen or jumping frames in both takes (frame differences over all 193 frames); the movement calms down in the
  last half second.
- A local upscale (FlashVSR+) of a 480p take looked good on calm pictures; in fast movement fine structure (a
  beard) smeared, because the 480p source is already blurred there. It returned 190 frames for 193 - count frames
  before a frame-exact cut.
- A voice from off is laid over a take without an audio reference (`"audio": false`).
- The takes' own sound (steps, a clatter, a stamp) is usable under the dialogue at 0.14-0.3 of its level, high-passed;
  several takes carried invented music - listen before keeping one. Visible events without a sound of their own (a
  paw hitting the floor, a burst of fire) need an effect laid at the frame where they happen.
- Draft takes are 854x480 at 24 fps, 4 s at least. Show the user the 480p cut before any upscale.

## Repairing a changed word in a returned track

Tried on the escalator take (2026-12-05, "Elemental" -> "Elementar"); the user heard no difference between the two
repairs. The lips follow the take's own sound, so the repair goes INTO that sound at the same place - never swap the
whole track for the input.

1. Split the take's sound into voice and rest (audio-separator, BS-RoFormer, `--cpu` is enough for seconds). Only the
   voice is touched; the room sound of the take runs through.
2. Measure the place in the take's voice and in the clean line: Whisper word times plus the loudness envelope for the
   real start and end of the sentence (Whisper put the first word at 0.00 although speech began at 0.98 s).
3. **First choice - only the wrong word:** cut the word from the clean line, bring it to the length of the take's
   word with `atempo` (pitch stays; here 1.04), match its RMS to the take's voice at that place (the clean line was
   about twice as loud: x0.56), 12 ms fades, mute the take's voice under it, add the rest back.
4. **Fallback - the whole sentence:** the same with the complete line over the sentence's span (here tempo 1.135,
   level x0.52). Use it when the word alone leaves an audible seam (the voice changes inside the sentence), when
   several words of one sentence are wrong, or when the word boundary cannot be found cleanly.
5. Check: Whisper on the repaired track must give the right words, each within ~0.1 s of its old place (0.06 s here).
   Keep the tempo change within 0.9-1.15; beyond that take the shot again or speak the line again.

A repair only fits words that look alike on the lips (one sound at the end of a word here). A different word, a
missing or an added one moves the mouth differently - that is a new take.

## The audio check: status `nsfw`

A job can end with `status: "nsfw"` and nothing else: Higgsfield gives no reason. A rejected job is refunded
(`ip_detected` likewise; an unchanged retry of that one passed).

- **The piece of audio itself is checked.** A harmless prompt plus 2 s of the isolated voice was rejected; the same
  image with stage directions and no audio passed; the written lyric without audio passed. Speech recognition heard
  nothing offensive in the piece.
- The check judges the whole piece and flips when its start or end moves by 0.2 s. What worked: other boundaries
  for the piece (start earlier in the line before, end later), or a silent take for that line. The full mix instead
  of the isolated voice was rejected as well.
- **Probe with `seedance_2_0_mini`** (2 credits for a passing 4 s probe): it rejects the same pieces. A piece that
  passes on mini can still fail on 2.5.
- A word in the lyric looked like the cause once and was not proven to be. **Do not reword a prompt or a lyric to
  get past a filter on your own initiative.** Report the rejection with what was probed, and let the user decide.

## Prompts

Free scenes and multi-shot prompts without singing (template, reference tags, audio notation): the
prompt-factory block's `references/seedance-prompting.md`. This section is for sung takes and wins over it.

Shape that worked: who is in `@Image1` and that they sing `@Audio1`, with the lyric quoted; framing and camera; the
character description again in full (wardrobe, microphone, hair); then the beats with take seconds
("1.3 s: "bin" - she walks towards the lens"); then who does not sing; then "One continuous take, no cuts. No text,
letters or logos anywhere; paper and screens stay blank."

- **Words of the lyric get acted out.** A line with "grinst" gave an unnatural grin: write "never smiles".
- **Mouths move in pauses.** Write "lips pressed together in the pause"; for other people in the picture "the
  dancers keep their mouths closed", "only she sings".
- **Lock the camera** ("locked camera on a tripod") ONLY when a prop must stay in place (with a walking camera a
  pile of paper travelled along) or the shot is meant to be calm. As a default it makes the film stand still - see
  "Movement" below.
- **A new angle needs its own start image.** A reference image without a start image copies the framing of the
  reference, and cuts between such takes are jump cuts. A face-only reference loses wardrobe and microphone: the
  reference is a full picture of the character in the look of the film.
- **A continuation take starts from the frame the cut leaves on** - that exact frame of the running take, not one
  half a second later (people jumped at four cuts). Such a take comes back **re-framed**: the start frame fills only
  the top left part of the new take (841x464 of 854x480, the same in every case); crop it back in the cut (`"fit"`
  in `take_cut.py`). Enter it at its frame 0, and expect its first ~8 frames to be soft.
- Extension mode (`video_extension`) returns only the new part. Its first frame continues the source, but it cut to
  a new angle when the source ended with the person leaving the picture: end part 1 in a pose part 2 can continue.
- Start images (GPT Image 2.6): the first reference is a correct full still of the character; sides are given both
  ways ("on her right cheek, which is the LEFT side of the picture"). A second character needs both reference
  photos and the full face text, or he drifts. Stills from another image model do not match the look: do not mix.

## Movement

Seedance moves exactly as much as the prompt asks for. A scene of five takes (motorcycle rescue, 2026-12-13) came
back with three stills: each of the three prompts said "locked camera on a tripod" and held only looks, a turned
head, one step. The user: "far too little movement". The same three start images with rewritten prompts moved.

| take | first prompt | motion | rewritten prompt | motion |
|---|---|---|---|---|
| man with shopping bags | stands, stares back, one step; tripod | 0.9 | spins around, bags tear, runs at the camera, arm up; handheld camera tracks backward in front of him | 7.7 |
| woman on the motorcycle speaks a line | holds her hand out, speaks; tripod | 0.2 | blips the throttle, glance over the shoulder, wheel spins; fast push-in to her face, whip to the side | 7.8 |
| two people riding | "rides, looks ahead"; camera rides alongside | 5.2 (only the lamps streak) | leans into a curve, accelerates, ducks; camera swings from the front to the side | 10.7 |

(motion = mean grey difference per frame at 160x88, `take_motion.py`; the claudia.gallery films read 15-20, a film of
tripod takes 1.6.)

- **A timed chain, not a state.** "0-1 s: ... 1-2.5 s: ... 2.5-4 s: ..." with one whole-body movement in every
  step: run, spin around, lean, tear, drop, duck, accelerate. Looks, a turned head, a nod and a smile are not
  movement. About one whole-body movement per 2.5 s.
- **The camera gets its own timed move**: "fast dolly push-in from the medium shot to her face during the first
  three seconds", "handheld, tracks backward in front of the running man", "swings in an arc from the side to the
  front". A camera that "rides alongside" a figure that only sits gives a still with a moving background - the
  number looks fine (5.2) and the picture is dead, so look at the strip too.
- **The start image decides half of it.** A start image of a posed, settled figure (seated, hand out, standing with
  bags) wants to stay posed. Where the shot is action, make the start image a moment IN the movement (mid-stride,
  leaning, hair flying), not the moment before or after.
- **Motion that Seedance plays slowly gets sped up in the cut** (a motorcycle arriving out of the haze looked like
  slow motion; 1.6x was right). Never the other way round. Speed up with `step_check.py --speed <s>` (RIFE), not
  with `setpts` + `fps=24`: dropped frames stutter in every camera move.
- **The spoken or sung line survives movement**: the take with the push-in and the glance over the shoulder spoke
  its line as written. For long sung lines the rules of "Lip sync" still decide how much the head may travel.
- **Check before the take and after it:** `prompt-factory/scripts/factory.py lint` (rules
  `locked-camera-idle-figure` = stop, `motion-budget` = warn) on the prompts, then `take_motion.py` on the pilot take. A
  take that reads STILL is not shown to the user as a result; rewrite the prompt first. A shot that is meant to stand
  still gets `"calm": true` in the plan - a decision, not a default.

## A flight through a place (start and end image)

The way out when a local start-image model cannot hold a place through a long camera move: H3 with only a start
image flew from a balcony into a living room and arrived in another room ("Advent bei uns zu Haus", 2026-12). One
Seedance take with both ends fixed held it on the first try:

```
hf generate create seedance_2_5 --mode omni_reference --prompt @takes/E01_prompt.json
   --start-image bilder/E01.png --end-image bilder/E02.png --image-references bilder/room.png
   --duration 9 --resolution 480p --aspect_ratio 16:9 --generate_audio false        (27 credits)
```

- **The end image is made from the start image** (and the place picture) as references. An end image generated on
  its own looked back at the balcony instead of into the room, and had to be made again.
- **The prompt is the route in timed steps**, naming what passes the lens and on which side ("0-2.5 s: sinks through
  the snow, glides OVER the top of the railing, never through the bars ... 7.5-9 s: settles just above the table,
  exactly as in the end image"), then one camera sentence: "smooth, steady forward flight at constant medium speed
  like a small drone, slightly descending, no shaking, no zoom". "No people anywhere" kept the room empty.
- **Generate it longer than its place and speed it up** (9 s for a 6.9 s place, 1.3 x) - with
  `step_check.py --speed 1.3`. The take had 29 skipped frames of its own in 216 steps; dropping frames on top of
  that put a stutter into the finished film that the user noticed.
- 480p is enough for a flight when it is upscaled before the cut (FlashVSR+ to 2048x1152); it was the only take of
  that film that needed upscaling.
- A title can ride on the flight: `film-finish/scripts/lights_text.py` (lettering of fairy lights the camera flies
  through), see `film-finish/references/lights-text.md`.

## When the CLI stalls

- **`higgsfield` hangs on an upload or a `generate` without creating a job** (seen three times in one evening on
  uploads of takes for the upscale). Nothing is charged. Stop that process and run the same call
  again; give every call a timeout.
- Stopping `hf.exe` by name stops every waiting call of the machine, also another take that is still being made.
  The job itself goes on at the service: find it with `generate list` and fetch the result when it is done.
- HTTP 520 on an upload: the same call passed on the second try.
- `account status` prints the user's e-mail address: do not copy that line into a log or a report.

## The sound of the takes

Each take has its own sound track: the voice sung again plus the noises of the action (paper, steps, a phone).
`seedance.py` also saves it as `<take>_d<n>_model.flac` next to the take and next to the delivered copy - the
same name the local H3 engines use, so a later step finds the model's sound without opening the mp4.
Splitting the voice off leaves a usable effects track, but Seedance invents a beat in some takes, which lands in
it. So never mix a whole track: let only chosen windows through, high-passed, and start them quiet (the first
levels were about 12 dB too loud). Slowed pieces stay silent - a stretched noise sounds wrong. film-finish
`take_fx.py` does this on the cut list of `take_cut.py`: `split`, `build`, `candidates`, then the user's choice, `mix`.

## The cut

Every "jump" the viewer found was the cut, never the take. `take_cut.py` of the film-finish block holds the rules:
pieces on the film's frame grid, pieces of one take joined on frame numbers, retimes on whole source frames with
`fps=24:round=up`, never a piece padded with its last frame, the frame count checked after every cut. Before
showing a cut run its `seams` and `freezes` reports; `trace` shows which take frame every film frame is.
Overlays that must pass behind a person (a clock on the wall behind her hand): gag key `"behind": true` in
film-finish `overlays.py`, with masks from `near_masks.py --frames ... --ref x y` of this block.

```
uv run "<plugin>/skills/film-finish/scripts/take_cut.py" cut takes_cut.json
```
