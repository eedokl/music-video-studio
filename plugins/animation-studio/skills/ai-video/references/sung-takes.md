# Sung takes on hosted models: Wan 3.0, Happy Wan, Seedance, MAGI-2

How a character sings a given vocal in time, on the video models of Higgsfield. Learned on one 4-minute music
video (2026-12, 42 takes, a woman singing with a second person in most pictures) and from the wiki of the makers
of the Claudia music videos (claudia.gallery, pages "seedance" and "recipe", read 2026-12-09; their method is
retold here in our words, with what our own tests confirmed and what they did not).

Everything here is hosted and paid per second: ask the user before every job and name the price. Prices and
model behaviour are of 2026-12 and change; run `generate cost` before a batch.

## Which model for which shot

| Shot | Model | Why |
|---|---|---|
| one sung line, calm, close | **Wan 3.0** | best picture and camera, natural mouth, copies our vocal 1:1 |
| two sung lines, or the person moves | **Happy Wan** | steady offset over both lines; the mouth is a little overdone |
| held notes, legato, chorus with choir | **Seedance 2.5 with the black-video trick** | the entry is always right; 480p, dearer |
| dance, a full turn, a gesture while singing, living surroundings | **Muse Video 2** (one pilot shot, then one whole film) | in time over two lines, cheapest per second, 720p: `muse.md` |
| walking, entrances, exits, the ending, no singing | **MAGI-2**, silent | it sings a given vocal again and early: never for lip sync |

This split is the user's choice after three A/B tests on real shots; it is one film, not a benchmark. The Muse row
came later (2026-12-26) from another film and was not compared with Wan, Happy Wan or Seedance on the same shot.

- **Wan 3.0** ran away in the second line of two-line takes (0.6-0.7 s early, twice) and was even on one line.
  A fixed offset does not repair that. Give it one line.
  *Note, 2026-12-28:* a later measurement with SyncNet did not find this drift. Mouth against vocal, line 1 / line 2
  (minus = mouth early): T24a -0.24 / -0.24 s, T30a -0.12 / -0.12 s, T30b -0.08 / -0.12 s, T35a -0.04 / -0.08 s.
  The 0.6-0.7 s came from the mouth-opening curve; on T30a the user compared both by eye and SyncNet's offset fitted.
  Four takes of 5-9 s, one film, one singer: the user keeps the one-line rule.
- **Happy Wan** stayed at a constant offset over two lines (0.25 s early in one test, none in another). It sings
  short lines again in its own rhythm, and a second person tends to make large arm movements: write "his
  movements are small and slow, no waving, no raised arms".
- **Seedance** plays theatrically (mouth wide open). The user found its lips perhaps the best with the trick
  below, but it costs more and comes at 480p.
- **MAGI-2** ignored the vocal in every way we fed it (sound correlation 0.25 to the original, words up to 1.1 s
  early, doubled words). Use it where nobody sings; `references/magi2.md`.

## Feeding the vocal

- **Only the lead-vocal stem**, never the mix, cut to exactly the length of the take. Do not fade it out at the
  end: let it run into the next line, so the cut is free to come a little later.
- **Start 0.5-1 s before the first word** (claudia.gallery; our takes confirmed it) and never cut inside a word.
  Wan sings from the first frame even when the vocal starts later, so a long silent lead-in is filled with singing.
- **Wan 3.0 and Happy Wan take the stem directly** as an audio reference. Wan 3.0 returns it unchanged (sound
  correlation 0.99); Happy Wan keeps the timing and changes the sound, which does not matter under the song.
- **Seedance needs the black-video trick.** Given the stem directly as an audio reference it moved the sound
  0.5 s forward (it swallows the silence at the start) and the mouth came 0.58 s early: "not very lip-sync", said
  the user. Given the same stem as the **sound track of a black MP4, passed as a video reference**, the sound
  stayed in place (0.03 s) and the mouth too (0.12 s early, curve r 0.76), with the same prompt. This also held
  over 15 s and two lines. The claudia.gallery wiki passes the stem directly; on our account that was not enough.
  The section "Lip sync" in `references/seedance.md` describes Seedance without the trick.
- **Name only words that can be heard in the piece.** A prompt that quoted the start of the next line, which was
  almost silent in the piece, made the model sing it a second early into the pause. Times from a lyric sheet are
  not enough: check the level of the piece.
- Wan 3.0 does not combine a start image with further reference media. Give only the start image and nail the
  clothes down in the prompt: with a face sheet as a second reference the picture jumped to a close-up in the
  sheet's clothes after 5.7 s.

## How long, and how much singing

- **At most two lines and 10 s per sung take** (the user's rule after four long takes of 13-16 s with four or
  five lines slid by 1-3.5 s). One line for Wan 3.0.
- **It depends on the seconds that are really sung, not on the length.** Measured on twelve Happy Wan takes: all
  good ones had under 4.5 s of voiced singing, the middling one 5.7 s, all bad ones 7-10 s. A 14.5 s take with
  4.2 s of singing and a clean pause was fine.
- **Risky whatever the length:** chorus and legato (under two note entries per second, long held notes, a choir
  in the backing), and a pause of more than 2.5 s inside a take (the model sang into it, 3.5 s early). Give such
  lines their own take or Seedance with the trick.
- **Check before paying:** `sung_risk.py --vocal <lead stem> T30a=153.6-160.6 ...` measures voiced seconds,
  entries per second, held notes, the longest pause and the choir level of each planned piece for free and gives
  low / medium / high with the reasons. On the twelve takes above it put the four bad ones on high and the
  middling one on medium; it called one good take with a 4.5 s pause medium and missed a slightly late second line.
- **Generate 1.5-2 s more than the place in the film**, and never use the last 0.4 s of a MAGI-2 take (frozen).
  Muse Video 2 has no frozen end: about 0.5 s is enough there (`muse.md`).
- **Measure the voice in the song before every sung take and compare it with the seconds in the prompt** (user,
  2026-12-29), over the whole take with its reserve: `vocal_times.py <lead stem> --from S --seconds N --prompt P`. Free, one
  second. `muse.py` and `seedance.py` do it themselves and do not send a take that fails; a project script of its own and
  the local engines need the call before the render. Whisper word times alone are not enough: a word reported at 41.94 s was
  heard at 42.2 s.
- **After the take: audio in against audio out first** (user, 2026-12-29): `vocal_times.py <sent.wav> --out <take.mp4>`
  compares the vocal that was sent with the sound in the take, second by second (offset, drift, sung anew, singing in the
  silence). Only when that fits does a mouth measurement say anything; a mouth curve against the song mixes both errors.
- **Plan the words of the reserve too.** The vocal piece and the prompt both run on to the end of the take: same stem, the
  words that are really sung there, with their seconds. Never fade the vocal out or pad it with silence at the end of the
  planned line: the lips close while the song sings on, the cut cannot move and the extra seconds are worthless (it
  happened several times, last on 2026-12-29 with three Muse takes of a project script). Closed lips, a look or a smile
  after the line belong only where the stem is really silent - measure it. `compose.py`, `muse.py` and `seedance.py` add
  the words from the song sheet; a project script of its own must do the same.
- **Walking only in gaps of the song**, then a hard cut. A sung take in a wide shot with an entrance lost the
  face and the lip sync. Sung takes are close; a close-up of the character as a second image reference holds
  her face (not with Wan 3.0, see above).
- **At the start of a line the singer only sings.** An action at her entry (handing something over) pushed the
  singing back by 0.8-1.8 s. Put the handover into the start image or into a silent take.

## The script prompt

The shape of claudia.gallery, 200-400 words in marked blocks. With it Wan 3.0 gave the best mouth of the film on
the first pilot (r 0.76 at 0.04 s), with a walking singer and a moving camera.

```
[Audio Policy]        the sound is audio 1, a clean vocal; copy it exactly: same words, timing, tempo; no music,
                      no other voices; every action in this video is silent
[Generation Goal]     one continuous N-second shot without a cut: where, who, what she sings, in one sentence
[Reference Asset Roles]  image 1 is the first frame; everything stays as in image 1 for the whole shot
[Subject]             the singer in full (hair, marks, clothes "from image 1 for the whole shot"); only one of
                      her; every other person: where, what they do, "never sings, lips stay closed"
[Performance Timeline]  0-0.5s: lips closed; ...
                      0.5-4.3s: she sings "<line>", her lips forming each word exactly when it sounds in
                      audio 1; <one small action>
                      4.3-5.9s: she sings "<line>"; ...
                      5.9-7s: the words the song goes on with, as another line - "lips closed; <look>" only if the
                      stem is silent there
[Camera]              one line: a slow dolly back from the two-shot to a medium shot of her; the same
                      continuous take from start to end
[Core Requirements]   lip sync word by word; faces, hair and clothes as in image 1; solid furniture; no text
[Audio Policy]        the only sound is audio 1, copied exactly
```

(The wiki writes the block names in lenticular brackets; both worked.)

- **Times in the timeline come from the measured piece**, to a tenth of a second, with the sung words quoted.
- **"Lips closed" for every span without singing**, and for every other person.
- **A timed camera move instead of "locked on a tripod".** Our early rule (tripod, framing of frame 1 stays)
  kept the lip sync but made the film static: median motion 1.6 against 15-20 in the reference videos. One slow
  move per take, written with its start and end framing, kept the sync and gave the picture life.
- **Keep the singer's own action small**; let the camera and the second person carry the motion.
- "All furniture is solid; she never moves into or through the workbench" stopped a walk through a table.
- A short prompt of three or four beats was our rule before the script prompt; it is superseded.

## Cut lengths

- The reference video cut every 3.8 s in the median (55 cuts in 244 s); our first version held 6.6 s. Long sung
  takes there are 6-8 s with two lines and much body and camera movement, with calm close-ups between them.
- **Cut in the breath between two lines.** For a second line that sits badly: a punch-in (crop to two thirds on
  the singer) and three to five offset variants in steps of 0.3 s, labelled; the user picks by eye.
- Inserts without lip sync (the other person, hands, details) shorten the takes and hide a line that drifts.
- Hard cuts. Never slow a take down to make it fit.

## Frame rates and size

| Model | Comes as | Make 24 fps with |
|---|---|---|
| Wan 3.0 | 30 fps with a double step after every fifth frame (k % 5 == 3) | `even_steps.py`: an in-between frame at each double step (RIFE), then RIFE to 24 fps |
| Happy Wan | 24 fps holding 18 fps content (frame i % 4 == 2 doubled) | drop the doubles, RIFE back to the frame count |
| MAGI-2 | 25 fps with every 25th frame doubled | `drop_doubles.py` (same length, no RIFE) |
| Seedance 2.5 | 25 fps with one doubled frame per second | `drop_doubles.py` |
| Seedance 2.5, 480p through the CLI (one flight, 2026-12) | 24 fps, no doubles, but single skipped frames: one a second at first, later every 4-5 frames (29 in 216 steps) | `step_check.py --speed 1` (RIFE fills each skipped step) |
| any take that must run faster | - | `step_check.py --speed <s>` (RIFE), never `setpts=PTS/s,fps=24` |

- The pattern differs by model, resolution and month: measure every hosted take with `step_check.py` before the
  cut, and the finished film's camera moves once more. A flight that was sped up 1.3 x by dropping frames went into a
  film unnoticed and the user saw the stutter; ffmpeg's `minterpolate` evened it (8 uneven steps left) but bent a
  railing that crossed the picture quickly, RIFE left 2 (0 on the upscaled take) and gave the exact frame count.
  RIFE is not clean there either: in the two or three fastest frames the railing bars dissolved into dark smears on
  the snow. Look at the frames where something thin crosses the picture fast before taking either version.

- Never thin Wan 3.0 with `fps=24`: it adds a second stutter and the background jumps in a camera move. 25 fps
  does not help.
- 720p and 480p takes are upscaled locally with FlashVSR+ to 2048x1152 before the cut (about 30 s of work per
  second of take; the user found the hosted upscale poor on faces). The result can be two or three frames short.
  The plugin's own upscalers (`upscale.py`, `seedvr.py`) write a picture-only file and keep the take's model sound
  next to it as `<name>_model.flac` (`media.keep_model_sound`); FlashVSR+ is outside the plugin - keep the small
  take for its sound.
  Make the upscale a step of the shot plan: a cut that falls back to the small take hides the gap
  (film-finish `references/hud-overlays.md`).
- **Upscale the version that was picked, after every other pass.** The face pass comes first (it works on the small
  take), the user compares `_g` with the original, and the upscale reads `_g` only where it was taken - a rule
  "use `_g` when it exists" upscales a rejected pass without anyone seeing it ("Drück auf Start": 18 of 21 passes
  taken, 3 back to the original; the upscale script keeps an explicit list of those). Log which file each upscale
  read and its frame count in and out. A 1344x768 H3 take is cropped losslessly to 1344x756 first (16:9; 768 is
  not 16:9) and comes out at 2048x1152 with the same frame count (40 of 40 takes, ~4 min each).

## Checking a take

- **Sound against sound says nothing for a model that returns our vocal** (Wan 3.0, Seedance with the trick):
  look at the mouth in the picture. For a model that sings again (Happy Wan) the sound offset is the mouth offset.
- The mouth curve is usable over a whole take and too noisy per line: on a good take it still wandered by 0.7 s
  per line, and on lines under 2 s it was 0.6 s off. With two faces `mouth.py` often measures the wrong one:
  `--faces 2` follows both and takes the mouth that moves (one two-shot: "weak", r 0.15 with one face;
  "follows", r 0.61 at 0.12 s with two).
- On a close seated shot with fast lines both models measured weak (r 0.16-0.38: small mouth, turned head) and
  looked fine. There the eye decides.
- **Face drift starts in the start image**, not in the take: show the references next to the faces of every
  start image before paying for the take.

## What it cost (Higgsfield, 2026-12-09)

| Model | 8 s | |
|---|---|---|
| Wan 3.0 720p / 1080p | 12 / 24 credits | "prime" 22 / 44 |
| Happy Wan 720p with audio reference | about 16 | 2 credits per second in our jobs; the price list said 42 |
| Seedance 2.5 480p / 720p | 24 / 56 | cashback offer: `references/seedance.md` |
| MAGI-2 | about 20 | |
