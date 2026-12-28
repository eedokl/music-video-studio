# Camera toolbox: which camera for which moment

**Read this before the shot list of any film with AI video.** 30 named camera shots, each rendered once by us on
MiniMax H3 (2026-12-23). First decide what the moment needs, then the camera.

```
uv run camera_shots.py list [--need shock] [--sung]
uv run camera_shots.py show snorricam        # wording, slots, limits
```

## In the plan

1. Write what happens in every shot first, without a camera.
2. Mark the few moments that deserve a striking camera: the turn of the story, the drop, the first and the last
   picture. Rule of thumb: at most one shot in four, the same one at most twice, the rare ones once.
3. Give every other shot an everyday camera or a plain move ("pushes in from her waist to her face"). Neighbouring
   shots differ.
4. Write the reason next to each named camera (`"idea"`), one sentence. No reason, no effect.
5. Show the user the list as moment, camera, reason - before anything renders.

## By need

| The moment needs | Everyday | Striking | Once in a film |
|---|---|---|---|
| a shock, a sudden realization | | dolly-zoom, crash-zoom-in, crash-zoom-out, eyes-in, snorricam, whip-pan | yoyo-zoom |
| showing where we are | slow-pan-reveal, crane-down, jib-up | crane-rise, aerial-pullback, fpv-drone, overhead-swing, crash-zoom-out | |
| holding back, then showing | slow-pan-reveal, tilt-up-reveal | | |
| somebody looks strong | low-angle-hero, tilt-up-reveal, jib-up | hero-spin, orbit-360, super-dolly-in | |
| inside a head, through somebody's eyes | | snorricam, pov, eyes-in, dolly-zoom | |
| something is wrong | handheld | dutch-angle, snorricam | fisheye |
| speed, a chorus, a drop | handheld, walk-past-camera | whip-pan, super-dolly-in, orbit-360, hero-spin, fpv-drone, overhead-swing, crash-zoom-in, cutaway-montage, snorricam | rooftop-swing, yoyo-zoom |
| lift-off, freedom | | crane-rise, fpv-drone | rooftop-swing |
| another place, time or person | rack-focus | whip-pan, time-lapse, cutaway-montage | split-screen |
| alone in the world | | aerial-pullback, time-lapse | |
| closeness | | pov | |
| comedy | | | fisheye |
| the last picture | walk-past-camera | aerial-pullback | |

`dolly-zoom-telephoto` (background comes closer) failed: do not use.

## Made in the edit from several takes

Not a camera of one take: plan every window as its own shot, put them together in the cut (`camera_shots.py show <id>`
has the steps and sizes). Never a `"camera_shot"`; `compose.py` stops on it. Each at most once in a film.

| Effect | The moment needs | Takes | What it does |
|---|---|---|---|
| `split-panels-stop` | a shock that hits everybody | 3 | the full picture shrinks to a tall panel on a beat, two reactions slide in, then the action in all three stops at the same moment (as in "Ocean's Eleven") |
| `two-windows-same-moment` | a secret, a joke | 2 | left what she shows (hand on the heart), right what she hides (crossed fingers), both from the first frame, 1/3 + 2/3 |

Both were taken into a finished film (2026-12-26). `split-screen` above is the other way: H3 draws three panels in one
take, without control over the sync. When the moment counts, use separate takes.

Two more joins hide a cut inside a camera move; the film's timing stays, so sung takes keep their lips. Both are made by
film-finish `join_takes.py`:

| Join | The moment needs | Takes | What it does |
|---|---|---|---|
| `crash-zoom-join` | a punch line, a realization | 2 of the same song time | the wide take rushes onto the face, the close take goes on at the fastest point |
| `whip-pan-bridge` | another place in the same breath | 2 | the camera whips from one room into the next, across a bridge made from the edge of the second picture |

`join_takes.py iris` closes the last picture in a circle that follows a detail (a hand, a grin), rests, then goes black.

## How sure we are

- **"Works" means one take**, silent, on Claudia, PRISM build at 1344x768. A new place or figure needs a pilot.
- **Dolly zoom:** at full length she kept her size with 2 of 2 seeds (1.07x, 1.11x). Head and shoulders 1 of 3; a calm
  face helps, render 3-4 seeds and keep the steadiest. Waist-up never held in 9 wordings with a push. It needs tall things behind her.
- **Crash zooms:** H3 takes over a second; speed the zoom up to 3 frames in the edit (silent takes only).
- **Weak or mild:** rack-focus is easy to miss, time-lapse blurs mainly the near people.
- **Two people:** whip-pan and rack-focus.
- **She must be moving:** snorricam, handheld, crane-rise.
- **Hosted engines, LTX:** the wording is untested there; use it as an idea and write the camera in their own style. Muse has
  its own table below.
- Bullet time does not exist in H3: hold a frame of an orbit-360 in the edit, or take Muse.

## With singing

None of them was tested with singing on H3. For a sung line choose a camera that keeps the face large and visible, and make
a pilot: snorricam, low-angle-hero, dutch-angle, handheld, crane-down (`list --sung`). Put the big moves on the silent
shots between the lines.

## With Muse Video 2

From one film (2026-12-27/28), one to three takes each. Write the camera as ONE sentence with start, way and end, and give it
its own windows of seconds; general rules: ai-video `references/muse.md`.

| Camera | Result | Wording that worked |
|---|---|---|
| crash zoom in | yes, also sung, time met to about 0.1 s | "0.0-2.4 s it glides backward in front of her. 2.4-2.7 s a violent crash zoom in: the lens zooms in a fraction of a second straight onto her face, the city behind her streaks with motion blur. 2.7-5.0 s it holds perfectly still on the close-up" |
| crash zoom out | yes | the same with "zooms back to the very wide view from @Image4"; "after it he is small and alone" |
| eyes in | once as ordered, once a hard jump | check frame by frame; else enlarge the frames before the jump yourself |
| half circle, quarter circle | yes | "moves slowly and at an even speed in a quarter circle around her, keeping her in the center, and ends beside her" |
| full circle | yes, after two tries | one picture of the place per direction, different backgrounds at start and end, "always onward in the same direction, never back" |
| bullet time | yes, first try | wax figures, voice only as audio, camera in a quarter circle (`muse.md`, "Standing still") |
| whip pan to a second place | yes, exactly in the pause | split the lyric line into two windows; "it whips once quickly to the side and stops on her again" |
| time lapse | yes | camera and person calm, start and end from the same position |
| rise with something that flies up | yes, from close to straight above | the rise gets its own window near the end; hard cut into the running rise |
| down to a puddle, up along the dress | yes | start and end picture given |
| steep flight up in 2-3 s | **no**: rushed, smeared, hidden cut | stay near, or give it 5 s |

A crash zoom reads as a cut in `hidden_cuts.py` (`--allow 2.3-2.8`). At a cut between two views of the same place compare light
on the FACE, not the mean of the picture (42 against 56 was seen at once), and where people and furniture stand against the
first shot of that place in the film.

## On a shot

```
{"name": "s12", "from": 40.0, "to": 46.0, "engine": "h3", "technique": "moving", "framing": "wide shot",
 "camera_shot": "dolly-zoom", "camera_slots": {"BACKGROUND": "the tall towers"},
 "idea": "she understands that he is gone", "action": "she stands still, her calm look turns inward"}
```

`compose.py` writes the opening framing and the camera from the recipe; the shot's `camera` and `framing_text` are
then not used, `framing` only picks the size where a shot has two (dolly-zoom: `wide` or `close`). A shot that needs
slots stops with an example when one is missing. The wording was tested inside the author's prompt frame, not yet
inside ours. For a close framing give the shot a `wardrobe` without shoes: named clothes outside the picture probably
turned up as stray boots (rule `shoes-outside-the-frame`).

Wording adapted from Loop Forge, github.com/loopforge0/minimaxh3-shots-skills (MIT, `assets/camera_shots.LICENSE`).
