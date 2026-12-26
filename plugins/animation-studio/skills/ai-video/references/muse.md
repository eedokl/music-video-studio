# Muse Video 2 (Meta) for music videos: sung takes from a picture and our own vocal

A hosted model on the same CLI as Seedance (`seedance.md` "The CLI": binary, prompt as a JSON string through
`--prompt @file`, `generate cost`). The script is `muse.py`, see "The recipe".

**Where this page comes from.** Every statement carries its weight:

- **[ours]** seen in our pilot of 2026-12-26: ONE sung shot of 8 s, four prompts, one take each (32 credits). A
  singer in a white dress dances with a partner among wedding guests, two lyric lines in English. One shot, no benchmark.
- **[Meta]** Meta's documentation and prompting guide, read 2026-12-26 (dev.meta.ai/docs/muse-video and
  dev.meta.ai/docs/skills/muse-video-2-guide.md).
- **[skills]** two German prompt skills by other users ("muse-prompts", "musikvideo-skill" of 2026-12-23), retold in
  our words. Experience of their authors, not tested here unless the line also says [ours].

**Rules first:** every take is paid. Show the user the whole prompt and the price of `generate cost`, wait for a
yes, make ONE take, check it, show it. A yes covers that one take. The start image and the vocal leave the machine.
A rejected job is reported, never reworded to get past the filter.

## When to take it

- **Good for** [ours]: a sung shot in which the singer really dances, turns, walks or makes a certain gesture, with
  living surroundings, in one take. Two lyric lines in 8 s stayed in time in all four takes.
- **Cheap** [ours]: 1 credit per second at 720p on Higgsfield (Wan 3.0 720p: 1.5, Happy Wan with an audio
  reference: about 2, `sung-takes.md`; ask `generate cost`). A take came back in about a minute.
- **Not for**: the last bit of sharpness (720p is all there is [Meta]); a detail that must come out the same in every take.
  Against the local H3 take of the same shot the Muse picture was softer and darker, its gestures were clearer.
- **Open**: German singing, more than two lines, two singers, takes over 8 s, night scenes, several shots in one take.
  Make a pilot before planning a film on it.

## Limits

| | value | source |
|---|---|---|
| model id | Higgsfield `muse_video_2_0`; Meta API `muse-video-2.0`; fal `meta/muse-video-2/reference-to-video` | CLI, Meta, fal |
| length | 4-30 s, whole seconds. Always pass it: the defaults differ (Higgsfield 5, Meta 10, fal 5) | CLI, Meta, fal |
| size | 720p only (16:9 = 1280x720), 24 fps, even steps (`step_check.py`: no doubled frame in four takes) | Meta, [ours] |
| aspect ratios | 16:9, 9:16, 4:3, 3:4, 1:1, 21:9 | CLI |
| references | 20 images, 5 videos, 5 audio files; no slot of its own for a start or end image | Meta |
| price outside Higgsfield | 0.08 $ per second (Meta and fal, 2026-12-26); Meta also bills input video per second | Meta, fal |
| modes on Higgsfield | `generate`, `video_edit` (exactly one video, no audio), `video_extend` (needs a video) | CLI |

Blocked by Meta: famous people, politicians, well-known film characters. Results of the check can differ between runs.
The pages read do not say how finished videos may be used: **read Meta's and the platform's terms before
publishing** a film with Muse takes.

## The recipe for a sung take

1. **Vocal:** the lead stem alone, cut exactly to the length of the take (WAV, 48 kHz), handed over directly with
   `--audio-references`. No black-video trick. Start 0.3-0.5 s before the first word [skills]; the held last note may
   run to the end of the piece [ours].
2. **Word times:** measure them again on the lead stem of exactly this passage, with more than one window. Two old word
   lists of our song were up to 0.9 s apart; four Whisper runs on short windows agreed to about 0.1 s [ours].
3. **Start image:** the finished start image of the shot, already in motion (hair and skirt flying), as the only image
   reference. The prompt says "The clip opens directly on @Image1". It is an ordinary reference, but the first frame
   matched our picture in all four takes [ours]. A face sheet in other clothes was not tried (with Wan 3.0 it jumped into
   the picture, `sung-takes.md`).
4. **Length:** plan 1-2 s more than the cut needs. About 10 s is where the model follows a script best [Meta].
5. **Last line of the prompt, alone and word for word:** `Copy the audio from @Audio1 exactly without any changes.`
   One of eight sentences Meta lists for this. Without it Muse sings the song anew after a few seconds [skills]. With
   it the take's own sound lay at 0.00 s against our stem [ours, two takes measured]. It does not work when extending a clip [Meta].
6. **In the cut** the original song lies under the take; do not move or stretch the take.

```
uv run muse.py cost <work>                                    # price and notes on each prompt
uv run muse.py make <work> s11                                # dry run: the finished prompt and the price
uv run muse.py make <work> s11 --send --confirm-credits 8     # only after the user's yes to this take
```

`skills/ai-video/scripts/muse.py` of this plugin does steps 1, 4 and 5 from `<work>/muse/takes.json` (format:
`muse.py --help`): it cuts the vocal, turns `[[song seconds]]` in the prompt into take seconds, adds the closing lines, warns
about the traps below, keeps every prompt in `muse/log.json`, never writes over an older take and lays the song under a copy
to judge the lips. For our pilot shot it builds the same prompt and the same vocal, bit for bit, as the script the takes were made with;
its own sending has run only against a stand-in CLI so far. Editing and extending clips are not in it.

## The prompt the user liked best

Plain English sentences, lyric lines with their seconds. The user's verdict after the first three versions: "this is
how to prompt it" about the second one, only with nothing happening in front of the singer. That is this template:

```
The clip opens directly on @Image1 and is one continuous shot, no cuts. <light: source and side>, <what glows behind>, shot on 35 mm film with fine grain, natural skin, her face bright in the warm light.

<Name> is the woman with <hair> from @Image1. Her face, <marks> and <clothes> stay exactly as in @Image1. <Who else is in the picture, one sentence each.> <The others> dance around them with closed lips. <Name> is the only one who sings, in <language>, with the voice from @Audio1. Her lips form exactly the words that are heard. After the turn her face stays turned to the camera and sharp.

0.0-1.2 s: <Name> is in the middle of a fast dance turn. <Partner> keeps the raised arm up and lets go of her other hand. She spins one full turn under the raised arm, all the way around, her back to the camera for a moment, and lands with her face to the camera. Her skirt flies out into a wide circle and her hair whips around.
0.3-3.7 s, <Name> sings: "<line 1>"
Out of the turn she dances toward the camera: she steps wide to the left and throws her left hip out, steps wide to the right and throws her right hip out, her shoulders roll against her hips, both arms swing across her body. The skirt swings after every step. The hand-held camera moves backward quickly in front of her and keeps her in a medium shot.
3.7-8.0 s, <Name> sings: "<line 2>"
She keeps stepping from side to side on the beat, her hips and skirt never stop swinging. <One gesture on one word.> She holds the last word as a long note, still dancing, until the clip ends.
Behind her and beside her <partner> and <the others> dance fast and spin, long sleeves whirl. <Name> is always the person nearest to the camera, and the space between her and the camera stays empty. Everyone keeps dancing until the clip ends.

No subtitles, no on-screen text.
Copy the audio from @Audio1 exactly without any changes.
```

The turn, the steps and the costume are one example. Invent the movement for each shot from its line; what carries
over is the shape: **body part, side, path, result**, one after the other.

## What the four takes taught [ours]

| wording | what came out |
|---|---|
| "dances toward the camera with swinging hips and shoulders" | swaying, no turn, a calm picture |
| one full turn described from start to landing, then single steps with side and body part | a real turn and real dancing in three of three takes; once she turned twice |
| "the guests spin past close to the camera" | guests danced in front of her and hid her face twice in 8 s |
| "always the person nearest to the camera, the space between her and the camera stays empty" | face free, sleeves only at the edges, wide steps with the whole body in the picture |
| camera held "from the waist up", partner "sways gently", guests "several steps behind" | face free too, but the user preferred the livelier version before it; three things had been calmed down at once |
| oath hand and crossed fingers in one line | both came, clearly readable |
| "crossed fingers" alone | right in two takes, a finger heart in the other two. Next try, untested: "index and middle finger stretched straight up, the middle finger wrapped over the index finger, the thumb folded over the other two fingers" |

- **Change only the sentence that failed.** Everything else stays word for word: each run throws the small things anew
  (ear studs appeared, the streak in the hair became narrower, the gesture changed).
- **A turn hides the mouth** for about half a second. Put it on a word that may be lost, or before the first word.
- With a big dance the camera went back until the face was small for about 2 s: fine for a dance shot, wrong for a line
  that must be read from the lips.

## From Meta's guide and the two skills

- **Say what is seen and heard, positively.** Naming an unwanted thing can bring it. "No" only in the closing line: no
  subtitles, no on-screen text; "no speech" for a silent take, or figures may start to talk. "No music" is sometimes
  ignored: the song goes under it in the cut anyway [Meta].
- **Every lyric line once**, word for word as sung. While she sings, the face has one job; other business belongs in the
  pauses, and pauses are written out ("her lips are closed") [skills].
- **Voice:** let the reference carry it. Adjectives such as "bright tenor" win over the sample [Meta].
- **Name the subject at first mention** ("Maya from @Image1"), then use the name. Tags are case-sensitive and count from 1
  per media type. A place as a reference: "The whole scene takes place in @Image2", or it can turn up as a poster [Meta].
- **Images beat text** that contradicts them: repair the picture first. Requested darkness tends to come back lit; a
  finished dark picture as a reference holds it [Meta].
- **Say how things happen:** which hand, which side, which way the door opens, cause before effect [skills].
- **Dance in a group:** the lead first, then the group, in separate sentences; about one movement per second for one
  person, slower for a group; name the number of people; end with "everyone keeps dancing until the clip ends" [skills].
- **Too long, too full:** long takes with many beats lose shots, add cuts or change the order. Split them [Meta].
- **Two similar voices** can blend: one singer per take, or clearly different voices [Meta].
- **Extending:** pass the character references again every time, "Continue seamlessly ..." or "Hard cut to ..."; only the
  new part comes back. The soundtrack cannot be copied there, so it is no way to a long sung take [Meta].
- **Editing:** one plain sentence for the change; "preserve 100 %, only change ..." can return the clip unchanged [Meta].

**Where the sources disagree:**

- *Look.* "muse-prompts" bans film words (cinematic, 8K, photorealistic) and starts every prompt with "Authentic" plus a
  real recording format (smartphone video, doorbell camera). "musikvideo-skill" writes "shot like a feature film". Meta calls the
  model trained for cinematic scenes. Ours: light and film stock in plain words ("shot on 35 mm film with fine grain")
  gave a natural picture, without any of the banned words. For a scene that shall look like found footage, take the
  "Authentic <format> filmed by <whom>" opening, with that format's own faults and sounds (untested here).
- *Start image.* "musikvideo-skill" advises against it. Meta describes it, and it held for us.
- *Character sheet.* "musikvideo-skill" wants the front view without a head, so that the face comes from the large
  portrait; Meta recommends several views plus a face close-up. Untested here.
- *Prompt language.* "musikvideo-skill" writes German with the English copy line, "muse-prompts" English. Ours were English.

## Checking a take

1. A strip of the WHOLE take, at least 6 pictures per second for a dance: face free? how many turns? partner and guests?
2. The gesture enlarged: a finger heart passes for crossed fingers on a small strip.
3. Mouth against the vocal (`mouth.py curve`): the four takes read 0 to 1 frame early. The curve is weak on a dance (r about
   0.4-0.5, the face measurable in 42-90 % of the frames), so also look whether the lips close on m, b, p at the
   measured word times.
4. Movement (`take_motion.py`): 6.8 / 13.2 / 7.5 / 8.1 for the four takes. The 13.2 is the user's favourite, but guests passing
   the lens count in it as well.
5. Face, marks, jewellery and clothes against the start image.
6. The user judges lips and swing in the running clip with the song; put versions side by side for that. The assistant's
   favourite of the first three was not the user's.
