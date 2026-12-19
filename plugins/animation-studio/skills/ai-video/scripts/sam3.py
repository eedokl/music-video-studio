# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Masks by name with SAM 3.1, locally in ComfyUI (core nodes of ComfyUI >= 0.49, templates utility_image_segment_sam3
/ utility_video_segment_sam3): say WHAT to cut out ("woman", "man, mug") and get one mask per thing in a picture, or
the thing followed through every frame of a take. Where near_masks.py answers "what is near" or "the foreground", this
answers "this figure and not the other one".

LICENCE: the weights carry Meta's "SAM License" (model page Comfy-Org/sam3.1). Read it before masks made with it go
into a film that is published or sold. Every run prints this note.

Model file (folder checkpoints, 1.7 GB): sam3.1_multiplex_fp16.safetensors - name from assets/models.json; override:
config comfy_models.
Usage:
  uv run sam3.py image <picture> "woman, man, mug" -o out/T20 [--threshold 0.5] [--union]
  uv run sam3.py video <take.mp4> "woman" --out masks/T20 [--max-objects 1] [--objects 0,2] [--from s --to s]
                 [--width 960] [--alpha] [--threshold 0.5] [--every 1]
  text         short nouns, several things with a comma, a count as "woman:1" - at most 32 tokens in all
  image        -> <out>_mask_00.png ... (white = the thing; one file per thing found, best order of the model),
                  <out>.json (boxes and scores per mask) and <out>_check.jpg (the things tinted on the picture).
                  --union = one mask of everything found
  video        -> <folder>/0001.png ... one mask per frame (all tracked things together; --objects picks some by their
                  number), <folder>.json and <folder>_check.jpg (six frames with the mask tinted - LOOK at it).
                  --max-objects   how many things are tracked at most (1 = the best match only)
                  --from / --to   only this stretch (seconds); mask 0001 is then its first frame
                  --width W       track on a smaller copy (long or large takes: the frames lie in memory); the masks
                                  come back in the take's own size
                  --every N       look for new things only every N frames (faster on long takes)
                  --alpha         write white pictures with alpha = the thing - the format of near_masks.py, so the
                                  folder can serve as <work>/masks/<take> for the code cut and for overlays "behind"
  --replace    write over existing masks (default: stop)
From Python: image(picture, text, "out/T20")  /  video(take, text, "masks/T20", max_objects=1)
Measured on a 16 GB card (2026-12-19): a 1344x752 still in 30 s with loading; 192 frames of a take in 60 s.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import comfy  # noqa: E402
import comfy_models  # noqa: E402

ROLE = "sam3"                                                    # role in assets/models.json
LICENCE = ('[sam3] SAM 3.1 weights: Meta\'s "SAM License" - read it before masks made with it go into a film that is '
           'published or sold')
TINTS = ((255, 60, 60), (60, 140, 255), (70, 210, 90), (255, 190, 40), (200, 90, 255), (40, 220, 220))
_told = []


def image_workflow(name, text, threshold=0.5, union=False, prefix="animation-studio/sam3"):
    """Picture + text -> masks (node 6) and the boxes with their scores as text (node 7)."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLE)}},
        "2": {"class_type": "LoadImage", "inputs": {"image": name}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": text}},
        "4": {"class_type": "SAM3_Detect", "inputs": {
            "model": ["1", 0], "image": ["2", 0], "conditioning": ["3", 0], "threshold": threshold,
            "refine_iterations": 2, "individual_masks": not union}},
        "5": {"class_type": "MaskToImage", "inputs": {"mask": ["4", 0]}},
        "6": {"class_type": "SaveImage", "inputs": {"images": ["5", 0], "filename_prefix": prefix}},
        "7": {"class_type": "PreviewAny", "inputs": {"source": ["4", 1]}},
    }


def video_workflow(name, text, threshold=0.5, max_objects=4, objects="", every=1, prefix="animation-studio/sam3"):
    """Take + text -> one mask per frame (node 8): the things are found by the text and followed through the take."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": comfy_models.file(ROLE)}},
        "2": {"class_type": "LoadVideo", "inputs": {"file": name}},
        "3": {"class_type": "GetVideoComponents", "inputs": {"video": ["2", 0]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": text}},
        "5": {"class_type": "SAM3_VideoTrack", "inputs": {
            "images": ["3", 0], "model": ["1", 0], "conditioning": ["4", 0], "detection_threshold": threshold,
            "max_objects": max_objects, "detect_interval": every}},
        "6": {"class_type": "SAM3_TrackToMask", "inputs": {"track_data": ["5", 0], "object_indices": objects}},
        "7": {"class_type": "MaskToImage", "inputs": {"mask": ["6", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}},
    }


def _tell():
    if not _told:
        _told.append(1)
        print(LICENCE, file=sys.stderr, flush=True)


def _boxes(h, node=7):
    """The detector's boxes with scores: [{"x", "y", "width", "height", "score"}, ...] (empty when nothing came)."""
    try:
        data = json.loads("".join(map(str, comfy.outputs(h, node, "text"))))
    except ValueError:
        return []
    while isinstance(data, list) and data and isinstance(data[0], list):
        data = data[0]
    return [b for b in data if isinstance(b, dict)] if isinstance(data, list) else []


def _tinted(picture, masks, width=None):
    """The picture with every mask laid on it in its own colour (half see-through)."""
    import numpy as np
    from PIL import Image
    img = picture.convert("RGB")
    a = np.asarray(img, np.float32)
    for k, m in enumerate(masks):
        on = np.asarray(m.convert("L").resize(img.size, Image.BILINEAR), np.float32)[..., None] / 255
        a = a * (1 - 0.5 * on) + np.array(TINTS[k % len(TINTS)], np.float32) * 0.5 * on
    out = Image.fromarray(a.astype(np.uint8))
    return out.resize((width, round(width * out.height / out.width)), Image.BILINEAR) if width else out


def image(picture, text, out, threshold=0.5, union=False, replace=False, timeout=1800):
    """Picture + text -> <out>_mask_NN.png, <out>.json, <out>_check.jpg. Returns the json's content."""
    from PIL import Image
    picture, out = Path(picture), Path(out)
    old = sorted(out.parent.glob(out.name + "_mask_*.png"))
    if old and not replace:
        raise SystemExit(f"sam3: {old[0]} exists - choose another name or --replace")
    _tell()
    comfy.ensure()
    comfy.lock("sam3", "comfy:sam3")
    try:
        name = comfy.upload(picture, f"sam3_in_{picture.name}")
        t0 = time.time()
        h = comfy.run(image_workflow(name, text, threshold, union, "animation-studio/sam3_" + out.name), timeout=timeout)
        took = time.time() - t0
        items = comfy.outputs(h, 6)
        out.parent.mkdir(parents=True, exist_ok=True)
        for f in old:
            f.unlink()
        files = [comfy.fetch(im, out.with_name(f"{out.name}_mask_{k:02d}.png")) for k, im in enumerate(items)]
    finally:
        comfy.clean_produced()
        comfy.unlock()
    masks = [Image.open(f) for f in files]
    found = [f for f, m in zip(files, masks) if m.convert("L").getextrema()[1] > 0]
    boxes = _boxes(h)
    info = {"model": "SAM 3.1", "picture": str(picture), "text": text, "threshold": threshold, "union": union,
            "masks": [{"file": f.name, **(boxes[k] if not union and k < len(boxes) else {})}
                      for k, f in enumerate(files) if f in found],
            "seconds_to_make": round(took, 1)}
    for f in files:                                      # nothing found: the node returns one empty mask - not kept
        if f not in found:
            f.unlink()
    if found:
        _tinted(Image.open(picture), [m for f, m in zip(files, masks) if f in found], 1280).save(
            out.with_name(out.name + "_check.jpg"), quality=90)
    out.with_name(out.name + ".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def _prepared(src, tmp, t_from=None, t_to=None, width=None):
    """The stretch / the smaller copy that is tracked (the take itself when neither is asked for)."""
    from media import ffmpeg
    if t_from is None and t_to is None and not width:
        return src
    dst = tmp / f"sam3_{src.stem}.mp4"
    cut = (["-ss", f"{t_from:.4f}"] if t_from else []) + (["-to", f"{t_to:.4f}"] if t_to is not None else [])
    vf = ["-vf", f"scale={width}:-2"] if width else []
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(src), *cut, *vf, "-an", "-c:v", "libx264", "-crf", "12",
                    "-pix_fmt", "yuv420p", str(dst)], check=True)
    return dst


def _frames(src, tmp, numbers):
    """Single frames of a video (0-based numbers) as PIL pictures, in order."""
    from PIL import Image
    from media import ffmpeg
    sel = "+".join(f"eq(n\\,{n})" for n in numbers)
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(src), "-vf", f"select='{sel}'", "-fps_mode", "passthrough",
                    str(tmp / "check_%02d.png")], check=True)
    return [Image.open(f).convert("RGB") for f in sorted(tmp.glob("check_*.png"))]


def video(take, text, folder, threshold=0.5, max_objects=4, objects="", every=1, t_from=None, t_to=None, width=None,
          alpha=False, replace=False, timeout=3 * 3600):
    """Take + text -> <folder>/0001.png ..., <folder>.json, <folder>_check.jpg. Returns the json's content."""
    import numpy as np
    from PIL import Image
    take, folder = Path(take), Path(folder)
    if folder.exists() and any(folder.iterdir()) and not replace:
        raise SystemExit(f"sam3: {folder} has files - choose another folder or --replace")
    _tell()
    tmp = Path(tempfile.mkdtemp(prefix="sam3_"))
    try:
        src = _prepared(take, tmp, t_from, t_to, width)
        comfy.ensure()
        comfy.lock("sam3", "comfy:sam3")
        try:
            name = comfy.upload(src, f"sam3_in_{take.stem}.mp4")
            t0 = time.time()
            h = comfy.run(video_workflow(name, text, threshold, max_objects, objects, every,
                                         "animation-studio/sam3_" + folder.name), timeout=timeout)
            took = time.time() - t0
            items = comfy.outputs(h, 8)
            if not items:
                raise RuntimeError("ComfyUI returned no masks")
            raw = tmp / "raw"
            comfy.fetch_frames(items, raw)
        finally:
            comfy.clean_produced()
            comfy.unlock()
        files = sorted(raw.glob("*.png"))
        n = len(files)
        picks = sorted({min(n - 1, int(n * (k + 0.5) / 6)) for k in range(6)})
        shots = _frames(take if src == take else src, tmp, picks)
        size = None
        if width:                                         # masks back in the take's own size
            first = _frames(take, tmp, [0])
            size = first[0].size if first else None
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        share = []
        for k, f in enumerate(files):
            m = Image.open(f).convert("L")
            if size and m.size != size:
                m = m.resize(size, Image.BILINEAR)
            share.append(float(np.asarray(m, np.float32).mean() / 255))
            if alpha:
                pic = Image.new("RGBA", m.size, (255, 255, 255, 0))
                pic.putalpha(m)
                m = pic
            m.save(folder / f"{k + 1:04d}.png")
        tiles = [_tinted(shot, [Image.open(files[p])], 640) for shot, p in zip(shots, picks)]
        if tiles:
            w, hh = tiles[0].size
            sheet = Image.new("RGB", (w * 3, hh * ((len(tiles) + 2) // 3)))
            for k, t in enumerate(tiles):
                sheet.paste(t, (w * (k % 3), hh * (k // 3)))
            sheet.save(folder.with_name(folder.name + "_check.jpg"), quality=88)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    empty = [k + 1 for k, s in enumerate(share) if s <= 0]
    jump = max((abs(b - a) for a, b in zip(share, share[1:])), default=0.0)
    info = {"model": "SAM 3.1", "take": str(take), "text": text, "threshold": threshold, "max_objects": max_objects,
            "objects": objects, "every": every, "from": t_from, "to": t_to, "width": width, "alpha": alpha,
            "frames": n, "check_frames": [p + 1 for p in picks], "share_min": round(min(share), 4),
            "share_max": round(max(share), 4), "largest_step": round(jump, 4), "empty_frames": empty,
            "seconds_to_make": round(took, 1)}
    folder.with_name(folder.name + ".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    i = sub.add_parser("image", help="one mask per thing in a picture")
    i.add_argument("picture", type=Path)
    i.add_argument("text")
    i.add_argument("-o", "--out", required=True, help="output path without extension")
    i.add_argument("--union", action="store_true")
    v = sub.add_parser("video", help="a thing followed through a take")
    v.add_argument("take", type=Path)
    v.add_argument("text")
    v.add_argument("--out", required=True, help="folder for the masks")
    v.add_argument("--max-objects", type=int, default=4)
    v.add_argument("--objects", default="", help="numbers of the tracked things to keep, e.g. 0,2 (default: all)")
    v.add_argument("--every", type=int, default=1)
    v.add_argument("--from", dest="t_from", type=float)
    v.add_argument("--to", dest="t_to", type=float)
    v.add_argument("--width", type=int)
    v.add_argument("--alpha", action="store_true")
    for p in (i, v):
        p.add_argument("--threshold", type=float, default=0.5)
        p.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    if not a.text.strip():
        raise SystemExit("sam3: say what to cut out, e.g. \"woman\"")
    if a.mode == "image":
        info = image(a.picture, a.text, a.out, a.threshold, a.union, a.replace)
        if not info["masks"]:
            print(f"nothing found for \"{a.text}\" - other words, or a lower --threshold")
            return 1
        for m in info["masks"]:
            score = f", score {m['score']:.2f}" if "score" in m else ""
            if m.get("score", 1) < 0.7:
                score += " (weak - it may be something else: look at the check picture)"
            print(f"-> {Path(a.out).with_name(m['file'])}{score}")
        print(f"   check: {a.out}_check.jpg ({info['seconds_to_make']:.0f} s)")
        return 0
    info = video(a.take, a.text, a.out, a.threshold, a.max_objects, a.objects, a.every, a.t_from, a.t_to, a.width,
                 a.alpha, a.replace)
    print(f"-> {a.out}/0001.png ... {info['frames']} masks in {info['seconds_to_make']:.0f} s; the thing covers "
          f"{info['share_min'] * 100:.1f}-{info['share_max'] * 100:.1f} % of the frame, largest step "
          f"{info['largest_step'] * 100:.1f} %")
    if info["empty_frames"]:
        e = info["empty_frames"]
        print(f"   NOTE: {len(e)} frame(s) without a mask (first: {e[0]}) - the thing was lost or is out of the picture")
    print(f"   check: {a.out}_check.jpg (frames {', '.join(map(str, info['check_frames']))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
