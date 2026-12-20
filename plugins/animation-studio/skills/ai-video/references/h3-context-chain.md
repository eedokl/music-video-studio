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
uv run h3_chain.py chain.json --join-only
```

```json
{"refs": ["refs/face_sheet.jpg", "refs/close.jpg"], "quality": "dev", "seed": 31, "frames": 156,
 "out": "multishot.mp4",
 "shots": [{"name": "s1", "prompt": "prompts/s1.txt"},
           {"name": "s2", "prompt": "prompts/s2.txt", "mode": "context"},
           {"name": "s3", "prompt": "prompts/s3.txt", "mode": "shot"}]}
```

The first shot is `shot`, every later one `context` unless it says `shot` (a hard cut). Shot length: 156 frames
(-> 158, 6.6 s) worked; 22 of them are the hold, so each context shot adds ~5.7 s of film. The join drops those 22
frames and writes `<out>.seams.json` (where the seams are). A strip of every take lands in `check/` - look at it
before the next shot is rendered on top of it. Approve the chain in `dev`, then render it in `prod` (a new profile is
a new take: every shot of the chain again, in order).

Redoing one shot changes the frames the next shot started from: `--redo` therefore redoes the following context shots
as well. `--keep-next` keeps them, and the seam after the redone shot then jumps - only for the last shot or when the
next shot is a hard cut anyway.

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
- Seen from behind or far away, the small canon details (streak, hair clip) are not drawn; they come back in the
  close-up. Put the close-up at the end, where the figure turns to the camera.

## Pilot (2026-12-20, scenes/h3_multishot)

Claudia v2 (face sheet + close-up as `<Picture 1/2>`, outfit in text: white racer-back tank top, bottle-green satin
midi skirt with a slit, black ankle boots), four shots of 158 frames, PRISM `dev` 1344x768, Spark 20 %, silent:
rainy neon street from behind (camera rising) -> sunflower field -> desert, profile, sandstorm rising -> snow and
cherry-blossom meadow, she turns and smiles into the lens. 23.6 s of film, 235-320 s GPU per shot (16 GB card).
Seams: framing, stride and colour run straight on in the frame strips; the outfit holds through all four shots.

## Not tried yet

Sound (a sung chain needs the vocal slice per shot plus the context: the vocal would have to start 22 frames in);
`prod`; more than four shots; a `shot` (hard cut) inside a chain; reference sizes `max`.
