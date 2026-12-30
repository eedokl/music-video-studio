# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""MiniMax video models, two backends:

  comfy  (local, default) MiniMax H3 fl2va in the local ComfyUI: start image + vocals -> singing clip. The given vocal
         track is laid into the conditioning as an audio anchor from frame 0 (node MiniMaxH3AddGuide) - no latent
         surgery. Shortest trained length is 124 frames (5.2 s @24 fps): shorter shots are rendered long and cut.
         1024x576, int8 pruned model + Turbo LoRA (8 steps), ~42 s GPU per second of video. Lip-sync comparison
         2026-11-12: r 0.64 / 0.49 / 0.37 (fast syllables / plosives / held call) - good lips, but the user found the
         rest of the body robotic -> rescue engine for plosive lines only, next to an LTX seed. Licence of the H3
         weights (read 2026-11-28): the grant excludes the EU, UK, USA and South Korea, outputs included - no local
         H3 takes in a published film there (references/models.md).
         --quality dev|prod|prem: the same start image + vocal anchor on the community few-step build PRISM in two
         passes (small pass -> H3 latent upscaler -> refining pass; profiles and needed files as in minimax_ref.py).
         Every local take also saves the sound the model wrote (<out>_model.flac) and how far it is the given vocal
         (out.json "sound_match": envelope r ~0.9 = sang the song, ~0.2 = sang on its own -> lips will not fit).
         dev = 1344x768, ~87 s GPU per second of video (dense). With a profile the takes are sampled with Spark
         Attention by default (ComfyUI node BlockSparseAttention, spark-attn, 20 % of the attention blocks kept;
         needs ComfyUI >= 0.48.2, an older server renders dense and says so). Measured 2026-12-14 on dev: 124
         frames 213 s instead of 361 s, 362 frames 568 s instead of 2007 s, sound match unchanged (r 0.98); a short
         take stays the dense picture (36 dB), a 15 s take plays like another seed (27 dB). --spark PCT sets the
         density, --no-spark (or config h3_spark = off) renders dense. Between the two passes the latent is
         enlarged by ComfyUI's own nodes (LatentUpscaleModelLoader + MiniMaxH3LatentUpscaleWithModel, 3D model,
         ComfyUI >= 0.48.2) when the server has them and the model file; else by the plugin's node
         H3LatentUpscaleOwn as before (--upscaler auto|native|own, config h3_upscaler; measured equal).
         Every local take is decoded with the Sol-H3 video VAE when ComfyUI has the file (role minimax_h3_sol_vae:
         124 frames at 1344x768 in ~19 s instead of ~31 s, 39.8 dB against the standard VAE, mouths alike in
         crops), else with the standard VAE as before (--vae auto|sol|std, config h3_vae). The start image is
         always encoded with the standard VAE. Found 2026-12-11 on a whole film (42 takes): PRISM obeys the
         start image and plays a timed action prompt written for a hosted model nearly as that model did. With a
         profile the prompt is sent as written plus " The scene opens exactly on image 1." only - who sings and how
         the camera moves stand in the prompt. How to prompt, inputs, findings: references/h3-start-image.md.
         VOCAL LOCK (--lock auto|on|off, config h3_lock; default auto with --quality, off without): the audio
         anchor is a soft guide - in a clip with a long silence (late entry, short line) the model sings on its
         own there and its mouth moves without a vocal. Locked, the given vocal is written into the audio half of
         the latent with noise mask 0 in both passes (plugin node H3AudioLockOwn, assets/comfy_nodes/
         h3_audio_lock_own.py -> ComfyUI custom_nodes, restart once) and only the picture is sampled. auto = render
         without the lock; if the model's sound leaves the vocal (sound_match r < 0.7, or >= 0.3 s of sound where
         the vocal is silent) the take is kept as <out>_unlocked.* and rendered again with the lock. A locked
         take's sound IS the vocal, so its sound_match says nothing: compare both versions by the mouth
         (mouth.py curve) - one of 13 locked takes was worse than its unlocked one (h3-start-image.md).
         Files: diffusion_models/minimax_h3_fl2va_pruned_int8_convrot, loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16,
         text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq, vae/minimax_h3_video_vae_int8_convrot,
         vae/minimax_h3_audio_vae_fp32 (names from assets/models.json; override: config comfy_models).
  cloud  (opt-in, PAID) MiniMax's hosted video API (Hailuo image-to-video). It takes a first frame + prompt but NO audio,
         so it is a B-roll / moving-still engine, not lip sync. Strictly opt-in:
           - the key is read ONLY from the environment variable MINIMAX_API_KEY (never from files, never printed,
             never written into logs, json or jobs);
           - without --send the request is only built and shown (key redacted, image as size) = dry run;
           - with --send every call costs credits and the start image + prompt leave the machine: ask the user first.
         Endpoint base: config key `minimax_api_base` (env ANIMATION_STUDIO_MINIMAX_API_BASE), default https://api.minimax.io;
         flow: POST /v1/video_generation -> task_id; GET /v1/query/video_generation?task_id= until Success -> file_id;
         GET /v1/files/retrieve?file_id= -> download_url. Model: --cloud-model (default MiniMax-Hailuo-02). Check the
         current MiniMax API documentation before the first real call (names/prices change).
Usage:
  uv run minimax.py start.png vocals.wav "prompt" -o clip.mp4 [--seed 31] [--song-start 12.3]
         [--frames 124] [--width 1024 --height 576] [--dry-run]                       # local H3
         [--spark 20 | --no-spark]                              # Spark Attention: default 20 with --quality, else off
         [--forecast [0.2]]                                     # ForecastCache (ComfyUI >= 0.50.0): off by default
         [--upscaler auto|native|own]                           # latent upscaler between the two passes (default auto)
         [--vae auto|sol|std]                                   # VAE that decodes the take (default auto)
         [--lock auto|on|off]                                   # vocal lock: default auto with --quality, else off
  uv run minimax.py start.png vocals.wav prompt.txt -o clip.mp4 --quality dev [--frames 192] [--seed 31]   # PRISM, 2 passes
  uv run minimax.py start.png - "prompt" -o broll.mp4 --backend cloud [--duration 6]
         [--resolution 768P] [--cloud-model MiniMax-Hailuo-02] [--send]                 # cloud (dry run without --send)
From Python: minimax.render(img, wav, prompt, out, ..., quality="dev") (local), minimax.cloud_request(...) / cloud_render(...).
"""
import argparse
import base64
import json
import math
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import clips  # noqa: E402
import comfy_models  # noqa: E402
import config  # noqa: E402

FPS = 24
W, H = 1024, 576
MIN_FRAMES = 124
KEY_ENV = "MINIMAX_API_KEY"
DEFAULT_BASE = "https://api.minimax.io"
H3_SUFFIX = (" The scene opens exactly on image 1. She sings along to the given lead vocal track, lip-synced to every "
             "syllable. Static camera, one continuous shot, no cuts.")
OPENS = " The scene opens exactly on image 1."      # suffix with a quality profile: the prompt itself says the rest
SPARK = 20.0                                        # Spark Attention: per cent of the attention blocks kept
SPARK_NODE = "BlockSparseAttention"
FORECAST = 0.2                                      # ForecastCache: reuse_threshold of a bare --forecast
FORECAST_NODE = "ForecastCache"
UPSCALERS = ("auto", "native", "own")               # latent upscaler of the two-pass profiles
VAES = ("auto", "sol", "std")                       # video VAE that decodes the take
LOCKS = ("auto", "on", "off")                       # vocal lock: auto = only when the unlocked take leaves the vocal
LOCK_NODE = "H3AudioLockOwn"                        # assets/comfy_nodes/h3_audio_lock_own.py
LOCK_R, LOCK_EXTRA = 0.7, 0.3                       # auto locks below this sound match / from this much sound in silences
UP_NATIVE = ("LatentUpscaleModelLoader", "MiniMaxH3LatentUpscaleWithModel")     # ComfyUI >= 0.48.2


# ------------------------------------------------------------------ local H3 (ComfyUI)
def frames_for(seconds, lead_in=0.25):
    """>= 124 frames (shortest trained length), else lead-in + shot + 0.28 s; 4n frames as in the H3 template."""
    n = int(math.ceil((seconds + lead_in + 0.28) * FPS))
    return max(MIN_FRAMES, (n + 3) // 4 * 4)


def h3_length(frames):
    """The length H3 really renders for a requested one: the next 17k+5 frames (248 -> 260, 176 -> 192)."""
    k = max(0, -(-(max(frames, MIN_FRAMES) - 5) // 17))
    return 17 * k + 5


def multishot_prompt(shot1, cuts, frames=None):
    """integrated_multimodal_description of a take with cuts inside (references/h3-multishot.md).
    shot1 = text of shot 1 (no timestamp); cuts = [(seconds into the clip, text starting with "the camera cuts to ..."),
    ...]. Cut times must rise and, with frames given, stay inside the clip."""
    out, last = "integrated_multimodal_description: [Shot 1] " + shot1.strip(), 0.0
    for i, (t, text) in enumerate(cuts, 2):
        if t <= last:
            raise ValueError(f"cut {i - 1} at {t} s: cut times must rise (previous {last} s)")
        if frames and t >= h3_length(frames) / FPS:
            raise ValueError(f"cut {i - 1} at {t} s lies outside the clip ({h3_length(frames) / FPS:.2f} s)")
        out += f" [Shot {i}] At {int(t // 60):02d}:{t % 60:06.3f}, {text.strip()}"
        last = t
    return out


def _sound(wf, last, prefix):
    """Also decode the audio half of the sampled latent: the sound the model wrote, which its mouths follow."""
    wf["70"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": [last, 0]}}
    wf["71"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["70", 1], "vae": ["5", 0]}}
    wf["72"] = {"class_type": "SaveAudio", "inputs": {"audio": ["71", 0], "filename_prefix": prefix}}
    return wf


def _lock(wf):
    """Lock the given vocal into the audio half of the latent in front of every sampler (first pass, refining pass)."""
    for n, (sampler, node) in enumerate((("34", "90"), ("56", "91"))):
        if sampler in wf:
            wf[node] = {"class_type": LOCK_NODE, "inputs": {"latent": wf[sampler]["inputs"]["latent_image"],
                        "audio": ["12", 0], "audio_vae": ["5", 0], "strength": 1.0}}
            wf[sampler]["inputs"]["latent_image"] = [node, 0]
    return wf


def lock_default(quality=None):
    """Lock mode when the caller names none: config h3_lock (auto | on | off), else auto with a quality profile
    (the two-pass PRISM build, where the lock was measured) and off without."""
    v = (config.get("h3_lock") or "").strip().lower()
    if v and v not in LOCKS:
        raise SystemExit(f"config h3_lock = {v!r}: one of {', '.join(LOCKS)}")
    return v or ("auto" if quality else "off")


def lock_usable(mode):
    """mode if the running ComfyUI has the lock node; without it `on` stops and `auto` renders unlocked and says so."""
    if mode == "off":
        return mode
    import comfy
    try:
        if LOCK_NODE in json.loads(comfy.call(f"/object_info/{LOCK_NODE}")):
            return mode
    except (Exception, SystemExit):
        pass
    hint = (f"this ComfyUI has no {LOCK_NODE} node - copy assets/comfy_nodes/h3_audio_lock_own.py into ComfyUI's "
            "custom_nodes folder and restart it")
    if mode == "on":
        raise SystemExit(f"--lock on: {hint}")
    print(f"NOTE: {hint}; rendering without the vocal lock", flush=True)
    return "off"


def spark_default(quality=None):
    """Density of Spark Attention when the caller names none: config h3_spark (per cent; off / 0 = dense), else
    20 with a quality profile (measured on PRISM dev) and dense on the one-pass Turbo build (not measured here)."""
    v = (config.get("h3_spark") or "").strip().lower()
    if v in ("off", "0", "no", "none", "false", "dense"):
        return None
    if v:
        return float(v.rstrip("%"))
    return SPARK if quality else None


def _spark(wf, model, keep):
    """Sparse attention on the model (node 80): every node that took `model` takes the patched model instead."""
    for n in wf.values():
        for name, v in n["inputs"].items():
            if v == model:
                n["inputs"][name] = ["80", 0]
    wf["80"] = {"class_type": SPARK_NODE, "inputs": {
        "model": model, "selection": "spark-attn", "selection.keep_percent": float(keep), "start_percent": 0.0,
        "end_percent": 1.0, "dense_blocks": "", "min_tokens": 12288, "extra_tokens": 256,
        "sink_conditioning": "exact_kv_and_rows", "verbose": False}}
    return wf


def _forecast(wf, threshold):
    """ForecastCache on the sampled model (node 85, behind Spark where Spark is on): model calls whose predicted
    change stays below `threshold` are forecast from the last computed ones, in both passes. Nothing without a
    threshold. Call it last, when every node that samples already takes its model."""
    if not threshold:
        return wf
    if not 0 < threshold <= 3:
        raise ValueError(f"forecast {threshold!r}: reuse_threshold of ForecastCache, above 0 up to 3 (0.2 = the node's default)")
    src = wf["30"]["inputs"]["model"]
    for n in wf.values():
        for name, v in n["inputs"].items():
            if v == src:
                n["inputs"][name] = ["85", 0]
    wf["85"] = {"class_type": FORECAST_NODE, "inputs": {
        "model": src, "reuse_threshold": float(threshold), "start_percent": 0.15, "end_percent": 0.9, "max_skip": 2}}
    return wf


def _upscale(wf, w, h, native=None):
    """Node 52: the video latent of the first pass (node 34) enlarged to w x h. native = model file name for
    ComfyUI's own nodes (loader = node 57); None = the plugin's node H3LatentUpscaleOwn."""
    if native:
        wf["57"] = {"class_type": UP_NATIVE[0], "inputs": {"model_name": native}}
        wf["52"] = {"class_type": UP_NATIVE[1], "inputs": {"model": ["57", 0], "samples": ["34", 1],
                                                           "width": w, "height": h}}
    else:
        wf["52"] = {"class_type": "H3LatentUpscaleOwn", "inputs": {
            "latent": ["34", 1], "width": w, "height": h, "model_name": comfy_models.file("h3_latent_upscaler")}}
    return wf


def _decode_with(wf, vae_name):
    """The final decode (node 40) through its own VAE loader (node 6); encoding stays on the standard VAE (node 4)."""
    if vae_name:
        wf["6"] = {"class_type": "VAELoader", "inputs": {"vae_name": vae_name}}
        wf["40"]["inputs"]["vae"] = ["6", 0]
    return wf


def decode_vae(choice=None):
    """File name of the Sol-H3 video VAE for the final decode, or None = the standard VAE.
    choice: auto (default; config h3_vae) = Sol if the running ComfyUI offers the file (role minimax_h3_sol_vae),
    else standard; sol = must be there; std = standard."""
    choice = (choice or config.get("h3_vae") or "auto").strip().lower()
    if choice not in VAES:
        raise SystemExit(f"vae {choice!r}: one of {VAES}")
    if choice == "std":
        return None
    import comfy
    name = comfy_models.file("minimax_h3_sol_vae")
    try:
        spec = json.loads(comfy.call("/object_info/VAELoader"))["VAELoader"]["input"]["required"]["vae_name"]
        offered = spec[1]["options"] if spec[0] == "COMBO" else spec[0]
    except (Exception, SystemExit):
        offered = []
    if name in offered:
        return name
    if choice == "sol":
        raise SystemExit(f"--vae sol: ComfyUI's models/vae has no {name}")
    print(f"NOTE: no {name} in ComfyUI's models/vae - decoding with the standard H3 video VAE", flush=True)
    return None


def upscaler(choice=None):
    """Model file name for ComfyUI's own latent-upscaler nodes, or None = use the plugin's node.
    choice: auto (default; config h3_upscaler) = the native nodes if the running ComfyUI has both and offers the
    model file (role h3_latent_upscaler_native), else the plugin's node; native = must be there; own = plugin's."""
    choice = (choice or config.get("h3_upscaler") or "auto").strip().lower()
    if choice not in UPSCALERS:
        raise SystemExit(f"upscaler {choice!r}: one of {UPSCALERS}")
    if choice == "own":
        return None
    import comfy
    name, why = comfy_models.file("h3_latent_upscaler_native"), None
    try:
        info = json.loads(comfy.call(f"/object_info/{UP_NATIVE[0]}"))
        offered = info[UP_NATIVE[0]]["input"]["required"]["model_name"][1]["options"]
        if name not in offered:
            why = f"models/latent_upscale_models has no {name}"
        elif UP_NATIVE[1] not in json.loads(comfy.call(f"/object_info/{UP_NATIVE[1]}")):
            why = f"no {UP_NATIVE[1]} node"
    except (Exception, SystemExit):
        why = f"no {UP_NATIVE[0]} node (needs ComfyUI >= 0.48.2)"
    if not why:
        return name
    if choice == "native":
        raise SystemExit(f"--upscaler native: this ComfyUI cannot do it - {why}")
    print(f"NOTE: latent upscaler: {why} - using the plugin's node H3LatentUpscaleOwn", flush=True)
    return None


def workflow(img, wav, prompt, frames, seed, prefix, w=W, h=H, steps=8, quality=None, suffix=None, sound=False,
             spark=None, native_upscaler=None, sol_vae=None, lock=False, end=None, forecast=None):
    """end: name of a picture in ComfyUI's input folder that the take ends on (last_frame, both passes).
    forecast: reuse_threshold of ForecastCache (_forecast); None / 0 = every model call is computed.
    lock: the given vocal is locked into the audio half of the latent in both passes (nodes 90, 91).
    quality: a two-pass profile of minimax_ref.QUALITY on the PRISM build (w, h, steps from the profile).
    sound: add the nodes that save the model's own sound (node 72).
    spark: per cent of the attention blocks Spark Attention keeps (20 = the measured setting); None / 0 = dense.
    native_upscaler: model file name for ComfyUI's own latent-upscaler nodes (upscaler()); None = the plugin's node.
    sol_vae: file name of the Sol-H3 video VAE for the final decode (decode_vae()); None = the standard VAE."""
    if spark and not 1 <= spark <= 100:
        raise ValueError(f"spark {spark!r}: per cent of the attention blocks kept, 1..100 (None or 0 = dense)")
    q = None
    if quality:
        import minimax_ref
        if quality not in minimax_ref.QUALITY:
            raise ValueError(f"quality {quality!r}: one of {sorted(minimax_ref.QUALITY)}")
        q = minimax_ref.QUALITY[quality]
        (w, h), steps = q["first"], q["steps"]
    if suffix is None:                                          # a prompt in MiniMax's own format is sent as written
        suffix = "" if "integrated_multimodal_description:" in prompt else (OPENS if q else H3_SUFFIX)
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": comfy_models.file("minimax_h3"),
                                                     "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "strength_model": 1.0,
              "lora_name": comfy_models.file("minimax_h3_turbo_lora")}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": comfy_models.file("minimax_h3_te"),
                                                     "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file("minimax_h3_video_vae")}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file("minimax_h3_audio_vae")}},
        "10": {"class_type": "LoadImage", "inputs": {"image": img}},
        "12": {"class_type": "LoadAudio", "inputs": {"audio": wav}},
        "20": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "width": w, "height": h,
               "length": frames, "first_frame": ["10", 0], "prompt": prompt.rstrip() + suffix}},
        "21": {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["20", 0], "audio_vae": ["5", 0], "latent": ["20", 1],
               "audio": ["12", 0], "frame_idx": 0}},
        "30": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["21", 0]}},
        "31": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "32": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
        "33": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "34": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["33", 0], "guider": ["30", 0], "sampler": ["31", 0],
               "sigmas": ["32", 0], "latent_image": ["20", 1]}},
        "40": {"class_type": "VAEDecode", "inputs": {"samples": ["34", 0], "vae": ["4", 0]}},
        "60": {"class_type": "SaveImage", "inputs": {"images": ["40", 0], "filename_prefix": prefix}},
    }
    if end:                                                     # before node 20 is copied for the second pass
        wf["11"] = {"class_type": "LoadImage", "inputs": {"image": end}}
        wf["20"]["inputs"]["last_frame"] = ["11", 0]
    _decode_with(wf, sol_vae)
    if not q:
        if spark:
            _spark(wf, ["2", 0], spark)
        if lock:
            _lock(wf)
        _forecast(wf, forecast)
        return _sound(wf, "34", prefix) if sound else wf
    # PRISM build: no Turbo LoRA, euler; second pass at the final size with the same start image and audio anchor
    m = ["1", 0]
    wf["1"]["inputs"]["unet_name"] = comfy_models.file("minimax_h3_prism")
    del wf["2"]
    wf["31"]["inputs"]["sampler_name"] = "euler"
    wf["30"]["inputs"]["model"] = m
    wf["32"]["inputs"]["model"] = m
    if q["beta57"]:
        wf["32"] = {"class_type": "BetaSamplingScheduler", "inputs": {"model": m, "steps": steps, "alpha": 0.5, "beta": 0.7}}
    fw, fh = q["final"]
    wf["50"] = json.loads(json.dumps(wf["20"]))
    wf["50"]["inputs"].update(width=fw, height=fh)
    wf["51"] = json.loads(json.dumps(wf["21"]))
    wf["51"]["inputs"].update(positive=["50", 0], latent=["50", 1])
    _upscale(wf, fw, fh, native_upscaler)
    wf["53"] = {"class_type": "BasicGuider", "inputs": {"model": m, "conditioning": ["51", 0]}}
    wf["54"] = {"class_type": "BasicScheduler", "inputs": {"model": m, "steps": q["steps2"],
                "scheduler": "beta" if q["beta57"] else "simple", "denoise": q["denoise2"]}}
    wf["55"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + 1}}
    wf["56"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["55", 0], "guider": ["53", 0],
                "sampler": ["31", 0], "sigmas": ["54", 0], "latent_image": ["52", 0]}}
    wf["40"]["inputs"]["samples"] = ["56", 0]
    if spark:
        _spark(wf, m, spark)
    if lock:
        _lock(wf)
    _forecast(wf, forecast)
    return _sound(wf, "56", prefix) if sound else wf


def sound_match(model_audio, given_audio, max_lag=0.6):
    """How far the sound the model wrote is the given vocal: correlation of the two loudness envelopes (10 ms steps).
    -> {"r": at lag 0, "best_r", "lag_ms" (positive = the model's sound is later), "sung": False for a silent slice}.
    Around 0.9 = the take sang the given vocal; around 0.2 = the model sang something of its own (measured on one
    take, references/h3-start-image.md) - then its mouths do not belong to the song."""
    import subprocess
    import numpy as np
    from media import ffmpeg

    def env(path):
        raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.float32)
        return np.sqrt((x[:len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1))

    a, b = env(model_audio), env(given_audio)
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    if n < 100 or b.max() < 0.003:                           # silent take (faint noise): nothing to compare
        return {"r": None, "best_r": None, "lag_ms": None, "sung": False}

    def r(k):
        x, y = a[max(0, k):n + min(0, k)], b[max(0, -k):n - max(0, k)]
        return float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else 0.0

    best = max(range(-int(max_lag * 100), int(max_lag * 100) + 1), key=r)
    return {"r": round(r(0), 2), "best_r": round(r(best), 2), "lag_ms": best * 10, "sung": True}


def sound_extra(model_audio, given_audio):
    """Seconds in which the model's sound is on while the given vocal is silent (50 ms steps, runs of 0.15 s and
    more) -> [[from, to], ...]. That is the model singing on its own in a silence: before a late entry, after a
    short line. Its mouth moves there without a vocal."""
    import subprocess
    import numpy as np
    from media import ffmpeg

    def env(path):
        raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.float32)
        return np.sqrt((x[:len(x) // 800 * 800].reshape(-1, 800) ** 2).mean(1))

    a, b = env(model_audio), env(given_audio)
    n = min(len(a), len(b))
    if n < 20 or b.max() < 0.003:
        return []
    on = (a[:n] > 0.12 * max(a.max(), 1e-6)) & (b[:n] < 0.03 * b.max())
    out, i = [], 0
    while i < n:
        j = i
        while j < n and on[j]:
            j += 1
        if j - i >= 3:
            out.append([round(i / 20, 2), round(j / 20, 2)])
        i = max(j, i + 1)
    return out


def estimate(frames, quality=None, spark=None):
    """Rough GPU seconds on a 16 GB card (dev measured 2026-12-11: 632 s for 175 frames, 689 s for 192).
    spark: with Spark Attention 0.6 of the dense time (dev, 20 %, 124 frames: 213 s instead of 361 s, 2026-12-14);
    long takes gain more (362 frames: 0.28), so this errs on the long side."""
    if not quality:
        return round(42 * frames / FPS)
    import minimax_ref
    return round(minimax_ref.QUALITY[quality]["est"] * 1.2 * frames / 124 * (0.6 if spark else 1))


def spark_usable(spark):
    """spark if the running ComfyUI has the node, else None (and a line that says the take is rendered dense)."""
    if not spark:
        return None
    import comfy
    try:
        if SPARK_NODE in json.loads(comfy.call(f"/object_info/{SPARK_NODE}")):
            return spark
    except (Exception, SystemExit):
        pass
    print(f"NOTE: this ComfyUI has no {SPARK_NODE} node (needs >= 0.48.2) - rendering dense, which takes longer",
          flush=True)
    return None


def forecast_usable(threshold):
    """threshold if the running ComfyUI has the ForecastCache node, else None (and a line that says so)."""
    if not threshold:
        return None
    import comfy
    try:
        if FORECAST_NODE in json.loads(comfy.call(f"/object_info/{FORECAST_NODE}")):
            return threshold
    except (Exception, SystemExit):
        pass
    print(f"NOTE: this ComfyUI has no {FORECAST_NODE} node (needs >= 0.50.0) - rendering without it, every model "
          "call is computed", flush=True)
    return None


def render(image, audio, prompt, out, frames=MIN_FRAMES, seed=31, w=W, h=H, meta=None, quality=None, suffix=None,
           sound=True, spark="default", upscaler_choice=None, vae=None, lock="default", end_image=None, forecast=None):
    """Local H3: start image + vocals (>= frames/24 s) -> out.mp4 (24 fps, no sound) + out.json.
    end_image: a picture the take ends on exactly (h3-start-image.md, "A fixed end image").
    quality: PRISM build in two passes (dev 1344x768, prod 1920x1088, prem 2048x1152).
    sound (default): also write the model's own sound as <out stem>_model.flac - what its mouths follow - and
    measure it against the given vocal (out.json "sound_match", sound_match() above; "sound_extra" = where it
    sounds in the vocal's silences); a low value is printed as a warning: the model sang something of its own
    and the take will not be lip-synced to the song.
    spark: Spark Attention, per cent of the attention blocks kept. "default" = spark_default() (config h3_spark,
    else 20 with a quality profile); None / 0 = dense. Used only if the running ComfyUI has the node.
    forecast: reuse_threshold of ForecastCache (0.2 = FORECAST); None (default) = off. Used only if the running
    ComfyUI has the node (>= 0.50.0). Saves time where a step of the large pass is forecast, see
    references/h3-start-image.md "ForecastCache". out.json records "forecast".
    upscaler_choice: auto | native | own (upscaler() above; None = config h3_upscaler, else auto).
    vae: auto | sol | std for the final decode (decode_vae() above; None = config h3_vae, else auto).
    lock: vocal lock, auto | on | off; "default" = lock_default() (config h3_lock, else auto with a quality
    profile). auto renders unlocked first and only when that take leaves the vocal (sound_match r < LOCK_R or
    >= LOCK_EXTRA s of sound in the silences) keeps it as <out stem>_unlocked.* and renders the locked take as
    out - twice the time for such a take, nothing extra for the others. out.json: "audio_lock", "lock_mode",
    and for a take auto locked "lock_reason" and "unlocked"."""
    import comfy
    if frames < MIN_FRAMES:
        raise SystemExit(f"MiniMax H3 needs >= {MIN_FRAMES} frames (shortest trained length)")
    comfy.ensure()
    spark = spark_usable(spark_default(quality) if spark == "default" else spark)
    forecast = forecast_usable(forecast)
    native = upscaler(upscaler_choice) if quality else None
    sol = decode_vae(vae)
    mode = lock_default(quality) if lock in ("default", None) else "on" if lock is True else "off" if lock is False else lock
    if mode not in LOCKS:
        raise ValueError(f"lock {lock!r}: one of {', '.join(LOCKS)}")
    mode = lock_usable(mode)
    if mode == "auto" and not sound:
        print("NOTE: --lock auto judges the take by the model's sound - without it the take stays unlocked", flush=True)
        mode = "off"
    comfy.lock("minimax_h3", "comfy:minimax_h3_prism" if quality else "comfy:minimax_h3")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tag = f"{out.parent.name}_{out.stem}"
    img = comfy.upload(image, f"h3_{tag}{Path(image).suffix}")
    wav = comfy.upload(audio, f"h3_{tag}{Path(audio).suffix}")
    end = comfy.upload(end_image, f"h3_{tag}_end{Path(end_image).suffix}") if end_image else None

    def take(locked):
        t0 = time.time()
        wf = workflow(img, wav, prompt, frames, seed, f"animation-studio/minimax_h3/{tag}", w, h, quality=quality,
                      suffix=suffix, sound=sound, spark=spark, native_upscaler=native, sol_vae=sol, lock=locked,
                      end=end, forecast=forecast)
        hist = comfy.run(wf, timeout=4 * 3600)
        fdir = out.with_suffix("")
        n = comfy.fetch_frames(comfy.outputs(hist, "60"), fdir)
        comfy.frames_to_mp4(fdir, out, FPS)
        shutil.rmtree(fdir, ignore_errors=True)
        m = dict(kind="minimax_h3_prism" if quality else "minimax_h3", fps=FPS, frames=n, seed=seed, image=str(image),
                 prompt=prompt, delay_frames=0, quality=quality, spark=spark, seconds=round(time.time() - t0, 1))
        m["vae"] = "sol" if sol else "std"
        if forecast:
            m["forecast"] = forecast
        m["audio_lock"], m["lock_mode"] = locked, mode
        if end_image:
            m["end_image"] = str(end_image)
        if quality:
            m["upscaler"] = "native" if native else "own"
        if sound:
            flac = comfy.fetch(comfy.outputs(hist, "72", kind="audio")[0], out.with_name(out.stem + "_model.flac"))
            m["sound_match"] = sound_match(flac, audio)
            m["sound_extra"] = sound_extra(flac, audio)
        return m

    def left(m):
        """Why this unlocked take does not hold the vocal, or None."""
        sm = m.get("sound_match")
        if not sm or not sm["sung"]:
            return None
        ex = round(sum(b - a for a, b in m["sound_extra"]), 2)
        if sm["r"] < LOCK_R:
            return f"sound match r {sm['r']} < {LOCK_R}"
        return f"{ex} s of sound where the vocal is silent" if ex >= LOCK_EXTRA else None

    m = take(mode == "on")
    why = left(m) if mode == "auto" else None
    if why:
        print(f"LOCK {out.name}: {why} - the unlocked take is kept as {out.stem}_unlocked.mp4, rendering it again "
              "with the vocal locked", flush=True)
        m.update(meta or {})
        clips.write_meta(out, **m)
        for suf in (".mp4", ".json", "_model.flac"):
            src = out.with_name(out.stem + suf)
            if src.exists():
                os.replace(src, out.with_name(out.stem + "_unlocked" + suf))
        m = take(True)
        m.update(lock_reason=why, unlocked=out.stem + "_unlocked.mp4")
    sm = m.get("sound_match")
    if m["audio_lock"]:
        if sm and sm["sung"] and sm["r"] < 0.9:
            print(f"WARNING {out.name}: the vocal lock did not hold (envelope r {sm['r']})", flush=True)
        print(f"NOTE {out.name}: vocal locked - its sound is the given vocal, so sound_match says nothing about the "
              "lips; check the mouth (mouth.py curve" + (", against the unlocked take" if why else "") + ")", flush=True)
    elif sm and sm["sung"] and (sm["r"] < 0.5 or left(m)):
        print(f"WARNING {out.name}: the model's sound does not match the given vocal ({left(m) or 'envelope r ' + str(sm['r'])}) - "
              "it sang on its own; lips will not fit the song" + ("" if mode != "off" else " (--lock on renders it "
              "with the vocal locked)"), flush=True)
    m.update(meta or {})
    clips.write_meta(out, **m)
    return out


# ------------------------------------------------------------------ cloud API (opt-in, paid)
def api_base():
    return (config.get("minimax_api_base") or DEFAULT_BASE).rstrip("/")


def _key():
    k = os.environ.get(KEY_ENV, "").strip()
    return k or None


def cloud_request(image, prompt, model="MiniMax-Hailuo-02", duration=6, resolution="768P"):
    """-> (url, headers WITHOUT the key, body). The image is embedded as a data URL."""
    p = Path(image)
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    body = {"model": model, "prompt": prompt, "duration": int(duration), "resolution": resolution,
            "first_frame_image": f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()}
    return api_base() + "/v1/video_generation", {"Content-Type": "application/json"}, body


def describe(url, headers, body):
    """Printable form of a request: key redacted, image replaced by its size."""
    b = dict(body)
    if "first_frame_image" in b:
        b["first_frame_image"] = f"<data URL, {len(b['first_frame_image'])} chars>"
    return {"POST": url, "headers": dict(headers, Authorization="Bearer <MINIMAX_API_KEY redacted>"), "json": b}


def _call(url, key, body=None, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:                      # never echo the request (it carries the key)
        raise RuntimeError(f"MiniMax HTTP {e.code} on {urllib.parse.urlparse(url).path}") from None


def cloud_render(image, prompt, out, model="MiniMax-Hailuo-02", duration=6, resolution="768P", send=False,
                 poll=10, timeout=1800):
    """Dry run unless send=True. With send=True: PAID call; needs MINIMAX_API_KEY in the environment."""
    url, headers, body = cloud_request(image, prompt, model, duration, resolution)
    if not send:
        return {"dry_run": True, "request": describe(url, headers, body), "key_present": _key() is not None}
    key = _key()
    if not key:
        raise SystemExit(f"cloud backend is opt-in: set {KEY_ENV} in the environment (never in a file of the plugin)")
    r = _call(url, key, body)
    task = r.get("task_id")
    if not task:
        raise RuntimeError(f"MiniMax refused the task: {json.dumps(r.get('base_resp', {}))[:300]}")
    t0 = time.time()
    while time.time() - t0 < timeout:
        q = _call(api_base() + "/v1/query/video_generation?" + urllib.parse.urlencode({"task_id": task}), key)
        st = q.get("status")
        if st == "Success":
            f = _call(api_base() + "/v1/files/retrieve?" + urllib.parse.urlencode({"file_id": q["file_id"]}), key)
            out = Path(out)
            out.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(f["file"]["download_url"], timeout=600) as r2:
                out.write_bytes(r2.read())
            clips.write_meta(out, kind="minimax_cloud", model=model, image=str(image), prompt=prompt, delay_frames=0,
                             seconds=round(time.time() - t0, 1), task_id=task)
            return {"dry_run": False, "out": str(out), "task_id": task}
        if st == "Fail":
            raise RuntimeError(f"MiniMax task {task} failed")
        time.sleep(poll)
    raise TimeoutError(f"MiniMax task {task} not finished after {timeout} s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("audio", help="vocals (local H3); '-' for the cloud backend")
    ap.add_argument("prompt", help="prompt text or a text file")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--end-image", metavar="PNG", help="local: picture the take ends on (same size as the start image); "
                    "holds camera and light, see references/h3-start-image.md \"A fixed end image\"")
    ap.add_argument("--backend", choices=["comfy", "cloud"], default="comfy")
    ap.add_argument("--frames", type=int, default=MIN_FRAMES)
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--width", type=int, default=W)
    ap.add_argument("--height", type=int, default=H)
    ap.add_argument("--song-start", type=float, default=0.0)
    ap.add_argument("--quality", choices=["dev", "prod", "prod-h", "prem"],
                    help="local: PRISM build in two passes (needs the PRISM file, the H3 latent upscaler and its node)")
    ap.add_argument("--no-sound", dest="sound", action="store_false",
                    help="local: do not save the model's own sound (<out>_model.flac) and its match with the vocal")
    ap.add_argument("--spark", type=float, metavar="PCT",
                    help="local: Spark Attention, per cent of the attention blocks kept (default: config h3_spark, "
                         "else 20 with --quality and dense without; lower = faster, further from the dense take)")
    ap.add_argument("--no-spark", action="store_true", help="local: dense attention (the build before Spark)")
    ap.add_argument("--forecast", type=float, nargs="?", const=FORECAST, metavar="THRESHOLD",
                    help="local: ForecastCache (ComfyUI >= 0.50.0), off by default - model calls whose predicted "
                         f"change stays below the threshold are forecast (bare --forecast = {FORECAST}; higher = "
                         "faster, further from the take without it)")
    ap.add_argument("--vae", choices=VAES,
                    help="local: VAE that decodes the take - auto (default; config h3_vae) = Sol-H3 if ComfyUI has "
                         "the file (faster decode), else the standard one")
    ap.add_argument("--upscaler", choices=UPSCALERS,
                    help="local, with --quality: latent upscaler between the passes - auto (default; config "
                         "h3_upscaler) = ComfyUI's own nodes if the server has them, else the plugin's node")
    ap.add_argument("--lock", choices=LOCKS,
                    help="local: vocal lock - auto (default with --quality; config h3_lock) = render unlocked and, "
                         "only if the model's sound leaves the vocal, again with the vocal locked into the audio "
                         "latent; on = always locked; off = never (default without --quality)")
    ap.add_argument("--dry-run", action="store_true", help="local: print the workflow summary only")
    ap.add_argument("--cloud-model", default="MiniMax-Hailuo-02")
    ap.add_argument("--duration", type=int, default=6)
    ap.add_argument("--resolution", default="768P")
    ap.add_argument("--send", action="store_true", help="cloud: really send (PAID, image leaves the machine)")
    a = ap.parse_args()
    p = Path(a.prompt)
    if len(a.prompt) < 260 and p.is_file():
        a.prompt = p.read_text(encoding="utf-8")
    if a.end_image and not Path(a.end_image).is_file():
        raise SystemExit(f"--end-image not found: {a.end_image}")
    if a.backend == "cloud":
        if a.end_image:
            raise SystemExit("--end-image is for the local backend")
        if a.send and a.dry_run:
            raise SystemExit("--send and --dry-run exclude each other")
        r = cloud_render(a.image, a.prompt, a.out, a.cloud_model, a.duration, a.resolution, send=a.send)
        print(json.dumps(r, indent=1))
        return
    if a.audio == "-":
        raise SystemExit("the local H3 backend needs a vocal track")
    if a.no_spark and a.spark:
        raise SystemExit("--spark and --no-spark exclude each other")
    spark = None if a.no_spark else a.spark if a.spark is not None else spark_default(a.quality)
    if a.dry_run:
        wf = workflow(Path(a.image).name, Path(a.audio).name, a.prompt, a.frames, a.seed, "dry", a.width, a.height,
                      quality=a.quality, sound=a.sound, spark=spark, lock=a.lock == "on",
                      end=Path(a.end_image).name if a.end_image else None, forecast=a.forecast)
        size = (wf["50"] if a.quality else wf["20"])["inputs"]
        print(json.dumps({"backend": "comfy", "frames": a.frames, "seconds": round(a.frames / FPS, 2),
                          "quality": a.quality, "spark": spark, "forecast": a.forecast, "lock": a.lock or lock_default(a.quality), "size": f"{size['width']}x{size['height']}",
                          "nodes": {k: v["class_type"] for k, v in wf.items()},
                          "estimate_s": estimate(a.frames, a.quality, spark)}, indent=1))
        return
    print("->", render(a.image, a.audio, a.prompt, a.out, a.frames, a.seed, a.width, a.height,
                       meta={"song_start": a.song_start}, quality=a.quality, sound=a.sound, spark=spark,
                       upscaler_choice=a.upscaler, vae=a.vae, lock=a.lock or "default", end_image=a.end_image,
                       forecast=a.forecast))


if __name__ == "__main__":
    main()
