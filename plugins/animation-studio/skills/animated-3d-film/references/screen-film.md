# A film with a screen in it (a laptop that shows a real page)

For films in which a screen plays a part: somebody types a sentence, a plan appears, a drawing is inked line by
line, a progress bar fills over a night. The screen is not a video and not UI built from boxes - it is **a small
web page of the project that draws itself from the film time**, photographed once per frame and laid on the screen
as a self-lit picture (stage-3d `stage_screen.py`; its docstring has every key and call).

## The idea: everything is a function of the film time

The page gets `?t=<film second>` and shows the screen at that moment. Nothing runs by itself: no CSS transitions,
no timers, no video. That is what makes it frame-exact and repeatable - the same second always gives the same
picture, a single frame can be rendered alone, and after a change only the frames whose picture changed are
rendered again. Write the page the same way a scene is written: a table of "at second X this happens", and a
`draw(t)` that sets the whole state from `t`.

## Steps

1. `stage_screen.py new <project> desk --size 1280x800` (skills/stage-3d/scripts of this plugin) writes
   `screens/desk.html` (a starter with a typed sentence and a list that fills) and the project.json entry
   `"screens": {"desk": {"page": "screens/desk.html", "size": [1280, 800]}}`. Give `size` the proportions of the
   screen it goes on (the bundled laptop: width x 0.92 by depth x 0.86 - the build prints the size to use when it
   does not fit). Fonts, pictures and scripts lie beside the page; no network.
2. Write the page. Open it in a browser with `?t=3.5` (the starter steps through frames with the arrow keys).
   Design it for the film, not for a desk: few, large elements, strong contrast, text big enough to read at the
   size it has in the picture - a screen that fills a third of the frame shows about a third of its pixels.
3. In the scene: `import stage_screen as SC`, then `scr = SC.screen(S, R["laptop"], "desk")` (any prop with a
   screen, or a Node plus `size=(w, h)` in metres). `scr.glow(frame, value)` keys the brightness.
4. Render as always (`stage_run.py clip ... --sheet`, `film3d.py preview`): the pictures of a clip are
   photographed before Blender starts (`SCREEN <clip> <name>: ...`, about 4 pictures per second at 2560x1656) and kept in
   `out/<clip>/screens/`; a page that did not change is not photographed again.

The page second of a frame is the film second: clip start + (frame - 1) / 24. A clip that shows another moment
(a flashback, clips of a longer story rendered alone) gets its own start: `"at": {"c07_memory": 12.5}` in the
screen's entry.

## Typing

`kb = SC.keyboard(S, loc, w=0.30, layout="us" | "de")` is a keyboard with single keys, built like a laptop
keyboard: low caps with a gap between them in a dark well, staggered rows, wide tab / shift / enter / space keys and
a legend on every cap, so it holds a close-up. `SC.keyboard(S, on=laptop)` puts it on a laptop of the props in place
of the flat key panel, with a trackpad in front.
`hits = kb.type("Make it a film.", f0, f1)` lets the keys go down in time (capitals hold shift) and returns
`[(frame, character)]`. Character k of n is typed at `f0 + (k + 0.5) / n * (f1 - f0)` - the starter page uses the
same rule with seconds, so the letter appears on the screen in the frame its key goes down. Keep the three in
step by writing the numbers once: the text and its two times as constants in a shared module of the film
(`scenes/<set>.py`) and the same values in the page. The frames in `hits` are also where the key sounds go.
`kb.press("enter", f)` presses one key, `kb.key_pos("enter")` says where it is - for a hand, or a small figure
that jumps on it.

A small figure on the desk can play on the keys: `tim.hop(f, h=0.45, dur=12, to=(k.x, k.y), to_z=k.z)` with
`k = kb.key_pos("enter")` lands on the key (press it at the landing frame, `kb.press("enter", f + 12, hold=10)`),
`tim.yawn(f)`, `tim.lie_down(f)`, `tim.sleep(f0, f1)` and `tim.get_up(f)` play the tired end of a night shift.
A figure lies down BEHIND where it stood - turn it so that there is room, and keep props out of that place.

Nobody has to be seen typing: keys that sink by themselves read as "the machine is being used" in an insert shot.
If a figure types, `K.typing_generic(figure, f0, f1)` moves the forearms; put the keyboard where its hands are.

## Light: let the screen do real work

- The picture lights the scene (it is emissive). `emit=1.0` reads as a display in a dim room. In a sunny room the
  sun washes it out - raise it to 2-3 or shade the screen; at night lower it to 0.5-0.8, or white pages blow out
  and the page's contrast is lost. Check on the contact sheet that the text is readable in **every** mood.
- A light arc inside one clip (the room goes from afternoon to night while the screen stays): 
  `sets.light_arc(S, R, [(1, "golden"), (90, "dusk"), (150, "night")])` after `sets.office(S, mood="golden")`.
  A lamp that is switched on is a hard step: key it yourself with `ease="hold"` on the frame of the click.
- Dark pages (a terminal, a night theme) need a brighter `emit` than white ones, and they do not light a face.

## Shots that work

- **The insert**: close on one part of the screen (lens 55-70, f/4), a slow push; the text appears while we read.
- **Over the shoulder with a focus pull**: the figure sharp and the screen a glow, then `cam.focus(f, point)` moves
  to the screen when something appears on it.
- **Keys**: a low, long lens along the rows (f/2.2), the figure soft behind.
- **The wide shot as a clock**: the same framing at several times of day; the screen is the only thing that
  stays lit.
Do not hold a screen close-up without something happening on it: plan the page's beats with the shots.

## A small figure on a desk

A film that plays on a desk top (a figure the size of a pencil beside a laptop) is built the other way round:
the figure keeps its normal size and the set is big - a laptop 2.6 m wide for a 1 m figure
(`P.laptop(S, loc, w=2.6, d=1.8)`), a desk top as the floor. Camera, depth of field and the contact of the feet
then work as in every other film.

## What went wrong before (so it does not again)

- **A rigid prop laid on a figure** (a pencil as a blanket) cuts into it from most angles, even when its place is
  computed from the body. Lay it beside the figure with a clear gap, or model it soft.
- **Walking through fixed way points** (one position per stretch) reads as warping. Use `walk()`, or a smooth
  path with the steps taken from the distance covered.
- **A page with a transition or a web font that loads late** gives pictures that differ from run to run: every
  frame then looks changed and is rendered again. Everything from `t`, fonts beside the page.
- **White page, sunny room**: the text was unreadable until the screen was brighter than the wall behind it.
