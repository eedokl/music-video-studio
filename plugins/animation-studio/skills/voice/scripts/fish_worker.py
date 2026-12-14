# Runs in the configured fish_python venv (fish-speech + CUDA torch), started by voice.py - no uv / PEP 723 header.
"""fish-speech S2-Pro worker - runs INSIDE the fish-speech venv (config key `fish_python`), started by voice.py.

  python fish_worker.py job.json
job.json: {"repo": "<fish-speech folder>", "items": [{"text", "out", "seed", "ref_audio", "ref_text"}]}
Every line is spoken in the voice of the reference sample (zero-shot clone). Stage tags in square brackets inside the
text ("[whisper] ...", "[sigh] ...") are part of the prompt - voice.py leaves them in for this engine.
The model is loaded once for all items. Takes the shared GPU lock first (one AI model at a time).
Writes 16-bit mono WAVs and job.out.json (durations).
"""
import json
import os
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _studio  # noqa: E402
_studio.use()
import config  # noqa: E402

config.setup_env()                     # HF_HOME (model cache) before importing the model code


def save_wav(path, audio, sr):
    import numpy as np
    a = np.clip(np.asarray(audio, dtype=np.float32), -1, 1)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())
    return len(a) / sr


def main():
    job_file = Path(sys.argv[1]).resolve()
    job = json.loads(job_file.read_text(encoding="utf-8"))
    repo = Path(job["repo"]).resolve()
    ck = repo / "checkpoints" / "s2-pro"
    if not (ck / "codec.pth").exists():
        raise SystemExit(f"fish-speech: no S2-Pro weights in {ck} (hf download fishaudio/s2-pro --local-dir {ck})")
    from gpu_lock import acquire
    acquire("tts-fish", model="fish-s2-pro")
    os.chdir(repo)                      # the repository reads its configs relative to its own folder
    sys.path.insert(0, str(repo))
    import torch
    from fish_speech.models.text2semantic import inference as inf
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    prec = torch.bfloat16
    model, decode_one_token = inf.init_model(ck, dev, prec, compile=False, reference_sampling=None)
    with torch.device(dev):
        model.setup_caches(max_batch_size=1, max_seq_len=model.config.max_seq_len,
                           dtype=next(model.parameters()).dtype)
    codec = inf.load_codec_model(inf.resolve_codec_path(ck, None), dev, prec)
    refs, out = {}, {}
    for it in job["items"]:
        seed = int(it.get("seed", 0))
        torch.manual_seed(seed)
        if dev == "cuda":
            torch.cuda.manual_seed(seed)
        if it["ref_audio"] not in refs:
            refs[it["ref_audio"]] = inf.encode_audio(it["ref_audio"], codec, dev).cpu()
        codes = [r.codes for r in inf.generate_long(model=model, device=dev, decode_one_token=decode_one_token,
                                                    text=it["text"], prompt_text=[it["ref_text"]],
                                                    prompt_tokens=[refs[it["ref_audio"]]])
                 if r.action == "sample"]
        if not codes:
            raise SystemExit(f"fish-speech: no audio for \"{it['text'][:50]}\"")
        audio = inf.decode_to_audio(torch.cat(codes, dim=1).to(dev), codec).cpu().float().numpy()
        out[it["out"]] = round(save_wav(it["out"], audio, codec.sample_rate), 3)
        print(f"  fish s2-pro: {Path(it['out']).name} ({out[it['out']]:.1f} s)", flush=True)
    job_file.with_suffix(".out.json").write_text(json.dumps(out), encoding="utf-8")
    del model, codec
    if dev == "cuda":
        torch.cuda.empty_cache()
    from gpu_lock import release
    release()
    sys.stdout.flush()
    os._exit(0)                        # some CUDA builds hang on interpreter shutdown


if __name__ == "__main__":
    main()
