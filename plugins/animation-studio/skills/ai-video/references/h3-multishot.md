# A cut inside one H3 take (MiniMax H3 PRISM multi-shot)

`scripts/minimax.py --quality dev` renders one take from a start image, the take's vocal and a prompt
(`h3-start-image.md`). That prompt may hold **more than one shot**: H3 then cuts inside the take, and the vocal, the
lips and the people run on across the cut. Found on one pilot (2026-12-20, film "Nachtschicht im Spiegel", shots
S12+S13 of the hook, 10.3 s, one seed). **The user took the pilot into the film.** One take is little evidence: show a
pilot before planning a section on it. Same licence limit as every local H3 take (test engine, EU excluded).
The other way round - one long take from several separately rendered H3 shots with no visible seam - is the context
chain: `h3-context-chain.md`.

## When it is worth it

- Two short sung shots that follow each other in one place with the same person (a close-up, then a reveal or the next
  gag), where two separate takes would break the vocal or the action at the cut.
- The second shot needs a new set-up that the start image does not show (here: foam on the glass, a squeegee at the
  lens). H3 builds it from the text.
- Not when the second shot must hold the face exactly: only shot 1 has a start image (see faults below). Not for a
  shot that needs its own start image anyway (another place, another person in front).

## Prompt (MiniMax's own format)

Source: `docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md` in the Hugging Face repo `MiniMaxAI/MiniMax-H3` (the GitHub copy
answers 404).

- The usual head line `For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is
  fully referenced.` - the start image belongs to shot 1.
- `[Shot 1]` gets **no timestamp**. Every later shot starts with its cut time on the **whole clip's timeline**, strictly
  increasing, inside the clip: `[Shot 2] At 00:03.670, the camera cuts to a close shot of the same woman ...`
  (MM:SS.mmm). Cut words from the guide: "the camera cuts to", "the shot cuts to", "the shot changes to". Dissolves
  only when asked for.
- **Place the cut between two sung lines.** Then the shot after it only says "Her singing continues seamlessly across
  the cut" and gets its own `(S1) sings: <d>[German] ...</d>` with the next line. A line that runs across a cut needs
  `<scenetrans>` at the joining point in both parts (guide; not tried by us).
- The speaker keeps the same ID in every shot. Name the person again after the cut ("the same woman"), with what
  shot 2 must show (framing, props, the new state of the place).
- Times inside a later shot are clip times too: "From 00:08.000 she pulls the squeegee across the lens".
- A cut must add something (new framing AND new action); for a mere change of distance use a camera move.

`minimax.multishot_prompt(shot1, [(3.67, "the camera cuts to ..."), ...])` writes the `integrated_multimodal_description`
part from shot texts and checks that the cut times rise and stay inside the clip; the head line and the sound fields stay
as for a single take. The pilot's builder: `scenes/maschine_spiegel/pilot_multishot/prep.py` (machine-local).

## Length

H3 renders the next length of 17k+5 frames (124, 141, ... 192, 209, 226, ... 260): `--frames 248` came out as 260 frames,
`--frames 176` as 192. The take's json records the real count (`frames`); plans that keep their own frame count must
read it from there, and `minimax.h3_length(n)` gives it beforehand. The cut time in the prompt does not move.

## Check

- `cut_check.py take.mp4` - where the cut fell and whether it is hard. Pilot: hard cut at frame 90 = 3.75 s for a
  requested 3.67 s (+2 frames). Place the editorial boundary on the measured frame and never shift the take against
  the song.
- `sound_match` in the take's json as usual (pilot r 0.97, lag 0); `take_motion.py` (pilot 6.1).
- A frame strip with at least one frame per shot, and a dense strip over the action the later shot asked for.

## Faults seen in the pilot

| fault | why / remedy |
|---|---|
| freckles appeared after the cut | shot 2 has no start image, so the face drifts a little. Name the face marks again after the cut (not tested); compare a frame of each shot by eye or with `face_id.py` |
| foam drawn as thick dripping gel blobs | material words are taken literally; describe "a thin, almost clear film of soapy water with a few streaks" if it matters |
| the wipe came ~0.6 s early, during the last sung word | an action timed right after the last word starts early; put it 0.5-1 s later than wanted |
| extras looked like casual office workers, not the script's grey suits | shot 2 rebuilds the background from text: name the extras' clothes in every shot |

The editorial result: two shots that share one continuous vocal and one continuous background, without a jump at the
cut. For a cut inside a sung clip on LTX see `multishot.md` (LTX-2.5, ~1 usable take in 10).
