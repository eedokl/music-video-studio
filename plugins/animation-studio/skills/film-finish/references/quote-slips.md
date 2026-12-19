# Quote slips and the screen outro

Two finishing tools from a music video about old fears of new media ("Schrei den Regen an", 2026-12): every verse
names a historic panic (reading mania 1794, photography 1859, the bicycle face 1895, talkies 1929, calculators 1986),
and a slip with the real quote swings in while the line is sung. At the end the camera pushes into the monitor in
the last shot, a line is typed, and the AI notice stands on the screen until the picture tube switches off.

- `skills/film-finish/scripts/quote_slips.py` of this plugin - quote cards on two ropes, burned onto a film or as a
  transparent overlay (ProRes 4444 / VP9 alpha / PNG sequence).
- `skills/film-finish/scripts/screen_outro.py` of this plugin - push into a monitor, typing with key clicks,
  character rain, CRT switch-off; writes the video and a wav of the clicks.

## Quote slips

```
uv run quote_slips.py slips.json --sheet sheet.png --over film.mp4          # look first: 4 moments per slip
uv run quote_slips.py slips.json --over film.mp4 -o film_quotes_v1.mp4      # burned on, sound copied
uv run quote_slips.py slips.json -o quotes.mov --size 1920x1080 --fps 24    # overlay for the edit (ProRes 4444)
```

```json
{"slips": [
  {"quote": "„Die Lesesucht ist ein thörigter, schädlicher Mißbrauch einer sonst guten Sache, ein wirklich großes Übel …“",
   "source": "J. G. Hoche, Vertraute Briefe über die jetzige abentheuerliche Lesesucht, 1794",
   "start": 11.6, "end": 17.4, "style": "book", "side": "l", "header": "Von der Lesesucht."},
  {"quote": "Auf den Schildern der Demonstranten: „Anything But Calculators“",
   "source": "Washington, April 1986, vor der Tagung der Mathematiklehrer",
   "start": 91.3, "end": 98.0, "style": "display", "side": "l", "header": "TR-1986"}],
 "notice": {"text": "Dieses Video wurde mit KI erzeugt.", "start": 170.0}}
```

Motion: the card drops in for 0.75 s from above the frame while it swings towards the camera (42 degrees, a 1.25 s
swing that dies out in about 2 s), hangs still, and is pulled up in the last 0.5 s with a small jerk. The 2.5D
look comes from a perspective projection around the rope axis above the frame: the edge that comes forward grows
and drops, the one going back shrinks. Card size and text scale with the output height.

Styles - pick the one that belongs to the scene the line is sung in, not one style for the whole film:

| style | looks like | used for |
|---|---|---|
| book | page torn out of an old book, blackletter initial in red, running head (`header`) | a 1790s pamphlet in a library scene |
| photo | sepia print on card, the quote as handwritten caption; `image`: a file or `"frame"` (the film at the slip's start) | the photography quote in the camera scene |
| poster | cinema bill, two faded inks, poster lettering, `header` in the red band | Chaplin and Sousa in the cinema scene |
| display | pocket calculator, the quote on the LCD, `header` = model label | the 1986 protest in the classroom |
| newspaper | clipping with torn edges, `header` = headline, `subhead` | the 1895 "bicycle face" warning |
| slip | plain paper slip, handwriting | anything else |
| sign | wet wooden sign, lettering painted on; one board line per `\n`; no source | the film title (52 degree swing) |

## Lessons

- **Quotes must be real and sourced.** Keep a source list in the project (a `ZITATE.md` / `QUOTES.md`): time in
  the film, the exact text on the card, author + work + year (+ page), where it was checked (URL), and how sure it
  is ("only through a secondary source", "our translation", "paraphrased - marked as such"). The card says
  "(übersetzt)" / "(sinngemäß)" where that is true. A quote that cannot be found is not used; the weakest source
  is named as weak in the list. The script prints a note for a slip without a source.
- **Put the slip where the singer is not** - decided per shot on the cut, not once for the film: look at the
  sheet (`--sheet ... --over film.mp4`) and flip `side` or move it with `margin` (one slip had to move close to the
  edge to clear a hat and a dinosaur). Slips may cover props, never a face or a gesture that carries the line.
- **Narrow slips**: the default text width (470 px at 1080 lines) keeps a card to about a quarter of the frame.
  Long quotes are cut with "…", not set smaller.
- **One slip at a time**, in the window of the sung line it belongs to (start a beat after the line starts, end
  before the next topic). Spoken lines and lines that already stand in the picture (a sign, a screen) get no slip.
- Lyrics are not drawn here: word-by-word lines with highlight, letter pop and beat kick are film-finish
  `overlays.py` ("lyrics", "lyrics_style"); lay the slips on top of that film, or both overlays in the edit.

## Screen outro

```
uv run screen_outro.py last_shot.mp4 -o outro_v1.mp4 --quad 686,462 1054,462 1054,668 686,668 \
    --text "Dieses Video wurde" --text "mit KI erzeugt." --type "schrei den regen an" \
    --answer "er fällt trotzdem." --answer "er fällt trotzdem." --answer-at 3.3 --sheet outro_sheet.png
```

- Give the monitor as four fixed corners (`--quad`, a locked-off shot) or one quad per frame (`--quads`, a JSON
  list - e.g. the track of film-finish `surface_replace.py` for a moving camera). Frame 0 = `--from`.
- Use the take's spare seconds: the push runs over the LAST `--push` seconds (2.8 s default) of a shot that keeps
  moving - nothing freezes. With `--lead` the screen content already sits in the monitor before the push, so text
  that was on the monitor during the shot becomes the full screen without a jump.
- The AI notice belongs on that screen (`--text`): it is read at the end, it is part of the picture, and nothing
  has to be laid over the singer. The film's bottom notice can then end with the shot.
- Typed line and answer: times from the arrival in the screen; key clicks are printed and in the wav at the same
  seconds (wav time 0 = first frame of the outro). Put the wav on its own track under the song's end, or use
  `--mux` for a self-contained clip. Character rain (`--no-rain` to drop it) starts with the answer - it rhymes
  with real rain in the song; the hiss under it is quiet on purpose.
- The tube switches off 3.6 s after the rain starts (a line, a dot, black) followed by 1.2 s of black - cut the
  song's last note before that or let it ring out over the black.
