# Muse Video 2 (Meta) for music videos: sung takes from a picture and our own vocal

A hosted model on the same CLI as Seedance (`seedance.md` "The CLI": binary, prompt as a JSON string through
`--prompt @file`, `generate cost`). The script is `muse.py`, see "The recipe".

**Where this page comes from.** Every statement carries its weight:

- **[ours]** seen in our pilot of 2026-12-26: ONE sung shot of 8 s, four prompts, one take each (32 credits). A
  singer in a white dress dances with a partner among wedding guests, two lyric lines in English. One shot, no benchmark.
- **[film]** one whole film made with it, 2026-12-27/28 ("Let Me Do That for You": 5:12, 720p takes enlarged to 1080p, most
  shots sung in English, up to ten people). One or a few takes per finding, no controlled test: strong hints, not laws.
- **[film 2]** a second film, 2026-12-29 ("Drop by Drop": 4:00, 60 shots, sung in English by one singer and a choir), 58 shots
  made from sheets only. The first take was used for 48 of them (two after a small retouch). Most entries compare the failed prompt with
  the one that worked: one take each, other sentences changed too, so strong hints, not laws.
- **[Meta]** Meta's documentation and prompting guide, read 2026-12-26 (dev.meta.ai/docs/muse-video and
  dev.meta.ai/docs/skills/muse-video-2-guide.md).
- **[skills]** two German prompt skills by other users ("muse-prompts", "musikvideo-skill" of 2026-12-23), retold in
  our words. Experience of their authors, not tested here unless the line also says [ours].
- **[video]** a tutorial by Samin Yasar (YouTube Igml1iFR98M, read 2026-12-29): one silent 15 s action scene, eight
  generations. It promotes Higgsfield; one example, not tested here.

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
- **Carries a whole film** [film]: walking, dancing groups of nine, camera moves, whispering, faceless figures, night and rain.
- **Open**: German singing, two singers, sung takes over 8 s. Make a pilot before planning a film on it.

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

## Before the first take: the sheets of the film

User's rule (2026-12-29), and how the finished film was made: **first all sheets, then the takes.** Go through the shot
list once and write down everything that appears in more than one shot. Each of these gets ONE picture of its own; every take
of the film uses the same files, so that nothing changes from shot to shot.

| Sheet | What is on it |
|---|---|
| every figure | front, side, back in the film's costume + one large portrait, plain background; one sheet per state (costume change, wet, greyed) |
| every group | the whole group in a row, each person once, always the same number (dancers, colleagues, crowd figure) |
| every reused object | the object alone, several views, one per state (glass empty / half / full; box closed / open / wet; sign front / back) |
| every place | the EMPTY place, no people, no loose props that move; one per light (day, evening, rain). Dancers already in the place picture end up in that pose again |

- Making them: draw a good storyboard picture once, then let the image model take the people out of it - that gives the empty
  place in the look of the film. Objects the same way: "only the mug of image 1, four views".
- Look at each sheet large before the first take: a mistake in a sheet is in every clip afterwards. Face sheets also with
  `face_id.py`.
- Keep a list (sheet -> file -> shots) in the project and pick the "refs" of a take from it: figures first, then objects, then
  the place, a layout last. Up to 20 pictures are allowed; send only what is in the shot.
- Something that appears in a single shot needs no sheet: the prompt describes it.
- **Every take carries the sheet of everything it shows** (user's rule, 2026-12-30): the face, the costume of THIS shot,
  every partner, the object, and for a gesture that must be read (crossed fingers) a close picture of it. A storyboard
  picture is no sheet: what it hides, the model invents. Two takes of film 3 show it: one was sent with face, group and
  storyboard picture only, and in that picture a jacket covered the dress - she came in a shirt dress with collar and
  buttons; one showed a hand "with crossed fingers" as a V until the close picture of the gesture was among the pictures
  and each finger was described (one take each, so which of the two did it is open).
- Let the script hold the rule: put the list into takes.json as `"sheets": [{"name": "her dress today", "when": ["weathered
  white dress", "no jacket"], "file": "outfit_today"}, ...]`. `cost` then notes every missing sheet as `SHEETS:`, and
  `make --send` refuses the take until the sheet is in "refs" (or `--sheets-ok "why"`). Write the list once, right after
  the sheets are made, with the words the prompts of this film use for each figure and costume.
- Storyboard pictures are not repaired for the takes: they are not sent.

## The recipe for a sung take

1. **Vocal:** the lead stem alone, cut exactly to the length of the take (WAV, 48 kHz), handed over directly with
   `--audio-references`. No black-video trick. Start 0.3-0.5 s before the first word [skills]; the held last note may
   run to the end of the piece [ours].
2. **Word times:** measure them again on the lead stem of exactly this passage, with more than one window. Two old word
   lists of our song were up to 0.9 s apart; four Whisper runs on short windows agreed to about 0.1 s [ours].
3. **References, no start picture** (user's rule, 2026-12-29). Hand over what must stay the same, each as its own picture
   and named at first mention: the character's **face** large (the face sheet, first), the **costume** (front, side, back),
   every partner, the **empty place**. The prompt describes the first moment in words, already in motion.
   - Why: Muse keeps the face of the picture a take opens on. Storyboard pictures are drawn from a costume sheet and are
     often a little off (rounder face, freckles gone); that face then stays for the whole take, worst in close-ups.
     Sheets plus one picture of the empty place gave the best likeness in a finished film [film].
   - Order and wording of that film: "The same office as in @Image3, now without other people. The picture is built as in
     @Image2: Claudia from @Image1 stands beside ..." - of its 120 recorded takes none opened on a picture [film].
   - The storyboard picture is for people. If the layout must be exact, add one picture for it, after the sheets: "The picture
     is built as in @Image4". Look at a large face in it first: a wrong one there beats the sheet [film]. Without that
     risk: a **grey sketch without faces** (a Blender frame; as a layout for still images it held places and camera
     exactly, for Muse takes untested here).
   - Exceptions, on purpose only: a shot without a known face, or a take that continues another one (`frame_of`).
   - Not measured: the same shot once each way. Our four pilot takes had only a start picture, and the first frame matched it [ours].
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
One continuous shot, no cuts. The whole scene takes place in the room of @Image3. <light: source and side>, <what glows behind>, looks like a modern feature film, natural skin, soft contrast, her face bright in the warm light. The scene reaches right up to all four straight edges of the picture.

<Name> is the woman from @Image1: her face, <hair> and <marks> stay exactly as in @Image1. She wears <clothes> from @Image2. <Who else is in the picture, one sentence each.> <The others> dance around them with closed lips. <Name> is the only one who sings, in <language>, with the voice from @Audio1. Her lips form exactly the words that are heard. After the turn her face stays turned to the camera and sharp.

0.0-1.2 s: <Name> is in the middle of a fast dance turn. <Partner> keeps the raised arm up and lets go of her other hand. She spins one full turn under the raised arm, all the way around, her back to the camera for a moment, and lands with her face to the camera. Her skirt flies out into a wide circle and her hair whips around.
0.3-3.7 s, <Name> sings: "<line 1>"
Out of the turn she dances toward the camera: she steps wide to the left and throws her left hip out, steps wide to the right and throws her right hip out, her shoulders roll against her hips, both arms swing across her body. The skirt swings after every step. The hand-held camera moves backward quickly in front of her and keeps her in a medium shot.
3.7-8.0 s, <Name> sings: "<line 2>"
She keeps stepping from side to side on the beat, her hips and skirt never stop swinging. <One gesture on one word.> She holds the last word as a long note, still dancing, until the clip ends.
Behind her and beside her <partner> and <the others> dance fast and spin, long sleeves whirl. <Name> is always the person nearest to the camera, and the space between her and the camera stays empty. Everyone keeps dancing until the clip ends.

No subtitles, no on-screen text.
Copy the audio from @Audio1 exactly without any changes.
```

(The liked take still said "shot on 35 mm film with fine grain". That wording is replaced here because of the black frame, see
"The picture" below.) The turn, the steps and the costume are one example. Invent the movement for each shot from its line; what carries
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

## What a whole film taught [film]

**Seconds.** While she sings or dances, put seconds only in front of lyric lines: at actions Muse reads them as a list of poses
or cuts and the dance stops between them. For a camera move, a silent action or separate solos, two to four clear windows
("0.0-2.4 s it glides ... 2.4-2.7 s ...") are kept to about 0.1-0.3 s.

**One shot without a hidden cut**
- `One continuous shot, no cuts, one camera: it starts ..., moves ..., ends ...` - four of four takes without a cut.
- One action per 5-6 s, one more only when it is small. Four actions in 6 s, a turn during a line, or props that must be got rid
  of brought a cut in spite of "no cuts".
- One picture of the place per direction the camera looks. Two pictures of the same place from different angles gave a cut, a
  jump of the background, or two blackboards. Two storyboard pictures for one take must show the same windows, blinds, houses.
- Check every take with `take_check.py --one-shot`: the hard-cut measure alone missed cuts between similar pictures.

**Pictures beat text**
- A face, hand or arrangement that is wrong in a picture is taken over, even against the character sheet. Look at each picture
  enlarged first. For an action give a picture from just BEFORE it, or none: a finished hand position spoils the grip.
- The character sheet goes first (@Image1) when another picture shows her face large.
- A prop cut off by the edge of the start image is replaced by a new, whole one. Things that must make way (a monitor in front
  of a chair that rolls in) vanish: leave them out from the start. The light of an end picture is taken over too.
- A person who stands elsewhere in a picture than in the text is pulled there in the middle of the take.
- Things out of view must be said when they come into view: what stands behind the person, what is outside the window.

**Repeating a take.** Give stills from the good take ("the shot begins exactly as in @Image4") and change only the faulty
sentence. A new prompt for one fault lost the pose and the acting the user liked.

**Lips**
- The mouth opens 0.2-0.5 s before the word although prompt, vocal and sound agree: let the shot before run on and cut later,
  close to the first word. Do not shift the take.
- Word times decide. A choir that leaks into the lead made a line "start" 2 s too early, and Muse sang along with the choir:
  song-analysis `align_words.py`; `muse.py` compares every line of the prompt with the sheet.
- Write pauses out ("between the lines her lips are closed"), but not where the song has none.
- No smile, shrug or blow right on the last word: it is pulled into the word and swallows it.
- **Reserve about 0.5 s, not 1.5-2 s** (user, 2026-12-29). The long reserve comes from MAGI-2, whose last 0.3-0.4 s freeze.
  Three Muse takes measured that day (5, 6 and 10 s) had no still frame at all, and every second is paid. Whole seconds are
  rounded up, so plan `from`/`to` so that the rounding is not a full extra second.
- Song times first: `muse.py` measures the voice and refuses to send a take whose seconds do not fit (`vocal_times.py`).
- The reserve after the cut is sung too: let the vocal run on and name its words (`sung-takes.md`, "Plan the words of the
  reserve too"). A vocal cut off at the end of the line gives closed lips over a sung line.
- "Only <Name> sings, <the other> says nothing, lips and jaw still", also for someone seen from behind.
- Whispering: "she does not sing, she whispers, her lips move only a little".
- The face is most like the sheet when it is large and one slow thing happens. A broad laugh changes it most: give her the small
  closed smile and let the others laugh. Sing near, pull the camera back after the line.

**Dance**
- Short prompt, number of people ("always exactly nine people, wide gaps between them"), low sun behind them, water or dust that
  flies up. Hips, knees and feet move, the arms stay calm. A pose per beat gave "mad robots".
- "Already in the middle of the dance in the first picture", "nobody stands still, nobody ends in a pose".
- A group must be visible side by side from the start: people who hide each other in a doorway disappear.
- A Blender dance as `--video-references` was judged much worse than a plain prompt.
  The same with a silent action scene [video]: "A rehearsal in 3D" below.
- **A dance without singing, on the beat** [film, one shot of 6 s, four takes, steps measured against the beats;
  one beat = 0.46 s]. Muse has a step tempo of its own, about 0.5 s, sung or not: the vocal holds the lips, not the
  feet. Sung takes only seem to sit on the beat because they are short. The tighter the beat was forced, the more
  mechanical the dance became, and the user took the natural take, not the exact one. So, in this order:
  1. **Default: the whole song as @Audio1** (the mix, not the vocal stem; `"vocals"` of the work file points to the
     song, `"pre": 0`, `--times-ok`), with "The music from @Audio1 plays loudly on the dance place, and everybody
     dances exactly on its beat: one small hop for every drum beat of @Audio1 ... Nobody sings and nobody speaks: all
     lips are closed or laughing, also when a voice is heard in the music." Step every 0.50 s, about 0.2 s behind
     after 4 s, which the user did not notice; a real step with swing and a way forward. Lay the first landing on a
     beat in the edit. A silent take with the tempo only in words ("about two steps a second") came 26 % slow.
  2. **Option, when that does not fit at all: the drum stem alone as @Audio1.** Step every 0.47 s, a constant lag of
     about 0.1 s that the edit takes out, hardly any drift. But the dancers only bobbed on the spot with both feet
     on the ground, which the user read as stomping.
  3. **Exception: a Blender mannequin video as `--video-references`** (grey figures that land exactly on the beats,
     large in the frame; "Use @Video1 only for the timing and the step of the hops, not for the look, the place, the
     light or the camera"). Every landing within 0.03 s of the beat and the picture unharmed, but Muse follows the
     video very exactly, the size and stiffness of the move included, whatever the sentence says: the dancers
     stomped like the mannequins. What the mannequins do is what you get, so this costs the good movement; if it
     must be used, animate a small soft step that travels, not a knee lift on every beat.
  Do not speed a take up to reach the beat for a drift of this size. `muse.py` sends no video reference: add
  `--video-references` to the call yourself.
- Four solos in 8 s worked with one good still and four windows.
- Short dress and fast turns: write "the white skirt always falls smoothly over her thighs", and give the hands something to do
  ("snaps the fingers of both hands at the height of her shoulders").
- **Dance shorts under the skirt: none by default, and the user decides** (2026-12-29). Do not put them in a prompt, a sheet or
  a picture on your own, and do not work around it either: no slower turn, no higher camera, no other change to the planned shot
  beyond the line above. Make the take as planned and show it; the user judges the result and says whether it is fine, gets a retake or a zoom.
- With a yes to shorts, for that shot only: they came out too long in some takes, so write the length: "short white dance shorts that end
  well above the hem of the skirt, hidden while she stands" (wording untested), and check the length in the first take.
  Mention them once and never next to the hands: in one shot a hand lifted the skirt in both takes whose prompt had shorts, the
  third without them was clean [film 2]. Probably, not proven, the cause: other takes with the shorts in the prompt were fine.
- She enjoys what she does ("dances with joy while she does it, playful look"): the user wanted this in every take that is not grave.

**Hands and props**
- Crossed fingers: a film still of a correctly crossed hand as a reference, plus the movement (stretch, then one over the other).
- Pulling on something: the object stands BETWEEN camera and person; from the side the hand reached past it. Write intention and
  obstacle ("she wants to pull it out, it does not move, her fingers slip off"); the strain stays in the face to the last frame.
- Describe a grip as a person does it: which hand, where it goes. Nothing behind the back while she looks into the camera.
- Count fingers and arms on an enlarged cut-out.

**Standing still and time**
- Frozen people: "life-size wax figures, natural skin, bright clothes, rigid from the first to the last moment", ONE living person
  with a clear action, only the voice as audio (drums make them dance). "Statues" turns them grey. "Suddenly everything freezes" in
  the middle of a sung move gave a cut: make it a take of its own.
- Time lapse (sunset, years): calm camera and person, start and end picture from the same position, "stays at exactly the same spot".
- A flash rebuilds the picture: things in the background may be missing afterwards. Compare the frames before and after; say "the
  same towers still stand after the flash".

**The picture**
- "35 mm film" probably brought a black frame with round corners (three bright indoor takes); forbidding it did not help. Without
  the words: four of four takes clean, same look. Measure the edge of every take, crop if needed.
- Naming earrings called them: "her ear lobes are bare" instead. One mark only: "exactly one star clip; the back of her head is
  plain black hair", "the orange strand is only in her fringe".
- No big flight in under 3 s: rushed, small figures, smeared at 720p. Short shots stay near.
- Places that come back are described in words every time (leaning, collapsed, broken panels), with the state of the costume at
  the end of the take before.

## What a second film taught [film 2]

**Lips: six of the nine shots that had to be repeated for a fault failed here.** Failed wording -> what the good take said:

| fault | what the good take said |
|---|---|
| the first word has no lips: she first raised her head from the keyboard | "In the very first moment she already looks straight into the camera, her face lifted and fully visible, and her lips open for the first word \"You\"." Business with hands and props goes to the partner |
| words behind a fixed grin, or a laugh over the first word | "she does not laugh and does not grin"; the big smile only "after the last word"; "sings every word with a lively, wide-moving mouth" |
| mouth closes on a long note | write the word long in the lyric line ("paaaaaale", "chaaaaair"); "one single very long note, her mouth is wide open the whole time and does not close once"; "She is still singing when the clip ends" instead of "after the last line her lips are closed" |
| lips closed during a spin | no spin on a lyric line: she leans on someone, sings the line, then pushes herself off and dances on; "her face stays turned to the camera the whole time" |
| short words mumbled | the mouth shape of each word: "\"I'm\" with an open jaw, \"turning\" with rounded lips, \"into\" with visible teeth, \"you\" long with pushed-out round lips" |
| a pointing or wiping hand in front of the mouth | "points from the hip, her hand stays at the height of her waist"; "her arm never passes in front of her mouth" |

**Choir and soloist in one take** worked when it was said twice who sings and who is silent. First in general: "Two voices take turns in
@Audio1. First the choir: <names> sing together, Claudia's lips are closed. Then Claudia alone, everyone else has closed lips."
Then in the lines: `0.1-1.8 s, the choir, <names>, sings: "Drop by drop"` / `2.5-4.3 s, Claudia sings: "I'm turning into you"`.
In the first tests, which opened on a picture, the choir sang in one shot and stayed silent in both takes of another.

**A change of face, hair or clothes needs a cover.** Turning around was not enough: the face jumped in plain sight. Good: a coat held up
"in front of her whole head: only dark grey cloth can be seen where the face would be", then thrown aside, plus "from the moment she
turns her back her human face is never seen again"; for the hair a flash of light from behind during a fast turn. Never blur a face
for it (user: "looks silly").

**Props**
- Say how many and in which hand: "exactly one coffee cup and exactly one phone", "the cup in her right hand, the phone in her left";
  after handing over "then her own hands are empty". Without it a second phone appeared.
- Describe a thing whole, also the part outside the first picture. "The thick wooden stick of a big sign" ended sawn off, without a sign.
  "One long wooden pole, taller than both of them; on its top, high above their heads, one big empty cardboard sign", with the
  camera moving back to show it, worked.

**Layout picture:** a figure in it came twice, once from the picture and once from the text. The take without the layout picture was clean.
Use one only when the arrangement cannot be said in words.

**Retouch before paying again.** A logo on a facade and a wrong number on a counter (100000 instead of 10000) were repaired in the
finished takes by code. Text that matters (signs, titles) is painted on afterwards: film-finish `references/sign-text.md`.

Camera moves that worked: prompt-factory `references/camera-toolbox.md`, "With Muse Video 2".

**Working in blocks of four.** Four takes in film order, price first, the user's yes, all four checked, a list of finds, the
user's verdict - and the lessons go into the prompts of all later takes before the next block. No repeat before the user has said
that the fault shows. A login that ran out while four jobs were sent cost nothing: look for the paid job (`fetch`) before
sending again.

## A rehearsal in 3D for a silent action shot [video]

- **Use the rehearsal to write the prompt, do not send it.** Sent as a video reference together with the photos, it left its
  3D-game look in the take. The rehearsal retold in words (action, camera, time window per shot) plus photos of person,
  clothes, place and creature came out real. The rehearsal sent seems to have been the coloured, detailed one, so plain grey
  boxes are not ruled out.
- **It carries over the idea of the shot, not the exact moment:** a throw came earlier than rehearsed. When steps or hits must
  land exactly, take H3 with a depth video instead (`video-reference.md`).
- For sung and danced takes the rule under "Seconds" stays: seconds only in front of lyric lines.

**A wrong colour in a good take** (orange flames that should be blue) can be changed by code like the logo above: select by
colour, limit it to the area and frames concerned, keep the brightness and the sound. It needs a colour that stands apart from its
surroundings; look for spill on skin and clothes in the running clip.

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
  model trained for cinematic scenes. Ours: light in plain words and "looks like a modern feature film" gave a natural
  picture; naming the film stock brought the black frame. For a scene that shall look like found footage, take the
  "Authentic <format> filmed by <whom>" opening, with that format's own faults and sounds (untested here).
- *Start image.* Decided: references instead (step 3). "musikvideo-skill" advises against it. Meta describes it, and it held for us; sheets plus one picture of the
  empty place worked as well and gave the best likeness for a new angle [film].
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
5. Face, marks, jewellery and clothes against the face sheet and the costume sheet, not against the storyboard picture.
6. The user judges lips and swing in the running clip with the song; put versions side by side for that. The assistant's
   favourite of the first three was not the user's.
