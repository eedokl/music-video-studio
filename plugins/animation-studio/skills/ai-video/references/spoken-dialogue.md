# Spoken dialogue takes: what the audio track must look like, H3 against MAGI-2 (Seedance: `seedance.md`)

Found 2026-12-05 on one film ("Ausgeloggt", 2-4 people in a shot, German dialogue from an ElevenLabs v4 text-to-dialogue
per scene). 17 H3 / PRISM takes of a night run against the H3 takes of an earlier version and one MAGI-2 take of the same
shot. Judged with a MediaPipe mouth-opening curve against the speech envelope, face cut-outs at 3-4 fps and Whisper -
findings, not statistics.

## The audio track decides the lips (H3)

The same model gave "almost perfect" lips in the first version and barely any in the second. Only the audio given to it
had changed:

| | first version - lips good | second version - lips mostly off |
|---|---|---|
| speech starts at | 1.0 s | 2.2-4.8 s (1.6 s cut lead + up to 2 s pre-roll) |
| pause at a change of speaker | always 0.5 s | 0.08-0.4 s (the natural timing of the dialogue model) |
| source of the lines | clean single lines, joined | a slice of one continuous scene audio |
| non-text sounds | none | laughs, sniffs, a "Ha!" from the audio tags - not written in the prompt |

What it looked like: mouths move already in the leading silence (a figure "talks" before its line) - seen as a start
delay; after a fast change of speaker the wrong mouth or none moves for a syllable or two and then catches up; a shot with
one line and no change was the only clearly synced one (r 0.61; the others around 0, best offset jumping between -0.5 and
+0.5 s - no constant offset to slide).

Community reports say the same (no official MiniMax document covers it): silence in the input turns into "a garbled
version of the input audio", clips "start with gibberish"; an incidental chuckle not written as dialogue broke the voice
binding; past ~6 turns per shot it gets unreliable; H3 takes no timestamps, only order. Remedies reported: near-silent
noise instead of digital zero, an ambience line in `overall_soundscape`, every line ending with a period.

Rules for the audio of a spoken H3 take:
- speech from ~1.0 s (cut lead and pre-roll come from the picture, not from silence at the start);
- fill pauses with near-silent noise (RMS ~1e-4), never digital zero;
- 0.5 s at each change of speaker; build the track from single lines, not a slice of a continuous dialogue;
- remove sounds the prompt does not name (laughs, sniffs, interjections from audio tags) - mix them back in the edit;
- at most ~6 turns per shot; split longer exchanges;
- name every line with its speaker in order, listeners "keep the lips closed".

Untested as a whole: these rules were derived from the comparison; a pilot with all of them is still open.

## MAGI-2 with two speakers in one take

Before, MAGI-2 takes had always had exactly one moving mouth (the other voice muted, `magi2.md`). One test with two
speakers in one 8-s take (Higgsfield, 20 credits):

- input: `--image-references` of both figures, `--audio-references` = the three lines, speech from 0.5 s, near-silent
  noise in the pauses;
- prompt in prose ("image 1" / "audio 1"): who says which line in quotes, in order, and after each line "while he speaks,
  <the other> keeps his lips closed"; "Only one person moves their lips at a time. GERMAN, no English, no extra
  syllables";
- result: each man moved his lips only on his own lines, the other kept his mouth closed; Whisper found every word in
  the returned sound.
- MAGI re-speaks the audio: its returned sound is a little slower (+0.45-0.7 s by the last line) and the lips follow
  that sound, not the input. With our own track under the picture it drifts; with MAGI's sound it is in sync.
- the user preferred MAGI's own sound for speech. Check the voices by ear: they must still match the cast voices.
- picture: one calm side shot, faces in profile, a costume colour changed (purple instead of red robe) - give the
  costume colour and the action (here a shared gesture) explicitly.
- cost 2.5 credits/s: a 5-minute film of ~26 dialogue shots ≈ 500 credits.

## Choosing

- Dialogue with several people in one shot, published film or no EU-licence problem: MAGI-2 two-speaker take with
  MAGI's own sound (one pilot showed it; check every take by strip and by ear).
- Seedance 2.5 also plays several speakers in one take (two men from reference pictures; four people from a start
  image, three speaking) - 3 credits/s at 480p against MAGI-2's 2.5 at 1080p, slower speech, one changed word in two
  takes; details and the cashback offer in `seedance.md` ("Spoken scenes", "Cashback").
- Free / local test engine: H3 with the audio rules above; pilot one shot before a batch and check the LIPS, not only
  faces and costume.
- LTX: one mixed dialogue track gives no lip binding (`ltx-vs-h3.md`).
- Measuring: MediaPipe face mesh finds few faces in profile or under hoods; use it as a pointer, then face cut-outs at
  3-4 fps over the speech windows.
