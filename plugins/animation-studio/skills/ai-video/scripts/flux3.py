# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""TEST MODEL - stills, start images and picture edits with FLUX 3 Image Klein (distilled, int8, 16 steps): text only,
or with reference images in the same call as qwen21.py / qwen_edit.py, to compare the models on a shot.

LICENCE: FLUX 3 Image Klein is under the FLUX Kommunity License v1.0 - non-commercial use, plus commercial use of the
pictures for users under USD 5M revenue (model card; read the licence text before a film is published or sold). The
Hugging Face repo black-forest-labs/flux-3-image-klein-comfy is gated: accept the licence there before the download.
Every run prints this note.

Model files: diffusion_models/flux3-image-klein-int8-convrot.safetensors, text_encoders/qwen3vl_4b_int8_convrot.safetensors,
vae/flux2-vae.safetensors (11 GB together) - names from assets/models.json; override: config comfy_models.
Usage:
  uv run flux3.py "prompt" -o still.png [--seed 1] [--width 1280 --height 720] [--variants 3]
  uv run flux3.py --ref sheet.png [--ref closeup.png] "prompt" -o start.png
From Python: edit([ref1, ref2], prompt, "start.png", seed=1)      ([] = text only)
In the prompt the references are "image 1", "image 2" as for the Qwen models; the script writes the model's own
<ref_image_0>, <ref_image_1> for them. With references the references are scaled to about 1 megapixel.
What a first comparison showed (four picture pairs against Qwen-Image 2.1, references/models.md): brighter, more
saturated and more set detail; a face from a sheet held by eye; slips in anatomy (a raven with hands), "laughs" came
out as a smile and a three-quarter view frontal. ~10 s text only, ~27 s with references, load included. NOT tested:
two or three people, edits of a finished picture, lettering, back views, the base model (50 steps), BFL's prompt
upsampler - the script uses neither of the last two.
The model works in multiples of 16: other sizes are rendered a little larger and cropped around the centre.
"""
import argparse
import re
import sys
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import comfy  # noqa: E402
import comfy_models  # noqa: E402

UNET, TE, VAE = "flux3_klein", "flux3_te", "flux2_vae"   # roles in assets/models.json
STEPS = 16
MAX_REFS = 3      # more is untested
LICENCE = ("[flux3] TEST MODEL under the FLUX Kommunity License: non-commercial, commercial use of the pictures only "
           "under USD 5M revenue - read the licence before a film is published or sold")
_uploaded = {}
_told = []


def ref_tags(prompt):
    """'image 1' / 'image 2' (as the Qwen builders count) -> <ref_image_0> / <ref_image_1>."""
    return re.sub(r"\bimage (\d+)\b", lambda m: f"<ref_image_{int(m.group(1)) - 1}>", prompt)


def workflow(refs, prompt, w, h, seed, steps=STEPS):
    """refs = names in ComfyUI's input folder (comfy.upload), [] = text only. After ComfyUI's templates
    image_flux3_klein_distilled_t2i.json and image_flux3_klein_distilled_image_edit.json (without the prompt upsampler)."""
    W, H = -(-w // 16) * 16, -(-h // 16) * 16
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": comfy_models.file(UNET), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": comfy_models.file(TE), "type": "flux3", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": comfy_models.file(VAE)}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ref_tags(prompt) if refs else prompt}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}},
    }
    if refs:
        ref = {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "resolution": "resize",
               "resolution.megapixels": 1.0}
        for i, r in enumerate(refs):
            wf[str(10 + i)] = {"class_type": "LoadImage", "inputs": {"image": r}}
            ref[f"images.image{i}"] = [str(10 + i), 0]
        wf["5"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}}
        wf["17"] = {"class_type": "ReferenceMultiLatent", "inputs": ref}
        pos, neg = ["17", 0], ["17", 1]
    else:
        wf["5"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": ""}}
        pos, neg = ["4", 0], ["5", 0]
    wf["7"] = {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": pos, "negative": neg,
                                                    "latent_image": ["6", 0], "seed": seed, "steps": steps, "cfg": 1.0,
                                                    "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    wf["30"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}}
    wf["31"] = {"class_type": "ImageCrop", "inputs": {"image": ["30", 0], "width": w, "height": h,
                                                      "x": (W - w) // 2, "y": (H - h) // 2}}
    wf["32"] = {"class_type": "SaveImage", "inputs": {"images": ["31", 0], "filename_prefix": "animation-studio/flux3"}}
    return wf


def edit(refs, prompt, out, w=1280, h=720, seed=1, steps=STEPS, timeout=1800):
    """Local reference images ([] = none) -> one picture (PNG). Returns seconds taken."""
    refs = list(refs or [])
    if len(refs) > MAX_REFS:
        raise ValueError(f"flux3: {len(refs)} references - more than {MAX_REFS} is untested; use one sheet per person")
    if not _told:
        _told.append(1)
        print(LICENCE, file=sys.stderr, flush=True)
    comfy.ensure()
    comfy.lock("flux3", "comfy:flux3")
    names = [_uploaded.setdefault(str(Path(r).resolve()), comfy.upload(r)) for r in refs]
    t0 = time.time()
    h_ = comfy.run(workflow(names, prompt, w, h, seed, steps), timeout=timeout)
    imgs = comfy.outputs(h_)
    if not imgs:
        raise RuntimeError("ComfyUI returned no image")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    comfy.fetch(imgs[0], out)
    return time.time() - t0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt")
    ap.add_argument("--ref", action="append", default=[], help=f"reference image (0-{MAX_REFS}, order matters)")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--steps", type=int, default=STEPS, help="4-16 (distilled model)")
    ap.add_argument("--variants", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    for k in range(a.variants):
        dst = out if a.variants == 1 else out.with_name(f"{out.stem}_v{k + 1}{out.suffix}")
        dt = edit(a.ref, a.prompt, dst, a.width, a.height, a.seed + k, a.steps)
        print(f"-> {dst} ({dt:.1f} s, seed {a.seed + k})")


if __name__ == "__main__":
    main()
