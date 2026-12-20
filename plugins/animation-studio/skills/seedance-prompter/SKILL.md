---
name: seedance-prompter
description: Write or improve ready-to-paste video prompts for Seedance 2.5 or 2.6 (Dreamina / Higgsfield), including single shots, multi-shot sequences, short comedies with dialogue, references, camera direction, and audio. Use when the user asks for a Seedance prompt, or names Seedance 2.5 or 2.6 while asking for a prompt, scene, or shot sequence. This skill writes text; it does not generate media.
---

# Seedance 2.5 / 2.6 prompts

The method lives in the prompt-factory block. Read the page for the model version before writing:

- **Seedance 2.6:** `${CLAUDE_PLUGIN_ROOT}/skills/prompt-factory/references/seedance-2-6-prose.md` - plain prose
  in the film's language with time anchors, cast with one costume mark each, two full example prompts, checklist.
- **Seedance 2.5** (and when no version is named): `${CLAUDE_PLUGIN_ROOT}/skills/prompt-factory/references/seedance-prompting.md`
  - the template, the shot rules, the reference tags, the audio notation and the checklist.

- **A free prompt** (a scene, a multi-shot sequence, the user pastes it into Dreamina / Higgsfield): write it with
  that page and deliver it in a code block.
- **Sung takes in a film project**: do not write them by hand - `compose.py --engine seedance` of the prompt-factory
  block writes them from the shot plan (`${CLAUDE_PLUGIN_ROOT}/skills/prompt-factory/BLOCK.md`).
- **Making the take** is paid: `seedance.py` of the ai-video block prints the price and sends only with the
  user's release for that price (`${CLAUDE_PLUGIN_ROOT}/skills/ai-video/references/seedance.md`). Writing a prompt
  never sends a job.
- Designs stay original; a job the platform rejects (`ip_detected`, `nsfw`) is reported, not reworded to get past
  the check.

**Building blocks** (shared code + docs of this plugin, not skills - read the one you need):
`${CLAUDE_PLUGIN_ROOT}/skills/<block>/BLOCK.md` for `studio-core`, `song-analysis`, `toon-2d`, `characters`, `voice`, `ai-video`, `bricks-3d`, `stage-3d`, `film-finish`, `prompt-factory`. In those files
`<plugin>` stands for `${CLAUDE_PLUGIN_ROOT}`. First use on a machine: `python "${CLAUDE_PLUGIN_ROOT}/skills/studio-core/scripts/check_tools.py" --setup` (finds the programs).
