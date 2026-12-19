# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A song or an instrumental with ACE Music V1 Flash, locally in ComfyUI (core nodes of ComfyUI >= 0.49, template
audio_ace_music_flash). The fast one of the three local song models: 40 s of music in about 20 s on a 16 GB card.
It first writes a plan (tempo, key, metre, its own caption - YAML) and a score (ABC), then sings and plays them; both
are text, so they can be read, edited and given back.

LICENCE: ACE Music v1 Flash Community License - commercial use is free below 500,000 USD yearly revenue; a product
that shows the music names "ACE Music" with a link to acemusic.ai; no music-generation service built on it; outputs
not for training other models. Every run prints this note.

Model file (Comfy-Org, folder checkpoints, 6.9 GB): ace_music_v1_flash_int8_convrot.safetensors - name from
assets/models.json; override: config comfy_models.
Usage:
  uv run ace_flash.py --caption caption.txt --lyrics lyrics.txt -o out/song_s1 [--seed 1] [--variants 3]
  uv run ace_flash.py --caption "Instrumental cinematic synthwave, 100 BPM, D minor, ..." -o out/bed
  uv run ace_flash.py --caption caption.txt --lyrics lyrics.txt --plan-only -o out/song     (then edit .abc / .plan.yaml)
  uv run ace_flash.py --caption caption.txt --lyrics lyrics.txt --abc out/song.abc --plan out/song.plan.yaml -o out/song_b
  --caption / --lyrics   a file or the text itself; lyrics with [Verse] / [Chorus] ... tags; no lyrics = no singing
  --no-score             no ABC score (faster; in the trial one word was sung wrong without it)
  --abc / --plan         a finished or edited score / plan instead of new ones
  --plan-only            write <out>.abc and <out>.plan.yaml and stop
  --max-seconds N        upper limit (default 240, max. 600); the song can end earlier
  --steps N              diffusion steps (default 15, the template's value)
  --seed / --variants N  another seed is another plan, score and performance
  --mp3                  also write <out>.mp3 for listening
  --replace              write over an existing <out>.flac (default: stop)
Writes <out>.flac, <out>.abc, <out>.plan.yaml and <out>.json (caption, lyrics, seed, settings, seconds, peak).
With --variants N: <out>_v1 ...
From Python: song(caption, lyrics, "out/song_s1", seed=1)
What it does well and what it does not, against Music 3 and YuE2: references/ace-flash.md.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import comfy  # noqa: E402
import comfy_models  # noqa: E402

ROLE = "ace_flash"                                               # role in assets/models.json
MAX_SECONDS = 600.0
LICENCE = ('[ace_flash] ACE Music v1 Flash Community License: free commercial use below 500,000 USD yearly revenue; '
           'a product that shows the music names "ACE Music" with a link to acemusic.ai; no music service, outputs '
           'not for training')
_told = []


def _plan_mode(plan):
    """The node's "Plan mode" choice: a new plan, or the given YAML text."""
    return {"plan_mode": "use supplied plan", "plan_mode.plan": plan} if plan else {"plan_mode": "generate"}


def plan_workflow(caption, lyrics, seed, max_seconds=240.0, plan=""):
    """Caption + lyrics -> the score (node 3) and the plan (node 4) as text."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLE)}},
        "2": {"class_type": "AceMusicFlashGenerateABC", "inputs": {
            "clip": ["1", 1], "caption": caption, "lyrics": lyrics, "duration": min(float(max_seconds), MAX_SECONDS),
            "seed": seed, "max_abc_tokens": 8192, **_plan_mode(plan)}},
        "3": {"class_type": "PreviewAny", "inputs": {"source": ["2", 0]}},
        "4": {"class_type": "PreviewAny", "inputs": {"source": ["2", 1]}},
    }


def workflow(caption, lyrics, abc, plan, seed, max_seconds=240.0, steps=15, prefix="animation-studio/ace_flash"):
    """After ComfyUI's template audio_ace_music_flash: the language model writes the song's tokens on the plan and the
    score (it also decides the length), the diffusion model renders them. Empty score = music without one; empty
    plan = the node plans by itself."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLE)}},
        "2": {"class_type": "TextEncodeAceMusicFlash", "inputs": {
            "clip": ["1", 1], "caption": caption, "lyrics": lyrics, "duration": min(float(max_seconds), MAX_SECONDS),
            "seed": seed, "use_abc": False, "abc": abc, **_plan_mode(plan)}},
        "3": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["2", 0]}},
        "4": {"class_type": "EmptyAceMusicFlashLatentAudio", "inputs": {"seconds": ["2", 1], "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "seed": seed,
            "steps": steps, "cfg": 1.0, "sampler_name": "ab3", "scheduler": "simple", "denoise": 1.0}},
        "6": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["6", 0], "filename_prefix": prefix, "format": "flac"}},
    }


def _tell():
    if not _told:
        _told.append(1)
        print(LICENCE, file=sys.stderr, flush=True)


def plan(caption, lyrics, seed=1, max_seconds=240.0, given_plan="", timeout=1800):
    """Caption + lyrics -> (score, plan, seconds it took)."""
    _tell()
    comfy.ensure()
    comfy.lock("ace_flash", "comfy:ace_music_flash")
    t0 = time.time()
    h = comfy.run(plan_workflow(caption, lyrics, seed, max_seconds, given_plan), timeout=timeout)
    abc, yaml = ("".join(map(str, comfy.outputs(h, n, "text"))) for n in (3, 4))
    if not abc.strip():
        raise RuntimeError("ComfyUI returned no score")
    return abc, yaml, time.time() - t0


def peak_db(flac):
    """True peak in dBTP (ffmpeg ebur128), or None. Above 0 the file clips when it is turned into mp3 / aac."""
    from media import ffmpeg
    r = subprocess.run([ffmpeg(), "-nostats", "-i", str(flac), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return float(m[-1]) if m else None


def song(caption, lyrics, out, seed=1, abc="", given_plan="", score=True, max_seconds=240.0, steps=15, mp3=False,
         plan_only=False, replace=False, timeout=3600):
    """Caption + lyrics (+ score, + plan) -> <out>.flac, <out>.abc, <out>.plan.yaml and <out>.json.
    Returns the json's content."""
    out = Path(out)
    out = out.with_suffix("") if out.suffix.lower() in (".flac", ".mp3", ".wav", ".json", ".abc") else out
    flac = out.with_name(out.name + ".flac")
    if flac.exists() and not replace and not plan_only:
        raise SystemExit(f"ace_flash: {flac} exists - choose another name or --replace")
    if plan_only and not score:
        raise ValueError("without a score there is nothing to plan")
    _tell()
    out.parent.mkdir(parents=True, exist_ok=True)
    info = {"model": "ACE-Music-V1-Flash", "caption": caption, "lyrics": lyrics, "seed": seed, "steps": steps,
            "max_seconds": max_seconds, "score": bool(score or abc), "score_given": bool(abc),
            "plan_given": bool(given_plan), "machine_generated": True}
    yaml = given_plan
    if score and not abc:
        abc, yaml, took = plan(caption, lyrics, seed, max_seconds, given_plan)
        info["seconds_to_plan"] = round(took, 1)
    if abc:
        out.with_name(out.name + ".abc").write_text(abc, encoding="utf-8")
    if yaml:
        out.with_name(out.name + ".plan.yaml").write_text(yaml, encoding="utf-8")
    if plan_only:
        return info
    comfy.ensure()
    comfy.lock("ace_flash", "comfy:ace_music_flash")
    t0 = time.time()
    h = comfy.run(workflow(caption, lyrics, abc, yaml, seed, max_seconds, steps), timeout=timeout)
    items = [i for o in h.get("outputs", {}).values() for v in o.values() if isinstance(v, list)
             for i in v if isinstance(i, dict) and i.get("filename")]
    if not items:
        raise RuntimeError("ComfyUI returned no audio")
    took = time.time() - t0
    comfy.fetch(items[0], flac)
    from media import duration, ffmpeg
    info.update(seconds=round(duration(flac), 2), seconds_to_make=round(took, 1), true_peak_db=peak_db(flac))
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
    ap.add_argument("--caption", required=True, help="file or text: language, genre, voice, instruments, tempo, key, mood")
    ap.add_argument("--lyrics", default="", help="file or text with [Verse] / [Chorus] ... tags; empty = no singing")
    ap.add_argument("-o", "--out", required=True, help="output path without extension")
    ap.add_argument("--abc", type=Path, help="a finished or edited score")
    ap.add_argument("--plan", type=Path, help="a finished or edited plan (YAML)")
    ap.add_argument("--no-score", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--variants", type=int, default=1, help="N songs with seed, seed+1 ...")
    ap.add_argument("--max-seconds", type=float, default=240.0)
    ap.add_argument("--steps", type=int, default=15)
    ap.add_argument("--mp3", action="store_true")
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    caption, lyrics = _text(a.caption).strip(), _text(a.lyrics).strip()
    if not caption:
        raise SystemExit("ace_flash: the caption must not be empty")
    if a.plan_only and a.no_score:
        raise SystemExit("ace_flash: --plan-only writes a score - drop --no-score")
    abc = a.abc.read_text(encoding="utf-8") if a.abc else ""
    given_plan = a.plan.read_text(encoding="utf-8") if a.plan else ""
    out = Path(a.out)
    for k in range(a.variants):
        dst = out if a.variants == 1 else out.with_name(f"{out.name}_v{k + 1}")
        info = song(caption, lyrics, dst, a.seed + k, abc, given_plan, not a.no_score, a.max_seconds, a.steps, a.mp3,
                    a.plan_only, a.replace)
        if a.plan_only:
            print(f"-> {dst}.abc + {dst}.plan.yaml (planned in {info.get('seconds_to_plan', 0):.0f} s, seed {a.seed + k})")
            continue
        peak = info.get("true_peak_db")
        print(f"-> {dst}.flac ({info['seconds']:.0f} s song, made in "
              f"{info['seconds_to_make'] + info.get('seconds_to_plan', 0):.0f} s, seed {a.seed + k})")
        if peak is not None and peak > -0.1:
            print(f"   note: true peak {peak:+.1f} dBTP - the file clips; turn it down before the mix "
                  f"(ffmpeg -af volume={min(-1.0 - peak, -1.0):.1f}dB)")


if __name__ == "__main__":
    main()
