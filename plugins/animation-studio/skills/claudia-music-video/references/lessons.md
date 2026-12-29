# Lessons from Europe 2031 (studio, V1 -> V2) and Europe 2031 - Live

| rule | why (what happened) |
|---|---|
| Never "young" in a prompt; write "28-year-old" / "late twenties" | image models drift her teenage |
| Identity text unchanged in every prompt; streak mentioned once | rewording or repeating gave two streaks |
| Mic: "single thin beige headset microphone, boom along her right cheek"; mic negatives always | "thin headset microphone" alone changed mic count, colour and side between clips; one S2V clip gave her a handheld mic (rejected) |
| Check start images for TWO microphones (canon.py mic test) | Qwen-Edit drew a boom on both cheeks in half of the variants despite the negatives (Europe 2031 V2 start images 4/7/27/40, plugin test 2 of 4) |
| Repair a two-mic start image by retouching the WRONG boom only (mask + OpenCV fill + FLUX refine on the mask), Qwen-Edit only as second try | the reference V5 repair (Qwen-Edit "change only the microphone" on the whole image) still left two mics on live start 17; the retouch changes only the masked pixels (face, streak, correct mic stay identical); clean when the boom lies on skin (2/6 test images), a visible patch where it crossed the hair edge or a 3/4 jaw - so every repair is checked by eye (mic_repair test 2026-11-14) |
| Mic repair is opt-in; a failed mic check = more frontal start variants | lgtm_nc: head turned to the image left put the boom on the visible wrong cheek in 19 of 38 shots; of 6 repaired images 3 kept a grey patch or a boom rest, one lost the mic |
| Two references for close/medium start images (face + streak close-up), one for wide | single reference produced the double streak; the close-up fixed it |
| LTX positive prompt never "no text"; text/letters/logos only in the negative prompt | V1 moving clips 01/06/11 painted garbled letters; re-rendered clean with text only negative |
| Every video prompt has ONE light sentence matching its start image | clip 21 jumped to another scene without one |
| Screens and projections: "no person / no face on the screen" in the negative | live clip 28 turned a projection into a face - Christian would no longer be anonymous |
| LTX seeds vary a lot: 2 seeds per sung shot, 4 for weak ones; pick by measured lip score | same shot ranged from r 0.10 to 0.58 across seeds |
| Reject clips whose mouth stays closed (range < 0.1) | shot 34 V1: mouth practically shut (range 0.005) |
| Apply the measured lag: lag > 0 = mouth late, show dt = +lag/24 later (only when it gains >= 0.08) | V2 shots 35/52/57 gained 0.15-0.5 with +3 frames |
| LTX clips start 0.25 s before the shot; the picture is placed 1 frame later | LTX starts sluggishly from the still; decoded picture ~50 ms early |
| S2V only for single expressive moments < 4.7 s | S2V clips 7 and 49 were expressive but off the words (r ~ 0); long runs drift to profile |
| Moving stills (LTX on the instrumental) instead of Ken Burns | V1 was 48 % stills with parallax - too static; V2 had 1 still left |
| Instrumental from Demucs (or a stem mix), not song minus vocal stems | mastered song != sum of stems: subtraction keeps vocal residue -> LTX makes people sing |
| Loud choruses: measure against Rhubarb AND loudness (`--curve mix`) | separated vocals carry choir/bleed; Rhubarb alone gave negative r for good lips |
| From behind, the streak is on the image right | live start images 36/66 had it on the wrong side |
| Label the film as AI-generated; credit "Claudia by anabology" | LTX licence; plugin rule; Claudia's licence asks for it |
| ComfyUI that ran for days: flush (`/free`) before every phase, retry once | 38 GB private memory -> `HostBuffer.read_file_slice failed` |
| B-roll FLUX stills: check for invented lettering on screens/boards | FLUX ignores "no text" now and then |
| Crowds: LTX img_compression 42 + "A cinematic scene of a rowdy, packed concert audience going wild." (`"recipe": "crowd"`) | plain prompts froze the crowd (motion 0.1-0.9, 2 of 3 frozen); the recipe x11 motion |
| Reject clips with a hidden scene cut or a frozen stretch (pick.py, motion_check) | live V2/V4: LTX jumped to another scene or stopped moving in several takes that measured fine on lips |
| Level every vocal input (-16 dBFS sung RMS, peaks -1 dBFS, ramps); start the window in a silence | live V2 onwards; quiet inputs gave tame mouths |
| Long sung passages: one chained InfiniteTalk take instead of several cuts | live V3 bridge 12.7 s, no seams; lip score like the reference |
| Typography only in code (typo.py), never by a model | models garble letters; stamps must land on the sung word |
| S2V re-adds a second mic between frames even from a one-mic start image; check the whole clip by eye | Europe 2031 re-shoot shot 46 |
| Real-ESRGAN smooths freckles | upscale test on an S2V close-up |
| Profile shots are not measurable (no face found) | live shot 14 - judge by eye |

## Lessons from Das Warum (2026-11-20: another lead, Oliver, with Claudia as a guest; 100 shots, one night run)

| rule | why (what happened) |
|---|---|
| Another character = project.json `characters` + shot `who`; never run Claudia's canon check or mic repair on him | the night-run hook "repaired" four start images of the male lead: headset and orange streak painted onto him |
| A person of the film is never B-roll | FLUX has no reference image: "a man with a black headband and a dog" came out as a stranger in s85 and s98; as `claudia_moving` with `who` it was him |
| "no people" in a B-roll subject is not enough for the moving clip | LTX walked a man with a printed T-shirt into the empty field of s02; people now go into the negative prompt of such clips |
| Do not describe hair or pose through a hand ("pushed back by hand", "runs a hand through his hair") | Qwen drew the hand in the hair in a third of the sung shots - the user noticed the repetition |
| No "raises his eyebrows" in a start image | wide-open staring eyes in the first frames (s05); "a relaxed face, a small smile" fixed it |
| Laptops and phones grow brand logos; write "plain unbranded" or use paper, folders, tools | an apple logo on three of four laptops (s34, s42, s48) |
| Say where people sit ("on chairs along the two long sides of the table, the head of the table empty") | "five colleagues at a meeting table" put one of them inside the table (s48) |
| A look back over the shoulder: "only the backs of their heads" gave a natural profile glance; asking for the glance turned the other person to the camera | s98, four start images |
| A changed prompt must make a new file | the old file counted as "done" (file name only): rewritten shots changed nothing until the files were moved away by hand - hence the job fingerprints |
| More takes = clips from every start image variant (`--all-starts`) | the user asked for "one more version" of seven shots; pinning each variant by hand took a run per variant |
| "Frozen" must be measured against the clip's own motion | the fixed threshold called 71 of 210 clips frozen (calm fields, static camera) and put stills into the cut; the user took the moving clip back in 31 shots. Relative rule: 17, among them the one clip the user called frozen at its start |
| Long lyric lines shrink to fit in every style | 70 letters in "caps" ran out of the picture on the left |
| Check project.json before the night run | a wrong "title" form stopped the cut after 4.5 h of rendering; `jobs.py` runs the check now |

Weak spots that stayed (no model solved them): lips closing on short p/b/m; fast spoken lines with plosives
(LTX r ~ 0 there; HuMo 1.7B / MiniMax were better but rejected for other reasons).

- **Plain vs timeline prompt (A/B test 2026-11-15, Europe 2031 live, 8 shots x 2 seeds, same seeds/images/audio):**
  metrics equal (lip 0.198 vs 0.206, motion 4.39 vs 4.24). By eye the timeline prompt won the multi-action shots
  (gesture list, chorus head bob + arms, "Hey" fist + walk); the plain prompt won close-ups, spoken lines, the quiet
  bridge and the run + jump (weak in all takes). Hence: plain by default, `timeline` only for multi-action shots,
  rendered mixed (A on odd, B on even seeds).

## A live film through many places ("Die bittere Lektion - Ein Haus, eine Nacht", 2026-11: 53 shots, 88 takes)

Another lead (Oliver, sings) and Claudia as a silent part; seven places in one house, one night run.

| rule | why (what happened) |
|---|---|
| People who sit in one room for the whole film look static; change the places and show the ways between them | the first live version (a lecture hall, cut against the graphics film) was rejected: "too static"; the house from the cellar to the garden was accepted |
| Another character: "medium shot from the waist up" with the face named as lit, never "medium wide shot" | c05 and f05: all four start images showed a slimmer stranger - the face was too small for the reference; the closer framing was him in every variant |
| The video model cannot handle things (hand over, turn a page, close a laptop, reach for something): show the state in the start image, the clip only looks | an apple changed hands and doubled, a star flew off; shots with "she already holds the apple" and a glance were clean |
| Clothes never "creased" / "crumpled" | the shirt got holes; "the collar open and the sleeves pushed up unevenly" gave the tired look |
| Two people in one picture: the lead from behind or over the shoulder | his face came out slimmer in every frontal two-shot (e08 stayed that way) |
| Small things on a person: "the small orange hair clip stays fixed in her hair, nothing floats", the head still | the clip drifted through the picture when she turned her head |
| A silent part's start pose already is her look (mouth closed, kind) | a look that had to develop in the clip turned stern or opened the mouth |
| Garbled letters in a clean prompt: another seed (shot `"seed"`), not a longer prompt | e07 painted "GJICEST" on a model railway; "no text" added to the prompt was refused by `jobs.py` (rightly), seed 8107 was clean |
| Measure the face of another character's start images (`face_id.py`, config `face_id_model`) | the four strangers of c05 / f05 scored 0.22-0.26 against his references, every picture that showed him 0.47-0.76; two-shots score lower (0.27-0.49) - a hint there, not a verdict |
| Check every take on 6 frames, not 3 (`sheets.py --frames 6`) | lettering, a fade to black at the end and a camera push-in lay between start, middle and end |
| Re-pick single shots with `pick.py clips --only c05,f05` | measuring all 88 takes again for two new shots took minutes |

## Code cut (Europe 2031 in the Y2Y2R method, 2026-11)

- **Frontal start images for sung shots.** Three-quarter images grew a second microphone when she turned to the lens
  (both seeds); frontal ones never did in 66 takes.
- **Check the microphone cheek in every start image**: the second seed often mirrored it.
- **One sung take in two is usable** (closed mouth, light drifting from red to white, crash zoom in the first second,
  leaving the scene at the end) - two seeds per line were enough for every line.
- **LTX turns medium shots into close-ups by itself**, so the film gets more close-ups than planned and code jump-ins
  stay small (8-12 %).
- **Pace is a choice per song**: the first cut (one picture per beat in the chorus, a cut inside almost every take)
  was "a bit too fast" for the user; `calm` is the default (the user's choice after seeing all three).

## Overlays on a finished live film ("Die bittere Lektion - Ein Haus, eine Nacht", 2026-11)

A film of 53 live shots got a second version with small code pieces only (counters, a struck list, stamps, a check
on the key press, notes flying off a wall, a calendar sheet, an iris out). What the user said, in order:

- **"Keep everything, only add overlays."** The first attempt was built on an older cut of the same song in another
  project folder (graphics and live in turns), so it looked as if scenes had been swapped. Find the current film
  first (`last_render.json`, the newest file the user names), and build a variant as a new file with its own
  work folder - never over the running cut.
- **Dust over the faces had to go** - behind people or not at all (ai-video `near_masks.py`, depth masks).
- **Show the word that is sung**: a sentence being translated on "Uebersetzen", a picture with a detection box on
  "Sehen-Lernen". Pieces that illustrate the lyric were asked for; decoration was not.
- **Notes fly behind the singer**, not in front (matte mask for that one shot).
- **A stamp that stands half a second is not seen**; it was held over the cut for about 2.8 s.
- **A quote belongs on the closing card** (5 s); its two-second flash earlier in the film was removed.
- **Iris out on the last picture**, like the wink ending of an earlier film - the user asked for the known ending
  by pointing at that film.
- Takes are shot with a static camera (the video model does not hold camera moves); the slow push-in and the beat
  pulse come from the cut (`cam`, world `pulse`), and the lyrics are drawn after them so that they stand still.

## Things in the picture that carry text ("Schrei den Regen an", 2026-12: cinema screen, blackboard, signs, monitor)

A song about two hundred years of "that is not art" got its text into the takes themselves: silent-film intertitles
on a cinema screen, chalk writing on a blackboard, protest signs, a monitor at the end, and quote slips that
swing in on ropes. The tools are film-finish `surface_replace.py`, `sign_text.py`, `quote_slips.py`,
`screen_outro.py`, and the check tool video-review `edge_check.py`. What the user's notes taught:

- **Generate the surface plain white and put the content in afterwards.** The video model cannot keep text
  readable. A white screen, board or sign that is replaced frame by frame keeps the take's light and motion blur
  ("projection": the content takes the surface's own brightness).
- **The cut-out is the work.** The user saw "white spots around Claudia and between her arms" and later "white
  artifacts at the arms and hands". It took four rounds. SAM and BiRefNet masks are 1-2 px too fat and hard-edged.
  Edge pixels are part screen white and must be un-mixed; real arm edge that the fat mask blackened must come back.
  Gaps between arm and body need their own rule. Warm, bright skin escapes white tests that exclude warm pixels.
- **Look at every frame, not at a still.** A still of the scene looked clean. The `edge_check.py` sheets (leftover
  white in magenta, all frames) and a loupe at 4-5x on the worst frames found the faults. The comparison was
  raw | previous | new.
- **Text on a sign must follow it over its whole path.** "The text on the sign jumps briefly at 2:00": a corner
  had left the picture as the sign fell. Rebuild a hidden corner from the other three and replace outlier corners.
  Check the frames where the sign leaves the picture.
- **Occlusion:** the monitor text showed through Claudia's arm. Anything in front of a replaced surface needs a
  matte, also for small screens.
- **Quotes must be real** and carry a source line; keep the sources in a file next to the film. Put the slip on the
  side where the singer is not, checked on the cut, and keep it narrow.
- **Encode quality:** `apply_look.py` writes CRF 18 by default, about 10 Mbit/s at 1080p. That is ~30 % smaller
  than CRF-15 intermediates, and the user accepted it for YouTube. Use `--crf 15` for a master.

## One shot on a music hit (title sting "Moneypenny will return", 2026-11)

A single 8.5 s LTX shot from a three-quarter start image (she aims a pistol off-screen, then swings it to the
camera on the hit), 8 takes. What drifted, and what the user chose:

- **The streak moves to the middle of the bangs when she turns to the lens.** In all 4 takes that ended
  frontal with a sharp face; "the single orange streak stays at the side of her bangs" in the prompt did not
  prevent it. It stayed at the side only in a take where her face was out of focus. If the streak matters,
  start frontal or cut before the turn.
- **A dark prop takes the colour of the key light.** The black pistol turned gold under the warm amber key in
  5 of 8 takes; "matte black" plus "golden gun, gold pistol, brass" in the negative prompt kept it dark in one
  of the three takes that had both.
- **"Straight into the camera lens" pulls the focus onto the prop**: the muzzle was sharp and her face soft for
  the rest of the shot. "Points straight into the camera" kept the face sharp with the gun beside it.
- **A black background fills up over 9 s** (a warm glow, lamps, once a whole room) in 4 of 8 takes; "black
  empty background with no lights in it" plus "background lights, bokeh lights, lamps" negative held in one of
  three.
- **A second star clip** appeared once in a tight close-up the model pushed into by itself.
- **The user kept the take with the readable face** (gold pistol, streak in the middle) over the take that had
  streak, prop colour and background right but the focus on the gun. Offer both kinds; do not sort takes by
  canon checks alone.
- Start-image note: Qwen-Edit kept the canon in all three variants for this pose (tuxedo, three-quarter view,
  pure black background, one amber key from the right); the clip must be left out of the scope bars' reach
  (film-finish `sting.py --fit`).

## Review rounds on a finished cut ("El-Ge-Te-Em", 2026-11: 81 shots, three comment rounds by the user)

**Before the takes**

- **Look at the start images before any clip is rendered.** The first night run made 378 jobs; 19 of 38 Claudia
  shots had the headset on the wrong cheek and the clips of all of them were wasted. Run the image phases alone
  (`night_run.py jobs.json --phases flux,qwen_edit`), show the sheets, then run the rest. The user asked for
  exactly this order.
- **The headset in two steps holds the side better than one prompt.** Start image without any microphone (the
  reference images edited bare first), then an add-only edit of that picture. What decided the side was the
  wording: "her right cheek (left side of the image)" put it on the wrong side in 20 of 20 edits; naming ONLY
  the picture side ("on the LEFT side of the picture ... the cheek on the right side of the picture, next to
  the star clip, stays bare") was right in 9 of 10.
- **Add it on the face only, never by an edit of the whole picture.** The add-only edit re-renders everything and
  invents a second microphone in the scene - a desk microphone, one lying on the table, a boom in the air - in
  about 10 of 24 pictures (overlooked at first because only the faces were compared). Editing a square around the
  head and pasting only the face area back (ai-video `face_edit.py`): 24 of 24 with one small headset on the
  right side, also with the head turned, no seam, the rest of the picture untouched. This is project.json
  `"mic": "added"` (opt-in since 0.21.0). Measures that did NOT work for checking: the difference picture between
  the bare and the edited image (the whole picture changes, grain included) and a line measure for cables below
  the chin (jacket collars score like cables) - cables are found by looking.
- **A small headset has to be asked for in sizes**: "one hair-thin skin-coloured wire ... a capsule no bigger
  than a grain of rice" (the user found the default boom "really very big"). It costs accuracy - about 17 of 24
  on the right side - so make three seeds and pick by eye. Rejected: shrinking a placed microphone by a second
  edit (a second microphone every time) and giving the canon reference as a size model (it replaced her face).
- **Look for a cable.** In the bed scenes the model hung a cable from the ear down to the blanket; it runs
  through the whole take and cannot be retouched out of a clip. Fix the start image (remove headset and cable,
  add the small one) and render new takes. In blue night light the capsule takes the orange of the streak -
  "beige" in the prompt plus "orange capsule" in the negative brought back two microphones or the cable; the
  orange one was kept.
- **A reference image can carry the fault**: the second Claudia reference (close-up for streak and clip) shows
  the boom on the picture's right. Check the references against the canon before blaming the prompt.

**Takes**

- **LTX holds the start image at the beginning of a take** - up to 18 frames, then the movement starts at once.
  With the 0.25 s lead-in 6 to 11 of these frames are in the film ("it stands still for a moment, then she
  moves"). Of 45 chosen lip-sync takes seven had 5 to 11 standing frames in the film. What helped, best first:
  - new takes with a longer lead-in (+16 frames: `audio.from` earlier, `frames` + 16, meta `song_start` /
    `lead_in` adjusted), so that the standing frames fall into the skipped lead-in (22 frames instead of 6);
  - a silent clip (`claudia_moving`, B-roll) simply starts later in the take: selection `"lag": 10`;
  - a sung take: the cut moves later by the standing frames, if the take BEFORE it is long enough (a silent one
    may be slowed a little); the lips stay where they are because clips are placed by `song_start`;
  - a transition on the cut. A white flash (6 frames) was not seen and left 4-5 standing frames visible ("I
    still see the stand and no flash"); `zoom_through` over 12 frames was chosen - the incoming picture settles,
    so the standing frames move.
  One user comment to remember: at one cut the short stand was "almost a nice effect" - ask before fixing all.
- **"She sings quietly" makes her mumble.** Three takes with it: mouth range 0.11-0.14, score around 0. With
  "sings softly but articulates every syllable with a clearly moving mouth" and only the words that fall into
  the shot (shot key `sing`): 0.55, 0.33, 0.25.
- **Mood words against a moving mouth - tested, with a control.** Three shots, the same two seeds in every arm,
  longer lead-in in all of them, 20 takes: (0) prompt unchanged, (A) mood words out, (B) A + articulation + a
  sentence for the held last word, (C) B without "natural small head movements and breathing". What it showed:
  - The seed mattered more than any wording: one seed was good and one weak across all arms in two of three shots.
    Never judge a prompt change by one take, and keep a control arm - the longer lead-in alone moves the numbers.
  - Mood words can shut the mouth: "dryly, with a tired smile" - shut with one seed (range 0.07), moving with
    the other; without the words both moved. Where the mouth already moved, taking them out changed nothing.
  - The held-note sentence raised the opening on a 2 s note in both seeds (0.20 -> 0.29 -> 0.34 and 0.24 -> 0.27
    -> 0.30 from arm 0 to A to B); S2V reaches 0.52. Shot key `"hold_last": true` since 0.23.0.
  - Arm C made no difference: the fixed mouth sentence does not hold the mouth back.
- **Why an S2V take looks hectic**: 832x480 scaled up by 1.5, 16 fps repeated to 24, and a mouth that opens two to
  three times as far as in LTX takes (range 0.65-1.09 against 0.2-0.5). Fine on one long note, restless on fast
  words. Two of three such shots were better served by an LTX take of the same start image (lip score 0.32
  against 0.09; 0.21 against 0.31 but the calmer face was chosen).
- **The S2V assignment rests on word lengths, and those came from raw Whisper times.** One "held note of 1.2 s"
  lasted 0.71 s by the times from the lead stem. Check the held word against refined times before S2V is paid for.
- **LTX does not sing a stacked gang chant that opens a line.** "El-Ge-Te-Em - und Freitag fünf bin": ten takes,
  four prompts (also a timed one: "0.9-1.7s: she shouts ... with a wide open mouth"), two audio sources (the Demucs
  vocals and the Suno lead stem): the mouth stayed shut or frozen on the chant every time and moved on the solo
  words right after it. The same word sung mid-line ("Ich sag El-Ge-Te-Em") worked. The cause is not known - two
  explanations were tested and failed (backing vocals in the audio; no instruction). What worked: **cut the shot
  in two** and give the chant to the gang - a 0.8 s B-roll of colleagues shouting, driven by the backing-vocal stem
  as audio (kind ltx_lipsync on a group picture; it moved from the first frame, the instrumental-driven clip did
  not), then the singer from the next word on. Takes are placed by their own `song_start`, so a shot can be split
  at any time without a new take; only the section list changes.
- **Two takes of the same start image are not cut together** inside one line (the Claudia recipe: no jump cuts
  inside a scene) - a split needs a different picture for one half.
- **A take chosen on the takes page before it was rated is saved with lag 0.** Rate first (`pick.py clips --only
  <shot>`), or set the measured lag afterwards: two of three such picks sat one frame off (0.20 -> 0.33).
  After a shot is split, the lag has to be measured over the part that is still shown (-3 -> -1 here).
- **The takes page reads the shot list when it starts.** After adding or splitting a shot, restart it.
- **More takes without disturbing the film**: `jobs.py` with a changed `action` or times re-fingerprints the
  shot, and the night run moves the existing takes (also the one the user chose) to `replaced/`. For a few extra
  takes write a second job file from the existing entries (new seed, new output name, the prompt changed in
  place) and run `night_run.py` on that file.
- **A new take is not automatically the better one**: for one shot all three new takes moved from the first
  frame but measured worse on the lips (around 0 against 0.19) - the old take stayed and the cut was changed.
- **The lip score says little where the lead voice pauses.** In a shot with 0.6 s of singing and 2 s of pause the
  take that kept mouthing scored higher (0.19) than the one that closed the mouth (-0.03); the user chose the
  second. Judge such shots by eye.
- **The takes page saves a choice for every shot.** After the user has been on it, all shots count as "by hand",
  and new takes are rated but never chosen. Enter the new take yourself for the shots the user asked to redo,
  keep a copy of selection.json first, and say which shots you changed.
- **Liquids need a source and a target in the prompt.** "A last drop falls into the empty jug" made water drip
  from a switch on the front panel. Naming the outlet, the path and the landing place, plus "nothing drips from
  the buttons ..." and negatives, gave one realistic take of five (a hand reached in once, the panel leaked
  again once, two showed almost nothing).

**Text**

- **Writing on a prop is added in code, and it must actually be added.** The sticky note of "... auf dem 'Finger
  weg' steht" was planned blank (image models cannot letter) and stayed blank in two cuts - the user noticed.
  The note is the only yellow area on a dark cabinet: find it per frame by colour, smooth the four corners over
  +-3 frames, warp the handwriting onto it and MULTIPLY it into the picture (grain and shading stay); write it a
  little before the words are sung so that it stands when they come.
- **Word times for shown lyrics come from an isolated lead voice.** `refine_timing.py` belongs to the lyric-video
  workflow and is not run by the Claudia pipeline: the lyrics ran on raw Whisper times and the user saw it
  ("the text is not well in sync"). On the Demucs track (lead and backing in one) the refinement halved the
  median error but could not see pauses that the backing vocals fill; two of three hand repairs made from that
  track were wrong. With the Suno lead stem: Whisper again on the stem, then `refine_timing.py` on the stem.
  Ask for the stems at the start of the project, not after the third cut.
- **Suno stems may be shifted against the song in use**: here by 38568 samples (0.8035 s; the song had been
  re-exported with silence at the start) and 8.9 dB louder. Correlate the fresh Suno song with the project's
  song at several places (a constant offset = the same recording) and shift the stems before using them.
- **A line that the film shows elsewhere gets no lyric**: the bot's sentences stand in its chat bubble, so their
  six lines are in `lyrics_skip`. The user asked for it the moment both were on screen.
- Tight lines in fast verses: see film-finish `overlays.py` (the line moves one row up; before that the last
  words of 26 of 51 lines stood under half a second or never appeared).

**Finish**

- **Film grain 5.5 looks gritty in the small mp4** (2x2-pixel grain, "35mm film look" in the prompts and the
  compression add up). The user chose 2.5 (`"finish": {"grain": 2.5}`); the full file shrank from 396 to 175 MB.
  The second film at 5.5 ("Du bist die Maschine") read as "verrauscht" too, so 2.5 is the default since 0.25.1;
  set `"finish": {"grain": 5.5}` only for an explicitly gritty look.
- **Cursive lyrics without the box** were chosen over the caps default for this film: `lyrics_style` with
  `"base": "script"`, a cursive font, `"box": null`, size 42 - legible on bright and dark shots because of the
  dark edge and the darker band at the bottom.
- **Collect, then build.** The user wrote a round of comments and wanted each one answered - what is seen, what
  it is measured as, what could be done - before anything was rendered. Measuring first changed several fixes
  (a standing start turned out to be a line with a pause; a "bad" take was the best by the numbers).

## Lessons from a likeness test of another lead (2026-11-23: one man, 8 scenes x 2 seeds, 4-step Qwen-Image-Edit 2511)

Face similarity (ArcFace) of every start image against 8 photos of him that no variant had seen; his own photos reach
0.79 among each other.

| references | mean | worst picture | seen |
|---|---|---|---|
| two photos (frontal with a cap, three-quarter with a hand at the head and a jacket logo) | 0.65 | 0.48 | cap and logo in many scenes |
| two clean single photos, bare-headed | 0.68 | 0.49 | the red t-shirt of one photo in several scenes; two men side by side until the prompt said "exactly ONE man" |
| **views sheet (front, three-quarter, profile) + close-up of the face** | **0.69** | **0.53** | no cap, no logo; best on small faces and on the singing shot |
| own identity LoRA (musubi-tuner, 840 steps, 768 px), strength 1.0 / 0.6 | 0.63 / 0.65 | 0.52 / 0.47 | at 1.0 flat colours and soft faces |
| full model instead of the 4-step one (20 steps, CFG 4, 5 min a picture) | 0.62 | 0.50 | not closer, ten times slower |

- **What a reference shows travels into every shot** - cap, logo, shirt colour, a hand at the head. Cut references
  to what must stay (head and hair) or build a sheet from clean photos; character key `"sheet": true`.
- **An identity LoRA did not beat the references** on this model and machine (six hours of training). Not tried:
  training at 1024 px with about 3000 steps, or without control images.
- **With the plugin's own wording** (`"sheet": true`, 8 single shots, 4 two-shots with Claudia as a guest): 0.71
  mean, worst 0.65, one man in every picture, exactly two people in every two-shot.
- **Claudia, same test (8 variants x 12 pictures, canon.py):** her face is not the problem - all variants made from
  the three stills in use lie at 0.52-0.56 against them. One boom on the correct cheek: the two Europe 2031
  references 5 of 12 (two booms in 7), a sheet cut from her three stills 8 of 12, the official claudia.gallery face
  sheet (no microphone on it) 7 of 12 with the headset still as image 2 and 5 of 12 with the headset from the text
  alone. The official sheet gives the official face (0.77 against the sheet, 0.52-0.56 with the stills) and lays
  the streak as the sheet has it, from the middle of the bangs toward the image right - canon.py, which expects
  the image left, then calls 10-11 of 12 wrong. Which face and which streak side are canon is the user's decision;
  nothing was changed. 12 pictures a variant: hints, not proof.
- The sheet here was three snapshots of different days. Photos taken in one session (same light, plain wall, bare
  head, no logo) are untested and should do better.

## Lessons from rebuilding a reference video shot for shot (long takes)

A music video with 7.3 s takes and a lot of movement was rebuilt with Qwen-Image-Edit and LTX-2.3 on the same song
(32 shots, two rounds, about 4.5 h GPU). Details and tables: `long-takes.md`.
- **The gap to such a film is movement, not picture or lips**: about 22 of 32 pictures matched the idea in one pass,
  lips measured the same on both films, movement reached about half (median 7.5 against 13.7).
- **Compare by the same measure**: the first verdict "lips are the biggest gap" came from our own scores alone; the
  same measurement on the reference gave the same numbers. Measure the reference before judging against it.
- **Round two pays for framing and single effects** (wider starts, a folding city, the mirror, the back view), not
  for the amount of movement: three seeds and timeline prompts moved the most moving shots from 19-47 % to 29-62 %
  of the reference.
- **A planned change needs its start image picked again** before the clips run - three takes of a re-planned shot
  were rendered on the old picture.
- **Slow motion is steered by the sound, not by words** (shot key `"speed"`), and only shot by shot.

## Far faces ("Du bist die Maschine", 2026-11-25: smeared eyes in the wide shots)

In wide shots her eyes looked crooked, half-closed and smeared while every start image was clean. Cause: LTX-2.3
(and 2.5 - same video encoder, only an optional diffusion decoder is new) works on a 32x smaller latent grid; a face of
40-90 px at 1024x576 lies on 1-3 grid cells and is invented anew in every frame. Five ways were compared on two shots
(runway 42->96 px, gallery 32->116 px), all on the same face crop pasted back with a soft ellipse:

| way | result | lips r (orig 0.65) | time per 7-s take |
|---|---|---|---|
| LTX video-to-video on the crop, denoise 0.5 / 0.3 | too weak, softer - LTX keeps the broken shape | 0.65 | ~1 min |
| KEEP video face restoration | sharp, but the worst frames stay crooked, "restored" look; weights non-commercial only | 0.60 | ~1 min |
| image detailer per frame (FLUX, denoise 0.2 / 0.35, like the CivitAI LTX face detailer) | almost no effect at 0.2, a little at 0.35; no time link | 0.62-0.68 | ~34 min |
| Lightricks pixel upscaler IC-LoRA x2 on the crop | clean, the gallery shot still crooked at the start | 0.66 | 4-6 min |
| **same + the start image's face as anchor on frame 0** | **clean in every frame, both shots** | **0.68** | 4-6 min |

Rules taken from it (ai-video `face_pass.py`, `face_fix.py`):
- **Fix only the picked take, after the pick**: ~1.6 s GPU per frame; a film had 8-9 far takes of 38 (~40 min).
- **"Far" is the small part of the take** (10th percentile of the face width < 85 px at 1024 wide), not the median:
  a take that zooms in from far (one shot 32 -> 116 px, another 78 -> 225 px) breaks in its first second.
- **Only where the face is small**: on a take zooming in from 78 to 225 px the pass made the near part worse
  (freckles, reddened lids, harder features) where the original was fine - the pass fades out between 85 and 130 px.
- **The crop needs head context**: crop side = 3.4 x face width. At 2.6 the pass squeezed the face in one shot.
- **Look at the sheet**: the face can come out a little more made-up (eyeliner, fuller lips), a hair streak next to
  the face can widen in some frames, skin gets more texture - in a profile shot there was little to gain.
- **The fixed take is an offer, not the answer**: compare `_g` with its original on the takes page. In the Dance
  cut (club light, neon, coloured light) 2 of 9 fixed takes went back to the original - the pass invented make-up:
  glitter eyeshadow (s06), strong eye make-up that changed the face (s08); since 0.30.0 the negative prompt names
  eyeshadow and glitter. In the Hymne (natural light) 3 of 3 were good, a profile at a table (s27) included. With 2-6
  faces in the frame it took Claudia in the middle every time - at the start; in "Drück auf Start" (2026-12-20) one
  track went over to the man beside her when she turned away (see the section of that film; `identity_check` now
  stops the pass there). In the main film the user re-picked the plain s24
  take over its fix. After a hand pick, `face_fix.py --list --only <the re-picked shots>` checks just
  those (CPU, minutes) - of six re-picked takes none was far.
- Better still: frame singing shots so the face is >= ~150 px; the pass is the repair for wide shots that must stay.

**Face tracker: MediaPipe by default, RetinaFace as an option.** The test used RetinaFace (facexlib, MIT, from the
KEEP venv); the plugin tracks with MediaPipe FaceLandmarker and has RetinaFace as a switch (`--tracker retinaface`,
ai-video `face_track_retina.py`, CPU PyTorch in its own uv environment - not the KEEP venv):
- MediaPipe is trained on near faces and misses an 80-px face in the full 1024 frame. `face_pass.py` gets around this:
  first frame = full frame + a grid of upscaled cut-outs, then each frame a window of ~6x face width around the last
  position, upscaled to 512 - there the face is "near". Both trackers on the ten wide takes of the film (median /
  small part px, frames with a face):

  | take | MediaPipe | RetinaFace |
  |---|---|---|
  | runway, far | 89 / 73, all | 91 / 74, all |
  | gallery 32->116 px | 84 / 38, all | 84 / 37, all |
  | stage, zoom 78->225 px | 225 / 78, all | 208 / 76, all |
  | two men + Claudia | 120 / 106, all | 117 / 100, all |
  | head turning away | 161 / 83, 153 of 161 | 157 / 75, 160 of 161 |
  | **man in profile** | 94 / 81, **77 of 161** | 96 / 93, **161 of 161** |

  Widths agree within ~5 px on frontal faces (RetinaFace measures the box, a little smaller on a near face).
  MediaPipe loses a strong profile (half the frames, bridged by interpolation); RetinaFace keeps it and there the
  profile face counts as not far (93 px) - the pass gained little on it anyway.
- Why not RetinaFace by default: in the KEEP venv it needed PyTorch + CUDA (py3.10, torch cu128, several GB,
  hand-repaired, only on one machine) and the GPU while ComfyUI renders; MediaPipe is a small CPU wheel the plugin
  already uses for the mouth curve. The optional tracker therefore runs CPU PyTorch in its own uv environment.
- **When RetinaFace is used** (default `"tracker": "auto"`): only where MediaPipe finds no face, or loses it (face
  in < 90 % of the frames) while the face's small part is under 110 px - near the 85-px line, where a profile or a
  turned head can decide "far" or not. On the three films (main, Dance, Hymne) MediaPipe lost a face in 11 takes,
  7 of them near faces (125-165 px: head turned away, hand in front, motion blur - never "far" either way); the narrow
  rule asks RetinaFace on 4. `"tracker": "mediapipe"` / `"retinaface"` = always that one. Useful cases: faces under
  ~40 px, strong profiles, crowds, fast pans where the face jumps out of the search window. RetinaFace sees every face of the whole frame (no search window),
  ~0.5-0.8 s per frame on the CPU; first use installs ~250 MB (CPU torch) and downloads detection_Resnet50_Final.pth
  (~105 MB).

## Rewriting a shot after the cut ("Du bist die Maschine", 2026-11-25: waving into the camera)

- **No waving unless asked.** "he gives a small polite wave" (s17, the man in the back seat) and "points at the
  viewer and waves one hand" (s23) became waving straight into the camera in every start image (3 + 2 variants) and
  every take. The user: no waving into the camera unless it is asked for. Rewritten as "he sits calmly with both hands
  resting in his lap and looks ahead down the road past the camera, not into the lens" / "points one finger at the
  viewer, her other hand rests at her side": no wave in 5 new start images and 10 takes. jobs.py now hints at a wave
  in `action` / `idea` (shot `"wave": true` when the user wants one).
- **"Looks ahead, not into the lens" with a camera in front** works only in part: of three start images one looked
  clearly past the camera, two just beside the lens. When a second person must not look at the viewer, place the
  camera to the side. In the new take the driver no longer turned to the back seat - the user accepted that.
- **One take still waved**: the driver lifted a hand at the end of 1 of 6 new takes although no prompt said so - look
  at the ends of the takes.
- **Keep the old takes**: `jobs.py --only s17,s23 --keep-old wink` renames the finished takes to `s17_wink_...`
  (start image copied to `ai/start_alt/`, selection.json and picks.log follow) - without it the night run moves them
  to `replaced/`, where the takes page no longer shows them and a hand pick on them breaks.
- **Two people in the frame, lip score**: 4 of 6 new car takes (and both old ones) measured "mouth closed" while she
  plainly sings; the other two measured normally. Probably the mouth of the silent man was measured - judge two-person
  shots by eye on the takes page.
- **A hidden cut the measure missed**: of two cinema takes that jump to a close-up at the end, pick.py flagged one
  ("1 hidden cut(s)?") and picked the other automatically - check the last second of the automatic pick.
- New s17/s23 cost 21 min GPU (5 start images + 10 LTX takes at ~110 s each), not the estimated hour.
- The takes page / review page now bind their port exclusively: on Windows a second server could share a port an old
  one still held, and the browser showed another project's page.

## Pinned finish and film versions (Dance / Hymne, 2026-11-25)

- **A plugin default changed a film's look silently**: 0.25.1 lowered the grain 5.5 -> 2.5; the Dance project had no
  `"finish"` in project.json and looked different after the update - the session first told the user the wrong grain.
  Since 0.30.0 plan.py writes `"finish": {"grain", "vignette"}` into a new project, render_shots.py pins them in an
  old one on its first run, and render_shots / make_film print the finish in use (make_film said only "look none").
- **Versions**: `make_film.py --version` keeps the cut as `film_vN.mp4` / `_small` / `_mail`, `film_vN_sheet.png`,
  `selection_vN.json` (the next free number, or `--version 8`) - each version had been copied by hand.

## Shared figure library (Dance / Hymne wish list, 2026-11-25)

- **Five copies of "oliver", two different men**: lgtm_nc, lgtm_nc_a/_mic, bl_haus, bl_live and das_warum used the two
  photos (frontal + three-quarter), scenes/maschine called the views-sheet figure "oliver", maschine_dance and
  erkenn_dich_selbst had both (as oliver / oliver_v2); wardrobe, "far" text and negatives differed between the copies.
  User decision: "oliver" = the Bitte-Lektion / LGTM figure, the sheet figure is "oliver_v2". Since 0.31.0 a figure
  lives once in the library (`<library>/<name>/character.json` + refs) and a project names it (`{"library": true}`),
  overriding only the wardrobe.
- **Renaming is free when the prompts and ref file names stay**: scenes/maschine switched oliver -> oliver_v2 from the
  library; jobs.py wrote byte-identical prompts.json, jobs.json differed only in the refs' folders, and
  `night_run.py --dry-run` showed 181 jobs, 0 redo. Proof done on a hard-linked copy of the project (JSON files copied),
  so the real jobs.json was never rewritten while another session worked in it.

## Another light from a finished film ("Nachtschicht", Du bist die Maschine -> maschine_dance, 2026-11-24)

- **Re-lighting beats re-making**: Qwen-Image-Edit with ONE reference - the film's picked start image - and "Change only
  the light and the time of day of this photo: <night light>. Keep everything else exactly as it is: the same woman
  ..., the same pose, clothes, people, place and framing" (seeds 11 / 23) kept Claudia's face, the headset, Oliver and
  the places in the dance version; new identity start images would have needed the canon check, mic repairs and new
  choices. The canon check was not needed - relight.py (0.32.0) therefore skips it on relit pictures.
- **One light per place** read better than one night for all (server hall red, office magenta / cyan, bathroom pink
  neon, kitchen disco dots); `--looks` carries that per source look.
- **Calmer light on the face**: of two variants the user took the second in 7 shots because the first threw
  colour onto her face - pick.py takes v1 automatically, so look at the sheet.
- **A black break stays**: the shot against pure black had nothing to re-light (`--keep`, or an empty instruction).
- **The LTX prompt needs a light word**: a night sentence without "light" ("lit by lamps") failed jobs.py's check
  (LTX jumps scenes without one) - relight.py refuses such a short sentence up front.

## A spoken film instead of a song ("Autopilot" sketch, 2026-11-26: Claudia + Oliver in a car, 43 s, 12 shots)

- **Set-up**: voices with the voice block (Qwen3-TTS, one fixed voice per figure, Whisper check), the dialogue laid out
  on a timeline with the pauses of the script = the "song"; the voices-only track is `analysis/vocals_lead.wav`
  (lip-sync input), the car bed is `stems.instrumental` (silent shots); `analysis/song_sheet.json` built from the
  Whisper word times; `analyze.py --only 4` (Rhubarb) for the lip score. Project `"delivery": "speech"`.
- **Claudia's speaking voice from her songs**: a Qwen Base clone of the SPOKEN intro line of "Du bist die Maschine"
  (under 3 s) was the user's pick over the designed voice and over clones of sung verses (those spoke faster and ran
  the sentences together). A clone of a man's sung verse ("Das Warum") sounded sung; Oliver got a designed voice.
- **Keep the strong mouth sentence**: a softer "natural conversational speech" mouth sentence plus "calmly" in the
  manner kept the mouth shut in 7 of 12 LTX takes; with the singing mouth sentence (only "sings" -> "says") Claudia's
  close-up went from "mouth closed" to 0.73.
- **Oliver's mouth stayed shut in LTX** in every take of four shots (8 takes): his start images smile with closed lips.
  InfiniteTalk moved it (0.16-0.48) - use it for a figure whose start images smile; Claudia's two long shots measured
  better with InfiniteTalk too (0.31 / 0.58 against 0.20 / 0.35).
- **A camera in front**: "he points ahead" became pointing at the viewer again, and the steering wheel landed in front
  of the passenger - say which seat has the wheel ("she sits on the left behind the steering wheel, he sits on the
  right with no steering wheel in front of him").
- **Moving clips with a fast background** (car windows, a tracking shot) are flagged "hidden cut" by the measure
  although they have none: look before taking the still.
- GPU: voices ~10 min, start images ~15 min, LTX + InfiniteTalk ~80 min for 12 shots.

## Two people who talk ("Autopilot" V3-V5, 2026-11-26/27: five versions until the user said "way better")

The method that came out of it is `references/dialogue.md`; these are the findings behind it.

- **Start images made shot by shot do not agree** (V2: the passenger behind a steering wheel, then on the back seat).
  ONE master picture of both, every single a crop of it, Qwen-Image-Edit changes only mouth and gaze
  (`ai-video master_crops.py`). From then on no seat was wrong.
- **A driving car does not work** with these models: the landscape behind the windows was frozen (InfiniteTalk) or
  wrong (LTX). The car stands in a traffic jam since V3. Ask for a place where the background may stand still.
- **InfiniteTalk stays right for one case**: a single person in a calm framing with a background that stands still,
  when LTX does not move the mouth. With an open-mouth start image LTX-2.3 held Oliver's mouth half open and still in
  4 of 7 takes (range ~0.005); InfiniteTalk spoke. Its frozen background is what the standing car needs - and why it
  failed in the driving car of V1.
- **LTX-2.5 with a cut inside holds two people**: the clip opens on the two-shot with the first speaker and cuts to
  the second (`dialogue_clips.py`). 21 of 21 clips kept seats, car and the car behind; with one singing person
  1 of 10 had been usable. Two speakers in one shot without a cut worked in 4 of 4.
- **Dissolves instead of cuts**: 4 of the first 9 takes with a cut (one through black), 0 of the next 8 - the sound
  and the opening sentences had changed in between, the cut sentence not. The 2 fps strip hid a 9-frame dissolve;
  `ai-video cut_check.py` measures it and `--harden` repairs it.
- **The voices were the next complaint** ("choppy, not nicely stressed, artificial"): plain clones of a neutral
  reference, 0.6-0.8 s between the turns. A direction per line (VoiceDesign) plus ~0.25 s gaps was the user's pick
  over the clones and over two ElevenLabs takes. Price: the voice wanders (Oliver 103-168 Hz over six lines).
- **A direction can miscast a line**: "a short firm instruction" came out at 154 Hz against 168-198 Hz for her other
  lines and sounded like the sat-nav to the user - who then made it the sat-nav and had the answer rewritten.
- **Nobody may mouth a voice from off**: the line was cut out of the lip-sync audio and the clip opened with
  "everybody listens, nobody speaks"; her mouth stayed closed through the whole shot.
- **Sound first**: the voices changed after V4 and all five dialogue clips had to be rendered again (~45 min). One
  line was then replaced by splicing at its start - the track before it stayed sample-identical, one clip was redone.
- **The user's own mix of three versions** (takes page) showed what bothered them: it joined a driving and a standing
  car. Before more takes, ask what should become consistent.
- Open after V5: the car at the end drives toward the exit but does not visibly turn off; in one close-up the car
  behind is only a blur; lip sync was judged on strips, not measured.

## A family film with a dog, a flight and lettering of light ("Advent bei uns zu Haus", 2026-12-19: 1:49, 24 takes)

Two real people from their reference heads, the family dog from one photo, one living room; start images Soul Cinema
+ Seedream, takes H3 PRISM dev, the opening flight Seedance. What the user sent back, in the order it came:

- **The dog raised his ears.** He is a Labradoodle and cannot. The take prompt had said "his ears lifting". The
  anatomy now stands in the figure text ("drop ears that hang down flat beside his head at all times and never stand
  up") and no take names a movement the animal cannot make (prompt factory rule `ears-move`). An animal has no face
  measurement: every take is checked on a strip for ears, size and coat.
- **The dog was too small.** One start image showed a small short-haired dog on the table. The image prompt now says
  how big he is and where he stands ("big, rearing on his hind legs on the rug in front of the table").
- **Pictures appeared on bare walls** when the camera swung. Kept in one shot because nobody would notice (the
  user's decision); cured in the next by a push-in that keeps facing what the start image shows. See ai-video
  `references/h3-start-image.md` "What goes wrong".
- **"Is the title an overlay? Make it cinematic."** A plain title was replaced by lettering of fairy lights that
  switches on word by word on the beat while the camera flies through it; the closing line and the AI notice use the
  same tool (`film-finish/scripts/lights_text.py`, `references/lights-text.md`). A pilot was shown first; the second,
  larger and brighter one was taken.
- **Numbers over the candles "on the word, not on the finger".** The whispered count was measured in the vocal stems
  (`song-analysis/scripts/word_onsets.py`); the digits light on those times in both choruses.
- **"Are there repeated frames in the flight?"** None - frames were missing: the hosted take skipped some, and our
  1.3 x speed-up dropped every fourth. Asked only after the film was called finished. `ai-video/scripts/step_check.py`
  now measures every take with a camera move and speeds up through RIFE.
- **For WhatsApp** the film went out as the 1280x720 `_small` file; only the 480p flight was upscaled.
- Choosing between three takes of one shot: the user asked for them side by side in one video and picked by letter.
- Not checked before delivery and said so: the film in motion, the digits against the whisper by ear. Local H3
  weights: the licence excludes the EU, outputs included - a private family film was the user's call, a public
  upload is not covered.

## A life with computers, one character at four ages ("Drück auf Start", 2026-12-20: 4:26, 40 takes)

Oliver grows up from 9 to 55 with his machines, Claudia beside him at his age (10, 14, 18, then mid-20s); start
images Soul Cinema + Seedream, all takes local H3 PRISM dev at 1344x768, face pass, FlashVSR+ to 2048x1152. What the
user sent back and what was learned on the way:

- **One character at several ages needs the anchor of that age.** The face pass pins the start image's face; with
  four Claudias the scene script picked the age from the shot's references (claudia_10/14/18/26). A sheet of the
  wrong age as anchor would have pulled a child's face toward the adult one.
- **The face pass on this film:** 21 takes, every anchor check 0.99-1.00; better on 15, neutral on 2, worse in places
  on 2 (user kept the original), and once **the track went over to the man beside her** from frame ~100 when she
  turned away - the anchor check at frame 0 passed. `face_pass.py identity_check` (ArcFace) now finds that (the
  right face stayed >= 0.22 also in profile and singing, the other person -0.03..0.08) and stops the pass there.
  The user saw before/after strips of all passes before the upscale and chose per shot.
- **Upscale what was picked** (ai-video `references/sung-takes.md`): the upscale read `_g` except for an explicit
  list of three takes that went back to the original.
- **Faults in the start image go into the take; the prompt does not take them out.** Two arms unnaturally far apart
  (a child's hands at a console) and tiny figures standing on a shelf both came from the start image - a new start
  image cured both ("Exactly ONE hand ... no second arm", "nobody on the shelf, no tiny figures"). When the user wants
  more people in a shot (all four Claudias), make a new start image with them at true size, not a prompt.
- **Naming a prop calls it**: "no headset and no microphone" (Claudia without headset in this film) put headsets on;
  and describing Claudia in a take where she is not in the picture brought a woman in. Prompt factory rule
  `negated-prop`.
- **Seated or kneeling singers bob to the music** and the child versions got childish gestures (fists, tapping
  fingers on the desk). Wanted: friendship, calm. "Her body still, both open hands on her knees; she never makes
  fists, she does not dance, bounce, rock or sway" fixed it at the next seed. Rule `seated-singer-sways`.
- **A lean toward him read as a kiss** in a two-shot of grown-ups; the friendly version: "gives his upper arm a
  friendly bump with her elbow like an old pal ... their heads always stay a clear distance apart".
- **Screen text in a pixel font**: draw each character in its own cell (Pillow; this machine's ffmpeg has no
  drawtext) - with the font's own advance N and O ran together and "NOCHMAL" read "NDCHMAL". Overlays the user kept:
  title + years line at the start, the year per era with one small device line under it ("3583 BYTES FREE",
  'LOAD"*",8,1'), "PLAYER 2 - READY" when she first joins; a loading bar along the bottom was taken out again.
- Working order that held: a phone copy with shot numbers in the corner for the user's notes, fixes one shot at a
  time shown as soon as each was ready, then title/overlays as a trial version, then face pass -> user check ->
  upscale -> final cut that stops when an upscaled take is missing.

## A song film with a story told by code overlays ("After the Wedding", 2026-12-22: 4:10, 37 takes)

A song about a research report (agents planning a wedding); Claudia in every scene, the human only as a grey faceless
figure, quotes of the report as overlays. All takes local H3 PRISM dev in reference mode (`h3-ref2va.md`), sung
single takes and silent inserts, face pass on four guest shots, FlashVSR+ to 2048x1152, cut and overlays in code,
final without the standard look (user choice). What the user sent back and what was learned:

- **Prompt times come from the song's word list, never from the lyric sheet.** Three takes of one shot had the
  words in the prompt 1-1.7 s too early because the line breaks were guessed (`woerter_medium.json` had them):
  the lips were off although the audio was locked. Read the word times for the take window before writing the
  `00:0x.xxx` brackets, and split a line where the take starts inside it.
- **Write the timeline for the length H3 really renders.** 177 frames were asked, the node rounded up to 192
  (17k+5) and every event of the prompt came later than planned: the world built itself back only after the cut.
  Ask for a length on the grid (172, 189, 206, ...) and end the prompt's last bracket there.
- **The take's song start must be the one it was rendered for.** One shot was placed 1.5 s late in the cut
  (t0 240.1 instead of 238.6): lips off for the whole shot. In the cut list keep `(shot, end, take, t0)` with the t0
  of the take; for a silent insert `t0 = segment start - take second shown there`.
- **Reference-mode takes start wide and push in fast** when the place picture is a wide shot. "Close-up of her face
  from the very first frame ... the camera stays close" fixed it; otherwise use the take only from ~2 s.
- **Continuing a finished take without a cut** (the next shot grows out of the one before): cut the earlier take at
  the film's cut frame, chain onto that (`h3-context-chain.md`, "Onto a take that is already in the film").
- **Destruction and rebuild in one take must end in the next shot's world.** The user asked for the hall to crumble
  behind her and then build itself back, so the hard cut into the next shot (the same hall, dark) matches. Put the
  rebuild before the last word and say "by 00:06.000 the hall stands complete again".
- **Face pass on shots with guests:** `--hint x y` on her face in the first frame of each part, a take with a hard
  cut inside split at the cut. Small faces (23-50 px) gained most; in fast dance with motion blur the pass made the
  mouth worse (user kept the original there). Show a before/after sheet per take; keep the rejected `_g` in `takes/alt/`.
- **Text on things in the picture:** a display is planar - track it with ORB features + homography from four start
  corners; a paper ticket held in a hand is a bright blob - gate it by brightness, saturation and a region, order the
  corners by sum/difference, clamp the angle to its median. A board that shook ("ruhiger von Bild zu Bild") was fixed
  by tracking all frames first and fitting a cubic per corner coordinate over time: jitter 11 px -> 0.02 px. A
  sheet held up in blue light could not be tracked at all; a small picture-in-picture card with the same content
  ("TERMS OF THE WEDDING", words drawn as dashes, a marker sweep on the beat) was the user's own better idea.
- **Fewer, longer things on screen.** A counter ("NOW SERVING") shown twice in short shots "does not carry"; the user
  took it out of one scene and let the shot before run longer, and a number on a ticket was "too restless" - removed.
- **A code effect may run across a cut.** "Tomorrow a plan": Claudia turns into a blueprint (edge detection on blue),
  the cut to the next shot happens inside the blueprint and only then it fades back to the real picture (user idea).
- **Title and end card are one drawing.** The end card with title, Yes/Not-yet boxes and the report credit was reused
  as the title in the second shot (top left, free space), without the credit lines, pulled up out of the picture at
  its end. The AI note on the end card was enough; a second line under the picture was taken out again.
- **Building faster:** cache every cut part under an md5 key of take, window, settings and script hash (a rebuild
  with three changed shots: 37 of 40 parts reused); seek with `-ss` before `-i` (frames checked identical, PSNR inf);
  draw the lyrics/overlay pass in six parallel chunks cut by frame count and join with `-c copy` (10 min -> 108 s).
  A full rebuild from new upscaled takes still takes ~11 min.
- **Previews are cut by frame number, not by seconds.** Two previews showed one stray frame of the old shot at the
  seam (`-ss` + `trim=end_frame` one frame long). Build previews with `trim=start_frame/end_frame` from the cut's own
  frame grid and scan them for single-frame jumps (mean frame difference > 4x the median) before sending.
- Working order that held: versions V4-V7 as 960 px phone copies (< 30 MB) after each round of notes, then face
  pass -> user choice per take -> FlashVSR+ of every take in the cut (37 takes, ~2.5 min each, no frame lost this
  time) -> five final builds; the user named the final file themselves.

### Publishing it (2026-12-22/24)

- **Claudia is anabology's character: say "fan-made" from the first upload** - in the description, the pinned comment and every profile bio. The commenters took the film for the original series; the line came only afterwards. Never another creator's name in the tags.
- Thumbnails: the director's pick (quiet, emotional) lost to the cheeky one (knife, sunglasses, cake) in YouTube's dynamic thumbnails - make three that differ in kind and let YouTube choose (`film-finish/references/publishing.md`).
- A probe the user liked but did not cut in (the world falling apart behind her) made the best Short and a thumbnail: `release_clips.py` `"source"`, `"frame": "full"` (the face window cut the edges away).
- The end of the song stopped dead under the end card: `film-finish/scripts/ring_out.py` (first try had a second attack - hand over inside the held chord).
- The most frequent comment is "what tools?" - answer with the method (vocal stem as audio input, longer takes cut from the middle, chained long shots, frame checks), not model names.

## A follow-up film, reviewed and rebuilt ("One More Minute", 2026-12-26: 3:56)

The answer film to "After the Wedding": local H3 takes, lyrics, cards and split screens in code, final without the
standard look (user choice). The upscaled version was reviewed critically, five findings were settled with the user, and
the final was built once.

- **Settle review findings one at a time, with samples, before touching the film.** Per finding: now | proposal side by
  side, only the seconds concerned. The user kept what worked, refused several proposals and had the better idea
  twice (two windows instead of three; "+ 1 human" on the sign). Then one left/right reel of all accepted changes,
  his go, one build.
- **Compare the new version with the last one frame by frame** (PSNR per frame, without the lyric strip). Differences
  may only appear at the planned times. It also found a fault nobody had seen: next line.
- **Overlays follow frame numbers, not time stamps.** The lyric layer is rendered in parallel pieces; in one piece the
  beat pulse of the line ran one frame off, because picture and text were matched by time stamp after a seek. Set both
  inputs to `settb=1/24,setpts=N`, seek to `(frame - 0.1) / 24`, and check one beat jump in every piece.
- **Fact cards: few words, small source line stays.** Long cards were not read; the source line may stay on every card,
  it is small and does not compete. A card that feels rushed may run on into the next shot.
- **One idea per board.** A game board with ring, kisses and jealousy was on screen too briefly to be understood; only the
  jealousy bar stayed. A set-up like this needs its pay-off: the bar comes back and empties a minute later
  ("No longer forgotten").
- **Say the premise in the first ten seconds.** Newcomers did not know who marries whom; one sign under the title
  ("A wedding of 17 AI agents + 1 human") was enough, name tags on the figures were refused.
- **A cut closer to the same face needs a reason.** Jump-ins inside a sung take only "for the rhythm" were questioned and
  dropped; a slow push-in plus one view from another side was taken.
- **Unused silent moments of old takes** (a turn, a lean back) make good inserts. Takes sung to another version of the
  song fit only where the mouth is closed, small or turned away.
- **"Never waves" made him wave**: naming the gesture calls it. "Like a stone statue" fixed it (same trap as rule `negated-prop`).
- **The wedding place was built once in Blender** and every view turned into a photograph: columns, stair and lanterns
  stayed where they were from the air, from above and from the floor (ai-video `references/blender-set.md`).
- **Split screens:** steps and sizes in the camera toolbox (`split-panels-stop`, `two-windows-same-moment`).
- Checked by stills, strips and measurements, not watched running, and said so at delivery.

## One song, two films: an orchestra and a cartoon ("Stundenblume", 2026-12-23: 3:17, 42 and 47 shots)

The same song first as a concert film with orchestra, then as a funny 3D-look animated film. Start images Soul Cinema +
Seedream, all takes local H3 PRISM dev at 1344x768. State: orchestra rough cut v2 with the user's notes worked in; the
cartoon rough cut v1 was left as it is. One film each, so read these as findings, not as measured rules. The H3 findings
(dark places, microphone, late gags, animal groups, lips of cartoon figures) are in ai-video
`references/h3-start-image.md`, "What goes wrong".

- **Settle who sings, line by line, before casting.** The first table gave the woman a whole verse that a man sings;
  four shots were recast. The pitch of the lead stem finds such a verse, but with two voices an octave apart it was
  wrong or undecided: **the user's ear decides**. Show the table with times and ask about the doubtful lines.
- **Who plays large in the picture must be heard.** Measure the instrument stems for the window of every instrument shot
  first. A piano close-up stood where no piano plays; the user heard it at once, violins replaced it.
- **A listening singer does not stand at the microphone beside the one who sings.** Her lips stayed open in two seeds,
  even from a start image with a closed mouth. The shot was made with the singer alone.
- **Check the state of a key prop across all start images** in one row, in film order: colour, open or closed, glowing or
  not. The stolen flower was grey in one scene and golden again in the next; found only in the finished cut.
- **Make several views of a place before the start images.** More than 20 scenes had the same look at the clock tower;
  three more views (gate, row of houses, square with fountain) and 13 new start images came afterwards and cost credits.
- Not checked: neither film was watched running with sound by the assistant; robot and hamster lips only on strips.

## A film made with a hosted model, block by block ("Let Me Do That for You", 2026-12-28: 5:12, 1080p)

Part 3 after "After the Wedding" and "One More Minute"; almost all takes Muse Video 2 on Higgsfield. What the model taught:
ai-video `references/muse.md`, "What a whole film taught"; its cameras: camera toolbox, "With Muse Video 2". The hopping lyric line and
overlays on events: film-finish `references/hud-overlays.md`. The rest:

- **The hook first.** Whole lyrics written before the hook was agreed were refused twice; two or three choruses to choose from,
  then the song. No stage directions in the lyrics for the music model: thunder and spoken lines became breaks nobody wanted.
- **A sequel answers the open pictures of its predecessors.** Look at the real frames of the earlier films (crossed fingers,
  the blade behind her back) and list them before writing. The user tests the logic of every action: who does it, why, how do they know?
- **Fewer, longer shots.** The plan went from 80 shots to 56 at the user's wish. A detail (crossed fingers) belongs into the
  camera's way around the person, not into an extra short shot.
- **One place, one plan.** Before several takes in one place: who stands where, what each camera sees behind them, what lies in
  which direction. The measure is the FIRST time the film shows the place. Scale and place of the main prop stay the same.
- **Direction and meaning of a repeated action** (lever down = on) are compared with its first time.
- **Eyes only.** The face pass drew hard freckles onto hosted takes; taking over just the eye area kept the skin. It
  was left out of blurred and turned frames.
- **Colour after enlarging.** FlashVSR+ changed contrast in dark shots: take the soft large-scale part (blur of a 320x180 copy)
  of brightness and colour back from the original, keep the new sharpness.
- **A replaced or joined take:** compare the number of frames of the whole film with the last version. One piece that is too short
  moves all lips behind it.
- **Review in small steps.** The user judged single seams, single overlays and before / after pairs, not whole films; sixteen
  versions in the end, each one kept, each compared with the last frame by frame so that only the wanted places differ.
- Not checked: whether another singer, language or place behaves the same with this model.

## The second film with Muse, from sheets only ("Drop by Drop", 2026-12-29: 4:06, 60 shots, 1080p)

Prompts, lips, choir, covers, props: ai-video `references/muse.md`, "What a second film taught". Words on signs: film-finish
`references/sign-text.md`. The rest:

- **Order at the end:** cut accepted -> eyes only on the small faces (11 shots, before / after strips) -> upscale -> colour back from the
  original -> signs painted -> overlays. The shots without an eye pass can be upscaled while the strips are being looked at.
- **Fact cards stay about 5 s.** The first version was too short to read (user).
- **The upscaler can bleach the pupils** of a small face in a side glance (about 80 px wide at 1280). Compare eyes before and after the
  upscale, not only before and after the eye pass. The user looked at the full version and kept it.
- **Judge small faults in the full 1080p file**, not on enlarged stills or the phone copy.
