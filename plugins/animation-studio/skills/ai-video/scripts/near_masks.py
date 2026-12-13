# Runs in the configured gpu_python (CUDA venv); without it run() falls back to `uv run --with ...` on the CPU - no PEP 723 header.
"""Near masks for the code cut (film-finish code_cut.py): where is "near" in every frame of a take, so that dust and overlays with "behind": true
pass behind people (code_cut/draw.js cuts them out with the mask).

Usage (needs torch + transformers: the configured gpu_python; `--kind matte` needs onnxruntime instead):
  <gpu_python> near_masks.py <work> [--takes t1,t2] [--kind depth|matte] [--near 0.26 0.38] [--width 640]
  <gpu_python> near_masks.py --frames <folder of frames | video> --out <folder> [--ref X Y [--ref-level V]]
                             [--from s --to s]            masks for ANY picture (film-finish overlays.py "behind")
  From Python (any interpreter):  _studio.use("ai-video"); import near_masks; near_masks.run(work, takes=[...])
Result: <work>/masks/<take>/0001.png ... (white, alpha = near; same numbering as frames/<take>) and
clips.json[take]["masks"] = true. Without --takes: every take that needs one (its world or the edit has "dust", or an
overlay with "behind": true lies on one of its parts).

--kind depth (default): Depth Anything V2 Small, every frame normalised by itself, alpha rises from --near A to B
  (0..1 of the frame's depth range). Fast (a film in about a minute on a GPU), soft edges: right for dust, haze, glow.
  Furniture in front of the person counts as near too. Takes the GPU lock.
--ref X Y (0..1 of the frame; depth only): near = nearer than THIS spot instead of a fixed part of the depth range. The
  spot is where an overlay hangs (a clock on the far wall): the reference is the farthest tenth of the depth values
  in a box around it, and whatever is clearly nearer than that covers the overlay - a hand in front of the wall, also
  when the wall is not the farthest thing in the picture. --ref-level V (0-255) fixes the level instead, for frames in
  which the spot itself is covered. Masks of --frames are named like the frames (a video: 000001.png ...).
--kind matte: a person or object cut out with clean edges, for single shots where cards or notes fly behind a person
  (and for cut-out figures: --frames with --width of the picture). Two engines, --matte-engine auto|comfy|onnx:
  comfy = BiRefNet-v2 in ComfyUI (0.48+; node RemoveBackground, model in models/background_removal, config key
    `matte_comfy_model`, default birefnet_v2_dis5k_bf16.safetensors): about 1 s per frame on the GPU, takes the GPU
    lock. Measured on a dance take (60 frames 1920x1080) against BRIA RMBG: masks 98 % alike, but it leaves out a lamp
    the hand touches and keeps a motion-blurred shoe that BRIA drops.
  onnx = a matting model as ONNX on the CPU (config key `matte_model` or --matte-model, e.g. BRIA RMBG, check its
    licence), 8-16 s per frame.
  auto (default) = comfy when ComfyUI runs (or can be started) and offers the model, else onnx.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

HERE = Path(__file__).resolve()


def run(work, takes=None, kind="depth", near=(0.26, 0.38)):
    """Run this script in the configured GPU python (falls back to uv on the CPU)."""
    py = config.get("gpu_python")
    cmd = ([py] if py and Path(py).exists() else
           ["uv", "run", "--no-project", "--with", "transformers", "--with", "torch", "--with", "pillow", "--with", "numpy",
            "--with", "onnxruntime", "python"])
    cmd += [str(HERE), str(work), "--kind", kind, "--near", str(near[0]), str(near[1])]
    if takes:
        cmd += ["--takes", ",".join(takes)]
    subprocess.run(cmd, check=True)


MATTE_COMFY = "birefnet_v2_dis5k_bf16.safetensors"
CHUNK = 16                                               # frames per ComfyUI prompt (one batch through the model)


def comfy_matte_model(name=None):
    """The BiRefNet model ComfyUI offers for RemoveBackground, or None (no server, an older ComfyUI, model missing)."""
    import comfy
    name = name or config.get("matte_comfy_model") or MATTE_COMFY
    try:
        if not comfy.running():
            if not config.get("comfy_start"):
                return None
            comfy.ensure()
        info = json.loads(comfy.call("/object_info/LoadBackgroundRemovalModel"))
        offered = info["LoadBackgroundRemovalModel"]["input"]["required"]["bg_removal_name"][1]["options"]
    except (Exception, SystemExit):
        return None
    return name if name in offered else None


def comfy_mattes(frames, model, size=1024):
    """(name, alpha as float array 0..1 = the figure) of every (name, PIL image) in frames: BiRefNet-v2 in ComfyUI,
    CHUNK frames per prompt. The model works on a square of `size`, so the frames go up no larger than that."""
    import tempfile
    import comfy
    import numpy as np
    from PIL import Image
    tmp = Path(tempfile.mkdtemp(prefix="near_masks_"))

    def flush(chunk):
        wf = {"1": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": model}}}
        batch = {}
        for k, (name, img) in enumerate(chunk):
            f = tmp / f"near_masks_{k:02d}.jpg"            # the same CHUNK names every time: nothing piles up in input/
            im = img if max(img.size) <= size else img.resize(
                (round(img.width * size / max(img.size)), round(img.height * size / max(img.size))), Image.LANCZOS)
            im.save(f, quality=95)
            wf[f"l{k}"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(f)}}
            batch[f"images.image{k}"] = [f"l{k}", 0]
        wf["2"] = {"class_type": "BatchImagesNode", "inputs": batch}
        wf["3"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["1", 0], "image": ["2", 0], "resolution": size}}
        wf["4"] = {"class_type": "MaskToImage", "inputs": {"mask": ["3", 0]}}
        wf["9"] = {"class_type": "PreviewImage", "inputs": {"images": ["4", 0]}}       # ComfyUI's temp folder, not output/
        items = comfy.outputs(comfy.run(wf), 9)
        if len(items) != len(chunk):
            raise SystemExit(f"ComfyUI returned {len(items)} masks for {len(chunk)} frames")
        for (name, img), it in zip(chunk, items):
            f = comfy.fetch(it, tmp / "mask.png")
            yield name, np.asarray(Image.open(f).convert("L"), np.float32) / 255
        comfy.clean_produced()

    comfy.lock("near_masks", "comfy:birefnet")
    try:
        chunk = []
        for item in frames:
            chunk.append(item)
            if len(chunk) == CHUNK:
                yield from flush(chunk)
                chunk = []
        if chunk:
            yield from flush(chunk)
    finally:
        comfy.clean_produced()
        comfy.unlock()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def near_of_ref(d, ref, box=0.09, level=None):
    """Alpha (1 = near) of a depth map d (0..255, large = near) against the spot ref = (x, y) in 0..1: the farthest
    tenth of the values in a box around it is the wall the overlay hangs on; alpha rises over 16 depth steps from 10
    steps nearer than that (level: a fixed depth value instead of the measured wall)."""
    import numpy as np
    h, w = d.shape
    r = max(2, int(box * w))
    x, y = int(ref[0] * w), int(ref[1] * h)
    wall = float(np.percentile(d[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1], 10)) if level is None else float(level) - 18
    return 1.0 - np.clip((wall + 26 - d) / 16, 0, 1)


def source_frames(src, t_from=None, t_to=None):
    """(name, PIL image) of every frame: a folder of pictures, or a video (optionally a time range)."""
    from PIL import Image
    src = Path(src)
    if src.is_dir():
        files = sorted(f for f in src.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg"))
        if not files:
            raise SystemExit(f"{src} holds no pictures")
        for f in files:
            yield f.stem + ".png", Image.open(f).convert("RGB")
        return
    from encoding import video_size
    w, h = video_size(src)
    cmd = [config.need("ffmpeg"), "-v", "error"]
    cmd += (["-ss", str(t_from)] if t_from else []) + ["-i", str(src)] + (["-t", str(t_to - (t_from or 0))] if t_to else [])
    p = subprocess.Popen(cmd + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    k = 0
    while True:
        raw = p.stdout.read(w * h * 3)
        if len(raw) < w * h * 3:
            break
        k += 1
        yield f"{k:06d}.png", Image.frombytes("RGB", (w, h), raw)
    p.wait()


def needed(edit):
    """Takes that carry dust or an overlay with "behind": true."""
    out = []
    behind = [o for o in edit.get("overlays", []) if o.get("behind")]
    for s in edit["shots"]:
        dust = (edit.get("worlds", {}).get(s.get("world"), {}) or {}).get("dust", edit.get("dust"))
        for p in s["parts"]:
            if p["kind"] == "take" and p["src"] not in out and (
                    dust or any(o["k0"] < p["k1"] and o["k1"] > p["k0"] for o in behind)):
                out.append(p["src"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", nargs="?", help="code-cut work folder (edit.json, frames/, clips.json) - or use --frames")
    ap.add_argument("--frames", help="any folder of pictures or a video instead of a work folder (needs --out)")
    ap.add_argument("--out", help="mask folder for --frames")
    ap.add_argument("--ref", type=float, nargs=2, metavar=("X", "Y"),
                    help="depth: near = nearer than this spot of the frame (0..1), e.g. where an overlay hangs")
    ap.add_argument("--ref-level", type=float, help="with --ref: a fixed depth value 0-255 instead of the measured spot")
    ap.add_argument("--from", dest="t_from", type=float, help="--frames with a video: from this second")
    ap.add_argument("--to", dest="t_to", type=float)
    ap.add_argument("--takes", help="comma separated take names (default: every take with dust or a 'behind' overlay)")
    ap.add_argument("--kind", default="depth", choices=["depth", "matte"])
    ap.add_argument("--near", type=float, nargs=2, default=[0.26, 0.38], metavar=("A", "B"),
                    help="depth: alpha rises from A to B of the frame's depth range (default 0.26 0.38)")
    ap.add_argument("--width", type=int, default=640, help="mask width in pixels (default 640)")
    ap.add_argument("--matte-engine", default="auto", choices=["auto", "comfy", "onnx"],
                    help="matte: BiRefNet-v2 in ComfyUI (GPU) or an ONNX model on the CPU (default: comfy when it offers the model)")
    ap.add_argument("--matte-model", help="matte: the ONNX file (default: config key matte_model), with --matte-engine "
                                          "comfy the model name in ComfyUI (default: config key matte_comfy_model)")
    a = ap.parse_args()
    if bool(a.frames) == bool(a.work) or (a.frames and not a.out):
        raise SystemExit("give a work folder, or --frames <folder | video> with --out <mask folder>")
    if a.ref and a.kind != "depth":
        raise SystemExit("--ref works on the depth map: use --kind depth")
    if a.frames:
        takes = [None]
    else:
        work = Path(a.work)
        edit = json.loads((work / "edit.json").read_text(encoding="utf-8"))
        clips_file = work / "clips.json"
        clips = json.loads(clips_file.read_text(encoding="utf-8"))
        takes = a.takes.split(",") if a.takes else needed(edit)
        if not takes:
            print('no take needs a mask (no "dust", no overlay with "behind": true)')
            return 0
    import numpy as np
    from PIL import Image

    if a.kind == "depth":
        config.setup_env()                              # hf_home -> HF_HOME before transformers is imported
        from gpu_lock import acquire
        acquire("near_masks", model="depth:small")
        import torch
        from transformers import pipeline
        dev = 0 if torch.cuda.is_available() else "cpu"
        pipe = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=dev,
                        torch_dtype=torch.float16 if dev == 0 else None)

        def alpha(img):
            d = np.asarray(pipe(img)["predicted_depth"].squeeze().float().cpu().numpy(), dtype=np.float32)   # large = near
            d = (d - d.min()) / (d.max() - d.min() + 1e-6)
            if a.ref:
                return near_of_ref(d * 255, a.ref, level=a.ref_level)
            return np.clip((d - a.near[0]) / max(a.near[1] - a.near[0], 1e-3), 0, 1)
    else:
        engine, comfy_model = a.matte_engine, None
        if engine != "onnx":
            comfy_model = comfy_matte_model(a.matte_model if engine == "comfy" else None)
            if not comfy_model and engine == "comfy":
                raise SystemExit("--matte-engine comfy: ComfyUI does not answer or does not offer the model (needs ComfyUI "
                                 "0.48+ and a BiRefNet-v2 file in models/background_removal)")
            engine = "comfy" if comfy_model else "onnx"
        a.kind = f"matte, {comfy_model} in ComfyUI" if comfy_model else "matte, ONNX on the CPU"
        model = None if comfy_model else (a.matte_model or config.get("matte_model"))
        if not comfy_model and (not model or not Path(model).exists()):
            raise SystemExit("--kind matte needs BiRefNet-v2 in ComfyUI (0.48+, models/background_removal) or an ONNX "
                             "matting model: --matte-model PATH or the config key matte_model")
    if a.kind.startswith("matte") and not comfy_model:
        import onnxruntime as ort
        ort.set_default_logger_severity(3)
        sess = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0].name

        def alpha(img):
            x = (np.asarray(img.resize((1024, 1024), Image.BICUBIC), np.float32) / 255 - 0.5).transpose(2, 0, 1)[None]
            y = sess.run(None, {inp: x})[0][0, 0]
            return (y - y.min()) / max(float(y.max() - y.min()), 1e-6)

    for take in takes:
        if take is None:                                  # --frames: any folder of pictures or a video
            frames, dst = source_frames(a.frames, a.t_from, a.t_to), Path(a.out)
        else:
            files = sorted((work / "frames" / take).glob("*.jpg"))
            if not files:
                raise SystemExit(f"frames/{take} has no frames")
            frames, dst = ((f.stem + ".png", Image.open(f).convert("RGB")) for f in files), work / "masks" / take
        dst.mkdir(parents=True, exist_ok=True)
        t0, count = time.time(), 0
        if a.kind.startswith("matte") and comfy_model:
            sizes = {}

            def remember(it):
                for name, img in it:
                    sizes[name] = img.size
                    yield name, img
            pairs = ((name, sizes.pop(name), al) for name, al in comfy_mattes(remember(frames), comfy_model))
        else:
            pairs = ((name, img.size, alpha(img)) for name, img in frames)
        for name, (iw, ih), al in pairs:
            h = round(a.width * ih / iw)
            al = Image.fromarray((np.clip(al, 0, 1) * 255).astype(np.uint8)).resize((a.width, h), Image.BILINEAR)
            m = Image.new("RGBA", (a.width, h), (255, 255, 255, 0))
            m.putalpha(al)
            m.save(dst / name)
            count += 1
        if take is not None:
            clips.setdefault(take, {})["masks"] = True
            clips_file.write_text(json.dumps(clips, ensure_ascii=False), encoding="utf-8")
        print(f"{take or a.frames}: {count} masks ({a.kind}{', against the spot ' + str(a.ref) if a.ref else ''}) "
              f"in {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
