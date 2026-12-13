# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A song or an instrumental with YuE2, locally in ComfyUI (core nodes, ComfyUI's template audio_yue2_text2music).
YuE2 first writes a score (ABC: a vocal line, an instrument line, chords) and then sings and plays it - so the score
can be read, edited or supplied: lyrics on the melody of an existing song, or music with no singing at all.

LICENCE: the YuE2 weights are CC BY-NC 4.0 with an added permission for individual creators: a person may publish and
sell what they make with the model; a company needs a commercial licence from the authors. Every run prints this note.

Model file (Comfy-Org/YuE2, folder checkpoints): yue2_3b_bf16.safetensors (7.8 GB) or, with --model int8,
yue2_3b_int8_convrot.safetensors (4 GB) - names from assets/models.json; override: config comfy_models.
Usage:
  uv run yue2.py --style "German, electro pop, female lead vocal, 120 BPM" --lyrics lyrics.txt -o out/song_s1
  uv run yue2.py --style "warm solo piano, 90 BPM" --instrumental -o out/piano
  uv run yue2.py --style style.txt --lyrics lyrics.txt --abc score.abc --mode melody --cfg 1.4 --temperature 0.8 -o out/cover_s1
  --style / --lyrics     a file or the text itself; lyrics with [Verse] / [Chorus] ... tags
  --mode full|melody|off full = plan melody and chords (default), melody = melody only (for a given score: a cover),
                         off = no score at all
  --abc score.abc        a finished or edited score instead of a new plan
  --plan-only            write the score (<out>.abc) and stop - read or edit it, then come back with --abc
  --instrumental         plan with a vocal line, move its notes into the instrument line and send only the section
                         tags as lyrics: nothing is left to sing. Needs the config key yue2_tools (see below)
  --model bf16|int8      bf16 = full precision (default), int8 = the template's small file
  --cfg X                guidance for style and lyrics while singing (1.0 = off; 1.3-1.4 gave clearer words)
  --temperature X        default 1.0; 0.8 kept a given melody better
  --max-seconds N        upper limit (default 240, max. 900); the model ends with the score
  --seed / --variants N  another seed is another performance; with a new plan also another melody
  --mp3                  also write <out>.mp3 for listening
Writes <out>.flac, <out>.abc (the score as sent; with --instrumental also <out>_original.abc) and <out>.json (style,
lyrics as sent, seed, settings, seconds). With --variants N: <out>_v1 ...
From Python: song(style, lyrics, "out/song_s1", seed=1)
Config key yue2_tools (only for --instrumental): the folder with instrumentalize.py of the YuE2 repository's agent
skill (skills/yue2-music/instrumental/scripts, Apache-2.0) - not part of this plugin.
What the model does well and what it does not: references/yue2.md.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import comfy  # noqa: E402
import comfy_models  # noqa: E402
import config  # noqa: E402

ROLES = {"bf16": "yue2", "int8": "yue2_int8"}                    # roles in assets/models.json
MAX_SECONDS = 900.0
NO_VOICE = ("no vocals", "no singing", "no choir", "no spoken words")
LICENCE = ("[yue2] YuE2 weights: CC BY-NC 4.0 + individual-creator permission - a person may publish and sell their "
           "songs, a company needs a commercial licence; mark a published song as machine-generated")
_told = []


def plan_workflow(style, lyrics, seed, mode="full", model="bf16"):
    """Style + lyrics -> the score as text (node 3)."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLES[model])}},
        "2": {"class_type": "YuE2GenerateABC", "inputs": {
            "clip": ["1", 1], "style": style, "lyrics": lyrics, "seed": seed, "mode": mode, "max_abc_tokens": 8192,
            "temperature": 0.7, "top_p": 0.9, "top_k": 30, "repetition_penalty": 1.005, "penalty_window": 100}},
        "3": {"class_type": "PreviewAny", "inputs": {"source": ["2", 0]}},
    }


def workflow(style, lyrics, abc, seed, mode="full", model="bf16", max_seconds=240.0, steps=32, cfg=None,
             temperature=1.0, prefix="animation-studio/yue2"):
    """After ComfyUI's template audio_yue2_text2music: the language model writes the song's tokens on the score (it
    also decides the length), the diffusion model renders them. With an empty score the node works without one."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLES[model])}},
        "2": {"class_type": "YuE2GenerateMusic", "inputs": {
            "clip": ["1", 1], "style": style, "lyrics": lyrics, "abc": abc, "seed": seed,
            "mode": "full" if mode == "off" else mode,
            "max_duration": min(float(max_seconds), MAX_SECONDS), "temperature": temperature, "top_p": 0.95,
            "top_k": 100, "repetition_penalty": 1.2, **({"cfg_scale": cfg} if cfg else {})}},
        "3": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["2", 0]}},
        "4": {"class_type": "EmptyYuE2LatentAudio", "inputs": {"seconds": ["2", 1], "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "seed": seed,
            "steps": steps, "cfg": 1.0, "sampler_name": "dpm_2", "scheduler": "sgm_uniform", "denoise": 1.0}},
        "6": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["6", 0], "filename_prefix": prefix, "format": "flac"}},
    }


def instrumental_style(style):
    style = style.strip().rstrip(".,")
    if not style.lower().startswith("instrumental"):
        style = "Instrumental, " + style
    for word in NO_VOICE:
        if word not in style.lower():
            style += ", " + word
    return style + "."


def section_tags(abc):
    """The score's section labels ('% chorus') as the only 'lyrics': no words, nothing to sing."""
    names = [line[2:].strip() for line in abc.splitlines() if line.startswith("% ")]
    return "\n\n".join("[" + n.title() + "]" for n in names) + ("\n" if names else "")


def to_instrument(abc, keep_chords=True):
    """Move every note of the vocal line into the instrument line (the YuE2 repository's instrumentalize.py)."""
    folder = config.get("yue2_tools")
    if not folder or not (Path(folder) / "instrumentalize.py").is_file():
        raise SystemExit("yue2: --instrumental needs the config key yue2_tools = the folder with instrumentalize.py "
                         "(YuE2 repository, skills/yue2-music/instrumental/scripts): "
                         "check_tools.py --set yue2_tools=<folder>")
    import importlib
    sys.path.insert(0, str(folder))                       # the file imports its neighbours (abc_tools, compile_score)
    return importlib.import_module("instrumentalize").convert_score(abc, keep_chords=keep_chords)


def _tell():
    if not _told:
        _told.append(1)
        print(LICENCE, file=sys.stderr, flush=True)


def plan(style, lyrics, seed=1, mode="full", model="bf16", timeout=1800):
    """Style + lyrics -> (score, seconds it took)."""
    if mode not in ("full", "melody"):
        raise ValueError("a score is planned in mode full or melody")
    _tell()
    comfy.ensure()
    comfy.lock("yue2", "comfy:yue2-" + model)
    t0 = time.time()
    h = comfy.run(plan_workflow(style, lyrics, seed, mode, model), timeout=timeout)
    text = "".join(comfy.outputs(h, 3, "text"))
    if not text.strip():
        raise RuntimeError("ComfyUI returned no score")
    return text, time.time() - t0


def song(style, lyrics, out, seed=1, mode="full", abc="", instrumental=False, model="bf16", max_seconds=240.0,
         steps=32, cfg=None, temperature=1.0, mp3=False, plan_only=False, timeout=3600):
    """Style + lyrics (+ score) -> <out>.flac, <out>.abc and <out>.json. Returns the json's content."""
    out = Path(out)
    out = out.with_suffix("") if out.suffix.lower() in (".flac", ".mp3", ".wav", ".json", ".abc") else out
    if instrumental and mode == "off":
        raise ValueError("an instrumental needs a score (mode full or melody)")
    if plan_only and mode == "off":
        raise ValueError("mode off has no score to plan")
    _tell()
    out.parent.mkdir(parents=True, exist_ok=True)
    if instrumental:
        style = instrumental_style(style)
    info = {"model": "YuE2-3B " + model, "style": style, "lyrics": lyrics, "mode": mode, "seed": seed, "steps": steps,
            "cfg": cfg, "temperature": temperature, "max_seconds": max_seconds, "instrumental": instrumental,
            "score_given": bool(abc), "machine_generated": True}
    if mode != "off" and not abc:
        abc, took = plan(style, lyrics, seed, mode, model)
        info["seconds_to_plan"] = round(took, 1)
    if instrumental:
        out.with_name(out.name + "_original.abc").write_text(abc, encoding="utf-8")
        abc, info["voice_transfer"] = to_instrument(abc, keep_chords=mode == "full")
        lyrics = info["lyrics"] = section_tags(abc)
    if abc:
        out.with_name(out.name + ".abc").write_text(abc, encoding="utf-8")
    if plan_only:
        return info
    comfy.ensure()
    comfy.lock("yue2", "comfy:yue2-" + model)
    t0 = time.time()
    h = comfy.run(workflow(style, lyrics, abc, seed, mode, model, max_seconds, steps, cfg, temperature), timeout=timeout)
    items = [i for o in h.get("outputs", {}).values() for v in o.values() if isinstance(v, list)
             for i in v if isinstance(i, dict) and i.get("filename")]
    if not items:
        raise RuntimeError("ComfyUI returned no audio")
    took = time.time() - t0
    flac = comfy.fetch(items[0], out.with_name(out.name + ".flac"))
    from media import duration, ffmpeg
    info.update(seconds=round(duration(flac), 2), seconds_to_make=round(took, 1))
    out.with_name(out.name + ".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    if mp3:
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(flac), "-c:a", "libmp3lame", "-q:a", "2",
                        str(out.with_name(out.name + ".mp3"))], check=True)
    return info


def _text(value):
    try:
        if value and len(value) < 1000 and Path(value).is_file():
            return Path(value).read_text(encoding="utf-8")
    except OSError:
        pass
    return value or ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--style", required=True, help="file or text: language, genre, voices, instruments, tempo")
    ap.add_argument("--lyrics", default="", help="file or text with [Verse] / [Chorus] ... tags")
    ap.add_argument("-o", "--out", required=True, help="output path without extension")
    ap.add_argument("--mode", choices=("full", "melody", "off"), default="full")
    ap.add_argument("--abc", type=Path, help="a finished or edited score")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--instrumental", action="store_true")
    ap.add_argument("--model", choices=tuple(ROLES), default="bf16")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--variants", type=int, default=1, help="N songs with seed, seed+1 ...")
    ap.add_argument("--max-seconds", type=float, default=240.0)
    ap.add_argument("--steps", type=int, default=32)
    ap.add_argument("--cfg", type=float, help="guidance for style and lyrics (1.0 = off)")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--mp3", action="store_true")
    a = ap.parse_args()
    style, lyrics = _text(a.style).strip(), _text(a.lyrics).strip()
    if not style:
        raise SystemExit("yue2: the style must not be empty")
    if not lyrics and not a.instrumental:
        raise SystemExit("yue2: no lyrics - for music without singing use --instrumental")
    if a.instrumental and a.mode == "off":
        raise SystemExit("yue2: --instrumental needs a score (--mode full or melody)")
    if a.plan_only and a.mode == "off":
        raise SystemExit("yue2: --plan-only needs --mode full or melody")
    abc = a.abc.read_text(encoding="utf-8") if a.abc else ""
    out = Path(a.out)
    for k in range(a.variants):
        dst = out if a.variants == 1 else out.with_name(f"{out.name}_v{k + 1}")
        info = song(style, lyrics, dst, a.seed + k, a.mode, abc, a.instrumental, a.model, a.max_seconds, a.steps,
                    a.cfg, a.temperature, a.mp3, a.plan_only)
        if a.plan_only:
            print(f"-> {dst}.abc (score planned in {info.get('seconds_to_plan', 0):.0f} s, seed {a.seed + k})")
        else:
            print(f"-> {dst}.flac ({info['seconds']:.0f} s song, made in {info['seconds_to_make']:.0f} s, seed {a.seed + k})")


if __name__ == "__main__":
    main()
