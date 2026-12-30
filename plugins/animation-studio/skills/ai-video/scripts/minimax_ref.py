# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""MiniMax H3 reference-to-video (Ref2VA) in the local ComfyUI: NO start image - a written description plus up to
nine reference pictures (one per figure or per look) and, for a sung shot, the vocal slice. This is how several copies
of one character in different clothes share one shot. How to write the prompt and what was measured:
references/h3-ref2va.md. **Test engine**: the H3 licence excludes the EU, UK, USA and South Korea, outputs included
(references/models.md) - no take of it in a published film there.

Audio modes (--audio-mode):
  ref      (default with a vocal) the vocal is <Audio 1> reference. Measured: the mouth already follows its timing.
  guide    the vocal is also laid into the conditioning as an audio guide from frame 0 (MiniMaxH3AddGuide), as
           minimax.py does. A SOFT guide: the model still writes the whole sound and can leave the vocal in a
           long silence (h3-start-image.md, "The model sings in the silence"). Measured equal to `ref` on one
           line. Until 0.72 this mode was called `lock` (still accepted); the real lock is --lock (below).
  The real lock is --lock on|auto|off (default off here): the vocal is written into the audio half of the latent
  with noise mask 0 in both passes (node H3AudioLockOwn, assets/comfy_nodes/h3_audio_lock_own.py, as minimax.py
  --lock) and only the picture is sampled. Works with `ref` and `guide`. auto = render unlocked and, if the
  model's sound leaves the vocal (minimax.LOCK_R / LOCK_EXTRA), keep that take as <out>_unlocked.* and render
  again locked. Off by default: in mode `ref` the sound match is lower by nature (0.63 on one spoken take), so
  auto would lock takes that are fine - use `guide` with auto, or lock on for a take with a long silence.
  silence  a silent track is anchored: b-roll in which nobody mouths anything (default without a vocal).
Lengths are 17k+5 frames at 24 fps (124 = 5.2 s is the shortest trained one, 362 the longest); the node rounds up.
20 steps, no Turbo LoRA (the 4-step LoRA posterises). ~120 s GPU per second of video at 1024x576 on 16 GB.

Quality profiles (--quality; measured 2026-11-29 on one 5.2 s shot of four figures, 16 GB card - table with
pictures in references/h3-ref2va.md). They use the community few-step build PRISM DMAD PDMD (8 steps, euler) and two
passes: a small first pass, the video latent enlarged x2 by the community H3 latent upscaler, a short refining pass
at the final size with the audio part passed through untouched.
  dev     672x384 -> 1344x768, 8 + 4 steps, denoise 0.5                       ~7 min   try ideas
  prod    960x544 -> 1920x1088, 8 + 4 steps, scheduler beta57, denoise 0.4    ~21 min  production default
  prod-h  as prod with scheduler simple, denoise 0.5 (a little harder skin)   ~21 min  flavour of prod
  prem    1024x576 -> 2048x1152, 8 + 4 steps, denoise 0.5                     ~25 min  premium
Without --quality: one pass, original H3 Ref2VA weights, 20 steps (no extra files needed).
The profiles need three things the plugin does not ship: the PRISM model file (role minimax_h3_prism), the upscaler
weights (role h3_latent_upscaler, folder latent_upscale_models) and the small loader node
assets/comfy_nodes/h3_latent_upscale_own.py copied into ComfyUI's custom_nodes folder (restart ComfyUI once).
preflight.py reports what is missing.
With a profile the takes are sampled with Spark Attention by default, as in minimax.py (ComfyUI node
BlockSparseAttention, 20 % of the attention blocks kept, needs ComfyUI >= 0.48.2; an older server renders dense and
says so). The times above are dense ones; with a start image Spark took 0.6 of the dense time at 124 frames and 0.28
at 362 (2026-12-14) - with reference pictures it is built in but not yet measured. --spark PCT sets the density,
--no-spark (or config h3_spark = off) renders dense as before.
The latent between the two passes is enlarged by ComfyUI's own upscaler nodes when the server has them (>= 0.48.2)
and the model file, else by the plugin's node as before (--upscaler auto|native|own, config h3_upscaler; minimax.py).
The take is decoded with the Sol-H3 video VAE when ComfyUI has the file (faster decode), else with the standard VAE
(--vae auto|sol|std, config h3_vae); the reference pictures are always encoded with the standard VAE.

Handover of --context (--handover):
  guide    (default) the last 22 frames go in as pictures (MiniMaxH3AddGuide). The model redraws them: the repeated
           frames are only about 25-32 dB like the original.
  latent   the previous take's own latent is written into the first 22 frames of this one and locked (noise mask 0)
           in both passes, no picture round trip. Needs --keep-latent on the previous take, the same --quality and
           ComfyUI's stock nodes only. --drop 17 also leaves out the previous take's last 17 frames: this take
           starts before them and draws them again. The sound is not handed over.

Every take also saves the sound the model wrote (<out>_model.flac - what its mouths follow) and, with a vocal, how
far that is the given vocal (out.json "sound_match", as in minimax.py: envelope r ~0.9 = spoke/sang the given vocal,
~0.2 = on its own). --no-sound leaves both out.

Usage:
  uv run minimax_ref.py prompt.txt -o clip.mp4 --ref look1.png --ref look2.png [--audio vocals.wav]
         [--quality dev|prod|prod-h|prem] [--audio-mode ref|guide|silence] [--lock on|auto|off] [--frames 124] [--seed 31]
         [--steps 20] [--width 1024 --height 576] [--song-start 12.3] [--dry-run]
         [--spark 20 | --no-spark]                              # Spark Attention: default 20 with --quality, else off
         [--forecast [0.2]]                                     # ForecastCache (ComfyUI >= 0.50.0): off by default
         [--upscaler auto|native|own]                           # latent upscaler between the two passes (default auto)
         [--vae auto|sol|std]                                   # VAE that decodes the take (default auto)
From Python: minimax_ref.render(refs, prompt, out, audio=None, mode=None, quality="dev", ...)
"""
import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import clips  # noqa: E402
import comfy_models  # noqa: E402
from media import ffmpeg  # noqa: E402

FPS = 24
W, H = 1024, 576
MIN_FRAMES = 124
CONTEXT_FRAMES = 22                                 # tail of the previous take anchored by --context (17k+5)
CONTEXT_STEPS = 7                                   # the same 22 frames in latent steps (1, 4, 4, 4, 4 | 1, 4)
HANDOVERS = ("guide", "latent")
DROPS = (0, 17)                                     # 17 frames = one whole cycle of 5 latent steps
LATENTS = {"first": "_first.latent", "final": "_final.latent"}      # side files of a take (--keep-latent)
MODES = ("ref", "guide", "silence")
OLD_MODES = {"lock": "guide"}                       # name until 0.72: it never locked, it guides
QUALITY = {   # first size, final size, steps pass 1 / pass 2, scheduler beta57, denoise of pass 2, seconds per 124 frames
    "dev": dict(first=(672, 384), final=(1344, 768), steps=8, steps2=4, beta57=False, denoise2=0.5, est=443),
    "prod": dict(first=(960, 544), final=(1920, 1088), steps=8, steps2=4, beta57=True, denoise2=0.4, est=1260),
    "prod-h": dict(first=(960, 544), final=(1920, 1088), steps=8, steps2=4, beta57=False, denoise2=0.5, est=1276),
    "prem": dict(first=(1024, 576), final=(2048, 1152), steps=8, steps2=4, beta57=False, denoise2=0.5, est=1521),
}


def align(frames):
    """Next length on H3's grid of 17k+5 frames."""
    n = max(5, int(frames))
    while n % 17 != 5:
        n += 1
    return n


def latent_steps(frames):
    """Latent steps of a take of 17k+5 frames: 5 per 17 frames, 2 for the last 5."""
    if frames % 17 != 5:
        raise ValueError(f"{frames} frames: H3 takes have 17k+5")
    return frames // 17 * 5 + 2


def _keep(wf, prefix):
    """Save the video latent of every pass (nodes 93 first / 95 final) with stock nodes."""
    passes = [("final", "94", "95", ["56", 0] if "56" in wf else ["34", 0])]
    if "56" in wf:
        passes.append(("first", "92", "93", ["34", 1]))
    for what, sep, save, src in passes:
        wf[sep] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": src}}
        wf[save] = {"class_type": "SaveLatent", "inputs": {"samples": [sep, 0], "filename_prefix": f"{prefix}_{what}"}}
    return wf


def _hold(wf, hold, frames):
    """The previous take's latent steps written into the first CONTEXT_STEPS of this one and locked with noise mask 0,
    in front of every sampler. hold: {"first": file, "final": file, "start": first step to take} (first only with two
    passes). The audio half stays as it is; the vocal lock comes after this."""
    total = latent_steps(align(frames))
    n = CONTEXT_STEPS
    wf["110"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": 16, "height": 16}}
    wf["111"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": 16, "height": 16}}
    for k, (src, count) in enumerate((("110", n), ("111", total - n))):
        wf[f"11{2 + k}"] = {"class_type": "MaskToImage", "inputs": {"mask": [src, 0]}}
        wf[f"11{4 + k}"] = {"class_type": "RepeatImageBatch", "inputs": {"image": [f"11{2 + k}", 0], "amount": count}}
    wf["116"] = {"class_type": "ImageBatch", "inputs": {"image1": ["114", 0], "image2": ["115", 0]}}
    wf["117"] = {"class_type": "ImageToMask", "inputs": {"image": ["116", 0], "channel": "red"}}
    passes = [("34", "first" if "56" in wf else "final", 120)] + ([("56", "final", 130)] if "56" in wf else [])
    for sampler, what, i in passes:
        a, b, c, d, e, f, g = (str(i + j) for j in range(7))
        wf[a] = {"class_type": "LoadLatent", "inputs": {"latent": hold[what]}}
        wf[b] = {"class_type": "LatentCut", "inputs": {"samples": [a, 0], "dim": "t", "index": hold["start"], "amount": n}}
        wf[c] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": wf[sampler]["inputs"]["latent_image"]}}
        wf[d] = {"class_type": "LatentCut", "inputs": {"samples": [c, 0], "dim": "t", "index": n, "amount": total - n}}
        wf[e] = {"class_type": "LatentConcat", "inputs": {"samples1": [b, 0], "samples2": [d, 0], "dim": "t"}}
        wf[f] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": [e, 0], "mask": ["117", 0]}}
        wf[g] = {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": [f, 0], "audio_latent": [c, 1]}}
        wf[sampler]["inputs"]["latent_image"] = [g, 0]
    return wf


def _lock(wf, lock, mode):
    """The given vocal locked into the audio latent in front of every sampler (minimax._lock); never for b-roll."""
    if lock and mode != "silence":
        import minimax
        minimax._lock(wf)
    return wf


def workflow(refs, wav, prompt, frames, seed, prefix, w=W, h=H, steps=20, mode="ref", quality=None, sound=False,
             spark=None, native_upscaler=None, sol_vae=None, lock=False, context=None,
             end=None, hold=None, keep=False, forecast=None):
    """forecast: reuse_threshold of ForecastCache (minimax._forecast); None / 0 = every model call is computed.
    hold: locked latent handover instead of context (_hold). keep: also save the latents of this take (_keep).
    end: name of a picture in ComfyUI's input folder that is anchored on the LAST frame (frame_idx -1, both passes).
    context: name of a video in ComfyUI's input folder whose LAST CONTEXT_FRAMES frames are anchored at frame 0
    (MiniMaxH3AddGuide, both passes) - the take continues that shot seamlessly (multi-shot "context" mode).
    refs / wav = names in ComfyUI's input folder (comfy.upload). mode / quality: see the module text.
    With a quality profile w, h and steps are taken from the profile.
    spark: per cent of the attention blocks Spark Attention keeps (as in minimax.py); None / 0 = dense.
    native_upscaler: model file for ComfyUI's own latent-upscaler nodes (minimax.upscaler()); None = plugin's node.
    sol_vae: file name of the Sol-H3 video VAE for the final decode (minimax.decode_vae()); None = standard VAE."""
    if spark and not 1 <= spark <= 100:
        raise ValueError(f"spark {spark!r}: per cent of the attention blocks kept, 1..100 (None or 0 = dense)")
    q = None
    if quality:
        if quality not in QUALITY:
            raise ValueError(f"quality {quality!r}: one of {sorted(QUALITY)}")
        q = QUALITY[quality]
        (w, h), steps = q["first"], q["steps"]
    mode = OLD_MODES.get(mode, mode)
    if mode not in MODES:
        raise ValueError(f"mode {mode!r}: one of {MODES}")
    if not 0 < len(refs) <= 9:
        raise ValueError("1 to 9 reference pictures")
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": comfy_models.file("minimax_h3_prism" if q else "minimax_h3_ref2va"), "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": comfy_models.file("minimax_h3_te"),
                                                     "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file("minimax_h3_video_vae")}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file("minimax_h3_audio_vae")}},
        "12": {"class_type": "LoadAudio", "inputs": {"audio": wav}},
        "20": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {
            "clip": ["3", 0], "vae": ["4", 0], "audio_vae": ["5", 0], "prompt": prompt, "width": w, "height": h,
            "length": align(frames), "ref_image_size": "match"}},
        "31": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler" if q else "res_multistep"}},
        "32": {"class_type": "BasicScheduler", "inputs": {"model": ["1", 0], "scheduler": "simple", "steps": steps,
                                                           "denoise": 1.0}},
        "33": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "34": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["33", 0], "guider": ["30", 0],
               "sampler": ["31", 0], "sigmas": ["32", 0], "latent_image": ["20", 1]}},
        "40": {"class_type": "VAEDecode", "inputs": {"samples": ["34", 0], "vae": ["4", 0]}},
        "60": {"class_type": "SaveImage", "inputs": {"images": ["40", 0], "filename_prefix": prefix}},
    }
    for i, r in enumerate(refs):
        wf[str(100 + i)] = {"class_type": "LoadImage", "inputs": {"image": r}}
        wf["20"]["inputs"][f"ref_images.ref_image_{i}"] = [str(100 + i), 0]
    cond = ["20", 0]
    if mode != "silence":
        wf["20"]["inputs"]["ref_audios.ref_audio_0"] = ["12", 0]
    if mode != "ref":
        wf["21"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {
            "positive": ["20", 0], "audio_vae": ["5", 0], "latent": ["20", 1], "audio": ["12", 0], "frame_idx": 0}}
        cond = ["21", 0]
    if context:
        wf["24"] = {"class_type": "LoadVideo", "inputs": {"file": context}}
        wf["25"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["24", 0]}}
        wf["26"] = {"class_type": "ImageFromBatch", "inputs": {"image": ["25", 0], "batch_index": -CONTEXT_FRAMES,
                                                               "length": CONTEXT_FRAMES}}
        wf["23"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {
            "positive": cond, "vae": ["4", 0], "latent": ["20", 1], "image": ["26", 0], "frame_idx": 0}}
        cond = ["23", 0]
    if end:
        wf["11"] = {"class_type": "LoadImage", "inputs": {"image": end}}
        wf["13"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {
            "positive": cond, "vae": ["4", 0], "latent": ["20", 1], "image": ["11", 0], "frame_idx": -1}}
        cond = ["13", 0]
    wf["30"] = {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": cond}}
    if sol_vae:
        import minimax
        minimax._decode_with(wf, sol_vae)
    if not q:
        if hold:
            _hold(wf, hold, frames)
        if keep:
            _keep(wf, prefix)
        _lock(wf, lock, mode)
        _forecast(_spark(wf, spark), forecast)
        return _sound(wf, "34", prefix) if sound else wf
    if q["beta57"]:                                   # beta schedule with alpha 0.5 / beta 0.7, a stock node
        wf["32"] = {"class_type": "BetaSamplingScheduler", "inputs": {"model": ["1", 0], "steps": steps,
                                                                      "alpha": 0.5, "beta": 0.7}}
    # second pass: conditioning rebuilt at the final size, video latent enlarged by the upscaler model, audio kept
    fw, fh = q["final"]
    wf["50"] = json.loads(json.dumps(wf["20"]))
    wf["50"]["inputs"].update(width=fw, height=fh)
    cond2 = ["50", 0]
    if "21" in wf:
        wf["51"] = json.loads(json.dumps(wf["21"]))
        wf["51"]["inputs"].update(positive=["50", 0], latent=["50", 1])
        cond2 = ["51", 0]
    if "23" in wf:
        wf["58"] = json.loads(json.dumps(wf["23"]))
        wf["58"]["inputs"].update(positive=cond2, latent=["50", 1])
        cond2 = ["58", 0]
    if "13" in wf:
        wf["14"] = json.loads(json.dumps(wf["13"]))
        wf["14"]["inputs"].update(positive=cond2, latent=["50", 1])
        cond2 = ["14", 0]
    import minimax
    minimax._upscale(wf, fw, fh, native_upscaler)
    wf["53"] = {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": cond2}}
    wf["54"] = {"class_type": "BasicScheduler", "inputs": {"model": ["1", 0], "steps": q["steps2"],
                "scheduler": "beta" if q["beta57"] else "simple", "denoise": q["denoise2"]}}
    wf["55"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + 1}}
    wf["56"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["55", 0], "guider": ["53", 0],
                "sampler": ["31", 0], "sigmas": ["54", 0], "latent_image": ["52", 0]}}
    wf["40"]["inputs"]["samples"] = ["56", 0]
    _spark(wf, spark)
    if hold:
        _hold(wf, hold, frames)
    if keep:
        _keep(wf, prefix)
    _lock(wf, lock, mode)
    _forecast(wf, forecast)
    return _sound(wf, "56", prefix) if sound else wf


def _tail(fdir, n, dst):
    """The last CONTEXT_FRAMES frames, lossless (x264 rgb qp 0): the context of a following take without a second
    round of compression."""
    from media import ffmpeg
    if n < CONTEXT_FRAMES:
        return None
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-framerate", str(FPS), "-start_number", str(n - CONTEXT_FRAMES),
                    "-i", str(Path(fdir) / "f.%04d.png"), "-frames:v", str(CONTEXT_FRAMES), "-c:v", "libx264rgb",
                    "-qp", "0", str(dst)], check=True)
    return dst


def held_latents(context, quality, w, h, drop=0):
    """The latent files of the take to continue and the first step to hold -> ({"first", "final": Path}, start).
    Stops with a clear message when they are missing or belong to another size."""
    c = Path(context)
    if drop not in DROPS:
        raise SystemExit(f"--drop {drop}: one of {', '.join(map(str, DROPS))}")
    files = {k: c.with_name(c.stem + LATENTS[k]) for k in (("first", "final") if quality else ("final",))}
    gone = [f.name for f in files.values() if not f.exists()]
    if gone:
        raise SystemExit(f"--handover latent: {c.name} has no {', '.join(gone)} - render it with --keep-latent first")
    m = clips.read_meta(c)
    size = list(QUALITY[quality]["final"]) if quality else [w, h]
    if m.get("quality") != quality or list(m.get("size", [])) != size:
        raise SystemExit(f"--handover latent: {c.name} is {m.get('quality')} {m.get('size')}, this take {quality} {size}"
                         " - a latent cannot be resized")
    start = latent_steps(m["frames"]) - CONTEXT_STEPS - drop // 17 * 5
    if start < 0:
        raise SystemExit(f"--handover latent: {c.name} is too short ({m['frames']} frames)")
    return files, start


def _forecast(wf, threshold):
    """ForecastCache behind Spark (node 85, built by minimax.py); nothing without a threshold."""
    if threshold:
        import minimax
        minimax._forecast(wf, threshold)
    return wf


def _spark(wf, spark):
    """Spark Attention on the model of both passes (node 80, built by minimax.py); nothing without spark."""
    if spark:
        import minimax
        minimax._spark(wf, ["1", 0], spark)
    return wf


def _sound(wf, last, prefix):
    """Also decode the audio half of the sampled latent: the sound the model wrote (node 72), as in minimax.py."""
    wf["70"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": [last, 0]}}
    wf["71"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["70", 1], "vae": ["5", 0]}}
    wf["72"] = {"class_type": "SaveAudio", "inputs": {"audio": ["71", 0], "filename_prefix": prefix}}
    return wf


def estimate(frames, steps=20, quality=None, spark=None):
    """Rough GPU seconds for a take on a 16 GB card. spark: 0.6 of the dense time, the factor measured with a
    start image at 124 frames (minimax.estimate) - not measured with reference pictures."""
    n = align(frames)
    dense = QUALITY[quality]["est"] * n / 124 if quality else 120 * n / FPS * steps / 20
    return round(dense * (0.6 if spark else 1))


def silence(path, seconds):
    """A silent stereo wav of the clip's length (needs the configured ffmpeg)."""
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", f"{seconds}", str(path)], check=True)
    return path


def render(refs, prompt, out, audio=None, mode=None, frames=MIN_FRAMES, seed=31, w=W, h=H, steps=20, meta=None,
           quality=None, sound=True, spark="default", upscaler_choice=None, vae=None, lock="off", context=None,
           end_image=None, handover="guide", drop=0, keep_latent=False, forecast=None):
    """Reference pictures (+ vocals) -> out.mp4 (24 fps, no sound) + out.json.
    forecast: reuse_threshold of ForecastCache (minimax.FORECAST = 0.2); None (default) = off; used only if the
    running ComfyUI has the node (>= 0.50.0). On a chain take it saved 4 % (h3-ref2va.md). out.json: "forecast".
    end_image: a picture the take ends on (h3-context-chain.md, "A fixed end image on a link").
    handover, drop: how --context is handed over (module text). keep_latent: also write <out stem>_first.latent and
    _final.latent, which a following take with handover "latent" needs.
    sound (default): also write the model's own sound as <out stem>_model.flac and, with a vocal, measure it against
    the vocal (out.json "sound_match", minimax.sound_match; "sound_extra" = its sound in the vocal's silences).
    spark: Spark Attention, per cent of the attention blocks kept. "default" = minimax.spark_default() (config
    h3_spark, else 20 with a quality profile); None / 0 = dense. Used only if the running ComfyUI has the node.
    upscaler_choice: auto | native | own (minimax.upscaler(); None = config h3_upscaler, else auto).
    vae: auto | sol | std for the final decode (minimax.decode_vae(); None = config h3_vae, else auto).
    lock: off (default) | on | auto - the vocal lock of minimax.py (module text); auto keeps the unlocked take as
    <out stem>_unlocked.* when it renders the locked one. out.json: "audio_lock", "lock_mode", "lock_reason"."""
    import comfy
    import minimax
    mode = OLD_MODES.get(mode, mode) or ("ref" if audio else "silence")
    if mode != "silence" and not audio:
        raise SystemExit(f"audio mode {mode} needs --audio")
    lmode = "on" if lock is True else "off" if lock in (False, None) else lock
    if lmode not in minimax.LOCKS:
        raise ValueError(f"lock {lock!r}: one of {', '.join(minimax.LOCKS)}")
    frames = align(frames)
    if handover not in HANDOVERS:
        raise ValueError(f"handover {handover!r}: one of {', '.join(HANDOVERS)}")
    if drop and (handover != "latent" or not context):
        raise SystemExit("--drop needs --context and --handover latent")
    held = held_latents(context, quality, w, h, drop) if context and handover == "latent" else None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tag = f"{out.parent.name}_{out.stem}"
    wav = Path(audio) if mode != "silence" else silence(out.with_name(out.stem + "_silence.wav"), frames / FPS)
    comfy.ensure()
    spark = minimax.spark_usable(minimax.spark_default(quality) if spark == "default" else spark)
    forecast = minimax.forecast_usable(forecast)
    native = minimax.upscaler(upscaler_choice) if quality else None
    sol = minimax.decode_vae(vae)
    lmode = "off" if mode == "silence" else minimax.lock_usable(lmode)
    if lmode == "auto" and not sound:
        print("NOTE: --lock auto judges the take by the model's sound - without it the take stays unlocked", flush=True)
        lmode = "off"
    comfy.lock("minimax_h3_ref", "comfy:minimax_h3_prism" if quality else "comfy:minimax_h3_ref2va")
    names = [comfy.upload(r, f"h3ref_{tag}_{i}{Path(r).suffix}") for i, r in enumerate(refs)]
    up = comfy.upload(wav, f"h3ref_{tag}{wav.suffix}")
    end = comfy.upload(end_image, f"h3ref_{tag}_end{Path(end_image).suffix}") if end_image else None
    ctx = hold = None
    if held:
        hold = {k: comfy.upload(f, f"h3ref_{tag}_{k}.latent") for k, f in held[0].items()}
        hold["start"] = held[1]
    elif context:                                       # prefer the lossless tail the previous take left
        c = Path(context)
        tail = c.with_name(c.stem + "_tail.mkv")
        ctx = comfy.upload(tail if tail.exists() else c, f"h3ref_{tag}_context{(tail if tail.exists() else c).suffix}")

    def take(locked):
        t0 = time.time()
        wf = workflow(names, up, prompt, frames, seed, f"animation-studio/minimax_h3_ref/{tag}", w, h, steps, mode,
                      quality, sound, spark, native, sol, lock=locked, context=ctx, end=end, hold=hold, keep=keep_latent,
                      forecast=forecast)
        hist = comfy.run(wf, timeout=6 * 3600)
        fdir = out.with_suffix("")
        n = comfy.fetch_frames(comfy.outputs(hist, "60"), fdir)
        comfy.frames_to_mp4(fdir, out, FPS)
        _tail(fdir, n, out.with_name(out.stem + "_tail.mkv"))
        if keep_latent:
            for node, what in (("93", "first"), ("95", "final")):
                for item in comfy.outputs(hist, node, kind="latents"):
                    comfy.fetch(item, out.with_name(out.stem + LATENTS[what]))
        shutil.rmtree(fdir, ignore_errors=True)
        m = dict(kind="minimax_h3_ref2va", fps=FPS, frames=n, seed=seed, steps=steps, audio_mode=mode, quality=quality,
                 spark=spark, upscaler=("native" if native else "own") if quality else None,
                 vae="sol" if sol else "std", audio_lock=locked, lock_mode=lmode,
                 size=list(QUALITY[quality]["final"]) if quality else [w, h],
                 refs=[str(r) for r in refs], prompt=prompt, context=str(context) if context else None,
                 context_frames=CONTEXT_FRAMES if context else 0, delay_frames=0, seconds=round(time.time() - t0, 1))
        if forecast:
            m["forecast"] = forecast
        if context:
            m.update(handover=handover, context_drop=drop)
        if end_image:
            m["end_image"] = str(end_image)
        if sound:
            items = comfy.outputs(hist, "72", kind="audio")
            if items:
                flac = comfy.fetch(items[0], out.with_name(out.stem + "_model.flac"))
                m["model_sound"] = flac.name
                if mode != "silence":
                    m["sound_match"] = minimax.sound_match(flac, wav)
                    m["sound_extra"] = minimax.sound_extra(flac, wav)
            else:
                print(f"NOTE {out.name}: ComfyUI returned no model sound", flush=True)
        return m

    def left(m):
        sm = m.get("sound_match")
        if not sm or not sm["sung"]:
            return None
        ex = round(sum(b - a for a, b in m["sound_extra"]), 2)
        if sm["r"] < minimax.LOCK_R:
            return f"sound match r {sm['r']} < {minimax.LOCK_R}"
        return f"{ex} s of sound where the vocal is silent" if ex >= minimax.LOCK_EXTRA else None

    m = take(lmode == "on")
    why = left(m) if lmode == "auto" else None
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
              "lips; check the mouth (mouth.py curve)", flush=True)
    elif sm and sm["sung"] and sm["r"] < 0.5:
        print(f"WARNING {out.name}: the model's sound does not match the given vocal (envelope r "
              f"{sm['r']}) - it spoke on its own; lips will not fit", flush=True)
    m.update(meta or {})
    clips.write_meta(out, **m)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", help="prompt text or a text file (six sections, see references/h3-ref2va.md)")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--ref", action="append", required=True, help="reference picture, <Picture N> in this order (1-9)")
    ap.add_argument("--audio", help="vocal slice of the shot (wav); none = silent b-roll")
    ap.add_argument("--audio-mode", choices=MODES + tuple(OLD_MODES))
    ap.add_argument("--quality", choices=sorted(QUALITY), help="two-pass profile (PRISM build + latent upscaler)")
    ap.add_argument("--frames", type=int, default=MIN_FRAMES)
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--no-sound", dest="sound", action="store_false",
                    help="do not save the model's own sound (<out>_model.flac) and its match with the vocal")
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--width", type=int, default=W)
    ap.add_argument("--height", type=int, default=H)
    ap.add_argument("--song-start", type=float, default=0.0)
    ap.add_argument("--spark", type=float, metavar="PCT",
                    help="Spark Attention, per cent of the attention blocks kept (default: config h3_spark, else 20 "
                         "with --quality and dense without; lower = faster, further from the dense take)")
    ap.add_argument("--no-spark", action="store_true", help="dense attention (the build before Spark)")
    ap.add_argument("--forecast", type=float, nargs="?", const=0.2, metavar="THRESHOLD",
                    help="ForecastCache (ComfyUI >= 0.50.0), off by default - model calls whose predicted change "
                         "stays below the threshold are forecast (bare --forecast = 0.2)")
    ap.add_argument("--vae", choices=("auto", "sol", "std"),
                    help="VAE that decodes the take - auto (default; config h3_vae) = Sol-H3 if ComfyUI has the "
                         "file (faster decode), else the standard one")
    ap.add_argument("--upscaler", choices=("auto", "native", "own"),
                    help="with --quality: latent upscaler between the passes - auto (default; config h3_upscaler) "
                         "= ComfyUI's own nodes if the server has them, else the plugin's node")
    ap.add_argument("--lock", choices=("auto", "on", "off"), default="off",
                    help="vocal lock (default off): on = the vocal is written into the audio latent and only the "
                         "picture is sampled; auto = render unlocked and lock only a take whose sound leaves the vocal")
    ap.add_argument("--context", metavar="PREV.mp4",
                    help="continue this earlier take seamlessly: its last 22 frames (~0.9 s) are anchored at frame 0 "
                         "of this one; cut them off when joining (multi-shot 'context' mode, h3-ref2va.md)")
    ap.add_argument("--handover", choices=HANDOVERS, default="guide",
                    help="with --context: guide (default) = the frames as pictures, redrawn by the model; latent = the "
                         "previous take's own latent, locked (needs --keep-latent on that take)")
    ap.add_argument("--drop", type=int, choices=DROPS, default=0,
                    help="with --handover latent: leave out the previous take's last 17 frames; cut them off it when "
                         "joining, and start the vocal slice 39 instead of 22 frames before its end")
    ap.add_argument("--keep-latent", action="store_true",
                    help="also save the take's latents (<out>_first.latent, _final.latent) for --handover latent")
    ap.add_argument("--end-image", metavar="PNG",
                    help="picture the take ends on, anchored on its last frame; give the same picture as a --ref too "
                         "(measured with --context, h3-context-chain.md)")
    ap.add_argument("--dry-run", action="store_true", help="print the workflow summary only")
    a = ap.parse_args()
    p = Path(a.prompt)
    prompt = p.read_text(encoding="utf-8") if len(a.prompt) < 260 and p.is_file() else a.prompt
    mode = OLD_MODES.get(a.audio_mode, a.audio_mode) or ("ref" if a.audio else "silence")
    if a.end_image and not Path(a.end_image).is_file():
        raise SystemExit(f"--end-image not found: {a.end_image}")
    if a.no_spark and a.spark:
        raise SystemExit("--spark and --no-spark exclude each other")
    import minimax
    spark = None if a.no_spark else a.spark if a.spark is not None else minimax.spark_default(a.quality)
    if a.dry_run:
        wf = workflow([Path(r).name for r in a.ref], Path(a.audio).name if a.audio else "silence.wav", prompt,
                      a.frames, a.seed, "dry", a.width, a.height, a.steps, mode, a.quality, a.sound, spark,
                      lock=a.lock == "on", context="prev.mp4" if a.context and a.handover == "guide" else None,
                      hold={"first": "first.latent", "final": "final.latent", "start": 0}
                      if a.context and a.handover == "latent" else None, keep=a.keep_latent,
                      end=Path(a.end_image).name if a.end_image else None, forecast=a.forecast)
        size = QUALITY[a.quality]["final"] if a.quality else (a.width, a.height)
        print(json.dumps({"frames": align(a.frames), "seconds": round(align(a.frames) / FPS, 2), "audio_mode": mode,
                          "quality": a.quality, "spark": spark, "forecast": a.forecast, "lock": a.lock, "size": f"{size[0]}x{size[1]}",
                          "nodes": {k: v["class_type"] for k, v in wf.items()},
                          "estimate_s": estimate(a.frames, a.steps, a.quality, spark)}, indent=1))
        return
    print("->", render(a.ref, prompt, a.out, a.audio, mode, a.frames, a.seed, a.width, a.height, a.steps,
                       meta={"song_start": a.song_start}, quality=a.quality, sound=a.sound, spark=spark,
                       upscaler_choice=a.upscaler, vae=a.vae, lock=a.lock, context=a.context, end_image=a.end_image,
                       handover=a.handover, drop=a.drop, keep_latent=a.keep_latent, forecast=a.forecast))


if __name__ == "__main__":
    main()
