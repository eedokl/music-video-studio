"""Own node (animation project, 2026-12-14): LOCK a given audio into a MiniMax H3 AV latent.
MiniMaxH3AddGuide hands the audio to the model as a guide; the audio half of the latent is still denoised from
noise, so the model may write another sound than the given one (it sang on its own in the silences of a vocal, and
its mouths follow ITS sound). This node writes the encoded audio into the audio half and sets its noise mask to 0:
the sampler puts the given audio back after every step, only the picture is denoised.
strength 1.0 = fully locked; lower values leave the audio that share of the noise (mask = 1 - strength)."""
import torch

import comfy.audio
import comfy.nested_tensor


class H3AudioLockOwn:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",), "audio": ("AUDIO",), "audio_vae": ("VAE",),
                             "strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05})}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "lock"
    CATEGORY = "latent/minimax_h3"

    def lock(self, latent, audio, audio_vae, strength):
        s = latent["samples"]
        if not getattr(s, "is_nested", False) or len(s.tensors) != 2:
            raise ValueError("H3AudioLockOwn expects a MiniMax H3 AV latent")
        video, old = s.tensors
        wave, sr = audio["waveform"], audio["sample_rate"]
        vsr = getattr(audio_vae, "audio_sample_rate", 32000)
        if sr != vsr:
            wave = comfy.audio.resample(wave, sr, vsr)
        z = audio_vae.encode(wave[:1].movedim(1, -1)).to(old.device, old.dtype)      # [1, 32, 2, T]
        t = old.shape[-1]
        new = torch.zeros_like(old)
        n = min(t, z.shape[-1])
        new[..., :n] = z[..., :n]
        if n < t:                                             # audio shorter than the clip: the rest stays free
            print(f"[H3AudioLockOwn] audio covers {n} of {t} latent frames; the rest is not locked")
        amask = torch.ones((old.shape[0], 1, old.shape[2], t), dtype=torch.float32)
        amask[..., :n] = 1.0 - strength
        vmask = None
        m = latent.get("noise_mask")
        if m is not None and getattr(m, "is_nested", False):
            vmask = m.tensors[0]
        elif m is not None:
            vmask = m
        if vmask is None:
            vmask = torch.ones((video.shape[0], 1, video.shape[2], video.shape[3], video.shape[4]), dtype=torch.float32)
        out = latent.copy()
        out["samples"] = comfy.nested_tensor.NestedTensor((video, new))
        out["noise_mask"] = comfy.nested_tensor.NestedTensor((vmask, amask))
        return (out,)


NODE_CLASS_MAPPINGS = {"H3AudioLockOwn": H3AudioLockOwn}
NODE_DISPLAY_NAME_MAPPINGS = {"H3AudioLockOwn": "H3 Audio Lock (own)"}
