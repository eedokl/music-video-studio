# Dancing in sung takes

Rules for every take in which the singer dances (any engine; learned on H3 PRISM with a start image). Read them
before the shot plan of a film with dancing, and lint the prompts (prompt-factory `factory.py lint`, rules
`dance-*`) before the pilot.

Where they come from: two films made within three days on the same engine and settings (H3 PRISM, `--quality dev`,
spark 20, seed 31). The dance remake of "Du bist die Maschine" needed eleven film versions and a rated portfolio of
about ninety takes before the club dancing was accepted; the user's notes on the rejected takes were "odd arm
movements", "too much", "too artificial", and most takes had no clear tempo. "Schrei den Regen an" (24 shots, a
woman dancing in the rain with four creatures) danced more and better at the first seed. The causes below are read
from the prompts, the start-image briefs and the ratings of both films - not from a controlled test with one change
at a time.

## The rules

1. **Write the dance as action, not as a list of moves.** Every movement gets a reason and something to act on: she
   kicks through the water, lands with both boots in the puddle, spins with her coat flying, grabs the arms of the
   two small ones and dances a round with them, dances over to the tall one. A list of dance figures ("her hips swing
   from side to side, one arm points diagonally up and sweeps down, she shimmies her shoulders, spins once and flips
   her hair") is what gave the odd arms.
2. **Let her travel.** No "dances on the spot" and no "she does not walk forward" for 5-9 s: on the spot the model
   has only arms and hips to make movement from. She walks, hops and turns across the place and the camera goes with
   her (an arc with large amplitude, tracking backward in front of her).
3. **A start image in the middle of the movement.** In mid-jump with the knees up, one leg kicked forward, in
   mid-step with the arms swinging. Not a held pose ("stands with her feet apart and her knees bent in a dance pose,
   one hand on her hip"): the take then has to start from standing.
4. **Give her partners.** Figures that dance along and react to her (a robot spinning with an umbrella, small ones
   hopping at her sides). A crowd that is only backdrop behind her does not carry the dance.
5. **Take turns between singing and dancing inside the take.** She dances with her lips closed, turns her face to
   the camera and sings one line, dances on. Plan takes of pure dancing without a sung line as well. Singing and
   dancing through every second of every take is the hardest thing to ask for.
6. **Do not expect the beat from the model.** It gets the vocal stem, not the music: a tempo in the prompt ("a fast
   dance track at 136 beats per minute") does not put her on the beat. Stage the dance so that it need not sit on the
   beat (romping in the rain instead of club dancing), and where the beat matters let the cut make it: short shots
   of 1-2 s cut into movement that is already running, placed on the beat.
   With Muse a dance shot without singing can take the whole song as its sound and then comes close to the beat
   (about 0.2 s off after 4 s) and stays natural; the drum stem alone or a Blender mannequin video are more exact
   and more mechanical. The order and the numbers: ai-video `references/muse.md`, "Dance".
7. **When it must be club or solo dancing:** small steps, feet under the body, the whole figure in the picture, and
   the sentence "it looks like someone really enjoying the music on her own, never like a workout or a stage show:
   feet under the body, small movements, nothing held". Written as a timed chain of four small things. These takes
   (bouncing from foot to foot with the hands in the pockets, jumping with the crowd) were the first club takes the
   user called "not bad at all".

## What finished music videos do

Thirteen published videos of the same singer were measured for cuts and movement (played at three times speed in
the browser, tiny grey frames compared; not watched in real time, not listened to):
- Singing and dancing are separate: sung near or half-near with a calm body, danced in shots of their own, mostly
  full body and often without visible singing.
- Dance shots are short, 1-2 s. Long shots are walking, standing or telling a story. None shows 5 s of solo dancing
  in one piece.
- The cut makes the beat: in the lively videos at most 9 % of the shots start from rest.
- Dance works through the surroundings (a dancing crowd, dancers behind her, a group) and variety comes from a new
  outfit and place per shot, not from new dance figures.

## Before the batch

One pilot per kind of dance shot, looked at as a strip and measured with ai-video `take_motion.py`
(CONVENTIONS.md, "Before a long run"). A take that moves a lot is not yet a good dance: look at the arms and at
whether the movement has a reason.
