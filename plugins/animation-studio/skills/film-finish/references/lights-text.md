# Lettering as a chain of fairy lights (lights_text.py)

A title that belongs to a warm, festive or night picture: every letter is a row of small glowing points along its
centre line, as if a chain of fairy lights had been bent into words. The words switch on one after the other - on
the beats of the intro, on the sung or whispered word. `skills/film-finish/scripts/lights_text.py` of this plugin
lays that over a finished take or a cut piece. Three kinds of items:

- **title** - lines of words. It either stands (and can go off again), or the camera **flies through** it: the
  lettering grows from a vanishing point, turns into bokeh discs as it comes near, and bursts into gold sparks that
  drift on into the picture; snowflakes fall in front until the fly-through.
- **marks** - short texts or digits above objects in the take (a number over each candle while somebody counts
  them), each switching on at its own time and following hand keyframes.
- **note** - a small plain text in a corner that fades in and stays (the AI notice of the last shot).

Proven on an Advent film (2026-12): the title "Advent / bei uns zu Haus" over a drone flight through a balcony door,
"1 2 3 4" over four candles on the whispered count, the closing wish with the AI notice. The script is those film
scripts made general; with the film's values it gives the film's pictures again (see Tested).

## Usage

```
uv run lights_text.py take.mp4 spec.json --out take_lights_v1.mp4 [--at SECONDS] [--sheet sheet.png] [--sheet-span 0:4]
uv run lights_text.py still.png spec.json --out t.mp4 --seconds 4 --fps 24
uv run lights_text.py color:12,16,30 spec.json --out t.mp4 --size 1280x720 --seconds 4
```

| option | what |
|---|---|
| `--out FILE` | the result; an existing file is refused (add a version to the name) unless `--replace` |
| `--at S` | the spec's times are film / song seconds and the clip's first frame is second S (default 0: clip seconds). Mark keyframes given as frame numbers always count from the clip's first frame |
| `--sheet png`, `--sheet-span a:b` | 4 x 3 contact sheet of the result, optionally only clip seconds a..b |
| `--seconds`, `--fps`, `--size` | for a still or `color:r,g,b` as the picture (pilots, tests) |
| `--crf` | x264 quality (default 14) |

Frame count, frame size and frame rate of the output are the input's (constant frame rate expected); the sound
packets are copied unchanged. Frames without lettering are passed through as decoded. CPU only: a 7 s piece at
1920x1080 with a fly-through takes about a minute (the bokeh frames are the slow ones).

## The spec

All sizes and positions are fractions of the picture, so one spec fits a 720p pilot and the 1080p film. The film's
title, complete:

```json
{
 "seed": 4,
 "font": "palabi.ttf",
 "color": [255, 189, 92],
 "core": [255, 242, 204],
 "spacing": 0.05,
 "items": [
  {"kind": "title", "darken": 0.38, "sparks": true, "snow": true,
   "lines": [
    {"words": ["Advent"], "on": [0.42], "size": 0.278, "y": -0.208},
    {"text": "bei uns zu Haus", "on": [0.84, 1.05, 1.26, 1.65], "size": 0.139, "y": 0.097}
   ],
   "fly": {"start": 0, "end": 3.75, "vanish": [0.50, 0.40]}},
  {"kind": "marks", "size": 0.117, "lift": 0.39, "off": 3.5,
   "marks": [
    {"text": "1", "on": 0.78, "keys": {"0": [701, 508], "32": [695, 544], "56": [683, 574], "88": [656, 586]}},
    {"text": "2", "on": 0.98, "keys": {"0": [806, 508], "32": [800, 544], "56": [788, 574], "88": [761, 586]}}
   ]},
  {"kind": "note", "text": "Pictures, video and music AI-generated", "corner": "bottom-right", "from": 3.6}
 ]
}
```

(The three items come from three different shots of the film; one spec per shot is the usual case.)

Top level: `seed` (default 4; flicker, twinkle, sparks and snow all come from it - same seed, same picture),
`font`, `color` (the glow), `core` (the hot middle of each point), `spacing` (distance of the points, fraction of
the letter size; 0.05) - the last four can also be set per item. `font` is a file path (also relative to the spec),
or the file name of an installed font; without it the first installed face of a bold-italic serif list (Palatino
Bold Italic first). No font is downloaded; when none is found the run stops and says so.

**title**

| key | what |
|---|---|
| `lines` | list of lines; each `{"words": [...]}` or `{"text": "split at spaces"}`, `"on"`: one switch-on time per word in seconds (one number = the whole line at once), `"size"`: letter size as a fraction of the picture height (default 0.28 for the first line, 0.14 for the others), `"y"`: top of the line relative to the anchor, fraction of the height (default: stacked around the anchor). Lines are centred on the anchor |
| `at` | [x, y] anchor of the lettering, fractions (default [0.5, 0.4]) |
| `fly` | `{"start": s, "end": s, "vanish": [x, y]}` - the camera has passed the lettering at `end`; `vanish` is the point it grows from (put it where the take's own vanishing point is; replaces `at`). Without `fly` the title stands and grows by `grow` (0.012) per second |
| `off` | standing title only: second it has faded out (0.5 s fade); default: stays to the end |
| `darken` | how much the picture is darkened while the title is on (0.38; 0 = not at all). It comes in over 0.5 s with the first word and lifts before the fly-through |
| `sparks` | with `fly`: true (260), a number, or false - gold sparks that leave the lettering in the last second and drift to `sparks_to` ([dx, dy] from the vanishing point, fractions of the height; default a little right and down) |
| `snow` | true (70 flakes), a number, or false - snowflakes in front of the lens; default on with `fly` (they end with the fly-through: the camera is indoors then), off for a standing title |
| `glow` | radius of the points' halo, fraction of the height (0.0093 = 10 px at 1080 lines) |

A word lights up from left to right within 0.22 s, each point flickers for its first 0.16 s and then twinkles
slowly.

**marks**

| key | what |
|---|---|
| `marks` | list of `{"text": "1", "on": s, "off": s, "size": f, "keys": {...}}`; `off` and `size` default to the item's |
| `keys` | `{"frame": [x, y], ...}` or `[[frame, x, y], ...]`: where the object is at these frames; linear in between, held before the first and after the last |
| `keys_in` | `"frames"` (default: frame numbers of the input clip, from 0) or `"seconds"` |
| `unit` | `"px"` (default: pixels of the input picture) or `"fraction"` |
| `size` | letter size, fraction of the picture height (0.12) |
| `lift` | the text's centre sits this many letter sizes above the keyframed point (0.6: just above it) |
| `off` | second the marks have faded out (0.35 s fade) |

A mark pops (35 % larger for a quarter second) and flickers briefly when it switches on. Marks do not darken the
picture.

**note**: `text`, `corner` (`bottom-right` default, `bottom-left`, `top-right`, `top-left`), `size` (0.024 of the
height), `from` (second it starts to fade in), `fade` (0.8 s), `opacity` (0.62), `color` ([235, 235, 235]),
`margin`, `font` (a plain sans by default).

## How the mark keyframes were found

By looking at frames, not by tracking. Write single frames of the take (studio-core `media.py frame take.mp4 1.33`,
or a dense `media.py sheet --from --to`), read the pixel position of each object's top (the tip of a candle flame)
on the first frame, the last frame and two or three in between where the camera move changes, and type them in.
Four keyframes over 3.8 s were enough for a slowly moving camera. The film found the candles by their red colour
per frame in the shot where they stood free; in the shot where they stood large in front of a red pullover and two
of them overlapped, that could not work, and hand keyframes were used. A colour tracker is film-specific and not
part of this script. Two objects that overlap in the picture get one keyframe row and two marks side
by side (shift x by half a letter size each way).

## Lessons from the film

- **Switch words on ON THE BEAT or on the sung / whispered WORD, measured in the audio - never on the gesture in
  the picture.** The user asked for this explicitly for the candle numbers. The whispered count "eins, zwei, drei,
  vier" lay only 0.2-0.3 s apart (39.92 / 40.12 / 40.40 / 40.72 s in the song) - a pointing finger in an AI take
  does not keep that time. The title words sit on the four beats of the intro. Measure the beats and word onsets (song-analysis: the song
  sheet, `word_onsets.py` for whispered or very short words) and write those numbers into `"on"`; with `--at` they
  can stay song seconds.
- **The first pilot was too small and too thin.** The user approved the second, larger and brighter one: title line
  about 28 % of the picture height, sub line about 14 %, halo 10 px and core 3 px at 1080 lines, picture darkened by
  0.38 under it. These are the defaults; do not start smaller "to be tasteful" - a chain of lights that cannot be
  read at phone size is no title.
- **The overlay has no depth.** It lies in front of everything, also in front of foreground objects the camera
  passes (a balcony railing in the film), and it casts no reflection on glass, snow or a table top. Say so when
  showing the pilot. In the film this was accepted: the bokeh and the sparks carry the fly-through, and the eye
  reads the lettering as hanging in the air in front of the lens. If it must go behind something, that needs masks
  (ai-video `near_masks.py`) and is not built in here.
- **Marks over objects in front of people end up over hands and chests** when the object stands large in the
  foreground: the space "above the candle" is then somebody's pullover or a pointing hand. Check every mark on the
  sheet; make them smaller, shorten the `lift`, or choose the wider shot for the count.
- **Render it BEFORE the film look** (paper, grain, vignette): lay the lettering on the cut piece without the look
  and let the look run once over the whole film, so that it covers picture and lettering alike (grain and
  paper then lie over the lights too, and they belong to the picture).
- Put the `vanish` point where the take itself flies to (the door the drone goes through), and the `end` of the fly
  on the frame the camera passes that opening - then the lettering seems to be passed with it.
- The light is added (screen), so it needs a picture that is not already bright there: over snow in daylight or a
  white wall the gold disappears. Night, dusk and warm interiors work; raise `darken` a little otherwise.
- The AI notice (`note`) belongs in the last shot, small and plain - not in fairy lights.

## Tested

- e2e `tests/e2e/test_lights_text.py`: synthetic take (48 frames 320x180 with a tone): output has the take's frame
  count, size and frame rate, the sound packets are identical, no pixel lights up before a switch-on time, the
  picture under the title gets darker, the mark's light sits within 0.1 px of its interpolated keyframes; on a plain
  colour: fly-through title, then the note alone in its corner; a bad spec stops with exit code 2; no overwrite.
- The film's title piece (1920x1080, 167 frames) built again with the spec above: PSNR 48.3 dB / SSIM 0.994 against
  the film's own version (two encodes of the same picture; the piece without lettering is at 22 dB). The film's
  candle count (4 marks, 91 frames): PSNR 46.3 dB / SSIM 0.993. The standing closing title with its note (202 frames) was
  built and looked at on a sheet; against the film's version it is at PSNR 28.6 dB - the same lettering a few pixels
  apart, because a standing title here grows from its first word on, in the film from the start of the clip (the
  cause was not measured separately).
