# Seamless multi-shot with MiniMax H3: the context chain

`scripts/h3_chain.py` (and `minimax_ref.py --context`) - one continuous take of any length from several H3
reference-to-video shots, each continuing the end of the one before. The figure keeps walking while the world
around her changes (night street -> sunflower field -> desert in a sandstorm -> blossom meadow), and nobody sees where
one shot ends. **Test engine**: the H3 licence excludes the EU, the UK, the USA and South Korea, outputs included
(`models.md`).

## Where it comes from

A tutorial on the ComfyUI node pack ComfyUI-Easy-Media (its "MultiTrack Editor": a timeline of H3 segments, each set
to `shot` = new set-up or `context` = continue the previous one). Read from the pack's own schema: a context segment
starts from the delivered last **22 frames** (~0.92 s at 24 fps) of the previous segment, and those frames are locked.
The segments are sampled one after another, so the card only has to hold the longest segment and the length has no
limit. A later segment knows nothing of the earlier ones except those 22 frames and the shared reference pictures.

We do not need the pack: ComfyUI's own `MiniMaxH3AddGuide` anchors a clip of 17k+5 frames (22 = 17 + 5) at any frame.
`minimax_ref.py --context PREV.mp4` anchors the last 22 frames of PREV at frame 0 in both passes. Every take now also
writes `<take>_tail.mkv` (those 22 frames, lossless), which the next take reads instead of the compressed mp4, so the
colour does not drift through a long chain.

## Use

```
uv run h3_chain.py chain.json --dry-run      # prompt check + plan + time estimate
uv run h3_chain.py chain.json                # render the missing shots, then join
uv run h3_chain.py chain.json --redo s3      # s3 again (old take -> takes/alt/s3_vN), and s4... if they continue it
uv run h3_chain.py chain.json --approve s3   # looked at and good, render on
uv run h3_chain.py chain.json --join-only
uv run chain_check.py takes/s3.mp4 --prev takes/s2.mp4 --sheet check/s3_sheet.jpg    # one take by hand
```

```json
{"refs": ["refs/face_sheet.jpg", "refs/close.jpg"], "quality": "dev", "seed": 31, "frames": 156,
 "out": "multishot.mp4",
 "shots": [{"name": "s1", "prompt": "prompts/s1.txt"},
           {"name": "s2", "prompt": "prompts/s2.txt", "mode": "context"},
           {"name": "s3", "prompt": "prompts/s3.txt", "mode": "shot"}]}
```

The first shot is `shot`, every later one `context` unless it says `shot` (a hard cut). Shot length: 156 frames
(-> 158, 6.6 s) worked; 22 of them are the hold and 17 are drawn again by the next shot (see Handover), so each context shot adds ~5 s of film. The join drops those 22
frames and writes `<out>.seams.json` (where the seams are). A frame sheet of every take lands in `check/` - look at
it before the next shot is rendered on top of it. Approve the chain in `dev`, then render it in `prod` (a new profile is
a new take: every shot of the chain again, in order).

Redoing one shot changes the frames the next shot started from: `--redo` therefore redoes the following context shots
as well. `--keep-next` keeps them, and the seam after the redone shot then jumps - only for the last shot or when the
next shot is a hard cut anyway.

## Handover: pictures or the locked latent (since 0.98.0)

**Default for new chains: the locked latent and 17 frames drawn again.** A chain file without `"handover"` whose takes
exist already goes on the way they were made (takes from before this default, also set-aside ones in `takes/alt`:
`guide`), so an old chain does not change. `--dry-run` prints which one is used; write `"handover": "guide"` to get the
pictures. `minimax_ref.py` by itself still defaults to `guide`.

`"handover": "latent"` (`minimax_ref.py --handover latent`) writes the latent of the shot before into the
first 22 frames of the next one and locks it (noise mask 0) in both passes, instead of handing the frames over as
pictures. `"drop": 17` also leaves out the last 17 frames of every continued shot; the next shot starts before them and
draws them again. Plan, vocal slices and join follow by themselves. Stock ComfyUI nodes only. Every take must keep its
latents (the chain does that; by hand `--keep-latent`, ~23 MB per 158 frames in dev), and quality and size must stay the
same along the chain. After a shot with an `end_image` nothing is dropped, or the film would never show that picture. After ComfyUI-H3-Motion-Context and the Geiru Context Suite (not needed).

Measured on one seam (2026-12-28, scenes/h3_multishot/latent_pilot; same prompt and seed 31, PRISM dev, Spark 20 %, silent):

| | guide | latent | latent + drop 17 |
|---|---|---|---|
| repeated frames against the original | 25.9 dB | 39.1 dB | 38.4 dB |
| brightness, frames 17-21 (grey levels) | +2.6 | +1.1 | 0.0 |
| sharpness, frames 17-21 | x1.32 | x1.09 | x0.99 |
| picture change at the join (11 frames before) | 12.5 (3-8) | 7.6 (3-8) | 8.1 (4-8) |
| time | 315 s | 257 s | 268 s |

A sung seam (2026-12-28, scenes/erkenn_dich_selbst_nahtlos/latent_pilot; c12 -> c13, 226 frames, seed 31, vocal locked):

| | guide (the film's take) | latent | latent + drop 17 |
|---|---|---|---|
| repeated frames against the original | 25.1 dB | 39.2 dB | 39.6 dB |
| brightness, frames 17-21 | +6.6 | +1.4 | 0.0 |
| sharpness, frames 17-21 | x1.51 | x1.07 | x1.01 |
| picture change at the join (11 frames before) | 24.9 (13-16) | 16.2 (12-19) | 14.6 (13-21) |
| mouth against the vocal, 5.4 s across the seam | r 0.41 | r 0.53 | r 0.49 |

The mouth lag was -0.04 s in all three; the r differences are too small to rank them. The guide take has a slightly older
prompt (wording of <Subject 2> and one rule) and so another c12 before it; its numbers are typical of the 31 seams of that
film (median +4.4, x1.46). Two seams, one seed each: no `prod`, no chain of several latent links yet. The sound is not
handed over (a sung chain gets its vocal slice anyway). A cross-dissolve inside a shot is a matter of the prompt and stayed one in all three.

## A sung chain

```json
{"refs": ["refs/face_sheet.jpg", "refs/close.jpg"], "quality": "dev", "frames": 226, "out": "film.mp4",
 "vocal": "vocals.wav", "song": "song.wav", "song_start": 0.0, "approve": 2,
 "shots": [{"name": "s1", "prompt": "prompts/s1.txt", "places": ["places/hall.png"]},
           {"name": "s2", "prompt": "prompts/s2.txt", "places": ["places/hall.png", "places/roof.png"]}]}
```

`h3_chain.py` cuts the vocal slice of every shot itself: a context shot's slice starts 22 frames (39 with the 17 dropped ones) **before** the end of
the shot before, so the held frames hear the same words the shot before sang over them. The start comes from the real
length of the finished takes. A slice without a voice is rendered silent; `"sung": true|false` on a shot decides by hand
(needed when the stem carries a choir or bleed). The vocal is locked (`"lock": "on"`), and the join lays `song` under
the film. 226 frames (9.4 s) worked throughout; each context shot adds 8.5 s.

`--dry-run` prints `song_start` of every shot. Write the lines into the prompt at their time **in the shot**
(word time - `song_start`): "At 00:03.250 <Subject 1> sings: <d>[German] ...</d>", define `<Audio 1>` in
`subject_definitions`, and close with "Between the lines her lips are closed." In a silent shot: "Her lips stay closed
for the whole shot; she does not speak or sing."

## Check every take before the next one is built on it

A fault in shot 5 is in the start of shot 6, so it costs every later take. Two nets:

1. **Numbers** (`chain_check.py`, after every take): a hard cut inside the take (scene score > 0.25) or a hectic camera
   (motion > 23) sets the take aside and renders it with the next seed, three tries. The colour value only points to a
   place to look at.
2. **Eyes** (`"approve": 2`): the run stops as soon as two takes wait for a look and writes `<out>_so_far.mp4`. Go through
   `check/<name>_sheet.jpg` (4 frames a second, the end of the take before in red), then `--approve` or `--redo`. No
   number found these: a person appearing out of nothing, walking through a pane of glass, a second staircase, lamp
   stands and flight cases on the stage, a back wall changing colour, a jacket turning beige, someone walking backwards.

With `approve` 2 the card renders one take ahead while you look; when the older one falls, the younger one falls with it.
Fall back to an earlier version by moving its files from `takes/alt/` back - then every later context shot is due again.

## Plan the whole chain first

There is no cut to hide behind, so what a cut normally covers has to be planned:
- **A continuity list** from shot to shot: where she stands and on which level (down the stairs means up again before the
  next scene on the stage), who is in the picture, clothes, props and who holds them, light, where the camera stands.
- **Settle clothes and build of every figure on a test take before the chain.** A change of mind later is visible in the
  middle of the film, or costs the chain from there.
- **Read the last second of the finished take before writing the next prompt.** Takes do not end as planned (both figures
  were already standing up); a prompt that contradicts the held frames fights them. So write the prompts of the later
  shots as drafts.
- **Change the place in the silent parts**, wide if you like; keep the sung parts from the knees up or closer.

## Prompts (MiniMax's six-section format, `h3-ref2va.md`)

`h3_chain.py` warns about the first four:
- **Every shot complete.** `subject_definitions` with the full identity text and the outfit in every prompt; the
  model never sees the other prompts. No "the same woman", "as before".
- **Hold first, then change.** A context shot opens with: "The camera keeps the direction and framing it arrived
  with and she keeps walking with the same stride and the same light." Nothing new before ~2 s - no cut, no line, no
  new action. Text that contradicts the locked frames comes out as an overlay, not as a change.
- **End in motion** when a context shot follows: "She is still walking at the end." Not "ends", "arrives",
  "settles", "stops" - the next shot would start from a standstill and look frozen.
- Give the hold something small to do (breath, a look aside) so it does not read as a freeze.
- **Describe the change physically and slowly.** "From about 00:02.000, without a cut, the sunflowers wilt, dry out
  and sink into the ground and the path turns into fine golden sand" became a real transformation in the pilot.
  "The asphalt turns into a dirt path, the buildings dissolve into sunflowers" became a 0.4 s cross-dissolve - smooth,
  but a dissolve.
- The pictures define identity only: no `<Picture N>` as the first frame; no `<Video N>` for the continuation.
- **A change of place needs two place pictures**: the place at the start first, then the one after the change ("they show
  only places and are references for the look of the rooms, not frames"). With the new place alone H3 cut straight to it.
  Keys `places` in the chain; the tool warns when the first one is not where the shot before ended.
- **Let visible machinery do the change**: a curtain falls, a pane comes down on wires, a lift rises, walls roll apart. It
  usually gives a physical change instead of a dissolve - not always (one curtain never fell), so check it.
- **One action per take, and give it time.** Walking while a lift moves, or taking glasses and putting them away, went
  wrong. Say when it starts and what she does until then.
- **Say how calm the camera is**: "moves slowly and steadily, never faster than a slow walk, at most a quarter turn around
  her in the whole shot". Without it several takes came out hectic.
- **Do not rely on forbidding things.** "no lamp stand", "no cases" stood in the prompts and both came all the same.
  Describe what IS there ("behind her only the dark empty stage") - and look at the sheet anyway.
- She may turn away: a walk seen from behind is fine in silent parts, better than a figure walking backwards for the lens.
- Seen from behind or far away, the small canon details (streak, hair clip) are not drawn; they come back in the
  close-up. Put the close-up at the end, where the figure turns to the camera.

## A fixed end image on a link (since 0.97.0)

`minimax_ref.py --context prev.mp4 --end-image end.png --ref face.jpg --ref end.png`, or `"end_image"` on a shot of the
chain: the last 22 frames of the shot before are anchored at the front and the picture on the last frame. The picture is
also given as a reference (the chain does that itself). One 25 s take of a singing woman whose costume changes piece by
piece was made like this (first link: start image + end image, two links with context + end image): the mouth ran through
both seams (sound match r 0.99), and the next link started from a known state. Used so far with `--context` only.

- Put the seam into a calm moment between two changes, and describe the state already reached in full in every prompt.
- "Every changed piece stays for the rest of the shot", then one time per piece. Name order and place of the growth
  ("begins at her neck on both sides and runs down"). Keep moving edges such as fur cuffs out of the frame.
- A small jump in tone at a seam: film-finish `match_take.py` with the end of the shot before as the reference.

## Pilot (2026-12-20, scenes/h3_multishot)

Claudia v2 (face sheet + close-up as `<Picture 1/2>`, outfit in text: white racer-back tank top, bottle-green satin
midi skirt with a slit, black ankle boots), four shots of 158 frames, PRISM `dev` 1344x768, Spark 20 %, silent:
rainy neon street from behind (camera rising) -> sunflower field -> desert, profile, sandstorm rising -> snow and
cherry-blossom meadow, she turns and smiles into the lens. 23.6 s of film, 235-320 s GPU per shot (16 GB card).
Seams: framing, stride and colour run straight on in the frame strips; the outfit holds through all four shots.

## The long sung chain (2026-12, scenes/erkenn_dich_selbst_nahtlos)

A whole song (4:32) planned as one take of 32 shots in `dev`, 226 frames each, about 10 minutes per take on the 16 GB
card; 23 shots were finished when this was written. The film was not joined yet, so the seams were judged take by take,
not in the finished film. The runs were made with a scene script; `h3_chain.py` took over its method. Every prompt rule
above that came from this chain rests on a handful of takes, without a clean A/B test. Counts: four takes were set
aside by the numbers (two hard cuts, two hectic cameras), clearly more by eye.

## Onto a take that is already in the film (2026-12-22, After the Wedding)

To let a new shot grow out of a finished one without a cut, chain onto the earlier take **as it stands in the film**:
cut it at the film's cut frame (`select='lt(n,N)'`, N = (cut - take t0) x 24), give that file as `--context`, and set
the new take's song start to `cut - 22/24`. Its first 22 frames are then the last 22 frames the film shows; drop them
in the cut. Checked: frame 0 of the new take matched frame N-22 of the cut earlier take. The new take is rendered for
the rounded H3 length (17k+5) - write its timeline for that length, or the events slide later (177 asked -> 192 made).

## Enlarging a finished chain to 1080p (pilot 2026-12-28, one sung seam, 2 x 226 frames)

Compared on the same two finished `dev` takes (1344x768), all at 1920x1080. "Same picture" = PSNR against the source
after alignment, whole picture / face; the time is GPU time per take on the 16 GB card.

| way | same picture | time | what the eye sees |
|---|---|---|---|
| FlashVSR+ | 28.8 / 26.2 dB | 260-325 s | closest to the take, a little soft; one eye nearly shut in one checked frame |
| latent upscale + redraw from 63 % noise (their method, rebuilt) | 24.2 / 22.2 dB | 850-900 s | crisper eyes and hair, but harder creases at the mouth and an invented strand on the cheek |
| our second pass from 92 % noise (`prod-h` setting) | 19.0 / 17.6 dB | 870-890 s | another performance: mouth shape and smile change |

- **Enlarge finished takes with FlashVSR+.** The 92 % pass is made for small drafts, never run it over a finished sung take.
- The cut itself is as smooth as any other frame step in all three (difference to the neighbours at most 0.1 dB).
- The rebuild used stock nodes, without their tiles, shared noise and lead-in decode: it rates the method, not their node.
- FlashVSR+ crops slightly to 16:9: align before measuring, unaligned it wrongly came out at 19.4 dB.
- Sharpening: their RCAS gives nothing that `cas` 0-0.1 does not (same edge gain, same grain); strong `cas` is cleaner.

## Not tried yet

`prod`; a `shot` (hard cut) inside a chain; reference sizes `max`.
