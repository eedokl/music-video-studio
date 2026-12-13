# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Upscale a finished clip with SeedVR2 3B in the local ComfyUI (one-step diffusion upscaler, Apache 2.0): 480p AI
takes -> 960p, which the cut scales to 1080p. Local and free, but slow; it INVENTS detail.

  uv run seedvr.py in.mp4 out.mp4 [--mult 2.0] [--color lab|wavelet|adain|none] [--chunk] [--seed N]

Needs ComfyUI with the core SeedVR2 nodes (comfy_extras.nodes_seedvr; no custom node pack) and two files from
huggingface.co/Comfy-Org/SeedVR2: diffusion_models/seedvr2_3b_fp16.safetensors (6.8 GB) and
vae/seedvr2_ema_vae_fp16.safetensors (0.5 GB) - roles seedvr2_3b / seedvr2_vae in assets/models.json.
The wiring is ComfyUI's template "Video Upscale: SeedVR2 3B" without its subgraph and switches.

Measured (RTX 5060 Ti 16 GB, a 4 s Seedance draft 854x480, 97 frames -> 1708x960): 365-510 s with --color lab, 370 s with
none; the whole clip in one piece, no --chunk needed (--chunk = SeedVR2TemporalChunk/Merge for longer clips; untested).
- --color none came out visibly orange: keep "lab" (the result is matched to the resized original).
- Against the hosted Higgsfield upscale: far more drawing in hair, fabric, metal and backgrounds - and a harder, older
  skin. It turned soft freckles into many dark dots and gave a clean-shaven man stubble. Good for wide shots and
  shots without a near face; show the user a face before a whole film is upscaled with it.
- The sound is not carried into the file: the cut takes it from the original take. The model's own sound is kept
  next to the result as <name>_model.flac. Frame count and fps stay (checked here).
Takes the shared GPU lock ("seedvr2_3b"); the files it puts into ComfyUI's input/output are removed again.
"""
import argparse
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import comfy  # noqa: E402
import comfy_models  # noqa: E402

COLORS = ("lab", "wavelet", "adain", "none")


def workflow(name, mult=2.0, color="lab", chunk=False, seed=1, prefix="video/seedvr2"):
    vae = ["5", 0]
    lat = ["6", 0]
    wf = {
        "1": {"class_type": "LoadVideo", "inputs": {"file": name}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["2", 0], "resize_type": "scale by multiplier",
                                                              "resize_type.multiplier": float(mult),
                                                              "scale_method": "lanczos"}},
        "4": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["3", 0]}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file("seedvr2_vae")}},
        "6": {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["4", 0], "vae": vae, "tile_size": 512, "overlap": 128,
                                                         "temporal_size": 64, "temporal_overlap": 8}},
        "7": {"class_type": "UNETLoader", "inputs": {"unet_name": comfy_models.file("seedvr2_3b"),
                                                     "weight_dtype": "default"}},
    }
    if chunk:
        wf["12"] = {"class_type": "SeedVR2TemporalChunk", "inputs": {"latent": ["6", 0], "temporal_overlap": 2,
                                                                     "chunking_mode": "auto"}}
        lat = ["12", 0]
    wf["8"] = {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["7", 0], "vae_conditioning": lat}}
    wf["9"] = {"class_type": "KSampler", "inputs": {"model": ["7", 0], "positive": ["8", 0], "negative": ["8", 1],
                                                    "latent_image": lat, "seed": int(seed), "steps": 1, "cfg": 1.0,
                                                    "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    out = ["9", 0]
    if chunk:
        wf["13"] = {"class_type": "SeedVR2TemporalMerge", "inputs": {"latents": ["9", 0], "temporal_overlap": ["12", 1]}}
        out = ["13", 0]
    wf["10"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": out, "vae": vae, "tile_size": 512, "overlap": 128,
                                                           "temporal_size": 64, "temporal_overlap": 8}}
    wf["11"] = {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["10", 0], "original_resized_images": ["3", 0],
                                                                  "color_correction_method": color}}
    wf["14"] = {"class_type": "CreateVideo", "inputs": {"images": ["11", 0], "fps": ["2", 2]}}
    wf["15"] = {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": prefix, "format": "auto",
                                                      "codec": "auto"}}
    return wf


def result_video(history):
    """The saved video of a finished run - not the preview of the loaded input, which ComfyUI lists as well."""
    for o in history.get("outputs", {}).values():
        for items in o.values():
            for i in items if isinstance(items, list) else []:
                if (isinstance(i, dict) and i.get("type") == "output"
                        and str(i.get("filename", "")).lower().endswith((".mp4", ".webm", ".mkv"))):
                    return i
    return None


def upscale(src, dst, mult=2.0, color="lab", chunk=False, seed=1, timeout=3 * 3600):
    """-> seconds the run took. Raises SystemExit when ComfyUI returns no video or the frame count changed."""
    import media
    src, dst = Path(src), Path(dst)
    comfy.ensure()
    comfy.lock("seedvr2-upscale", "seedvr2_3b")
    try:
        name = comfy.upload(src, f"seedvr2_in_{src.stem}{src.suffix}")
        t0 = time.time()
        h = comfy.run(workflow(name, mult, color, chunk, seed, "video/seedvr2_" + src.stem), timeout=timeout)
        item = result_video(h)
        if item is None:
            raise SystemExit("seedvr.py: ComfyUI returned no video for " + src.name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        comfy.fetch(item, dst)
        media.keep_model_sound(src, dst)                 # the model's sound of the take, as <dst stem>_model.flac
        took = time.time() - t0
    finally:
        comfy.clean_produced()
        comfy.unlock()
    a, b = round(media.duration(src) * media.video_fps(src)), round(media.duration(dst) * media.video_fps(dst))
    if abs(a - b) > 1:
        raise SystemExit(f"seedvr.py: {dst.name} has about {b} frames, the source {a} - do not cut it frame by frame")
    return took


def main():
    p = argparse.ArgumentParser(description="Upscale a clip with SeedVR2 3B in the local ComfyUI.")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--mult", type=float, default=2.0, help="size factor (2.0: 854x480 -> 1708x960)")
    p.add_argument("--color", choices=COLORS, default="lab", help="colour matching to the original (none shifts colours)")
    p.add_argument("--chunk", action="store_true", help="work in temporal chunks (longer clips)")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    took = upscale(a.src, a.dst, a.mult, a.color, a.chunk, a.seed)
    print(f"-> {a.dst}  ({took:.0f} s)")


if __name__ == "__main__":
    main()
