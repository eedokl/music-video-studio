# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""An outtake block for a 2D / AI film: title card "Outtakes", then every outtake with a drawn clapperboard and a
called-out take announcement ("Fourteen, take two!"), as on a real set - the 2D twin of stage-3d's 3D clapperboard.

Found on the outtakes of a series film (2026-12, 9 outtakes: three new AI blooper takes, unused takes, a deleted
scene). Rules from that film:
- **The whole clapperboard stands over a still of the outtake's first frame**, then the take runs. The board over
  the running take hid the gag (user's correction: "first the board over a still, then go").
- The board slides in from below (0.2 s), stays open while the announcement is called, the stick claps shut
  (clack at 0.15 s + call length + 0.12 s, at least 0.52 s) and the board leaves 0.15 s later in 0.25 s.
- Short calls: "Fourteen, take two!" (~1 s). The first, longer calls (2-3.8 s) made every outtake drag.
- The board carries the production title, scene / take / attempt, director and camera (fun credits are fine:
  "camera: a sheep"), and an optional note in yellow ("uncut", "deleted scene"). No real names, no dates.
- A take's own sound starts with its first moving frame; sound effects are laid at times measured from that frame.

    uv run outtake_reel.py reel.json out.mp4 [--sheet sheet.png]

reel.json:
  fps 25, size [1920, 1080], card "Outtakes" (null = no title card), card_s 1.2
  board  {"production": "...", "director": "...", "camera": "...",
          "labels": {"prod": "PROD.", "scene": "SCENE", "take": "TAKE", "attempt": "ATTEMPT",
                     "director": "DIRECTOR", "camera": "CAMERA"}}       (labels in the film's language)
  clack  wav of the clap (default: a short synthetic clack); clack_db -4; call_db -3
  items  [{"file": "takes/m1.mp4", "from": 1.0, "to": 6.7,          (seconds in the take; never its last 0.4 s if
           "scene": "14", "take": "3", "attempt": "1", "note": null,  it is an AI take that freezes there)
           "call": "calls/14_3.wav",                                  (the shouted announcement; null = silent board)
           "take_sound": true,                                         (false = the take's own sound is muted)
           "sounds": [[0.95, "sfx/poof.wav", -6], ...],                (s after the first moving frame, file, dB peak)
           "caption": {"at": 2.6, "text": "Mangar is polymorphed."}}]  (a line that fades in bottom left, e.g. a
                                                                       game chat line - it can give an unused take its gag)
Paths are relative to reel.json. Prints the timeline (start of every piece) and writes out.json with it.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import _studio

_studio.use()
from media import ffmpeg  # noqa: E402

SR = 48000
CALL_AT = 0.15
S = 2                                    # supersampling of the board
BW, BH, SH = 820, 560, 112               # board size and stick height at 1920x1080
FONT_DIRS = ["C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/System/Library/Fonts/Supplemental/",
             "/Library/Fonts/"]
CHALK = ["Inkfree.ttf", "segoepr.ttf", "comic.ttf", "Chalkboard.ttc", "DejaVuSans.ttf", "Arial.ttf"]
BOLD = ["arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
LABELS = {"prod": "PROD.", "scene": "SCENE", "take": "TAKE", "attempt": "ATTEMPT", "director": "DIRECTOR",
          "camera": "CAMERA"}


def font(names, size):
    for n in names:
        for d in FONT_DIRS:
            if Path(d + n).exists():
                return ImageFont.truetype(d + n, int(size))
    return ImageFont.load_default()


def clack_time(call_s):
    """seconds from the board's first frame to the clap"""
    return max(0.52, CALL_AT + call_s + 0.12)


def board_seconds(call_s):
    return clack_time(call_s) + 0.4


# ------------------------------------------------------------------ the board

def _stripes(d, x0, y0, w, h, phase=0):
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(18, 18, 18))
    sw = 70 * S
    for k in range(-2, w // sw + 3):
        x = x0 + k * sw + phase
        d.polygon([(x, y0 + h), (x + sw // 2, y0 + h), (x + sw // 2 + h * 0.6, y0), (x + h * 0.6, y0)],
                  fill=(238, 238, 232))


def _slate(board, scene, take, attempt, note):
    lab = {**LABELS, **(board.get("labels") or {})}
    w, h = BW * S, BH * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=14 * S, fill=(24, 26, 28, 255), outline=(70, 70, 70), width=3 * S)
    bar = Image.new("RGBA", (w, SH * S), (0, 0, 0, 0))
    _stripes(ImageDraw.Draw(bar), 0, 0, w, SH * S)
    im.alpha_composite(bar, (0, 0))
    d.line([(0, SH * S), (w, SH * S)], fill=(10, 10, 10), width=4 * S)
    small, big, tiny = font(CHALK, 30 * S), font(CHALK, 64 * S), font(CHALK, 24 * S)
    white = (240, 240, 235, 255)
    y = SH * S + 22 * S
    d.text((30 * S, y), lab["prod"], font=small, fill=white)
    d.text((150 * S, y - 10 * S), str(board.get("production", ""))[:28], font=font(CHALK, 48 * S), fill=white)
    y += 78 * S
    d.line([(20 * S, y), (w - 20 * S, y)], fill=(200, 200, 195), width=2 * S)
    for i, (x, head, val) in enumerate([(20, lab["scene"], scene), (300, lab["take"], take),
                                        (560, lab["attempt"], attempt)]):
        if i:
            d.line([(x * S - 14 * S, y), (x * S - 14 * S, y + 190 * S)], fill=(200, 200, 195), width=2 * S)
        d.text((x * S + 8 * S, y + 10 * S), head, font=small, fill=white)
        val = str(val)
        d.text((x * S + 8 * S, y + 60 * S), val, font=big if len(val) <= 6 else font(CHALK, 44 * S), fill=white)
    y += 190 * S
    d.line([(20 * S, y), (w - 20 * S, y)], fill=(200, 200, 195), width=2 * S)
    if board.get("director"):
        d.text((30 * S, y + 14 * S), f"{lab['director']}: {board['director']}", font=tiny, fill=white)
    if board.get("camera"):
        d.text((330 * S, y + 14 * S), f"{lab['camera']}: {board['camera']}", font=tiny, fill=white)
    if note:
        d.text((w - 30 * S, y + 8 * S), str(note), font=font(CHALK, 36 * S), fill=(255, 215, 120, 255), anchor="ra")
    return im


def _stick():
    w, h = BW * S, SH * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _stripes(ImageDraw.Draw(im), 0, 0, w, h, phase=35 * S)
    ImageDraw.Draw(im).rectangle([0, 0, w - 1, h - 1], outline=(60, 60, 60), width=3 * S)
    return im


def board_frames(board, scene, take, attempt, note, call_s, fps, size):
    """RGBA float arrays (H, W, 4), 0..1: board slides in, stick open during the call, clap, board slides out."""
    W, H = size
    k = H / 1080
    slate, stick = _slate(board, scene, take, attempt, note), _stick()
    room = 260 * S
    cw, ch = BW * S, BH * S + room
    kt = clack_time(call_s)
    out = []
    for i in range(round(board_seconds(call_s) * fps)):
        t = i / fps
        if t < kt - 0.07:
            ang = 26.0
        elif t < kt:
            ang = 26.0 * (1 - (t - kt + 0.07) / 0.07) ** 2
        else:
            ang = 0.0
        can = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        can.alpha_composite(slate, (0, room))
        st = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        st.alpha_composite(stick, (0, room - SH * S))
        can.alpha_composite(st.rotate(ang, resample=Image.BICUBIC, center=(6 * S, room)))
        can = can.resize((max(1, round(cw / S * k)), max(1, round(ch / S * k))), Image.LANCZOS)
        if t < 0.2:
            u = 1 - (1 - t / 0.2) ** 3
        elif t < kt + 0.15:
            u = 1.0
        else:
            u = 1 - ((t - kt - 0.15) / 0.25) ** 2
        u = max(0.0, u)
        can = can.rotate(-3 * (1 - u) + 2, resample=Image.BICUBIC, expand=True)
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        y_end = H - can.height + round(10 * k)
        y = round(y_end + (1 - u) * (H - y_end + 40 * k))
        if y < H:
            fr.alpha_composite(can, ((W - can.width) // 2, y))
        out.append(np.asarray(fr, np.float32) / 255)
    return out


# ------------------------------------------------------------------ media

def frames(path, t0, n, fps, size):
    W, H = size
    vf = (f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    raw = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t0:.3f}", "-i", str(path), "-frames:v", str(n), "-vf", vf,
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    if len(f) == 0:
        raise SystemExit(f"{path}: no frames at {t0:.2f} s")
    if len(f) < n:
        f = np.concatenate([f, np.repeat(f[-1:], n - len(f), 0)])
    return f


def audio(path, t0=0.0, dur=None):
    a = ["-ss", f"{t0:.3f}"] if t0 else []
    b = ["-t", f"{dur:.3f}"] if dur else []
    raw = subprocess.run([ffmpeg(), "-v", "error", *a, "-i", str(path), *b, "-vn", "-ac", "2", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def at_peak(a, db):
    m = float(np.abs(a).max()) if len(a) else 0.0
    return a / m * 10 ** (db / 20) if m > 0 else a


def synthetic_clack():
    """a dry wooden clap: two noise bursts 12 ms apart with a fast decay"""
    rng = np.random.default_rng(7)
    n = round(0.12 * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n) * np.exp(-t / 0.012)
    x[round(0.012 * SR):] += 0.6 * rng.standard_normal(n - round(0.012 * SR)) * np.exp(-t[:n - round(0.012 * SR)] / 0.008)
    x = np.convolve(x, np.ones(6) / 6, "same")
    return np.repeat(x[:, None], 2, 1).astype(np.float32)


def lay(track, piece, t):
    k0 = round(t * SR)
    piece = piece[:max(0, len(track) - k0)]
    track[k0:k0 + len(piece)] += piece


def caption_rgba(text, size):
    W, H = size
    k = H / 1080
    f = font(BOLD, 34 * k)
    pad = round(14 * k)
    box = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=f)
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x, y = round(40 * k), H - h - round(60 * k)
    d.rounded_rectangle([x, y, x + w, y + h], radius=round(8 * k), fill=(0, 0, 0, 150))
    d.text((x + pad - box[0], y + pad - box[1]), text, font=f, fill=(255, 220, 120, 255))
    return np.asarray(im, np.float32) / 255


def card(text, size):
    W, H = size
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((W / 2, H / 2), text, font=font(CHALK, 64 * H / 1080), fill=(255, 210, 63), anchor="mm")
    return np.asarray(im)


def over(f, a, alpha=1.0):
    al = a[..., 3:4] * alpha
    return f * (1 - al) + a[..., :3] * 255 * al


# ------------------------------------------------------------------ build

def build(reel_path, out, sheet=None):
    reel_path = Path(reel_path)
    R = json.loads(reel_path.read_text(encoding="utf-8"))
    base = reel_path.parent
    fps = int(R.get("fps", 25))
    size = tuple(R.get("size", [1920, 1080]))
    W, H = size
    board = R.get("board", {})
    clack = at_peak(audio(base / R["clack"]) if R.get("clack") else synthetic_clack(), R.get("clack_db", -4))
    out = Path(out)
    tmp_v = out.with_name(out.stem + "_picture.mp4")
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                            "-pix_fmt", "yuv420p", str(tmp_v)], stdin=subprocess.PIPE)
    track, timeline, nframes, thumbs = [], [], 0, []

    def put(f):
        nonlocal nframes
        enc.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
        nframes += 1

    if R.get("card", "Outtakes"):
        timeline.append({"t": 0.0, "piece": "card"})
        c = card(R.get("card", "Outtakes"), size)
        nc = round(R.get("card_s", 1.2) * fps)
        for _ in range(nc):
            put(c)
        track.append(np.zeros((round(nc / fps * SR), 2), np.float32))

    for it in R["items"]:
        call = at_peak(audio(base / it["call"]), R.get("call_db", -3)) if it.get("call") else np.zeros((0, 2), np.float32)
        call_s = len(call) / SR
        kt = clack_time(call_s)
        bf = board_frames(board, it.get("scene", ""), it.get("take", ""), it.get("attempt", "1"), it.get("note"),
                          call_s, fps, size)
        n_still, n = len(bf), round((it["to"] - it["from"]) * fps)
        src = base / it["file"]
        fr = frames(src, it["from"], n, fps, size)
        start = nframes / fps
        name = f"{it.get('scene', '')}/{it.get('take', '')}/{it.get('attempt', '1')}"
        timeline.append({"t": round(start, 3), "piece": name, "file": it["file"], "board_s": round(n_still / fps, 3)})
        cap = caption_rgba(it["caption"]["text"], size) if it.get("caption") else None
        for i in range(n_still):
            put(over(fr[0].astype(np.float32), bf[i]))
        thumbs.append(fr[0])
        for i in range(n):
            f = fr[i].astype(np.float32)
            if cap is not None:
                al = float(np.clip((i / fps - it["caption"]["at"]) / 0.15, 0, 1))
                if al > 0:
                    f = over(f, cap, al)
            put(f)
        a = np.zeros((round((n_still + n) / fps * SR), 2), np.float32)
        if it.get("take_sound", True):
            lay(a, audio(src, it["from"], n / fps), n_still / fps)
        lay(a, call, CALL_AT)
        lay(a, clack, kt)
        for t, f, db in it.get("sounds", []):
            lay(a, at_peak(audio(base / f), db), n_still / fps + t)
        track.append(a)
        peak = float(np.abs(a).max()) if len(a) else 0.0
        warn = "  PEAK OVER 0 dB - lower the sounds" if peak > 1.0 else ""
        print(f"{start:7.2f}  {name:14s} {it['file']}  {it['from']:.2f}-{it['to']:.2f} s, board {n_still / fps:.2f} s "
              f"(clack {kt:.2f} s){warn}", flush=True)
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg could not encode the picture")
    a = np.concatenate(track)
    a = a[:round(nframes / fps * SR)]
    if len(a) < round(nframes / fps * SR):
        a = np.concatenate([a, np.zeros((round(nframes / fps * SR) - len(a), 2), np.float32)])
    peak = float(np.abs(a).max())
    if peak > 0.98:
        print(f"note: whole reel peaks at {20 * np.log10(peak):+.1f} dB - limited to -0.2 dB", flush=True)
        a *= 0.977 / peak
    tmp_a = out.with_name(out.stem + "_sound.f32")
    tmp_a.write_bytes(a.astype(np.float32).tobytes())
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(tmp_v), "-f", "f32le", "-ar", str(SR), "-ac", "2",
                    "-i", str(tmp_a), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-shortest", str(out)], check=True)
    tmp_v.unlink(missing_ok=True)
    tmp_a.unlink(missing_ok=True)
    info = {"frames": nframes, "fps": fps, "seconds": round(nframes / fps, 3), "timeline": timeline}
    out.with_suffix(".json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    if sheet and thumbs:
        tw = 480
        th = round(tw * H / W)
        cols = min(3, len(thumbs))
        rows = -(-len(thumbs) // cols)
        im = Image.new("RGB", (cols * tw, rows * th))
        for i, t in enumerate(thumbs):
            im.paste(Image.fromarray(t).resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
        im.save(sheet)
    print(f"{out}: {nframes} frames, {nframes / fps:.2f} s", flush=True)
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("reel")
    ap.add_argument("out")
    ap.add_argument("--sheet", help="png with the first frame of every outtake")
    a = ap.parse_args(argv)
    build(a.reel, a.out, a.sheet)


if __name__ == "__main__":
    sys.exit(main())
