"""Own node (animation project, 2026-11-29): enlarge the VIDEO part of a MiniMax H3 AV latent with the community
latent upscaler `minimax_h3_latent_upscaler_3d_conv_v1` (LBH-123-AI, weights Apache-2.0), audio part untouched.
The network is re-written here from the published description (their node pack is not installed); the weights load
with strict=True, so a wrong layout fails loudly. Height and width grow, the time axis stays.
Long clips are worked through in overlapping pieces along the time axis (WINDOW latent frames, OVERLAP shared,
blended with a linear ramp): a 7 s clip at 1920x1088 in one go overflowed 16 GB VRAM, Windows paged it into system
memory and the take crawled for an hour (2026-11-29)."""
import torch
import torch.nn as nn
import torch.nn.functional as F

import comfy.model_management as mm
import comfy.nested_tensor
import comfy.utils
import folder_paths

MEAN = [0.858090341091156, -0.9606591463088989, 1.0661640167236328, -0.5090325474739075, -0.2727581858634949,
        -1.3675414323806763, -0.2553254961967468, -0.26907554268836975, -0.5376840829849243, -0.0464097298681736,
        0.6657370328903198, 0.19690127670764923, -0.5460608005523682, -0.4035342037677765, -0.23683024942874908,
        0.25928452610969543, -0.30133944749832153, 0.211341992020607, -1.1206848621368408, 0.3581933379173279,
        -0.04225143790245056, 0.2604829967021942, 0.22864092886447906, 0.7056031823158264]
STD = [1.2223774194717407, 1.2767263650894165, 1.6831774711608887, 1.7549455165863037, 1.5636216402053833,
       2.194143533706665, 0.9653137922286987, 1.0569885969161987, 0.841948926448822, 0.7729952931404114,
       1.8955937623977661, 0.946841835975647, 0.7996809482574463, 0.44988900423049927, 0.7197399735450745,
       0.6936293244361877, 2.961095094680786, 2.7694199085235596, 3.0496184825897217, 2.1088054180145264,
       3.276226282119751, 3.1627357006073, 2.2816812992095947, 2.6127843856811523]


class Res(nn.Module):
    def __init__(self, c, e):
        super().__init__()
        self.in_layers = nn.Sequential(nn.GroupNorm(32, c), nn.SiLU(), nn.Conv3d(c, c, 3, padding=1))
        self.emb_layers = nn.Sequential(nn.SiLU(), nn.Linear(e, 2 * c))
        self.out_norm = nn.GroupNorm(32, c)
        self.out_layers = nn.Sequential(nn.SiLU(), nn.Dropout(0.1), nn.Conv3d(c, c, 3, padding=1))

    def forward(self, x, emb):
        h = self.in_layers(x)
        scale, shift = self.emb_layers(emb)[:, :, None, None, None].chunk(2, dim=1)
        return x + self.out_layers(self.out_norm(h) * (1 + scale) + shift)


class Temporal(nn.Module):
    def __init__(self, c, k=5):
        super().__init__()
        self.norm = nn.GroupNorm(32, c)
        self.dwconv = nn.Conv3d(c, c, (k, 1, 1), padding=(k // 2, 0, 0), groups=c)
        self.pwconv = nn.Conv3d(c, c, 1)

    def forward(self, x, emb=None):
        return x + self.pwconv(self.dwconv(F.silu(self.norm(x))))


def _blocks(c, e, n=12):
    out = []
    for b in range(n):                      # R T R  R T R ... : a temporal block after every second residual block
        out.append(Res(c, e))
        if b % 2 == 0:
            out.append(Temporal(c))
    return nn.ModuleList(out)


class Upscaler3D(nn.Module):
    def __init__(self, c=512, e=64):
        super().__init__()
        self.conv_in = nn.Conv3d(24, c, 3, padding=1)
        self.embed = nn.Sequential(nn.Linear(1, e), nn.SiLU(), nn.Linear(e, e))
        self.in_blocks = _blocks(c, e)
        self.out_blocks = _blocks(c, e)
        self.norm_out = nn.GroupNorm(32, c)
        self.conv_out = nn.Conv3d(c, 24, 3, padding=1)

    def forward(self, x, scale, size):
        emb = self.embed(torch.full((x.shape[0], 1), scale - 1.0, device=x.device, dtype=x.dtype))
        h = self.conv_in(x)
        for b in self.in_blocks:
            h = b(h, emb)
        h = F.interpolate(h.float(), size=size, mode="trilinear", align_corners=False).to(x.dtype)
        for b in self.out_blocks:
            h = b(h, emb)
        return self.conv_out(F.silu(self.norm_out(h)))


WINDOW, OVERLAP = 24, 8          # latent frames (124 video frames = 37 latent frames)


def upscale_video(net, x, scale, ho, wo):
    """x [B,24,T,h,w] normalised, on the device -> [B,24,T,ho,wo] float32. Pieces of WINDOW frames, OVERLAP blended."""
    t = x.shape[2]
    if t <= WINDOW:
        return net(x, scale, (t, ho, wo)).float()
    out = torch.zeros((x.shape[0], 24, t, ho, wo), device=x.device, dtype=torch.float32)
    weight = torch.zeros((1, 1, t, 1, 1), device=x.device, dtype=torch.float32)
    step = WINDOW - OVERLAP
    start = 0
    while True:
        end = min(start + WINDOW, t)
        a = max(0, end - WINDOW)                       # the last piece is as long as the others
        y = net(x[:, :, a:end], scale, (end - a, ho, wo)).float()
        w = torch.ones(end - a, device=x.device)
        if a > 0:                                      # ramp in over the frames shared with the piece before
            n = min(OVERLAP, end - a)
            w[:n] = torch.linspace(1 / (n + 1), n / (n + 1), n, device=x.device)
        if end < t:                                    # ramp out towards the next piece
            n = min(OVERLAP, end - a)
            w[-n:] = torch.minimum(w[-n:], torch.linspace(n / (n + 1), 1 / (n + 1), n, device=x.device))
        w = w.view(1, 1, -1, 1, 1)
        out[:, :, a:end] += y * w
        weight[:, :, a:end] += w
        del y
        if end >= t:
            break
        start += step
    return out / weight


class H3LatentUpscaleOwn:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",),
                             "model_name": (folder_paths.get_filename_list("latent_upscale_models"),),
                             "width": ("INT", {"default": 1024, "min": 32, "max": 8192, "step": 32}),
                             "height": ("INT", {"default": 576, "min": 32, "max": 8192, "step": 32})}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "run"
    CATEGORY = "model/latent/minimax"

    def run(self, latent, model_name, width, height):
        s = latent["samples"]
        if not getattr(s, "is_nested", False):
            raise ValueError("expects a MiniMax H3 AV latent")
        video, audio = s.tensors
        b, c, t, h, w = video.shape
        ho, wo = height // 16, width // 16
        net = Upscaler3D()
        sd = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("latent_upscale_models", model_name))
        net.load_state_dict(sd, strict=True)
        dev = mm.get_torch_device()
        mm.unload_all_models()
        mm.soft_empty_cache()
        net = net.to(dev, torch.float16).eval()
        mean = torch.tensor(MEAN, device=dev).view(1, 24, 1, 1, 1)
        std = torch.tensor(STD, device=dev).view(1, 24, 1, 1, 1)
        with torch.no_grad():
            x = ((video.to(dev, torch.float32) - mean) / std).half()
            y = upscale_video(net, x, ((ho / h) + (wo / w)) / 2, ho, wo) * std + mean
        out = y.to(video.device, video.dtype)
        del net
        mm.soft_empty_cache()
        return ({"samples": comfy.nested_tensor.NestedTensor((out, audio))},)


NODE_CLASS_MAPPINGS = {"H3LatentUpscaleOwn": H3LatentUpscaleOwn}
NODE_DISPLAY_NAME_MAPPINGS = {"H3LatentUpscaleOwn": "H3 Latent Upscale (own loader)"}
