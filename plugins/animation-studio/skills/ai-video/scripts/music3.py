# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A whole song (up to 6 minutes, 44.1 kHz stereo) from a caption and lyrics with MiniMax Music 3, locally in ComfyUI
(core nodes, ComfyUI's template audio_minimax_music_3).

LICENCE: MiniMax-Music3 Community License - commercial use is free below 20 million USD yearly revenue; a commercial
product must show the name "MiniMax-Music3", and a song that is published must be marked as machine-generated.
Every run prints this note.

Model files (Comfy-Org/MiniMax-Music-3, 14.3 GB): diffusion_models/minimax_music3_dit_fp16.safetensors,
text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors, vae/minimax_music3_dav.safetensors - names
from assets/models.json; override: config comfy_models.
Usage:
  uv run music3.py --caption caption.txt --lyrics lyrics.txt -o out/song_s1 [--seed 1] [--variants 2]
         [--plain-tags] [--first 4] [--max-seconds 300] [--steps 30] [--ar-cfg 1.5] [--mp3]
  --caption / --lyrics   a file or the text itself
  --plain-tags           reduce director tags ("[Verse 1 - rap, laid-back MC]") to plain section tags ("[Verse]")
  --first N              only the first N sections of the lyrics (a short trial)
  --max-seconds          upper limit (max. 360); the model ends the song where the lyrics end
  --mp3                  also write <out>.mp3 for listening
Writes <out>.flac and <out>.json (caption, lyrics as sent, seed, settings, seconds). With --variants N: <out>_v1 ...
From Python: song(caption, lyrics, "out/song_s1", seed=1)
How to write the caption and the lyrics: references/music3.md. Takes ~2.4 x the song length on a 16 GB card once the
models are loaded (loading: about a minute).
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

DIT, TE, VAE = "music3_dit", "music3_te", "music3_vae"          # roles in assets/models.json
MAX_SECONDS = 360.0
HEADINGS = ("Global Metadata", "Vocal Details", "Arrangement")
TAGS = {"intro": "Intro", "verse": "Verse", "pre-chorus": "Pre-Chorus", "prechorus": "Pre-Chorus", "chorus": "Chorus",
        "hook": "Chorus", "refrain": "Chorus", "final": "Chorus", "post-chorus": "Post-Chorus", "bridge": "Bridge",
        "break": "Bridge", "interlude": "Bridge", "outro": "Outro", "instrumental": "Instrumental", "solo": "Solo",
        "spoken": "Spoken"}
LICENCE = ('[music3] MiniMax-Music3 Community License: mark a published song as machine-generated; a commercial '
           'product shows the name "MiniMax-Music3"; free commercial use below 20 million USD yearly revenue')
_told = []


def plain_tags(lyrics):
    """'[Verse 1 - rap, laid-back MC]' -> '[Verse]'. Unknown first words become [Verse]. Directions belong in the
    caption (section by section, under Arrangement), where the model reads them."""
    def repl(m):
        word = re.split(r"[\s–—:,]+", m.group(1).strip())[0].lower()
        return "[" + TAGS.get(word, "Verse") + "]"
    return re.sub(r"\[([^\]]+)\]", repl, lyrics)


def first_sections(lyrics, n):
    parts = [p for p in re.split(r"(?=^\[)", lyrics, flags=re.MULTILINE) if p.strip()]
    return "".join(parts[:n]).strip()


def caption_notes(caption):
    """Things worth a second look before 5-8 minutes of GPU time (never an error)."""
    notes = []
    missing = [h for h in HEADINGS if h.lower() not in caption.lower()]
    if missing:
        notes.append("caption without the heading(s) " + ", ".join(missing) + " - see references/music3.md")
    if not re.search(r"\bbpm\b", caption, re.IGNORECASE):
        notes.append("caption names no tempo (bpm)")
    return notes


def workflow(caption, lyrics, seed, max_seconds=300.0, steps=30, ar_cfg=1.5, prefix="animation-studio/music3"):
    """After ComfyUI's template audio_minimax_music_3: the text encoder writes the song's tokens (it also decides the
    length), the diffusion model renders them."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": comfy_models.file(DIT), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": comfy_models.file(TE), "type": "minimax", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file(VAE)}},
        "4": {"class_type": "MiniMaxMusic3TextEncode", "inputs": {
            "clip": ["2", 0], "caption": caption, "lyrics": lyrics, "seed": seed,
            "max_duration": min(float(max_seconds), MAX_SECONDS), "cfg_scale": ar_cfg, "top_k": 50}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptyMiniMaxMusic3LatentAudio", "inputs": {"seconds": ["4", 1], "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": seed,
            "steps": steps, "cfg": 1.7, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecodeAudioTiled", "inputs": {"samples": ["7", 0], "vae": ["3", 0], "tile_size": 1536, "overlap": 64}},
        "9": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["8", 0], "filename_prefix": prefix, "format": "flac"}},
    }


def song(caption, lyrics, out, seed=1, max_seconds=300.0, steps=30, ar_cfg=1.5, mp3=False, timeout=3600):
    """Caption + lyrics -> <out>.flac and <out>.json. Returns the json's content."""
    out = Path(out)
    out = out.with_suffix("") if out.suffix.lower() in (".flac", ".mp3", ".wav", ".json") else out
    if not _told:
        _told.append(1)
        print(LICENCE, file=sys.stderr, flush=True)
        for n in caption_notes(caption):
            print(f"[music3] note: {n}", file=sys.stderr, flush=True)
    comfy.ensure()
    comfy.lock("music3", "comfy:music3")
    t0 = time.time()
    h = comfy.run(workflow(caption, lyrics, seed, max_seconds, steps, ar_cfg), timeout=timeout)
    items = [i for o in h.get("outputs", {}).values() for v in o.values() if isinstance(v, list)
             for i in v if isinstance(i, dict) and i.get("filename")]
    if not items:
        raise RuntimeError("ComfyUI returned no audio")
    took = time.time() - t0
    out.parent.mkdir(parents=True, exist_ok=True)
    flac = comfy.fetch(items[0], out.with_name(out.name + ".flac"))
    from media import duration, ffmpeg
    info = {"model": "MiniMax-Music3", "caption": caption, "lyrics": lyrics, "seed": seed, "steps": steps,
            "ar_cfg": ar_cfg, "max_seconds": max_seconds, "seconds": round(duration(flac), 2),
            "seconds_to_make": round(took, 1), "machine_generated": True}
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
    ap.add_argument("--caption", required=True, help="file or text: Global Metadata / Vocal Details / Arrangement")
    ap.add_argument("--lyrics", required=True, help="file or text with [Verse] / [Chorus] ... tags")
    ap.add_argument("-o", "--out", required=True, help="output path without extension")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--variants", type=int, default=1, help="N songs with seed, seed+1 ...")
    ap.add_argument("--plain-tags", action="store_true")
    ap.add_argument("--first", type=int, help="only the first N sections")
    ap.add_argument("--max-seconds", type=float, default=300.0)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--ar-cfg", type=float, default=1.5)
    ap.add_argument("--mp3", action="store_true")
    a = ap.parse_args()
    caption, lyrics = _text(a.caption).strip(), _text(a.lyrics).strip()
    if not caption or not lyrics:
        raise SystemExit("music3: caption and lyrics must not be empty (an instrumental: lyrics \"[Instrumental]\")")
    if a.plain_tags:
        lyrics = plain_tags(lyrics)
    if a.first:
        lyrics = first_sections(lyrics, a.first)
    out = Path(a.out)
    for k in range(a.variants):
        dst = out if a.variants == 1 else out.with_name(f"{out.name}_v{k + 1}")
        info = song(caption, lyrics, dst, a.seed + k, a.max_seconds, a.steps, a.ar_cfg, a.mp3)
        print(f"-> {dst}.flac ({info['seconds']:.0f} s song, made in {info['seconds_to_make']:.0f} s, seed {a.seed + k})")


if __name__ == "__main__":
    main()
