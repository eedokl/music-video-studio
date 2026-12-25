# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==1.2.3", "numpy==2.5.4", "onnxruntime==1.32.0", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""A video as MOTION reference: an unrendered Blender blockout (depth, blockout_ref.py), a depth video of a real clip or
a pose video leads the camera and the layout of a new take; the start image gives the look. What each engine follows and
what it does not, prompt template, measured numbers: references/video-reference.md.

  uv run video_ref.py <reference: video or folder of f.%04d.png> --start start.png --prompt prompt.txt -o take.mp4
         [--engine h3|h3-control|ltx] [--seed 31] [--size 1344x768] [--frames 124] [--strength 1.0] [--neg "..."]
         [--dry-run]

--engine
  h3          (default) MiniMax H3 reference-to-video on the PRISM build, standard `dev` profile of minimax_ref.py: the
              video is <Video 1>, the start image is <Picture 1> AND pinned on frame 0. Keeps rich detail best; legs
              and arms leave the reference after about 2 s.
  h3-control  the same start image and profile, the video through the H3 Fun ControlNet instead of <Video 1>. TAKE
              THIS FOR FIGURES: steps and arms stayed right to the end. Fine detail of a set can get lost. Feed depth,
              never a drawn skeleton (its lines appear in the picture). The prompt must not mention <Video 1>.
  ltx         LTX-2.3 with the Union-Control IC-LoRA. Closest outlines and fastest, but changes the look most.
              Plain prose prompt, 121 frames, no H3 sections.
The H3 engines are test engines (licence: references/models.md).
The start image must be frame 0 of the reference in the final look (same camera, same pose) - the script does not
check that. The take is silent. The reference is brought to 24 fps, --size and the take's length; one that is too short
stops the run (nothing is stretched). --size: both sides multiples of 64 (1344x576 for scope).
Writes take.mp4 + take.json and never over an existing take. Needs ComfyUI; takes the GPU lock.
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
import comfy_models  # noqa: E402
import minimax_ref as mr  # noqa: E402

FPS = 24
ENGINES = ("h3", "h3-control", "ltx")
NEG = "blurry, warped structure, morphing, extra objects, text, watermark, cartoon, cut, camera shake"


def h3_workflow(start, small, large, wav, prompt, frames, seed, prefix, size=(1344, 768), control=False, strength=1.0,
                spark=None, native_upscaler=None, sol_vae=None):
    """minimax_ref's two-pass dev graph + the start image pinned on frame 0 + the reference video, small in pass 1 and
    large in pass 2 (names in ComfyUI's input folder)."""
    w, h = size
    old = mr.QUALITY["dev"]
    mr.QUALITY["dev"] = {**old, "first": (w // 2, h // 2), "final": (w, h)}
    try:
        wf = mr.workflow([start], wav, prompt, frames, seed, prefix, mode="silence", quality="dev", spark=spark,
                         native_upscaler=native_upscaler, sol_vae=sol_vae)
    finally:
        mr.QUALITY["dev"] = old
    if control:
        wf["220"] = {"class_type": "ModelPatchLoader", "inputs": {"name": comfy_models.file("minimax_h3_fun_control")}}
    for i, (guider, ref, video) in enumerate((("30", "20", small), ("53", "50", large))):
        g = wf[guider]["inputs"]
        wf[f"27{i}"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {
            "positive": g["conditioning"], "vae": ["4", 0], "latent": [ref, 1], "image": ["100", 0], "frame_idx": 0}}
        g["conditioning"] = [f"27{i}", 0]
        wf[f"20{i}"] = {"class_type": "LoadVideo", "inputs": {"file": video}}
        wf[f"21{i}"] = {"class_type": "GetVideoComponents", "inputs": {"video": [f"20{i}", 0]}}
        if control:
            wf[f"23{i}"] = {"class_type": "MiniMaxH3FunControlNetApply", "inputs": {
                "model": g["model"], "model_patch": ["220", 0], "vae": ["4", 0], "strength": strength,
                "start_percent": 0.0, "end_percent": 1.0, "control_video": [f"21{i}", 0]}}
            g["model"] = [f"23{i}", 0]
        else:
            wf[ref]["inputs"]["ref_videos.ref_video_0"] = [f"21{i}", 0]
    return wf


def ltx_workflow(start, small, wav, prompt, frames, seed, prefix, size=(1344, 768), strength=1.0, neg=NEG):
    """The IC-LoRA graph of face_pass.py with the Union-Control LoRA (reference at half size) and a free picture size."""
    import face_pass
    wf = face_pass.workflow(small, start, wav, frames, prompt, neg, seed, prefix, strength)
    wf["4"]["inputs"]["lora_name"] = comfy_models.file("ltx23_union_control")
    for n in ("11", "30", "43"):
        wf[n]["inputs"].update(width=size[0], height=size[1])
    wf["60"]["inputs"]["tile_size"] = max(size)
    return wf


def conform(src, out, size, frames, start_number=0):
    """Reference -> 24 fps, exact size and length (scaled to cover, centre crop). Stops when it is too short."""
    from media import ffmpeg
    src = Path(src)
    inp = ["-framerate", str(FPS), "-i", str(src / "f.%04d.png")] if src.is_dir() else ["-i", str(src)]
    w, h = size
    subprocess.run([ffmpeg(), "-y", "-v", "error", *inp, "-an", "-frames:v", str(frames), "-vf",
                    f"fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase:flags=area,crop={w}:{h},"
                    "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(out)], check=True)
    import cv2
    n = int(cv2.VideoCapture(str(out)).get(cv2.CAP_PROP_FRAME_COUNT))
    if n < frames:
        raise SystemExit(f"the reference has {n} frames at {FPS} fps, the take needs {frames} ({frames / FPS:.2f} s) - "
                         "render the blockout longer")
    return out


def check_prompt(prompt, engine):
    has = "<Video 1>" in prompt
    if engine == "h3" and not has:
        raise SystemExit("engine h3: the prompt must define <Video 1> and say what to take from it "
                         "(template: references/video-reference.md)")
    if engine == "h3-control" and has:
        raise SystemExit("engine h3-control has no <Video 1> - remove its lines from the prompt")
    if engine == "ltx" and ("subject_definitions:" in prompt or "<Picture" in prompt or has):
        raise SystemExit("engine ltx wants plain prose, not the H3 sections and tags")


def render(ref, start, prompt, out, engine="h3", seed=31, size=(1344, 768), frames=None, strength=1.0, neg=NEG,
           dry_run=False):
    if engine not in ENGINES:
        raise ValueError(f"engine {engine!r}: one of {ENGINES}")
    if any(v % 64 or v <= 0 for v in size):
        raise SystemExit(f"size {size[0]}x{size[1]}: both sides must be multiples of 64")
    ltx = engine == "ltx"
    frames = ((frames or 121) - 1 + 7) // 8 * 8 + 1 if ltx else mr.align(max(frames or mr.MIN_FRAMES, mr.MIN_FRAMES))
    check_prompt(prompt, engine)
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out} exists - takes are never overwritten, choose another name")
    if not Path(start).is_file():
        raise SystemExit(f"no start image {start}")
    role = "comfy:ltx23" if ltx else "comfy:minimax_h3_prism"
    with tempfile.TemporaryDirectory() as tmp:
        small = conform(ref, Path(tmp) / "small.mp4", (size[0] // 2, size[1] // 2), frames)
        large = None if ltx else conform(ref, Path(tmp) / "large.mp4", size, frames)
        wav = mr.silence(Path(tmp) / "silence.wav", frames / FPS)
        if dry_run:
            wf = (ltx_workflow("start.png", "small.mp4", "s.wav", prompt, frames, seed, "dry", size, strength, neg) if ltx
                  else h3_workflow("start.png", "small.mp4", "large.mp4", "s.wav", prompt, frames, seed, "dry", size,
                                   engine == "h3-control", strength))
            print(json.dumps({"engine": engine, "frames": frames, "seconds": round(frames / FPS, 2),
                              "size": f"{size[0]}x{size[1]}", "nodes": sorted({n["class_type"] for n in wf.values()})},
                             indent=1))
            return None
        import comfy
        out.parent.mkdir(parents=True, exist_ok=True)
        tag = f"vref_{out.parent.name}_{out.stem}"
        comfy.ensure()
        comfy.lock("video_ref", role)
        up = [comfy.upload(p, f"{tag}_{Path(p).name}") for p in (start, small, wav)]
        prefix = f"animation-studio/video_ref/{tag}"
        if ltx:
            wf, node = ltx_workflow(up[0], up[1], up[2], prompt, frames, seed, prefix, size, strength, neg), "70"
        else:
            import minimax
            wf, node = h3_workflow(up[0], up[1], comfy.upload(large, f"{tag}_large.mp4"), up[2], prompt, frames, seed,
                                   prefix, size, engine == "h3-control", strength,
                                   minimax.spark_usable(minimax.spark_default("dev")), minimax.upscaler(None),
                                   minimax.decode_vae(None)), "60"
        t0 = time.time()
        hist = comfy.run(wf, timeout=3 * 3600)
        fdir = out.with_name(out.stem + "_frames")
        n = comfy.fetch_frames(comfy.outputs(hist, node), fdir)
        comfy.frames_to_mp4(fdir, out, FPS)
        shutil.rmtree(fdir, ignore_errors=True)
    import clips
    clips.write_meta(out, kind="video_ref", engine=engine, fps=FPS, frames=n, seed=seed, size=list(size),
                     strength=strength, reference=str(ref), image=str(start), prompt=prompt, delay_frames=0,
                     seconds=round(time.time() - t0, 1))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", help="motion reference: video, or folder of f.%%04d.png (blockout_ref.py)")
    ap.add_argument("--start", required=True, help="frame 0 of the reference in the final look")
    ap.add_argument("--prompt", required=True, help="prompt text or a text file")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--engine", choices=ENGINES, default="h3")
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--size", default="1344x768")
    ap.add_argument("--frames", type=int, help="default 124 (H3) / 121 (LTX); rounded up to the engine's grid")
    ap.add_argument("--strength", type=float, default=1.0, help="h3-control / ltx: only 1.0 was tried here")
    ap.add_argument("--neg", default=NEG, help="ltx only")
    ap.add_argument("--dry-run", action="store_true", help="check inputs and print the plan, no GPU")
    a = ap.parse_args()
    p = Path(a.prompt)
    prompt = p.read_text(encoding="utf-8") if len(a.prompt) < 260 and p.is_file() else a.prompt
    out = render(a.ref, a.start, prompt, a.out, a.engine, a.seed, tuple(int(v) for v in a.size.lower().split("x")),
                 a.frames, a.strength, a.neg, a.dry_run)
    if out:
        print("->", out)


if __name__ == "__main__":
    sys.exit(main())
