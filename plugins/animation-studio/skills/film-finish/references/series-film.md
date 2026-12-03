# A series of music videos as one long film

Found on a private series of three songs (part 0, part 1, "episode" 2; about 14 min together, 2026-12): every part
is a finished music video of its own, and one build script cuts them into one film with bridges, end credits, a
post-credits scene, outtakes and an epilogue. The parts keep being changed while the whole film already exists.

## Build in pieces, rebuild only what changed

- Every part is a **piece** with its own cache file (`takes/_gf_<piece>.mp4`, raw frames at the film's rate):
  part 0, the bridge scene, part 1, the rest of a shot, the bridge take, part 2, credits, post-credits, outtakes.
- An env list names the pieces to rebuild (`GF_NEU=t0,bo`); `none` only joins the cached pieces and lays the sound.
  A change in one part costs one piece, not the whole film.
- The **sound is laid once over the joined picture** from the songs' own files (song-time anchors in the script:
  "part-1 song starts at G 230.40"), never from the pieces - pieces stay silent, so a rebuilt piece cannot drift.
- Keep the timeline as a table at the top of the build script (G seconds -> piece -> source file and frame range)
  and print every piece's frame count; a piece that changed length moves everything after it - re-check the
  anchors of the songs that follow.
- Each part's own film (part 0 alone, part 2 alone) stays buildable; the series build takes the parts' finished
  pictures and burns no overlay twice.

## Bridges between two songs

- **Timing:** the next song's first note comes **two beats of the grid** after the last note of the song before (the
  same gap at every seam). Let the outgoing song play its outro out; do not overlap songs.
- **Picture:** a bridge take (an AI take whose start frame is the last frame of the outgoing part and whose end frame
  is the first frame of the next part) or a short scene of its own (falling asleep at the forge, a hammer blow,
  sparks rising). A morph dissolve with flow alignment (0.8 s) between night and dusk **separates the days**; a title
  card ("Part 1 - ...") sits on the first beats of the new song.
- Hard cuts everywhere else; dissolves only where the user asks.

## The end, in this order

1. End credits of the last part (text roll, true-story pictures - `true-story-credits.md`), without the waving.
2. One second of black, then the **post-credits scene** in full length (a character who was right all along).
3. **Outtakes** block: title card "Outtakes" (1.2 s), each outtake with clapperboard and announcement.
4. The **epilogue last** (the couple waving -> portal -> real world -> empty jetty -> fade out). The user moved the
   waving behind the outtakes so the film ends on it.
`credits.py` puts outtakes into windows beside the text; a separate outtake block after the post-credits scene is
built as its own piece in the series script.

## Windows: the player holds the file

A film open in a player cannot be replaced (WinError 32). Give the build an output-name variable
(`GF_OUT=film_neu.mp4`), build under the new name, and swap after the user closes the player: back up the old file
to `alt/<name>_vN.mp4` first, then rename. Tell every other session that reads the film which file is now current.

## Before it goes public (YouTube)

- **Licences of every model in the film.** A private film may use weights whose licence excludes the EU or allows
  research only (MiniMax H3 local, Qwen-Image 2.1); a public upload may not. List the shots made with them and ask:
  replace them, or upload unlisted at the user's own risk.
- **Real photos and people:** only photos the user cleared; no faces or names of former partners or children; game
  names only, no real names, no home towns, no private dates in title, description or chapters.
- **AI label:** tick "altered or synthetic content" on upload; say in the description that music and picture are
  AI-generated, and credit the lyrics author by the handle the user gave.
- **Chapters** straight from the build timeline (first chapter 0:00, every chapter >= 10 s): part titles, bridge,
  post-credits scene, outtakes.
- **Fan content:** name the game's owner and say there is no connection to them; game art served as inspiration only.
