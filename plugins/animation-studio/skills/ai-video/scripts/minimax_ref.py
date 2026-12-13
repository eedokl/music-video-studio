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
  lock     the vocal is also anchored at frame 0 (MiniMaxH3AddGuide, never denoised) - the "audio lock". Measured
           equal to `ref` on one line; kept because the model's own sound then IS the given vocal.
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

Every take also saves the sound the model wrote (<out>_model.flac - what its mouths follow) and, with a vocal, how
far that is the given vocal (out.json "sound_match", as in minimax.py: envelope r ~0.9 = spoke/sang the given vocal,
~0.2 = on its own). --no-sound leaves both out.

Usage:
  uv run minimax_ref.py prompt.txt -o clip.mp4 --ref look1.png --ref look2.png [--audio vocals.wav]
         [--quality dev|prod|prod-h|prem] [--audio-mode ref|lock|silence] [--frames 124] [--seed 31]
         [--steps 20] [--width 1024 --height 576] [--song-start 12.3] [--dry-run]
From Python: minimax_ref.render(refs, prompt, out, audio=None, mode=None, quality="dev", ...)
"""
import argparse
import json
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
MODES = ("ref", "lock", "silence")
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


def workflow(refs, wav, prompt, frames, seed, prefix, w=W, h=H, steps=20, mode="ref", quality=None, sound=False):
    """refs / wav = names in ComfyUI's input folder (comfy.upload). mode / quality: see the module text.
    With a quality profile w, h and steps are taken from the profile."""
    q = None
    if quality:
        if quality not in QUALITY:
            raise ValueError(f"quality {quality!r}: one of {sorted(QUALITY)}")
        q = QUALITY[quality]
        (w, h), steps = q["first"], q["steps"]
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
    wf["30"] = {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": cond}}
    if not q:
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
    wf["52"] = {"class_type": "H3LatentUpscaleOwn", "inputs": {
        "latent": ["34", 1], "width": fw, "height": fh, "model_name": comfy_models.file("h3_latent_upscaler")}}
    wf["53"] = {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": cond2}}
    wf["54"] = {"class_type": "BasicScheduler", "inputs": {"model": ["1", 0], "steps": q["steps2"],
                "scheduler": "beta" if q["beta57"] else "simple", "denoise": q["denoise2"]}}
    wf["55"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + 1}}
    wf["56"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["55", 0], "guider": ["53", 0],
                "sampler": ["31", 0], "sigmas": ["54", 0], "latent_image": ["52", 0]}}
    wf["40"]["inputs"]["samples"] = ["56", 0]
    return _sound(wf, "56", prefix) if sound else wf


def _sound(wf, last, prefix):
    """Also decode the audio half of the sampled latent: the sound the model wrote (node 72), as in minimax.py."""
    wf["70"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": [last, 0]}}
    wf["71"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["70", 1], "vae": ["5", 0]}}
    wf["72"] = {"class_type": "SaveAudio", "inputs": {"audio": ["71", 0], "filename_prefix": prefix}}
    return wf


def estimate(frames, steps=20, quality=None):
    """Rough GPU seconds for a take on a 16 GB card."""
    n = align(frames)
    return round(QUALITY[quality]["est"] * n / 124) if quality else round(120 * n / FPS * steps / 20)


def silence(path, seconds):
    """A silent stereo wav of the clip's length (needs the configured ffmpeg)."""
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", f"{seconds}", str(path)], check=True)
    return path


def render(refs, prompt, out, audio=None, mode=None, frames=MIN_FRAMES, seed=31, w=W, h=H, steps=20, meta=None,
           quality=None, sound=True):
    """Reference pictures (+ vocals) -> out.mp4 (24 fps, no sound) + out.json.
    sound (default): also write the model's own sound as <out stem>_model.flac and, with a vocal, measure it against
    the vocal (out.json "sound_match", minimax.sound_match)."""
    import comfy
    mode = mode or ("ref" if audio else "silence")
    if mode != "silence" and not audio:
        raise SystemExit(f"audio mode {mode} needs --audio")
    frames = align(frames)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tag = f"{out.parent.name}_{out.stem}"
    wav = Path(audio) if mode != "silence" else silence(out.with_name(out.stem + "_silence.wav"), frames / FPS)
    comfy.ensure()
    comfy.lock("minimax_h3_ref", "comfy:minimax_h3_prism" if quality else "comfy:minimax_h3_ref2va")
    t0 = time.time()
    names = [comfy.upload(r, f"h3ref_{tag}_{i}{Path(r).suffix}") for i, r in enumerate(refs)]
    wf = workflow(names, comfy.upload(wav, f"h3ref_{tag}{wav.suffix}"), prompt, frames, seed,
                  f"animation-studio/minimax_h3_ref/{tag}", w, h, steps, mode, quality, sound)
    hist = comfy.run(wf, timeout=6 * 3600)
    fdir = out.with_suffix("")
    n = comfy.fetch_frames(comfy.outputs(hist, "60"), fdir)
    comfy.frames_to_mp4(fdir, out, FPS)
    shutil.rmtree(fdir, ignore_errors=True)
    m = dict(kind="minimax_h3_ref2va", fps=FPS, frames=n, seed=seed, steps=steps, audio_mode=mode, quality=quality,
             size=list(QUALITY[quality]["final"]) if quality else [w, h],
             refs=[str(r) for r in refs], prompt=prompt, delay_frames=0, seconds=round(time.time() - t0, 1))
    if sound:
        items = comfy.outputs(hist, "72", kind="audio")
        if items:
            flac = comfy.fetch(items[0], out.with_name(out.stem + "_model.flac"))
            m["model_sound"] = flac.name
            if mode != "silence":
                import minimax
                m["sound_match"] = sm = minimax.sound_match(flac, wav)
                if sm["sung"] and sm["r"] < 0.5:
                    print(f"WARNING {out.name}: the model's sound does not match the given vocal (envelope r "
                          f"{sm['r']}) - it spoke on its own; lips will not fit", flush=True)
        else:
            print(f"NOTE {out.name}: ComfyUI returned no model sound", flush=True)
    m.update(meta or {})
    clips.write_meta(out, **m)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", help="prompt text or a text file (six sections, see references/h3-ref2va.md)")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--ref", action="append", required=True, help="reference picture, <Picture N> in this order (1-9)")
    ap.add_argument("--audio", help="vocal slice of the shot (wav); none = silent b-roll")
    ap.add_argument("--audio-mode", choices=MODES)
    ap.add_argument("--quality", choices=sorted(QUALITY), help="two-pass profile (PRISM build + latent upscaler)")
    ap.add_argument("--frames", type=int, default=MIN_FRAMES)
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--no-sound", dest="sound", action="store_false",
                    help="do not save the model's own sound (<out>_model.flac) and its match with the vocal")
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--width", type=int, default=W)
    ap.add_argument("--height", type=int, default=H)
    ap.add_argument("--song-start", type=float, default=0.0)
    ap.add_argument("--dry-run", action="store_true", help="print the workflow summary only")
    a = ap.parse_args()
    p = Path(a.prompt)
    prompt = p.read_text(encoding="utf-8") if len(a.prompt) < 260 and p.is_file() else a.prompt
    mode = a.audio_mode or ("ref" if a.audio else "silence")
    if a.dry_run:
        wf = workflow([Path(r).name for r in a.ref], Path(a.audio).name if a.audio else "silence.wav", prompt,
                      a.frames, a.seed, "dry", a.width, a.height, a.steps, mode, a.quality, a.sound)
        size = QUALITY[a.quality]["final"] if a.quality else (a.width, a.height)
        print(json.dumps({"frames": align(a.frames), "seconds": round(align(a.frames) / FPS, 2), "audio_mode": mode,
                          "quality": a.quality, "size": f"{size[0]}x{size[1]}",
                          "nodes": {k: v["class_type"] for k, v in wf.items()},
                          "estimate_s": estimate(a.frames, a.steps, a.quality)}, indent=1))
        return
    print("->", render(a.ref, prompt, a.out, a.audio, mode, a.frames, a.seed, a.width, a.height, a.steps,
                       meta={"song_start": a.song_start}, quality=a.quality, sound=a.sound))


if __name__ == "__main__":
    main()
