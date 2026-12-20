# H3 scene profiles and the scene catalogue

What the "MiniMax H3 Prompt Enhancer" ComfyUI nodes add on top of MiniMax's own prompt format, and what we took
from them (read 2026-12-20: the SOTAI video "Master MiniMax H3: Auto-Upgrade Prompts", T8mars'
`comfyui-minimax-h3-prompt-enhancer-T8` and MiniMax's `MiniMax-AI/MiniMax-H3` repository).

## What such an enhancer is

A small LLM (Qwen GGUF locally, or a cloud model) rewrites a one-line idea into an H3 prompt. Its fixed core is
MiniMax's own skill `h3-prompt-writing` (base guide for T2VA/I2VA/FL2VA/L2VA, reference guide for Ref2VA) - the same
format our `compose.py` and ai-video `references/h3-start-image.md` / `h3-ref2va.md` already write. What it adds:

| setting | what it does | with us |
|---|---|---|
| scene skill | one of MiniMax's 8 creative skills as a writing profile | `assets/h3_scene_profiles.json`, source `official` |
| directional / community skill | T8's 9 own directing methods (drama, dance, fights, POV) | same file, source `t8-directional` (own words) |
| template | one of T8's 307 case templates (mechanism of a real viral clip) | browse only: `scene_catalog.py` |
| rewrite mode strict / balanced / creative | how much the writer may add | `rewrite_levels` in the same file; say the level in the shot plan when it matters |
| length / shots / duration | word target, shot count, seconds | our shot plan already fixes these |
| format repair | ASCII speaker IDs, language tags | rule `h3-speaker-id` |

The video's two demos (rain chase, perfume ad) improve because the rewrite gives cuts, camera moves, a stated
facial emotion and written sound - one A/B each, no seeds fixed. That is what our shot plan + `compose.py` already
do; the enhancer adds nothing a careful writer with the official guide does not, and Claude is that writer here.

## The eight official creative skills

In `skills/` of MiniMax-AI/MiniMax-H3. Each is a whole MiniMax Hub workflow (canvas, choice cards, Hub generation
tools) and does not run outside the Hub; only their prompt-writing rules carry over. Licence: the repository's
MiniMax H3 Community License - we keep our own summaries, no copied text.

| skill | for | fit for our films |
|---|---|---|
| `music-video-subtitle-generator` | music videos with lyric typography, long songs from joined takes | **high** |
| `3d-animation-short-generator` | stylized 3D animated shorts with Disney/Pixar acting | **high** |
| `handdrawn-live-video-generator` | glowing hand-drawn creature in a live-action room | medium |
| `paper-collage-explainer-generator` | halftone paper-collage stop-motion explainers | low |
| `papercraft-stop-motion-explainer` | layered papercraft dioramas with pop-ups and pull-tabs | low |
| `minimalist-product-ad-generator` | clean product ads with negative space | low |
| `brand-promo-video-generator` | brand promos from supplied facts only | low |
| `co-op-game-intro-generator` | two-player game menu / opening | low |

Plus the always-on `h3-prompt-writing` (the format itself, portable).

## T8's nine directional skills

`directional_skills/` in T8mars' repository (all rights reserved; `drama_scene` and `situational_drama` adapt the
MIT `jtydhr88/screenwriting-skills` method). Ours in own words: `drama-subtext`, `situational`, `dance-continuity`
(T8: rabbit_dance), `pov-participation` (zhenzhen_pov), `attention-direction` (ning_wenwu), `martial-arts`
(wushu_combat), `gunfight`, `continuous-combat`, `dense-exchanges` (high_density_combat).

## Rules worth keeping (in the profiles; not yet measured on our takes)

- **Music video:** lyrics locked word for word; cut on a breath, snare or drop, never inside a sung vowel; cuts on
  the quarter/eighth grid; one master audio, takes of 2-5 s joined with head/tail continuity; text as a spatial layer,
  one main text event per shot, exactly the sung phrase, never over the eyes; one role per reference picture.
- **3D animation:** at most three important figures per shot; two or three fixed marks per figure named the same way
  every shot; acting as animation principles (anticipation, squash and stretch, overshoot, follow-through, arcs);
  fixed set landmarks and light direction; each shot starts from the last one's end state; one music bed for the film.
- **Dance:** for each transition the standing foot, weight path, turn and arm path; each cue bound to its exact move;
  a continued take starts in motion, never a freeze.
- **Drama:** the relation shows in how a line is received (a continuing task, a pause, an object taken or refused);
  no invented motives; a scene may end unresolved.

## How to use a profile

1. Pick at most one profile per take, in the shot plan or when writing by hand: `scene_catalog.py snippet <id>`
   prints the rules for the writer. User intent, locked lines, duration, shot count and our measured rules
   (ai-video references) always come first.
2. Write the prompt in the official format as usual (`compose.py` for H3), then `factory.py lint`.
3. When a profile helped or hurt on a real take, write that into its `ours` note (with the film) - then it counts as
   measured.

## The scene catalogue (tool and page)

```
uv run scene_catalog.py list [--source official|t8-directional|case] [--fit high]
uv run scene_catalog.py search dance beat
uv run scene_catalog.py show dance-continuity
uv run scene_catalog.py snippet music-video
uv run scene_catalog.py serve --open          # http://127.0.0.1:8195/ : filter, search, GIF previews, copy button
```

The page shows our 17 profiles; with config key `h3_case_catalog` set to a local clone of T8mars' repository it also
shows the 307 case templates with their GIF previews, required anchors and "creative DNA" (English labels from a
`labels_en.json` in that folder, our own translation). Those templates are **all rights reserved**: look at them for
ideas, never copy their text into a prompt library, the plugin or anything published.

## Our prompts against the official guide (lint run over scenes/, 2026-12-20)

- Ref2VA `detailed_description`: the guide says 350-500 English words for a generated clip; all 237 of our Ref2VA
  prompts (Ausgeloggt) had about 160. Rule `h3-ref-description-short` (info) points at it; whether longer texts
  give better takes is untested - try it on the next Ref2VA pilot before changing `compose.py`.
- Speaker IDs: base-mode prompts with a spoken line in a sentence without `(S1)` (4 takes of the Maschine dance
  film, "she adds: <d>...") - rule `h3-speaker-id` (info). Ref2VA prompts with an `<Audio n>` reference are exempt:
  the audio label binds the voice there.
