# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4", "opencv-python-headless==5.0.0.93", "pillow==13.0.0"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Screen outro: the camera pushes into a monitor in the running shot, on the screen a line is typed with key
clicks, the answer is written, "character rain" falls, and the picture tube switches off.

    uv run screen_outro.py shot.mp4 -o outro.mp4 --quad 686,462 1054,462 1054,668 686,668
                           [--quads monitor.json] [--from S] [--to S] [--push 2.8] [--lead 0]
                           [--text "This video was made with AI." ...] [--type "schrei den regen an"]
                           [--answer "er fällt trotzdem." ...] [--answer-at S] [--no-rain]
                           [--colour 190,255,170] [--font consolab.ttf] [--wav outro.wav] [--mux]
                           [--sheet sheet.png] [--replace]

The monitor: --quad = four fixed corners x,y (top left, top right, bottom right, bottom left, in pixels of the shot)
or --quads = a JSON with one quad per frame of the shot (from --from on): [[[x,y]x4], ...] or {"quads": [...]} or
{"frames": {"0": [[x,y]x4], ...}} (missing frames hold the nearest earlier quad) - e.g. the track written by a
surface finder (film-finish surface_replace.py) for a hand-held shot.
The shot runs on; over its last --push seconds the picture moves into the monitor (nothing freezes), the screen
content sits in the monitor from --lead seconds before the push and fills the frame at the end. Times on the screen
count from the arrival (the end of the shot): typing from 0.3 s (0.088 s per key, a little irregular), Enter,
the answer lines (--answer-at, default 0.9 s after Enter) are written at 0.055 s per letter, the rain starts with the
answer, the tube switches off 3.6 s later (or 1.5 s after the last letter), then 1.2 s of black.
--text lines stand big and still (the AI notice belongs here), the typed line and the answers are smaller below.
Writes the picture (silent; --mux: with the shot's sound plus the clicks) and a wav of the same length (key clicks,
Enter, a soft hiss under the rain, the switch-off chirp) - synthesised here, no sound files are downloaded. The key
times are printed. Nothing is overwritten without --replace.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import wave
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

import _studio

_studio.use()
from encoding import h264, video_size  # noqa: E402
from media import ffmpeg, video_fps  # noqa: E402
from quote_slips import font  # noqa: E402

SR = 48000
DARK = np.float32([10, 14, 10])


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def rgb(s):
    try:
        v = tuple(int(x) for x in s.split(","))
        assert len(v) == 3 and all(0 <= x <= 255 for x in v)
        return v
    except (ValueError, AssertionError):
        raise SystemExit(f"colour {s!r}: give r,g,b (0-255)") from None


def load_quads(a):
    """Function frame index -> 4x2 float32 quad (TL, TR, BR, BL)."""
    if a.quad:
        q = np.float32([[float(v) for v in c.split(",")] for c in a.quad])
        if q.shape != (4, 2):
            raise SystemExit("--quad: four corners x,y (top left, top right, bottom right, bottom left)")
        return lambda n: q
    data = json.loads(Path(a.quads).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("quads", data.get("frames", data))
    if isinstance(data, dict):
        table = {int(k): np.float32(v) for k, v in data.items() if k.lstrip("-").isdigit()}
        keys = sorted(table)
    else:
        table = {i: np.float32(v) for i, v in enumerate(data) if v is not None}
        keys = sorted(table)
    if not keys:
        raise SystemExit(f"{a.quads}: no quads found")
    for k in keys:
        if table[k].shape != (4, 2):
            raise SystemExit(f"{a.quads}: frame {k} is not four corners x,y")

    def at(n):
        i = np.searchsorted(keys, n, side="right") - 1
        return table[keys[max(0, i)]]
    return at


def frames(video, t0, t1, W, H):
    cmd = [ffmpeg(), "-v", "error", "-ss", f"{t0:.4f}", *(["-t", f"{t1 - t0:.4f}"] if t1 else []), "-i", str(video),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = W * H * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()


class Screen:
    """The full-frame screen at time t (seconds from the arrival) as RGB float32."""

    def __init__(self, a, W, H, R):
        self.a, self.W, self.H = a, W, H
        rw, rh = R[1, 0] - R[0, 0], R[2, 1] - R[1, 1]
        self.big = round(rh * 0.15)
        self.lines = [x for t in a.text for x in t.split("\n")]
        fb = font("mono", self.big, a.font)
        d = ImageDraw.Draw(Image.new("L", (8, 8)))
        while self.lines and max(d.textlength(x, font=fb) for x in self.lines) > rw * 0.91 and self.big > 8:
            self.big = int(self.big * 0.94)
            fb = font("mono", self.big, a.font)
        self.fb, self.fs, self.fr = fb, font("mono", round(self.big * 0.52), a.font), font("mono", max(8, round(rh * 0.07)), a.font)
        self.x0, self.y0, self.step = R[0, 0] + rw * 0.045, R[0, 1] + rh * 0.11, rh * 0.22
        self.yk = self.y0 + max(0, len(self.lines) - 1) * self.step + self.big * 1.28 if self.lines else self.y0
        self.small = self.big * 0.6
        rng = np.random.default_rng(a.seed + 5)
        self.keys, t = [], a.type_at
        for ch in a.type or "":
            self.keys.append(t)
            t += a.key * (1.0 + rng.uniform(-0.3, 0.45)) * (1.5 if ch == " " else 1.0)
        self.enter = (self.keys[-1] + 0.45) if self.keys else None
        base = a.answer_at if a.answer_at is not None else ((self.enter + 0.9) if self.enter else a.type_at)
        self.answers = [(base + j * 1.5, txt) for j, txt in enumerate(a.answer)]
        last = max([t0 + len(txt) * a.per_letter for t0, txt in self.answers] + [self.enter or 0.0, 0.0])
        self.rain_at = base if (a.rain and (self.answers or self.keys)) else (a.type_at if a.rain else None)
        self.off = max(self.rain_at + 3.6 if self.rain_at is not None else 0.0, last + 1.5, a.type_at + 2.5)
        self.end = self.off + 1.2
        self.colour = np.float32(rgb(a.colour))
        r = np.random.default_rng(a.seed)
        self.drops = []
        if self.rain_at is not None:
            for _ in range(int(900 * W / 1920)):
                t0 = self.rain_at + r.uniform(0, 1) ** 0.7 * (self.off - self.rain_at)
                self.drops.append((r.uniform(-80, W + 80) * 1.0, t0, r.uniform(900, 1700) * H / 1080,
                                   a.rain_chars[int(r.integers(0, len(a.rain_chars)))], r.uniform(0.18, 0.55)))
        self.scan = (np.arange(H) % 4 < 2).astype(np.float32)[:, None] * 0.12
        self.flicker = np.random.default_rng(a.seed + 1)

    def text(self, t):
        blink = int(math.floor(t * 2)) % 2 == 0
        im = Image.new("L", (self.W, self.H), 0)
        d = ImageDraw.Draw(im)
        prompt = bool(self.keys) and t >= self.a.type_at - 0.25
        for i, z in enumerate(self.lines):
            cur = " _" if (i == len(self.lines) - 1 and blink and not prompt) else ""
            d.text((self.x0, self.y0 + i * self.step), z + cur, font=self.fb, fill=255)
        if prompt:
            typed = self.a.type[:sum(1 for k in self.keys if k <= t)]
            waiting = not self.answers or t < self.answers[0][0]
            d.text((self.x0, self.yk), "> " + typed + ("_" if blink and waiting else ""), font=self.fs, fill=255)
        for j, (t0, txt) in enumerate(self.answers, 1):
            if t >= t0:
                d.text((self.x0, self.yk + j * self.small), txt[:int((t - t0) / self.a.per_letter) + 1], font=self.fs, fill=255)
        return np.asarray(im, np.float32) / 255

    def rain(self, t):
        if self.rain_at is None or t < self.rain_at:
            return None
        im = Image.new("L", (self.W, self.H), 0)
        d = ImageDraw.Draw(im)
        tail = self.fr.size * 0.5
        for x, t0, v, c, light in self.drops:
            if t >= t0:
                y = -60 + (t - t0) * v
                if y < self.H + 40:
                    for s in range(4):                           # a short tail
                        d.text((x - s * 3, y - s * tail), c, font=self.fr, fill=int(255 * light * (1 - s / 4)))
                elif y < self.H + 40 + v * 0.12:
                    d.text((x, self.H - self.fr.size * 1.3), ".", font=self.fr, fill=int(255 * light))
        return np.asarray(im, np.float32) / 255

    def image(self, t):
        txt = self.text(t)
        sc = np.clip(txt + cv2.GaussianBlur(txt, (0, 0), max(1.0, self.H / 120)) * 0.45, 0, 1)
        r = self.rain(t)
        if r is not None:
            sc = np.clip(sc + r * 0.8 + cv2.GaussianBlur(r, (0, 0), max(1.0, self.H / 216)) * 0.3, 0, 1)
        sc = sc * (1 - self.scan) * (0.985 + 0.015 * self.flicker.random())
        return sc[..., None] * self.colour + DARK * (1 - sc[..., None])

    def final(self, t):
        """A frame after the arrival: the screen, from `off` on the tube collapses to a line, a dot, black."""
        img = self.image(t)
        if t >= self.off:
            u = t - self.off
            hy = max(2, int(self.H * (1 - smooth(u / 0.16))))
            hx = max(4, int(self.W * (1 - smooth((u - 0.14) / 0.14))))
            small = cv2.resize(img, (hx, hy), interpolation=cv2.INTER_AREA) * (1 + 2.5 * smooth(u / 0.2))
            img = np.zeros((self.H, self.W, 3), np.float32)
            if u < 0.42:
                oy, ox = (self.H - hy) // 2, (self.W - hx) // 2
                img[oy:oy + hy, ox:ox + hx] = small * (1 - smooth((u - 0.3) / 0.12))
        return np.clip(img, 0, 255).astype(np.uint8)


def push_frame(frame, q, R, pr, screen_img, W, H, on_monitor):
    """One frame of the push: the shot warped so that the monitor quad q moves towards the full-screen rectangle R
    (pr 0..1), the screen content inside the monitor, the whole picture opening into the screen's dark."""
    cR, sR = R.mean(0), float(np.linalg.norm(R[1] - R[0]))
    cq, sq = q.mean(0), float(np.linalg.norm(q[1] - q[0]))
    s = sq * (sR / sq) ** pr
    w = (s - sq) / (sR - sq) if abs(sR - sq) > 1e-3 else pr
    Q = ((cq + (cR - cq) * w) + ((q - cq) / sq * (1 - pr) + (R - cR) / sR * pr) * s).astype(np.float32)
    shot = cv2.warpPerspective(frame, cv2.getPerspectiveTransform(q, Q), (W, H), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    scr = cv2.warpPerspective(screen_img, cv2.getPerspectiveTransform(R, Q), (W, H), flags=cv2.INTER_AREA,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=tuple(float(x) for x in DARK))
    if on_monitor:
        mask = np.zeros((H, W), np.float32)
        cv2.fillConvexPoly(mask, np.round(Q * 4).astype(np.int32), 1.0, lineType=cv2.LINE_AA, shift=2)
        mask = cv2.GaussianBlur(mask, (0, 0), 0.8)[..., None]
        shot = shot * (1 - mask) + scr * mask
    a = smooth((pr - 0.5) / 0.5)
    return np.clip(shot * (1 - a) + scr * a, 0, 255).astype(np.uint8)


def lead_frame(frame, q, R, screen_img, W, H):
    """Before the push: the screen content sits in the monitor of the unmoved shot."""
    scr = cv2.warpPerspective(screen_img, cv2.getPerspectiveTransform(R, q), (W, H), flags=cv2.INTER_AREA)
    mask = np.zeros((H, W), np.float32)
    cv2.fillConvexPoly(mask, np.round(q * 4).astype(np.int32), 1.0, lineType=cv2.LINE_AA, shift=2)
    mask = cv2.GaussianBlur(mask, (0, 0), 0.8)[..., None]
    return np.clip(frame * (1 - mask) + scr * mask, 0, 255).astype(np.uint8)


def sound(scr, arrive, total, seed):
    """Stereo int16: key clicks, Enter, a soft hiss under the rain, the switch-off chirp. Time 0 = first frame."""
    n = int(round(total * SR))
    out = np.zeros((n, 2), np.float64)
    r = np.random.default_rng(seed)

    def at(t):
        return int(round((arrive + t) * SR))

    def click(t, level, low=False):
        k = int(0.05 * SR)
        i = np.arange(k)
        x = r.standard_normal(k) * np.exp(-i / (0.006 * SR))
        x += np.sin(2 * np.pi * (180 if low else 420) * i / SR) * np.exp(-i / (0.012 * SR)) * (1.2 if low else 0.5)
        j = at(t)
        if 0 <= j < n:
            m = min(k, n - j)
            pan = r.uniform(-0.15, 0.15)
            out[j:j + m, 0] += x[:m] * level * (1 - pan)
            out[j:j + m, 1] += x[:m] * level * (1 + pan)
    for t, ch in zip(scr.keys, scr.a.type or ""):
        click(t, r.uniform(0.055, 0.09), low=(ch == " "))
    if scr.enter is not None:
        click(scr.enter, 0.12, low=True)
    if scr.rain_at is not None:                                 # hiss under the character rain
        j0, j1 = max(0, at(scr.rain_at)), min(n, at(scr.off + 0.25))
        if j1 > j0:
            m = j1 - j0
            sp = np.fft.rfft(r.standard_normal(m))
            f = np.fft.rfftfreq(m, 1 / SR)
            sp *= ((f > 900) & (f < 11000)) / np.maximum(f, 200) ** 0.35
            hiss = np.fft.irfft(sp, m)
            hiss /= max(1e-9, np.abs(hiss).max())
            tt = np.arange(m) / SR
            env = np.interp(tt, [0, 1.2, max(1.3, m / SR - 0.25), m / SR], [0.0, 0.08, 0.08, 0.0])
            out[j0:j1] += (hiss * env)[:, None]
    k = int(0.3 * SR)                                            # switch-off: a falling tone
    ph = np.cumsum(2 * np.pi * np.geomspace(9000, 300, k) / SR)
    j = at(scr.off)
    if 0 <= j < n:
        m = min(k, n - j)
        out[j:j + m] += (np.sin(ph) * np.exp(-np.arange(k) / (0.07 * SR)) * 0.12)[:m, None]
    click(scr.off, 0.12, low=True)
    return (np.clip(out, -1, 1) * 32767).astype(np.int16)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("video", help="the running shot with the monitor in it")
    ap.add_argument("-o", "--out", required=True, help="output video (.mp4)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--quad", nargs=4, metavar="X,Y", help="fixed monitor corners: top left, top right, bottom right, bottom left")
    g.add_argument("--quads", help="JSON: one quad per frame (frame 0 = --from)")
    ap.add_argument("--from", dest="t0", type=float, default=0.0, help="start second in the shot")
    ap.add_argument("--to", dest="t1", type=float, help="end second in the shot (the push ends here)")
    ap.add_argument("--push", type=float, default=2.8, help="seconds of the move into the monitor (default 2.8)")
    ap.add_argument("--lead", type=float, default=0.0, help="seconds before the push with the screen already in the monitor")
    ap.add_argument("--text", action="append", default=[], help="a big still line on the screen (repeat for more)")
    ap.add_argument("--type", help="the line that is typed with key clicks")
    ap.add_argument("--answer", action="append", default=[], help="an answer line written after Enter (repeatable)")
    ap.add_argument("--type-at", type=float, default=0.3, help="first key, seconds after the arrival")
    ap.add_argument("--key", type=float, default=0.088, help="seconds per key (default 0.088)")
    ap.add_argument("--per-letter", type=float, default=0.055, help="seconds per letter of an answer")
    ap.add_argument("--answer-at", type=float, help="first answer line, seconds after the arrival")
    ap.add_argument("--no-rain", dest="rain", action="store_false", help="no character rain")
    ap.add_argument("--rain-chars", default="|':.|01", help="characters of the rain")
    ap.add_argument("--colour", default="190,255,170", help="screen colour r,g,b (default phosphor green)")
    ap.add_argument("--font", help="monospace font file/name (default Consolas Bold -> DejaVu Sans Mono Bold)")
    ap.add_argument("--wav", help="sound file (default: <out>.wav)")
    ap.add_argument("--mux", action="store_true", help="put the shot's sound plus the clicks into the video")
    ap.add_argument("--sheet", help="contact sheet PNG of 12 frames over the push and the screen")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--replace", action="store_true", help="overwrite existing output")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    wav = Path(a.wav).resolve() if a.wav else out.with_suffix(".wav")
    for p in [out, wav] + ([Path(a.sheet)] if a.sheet else []):
        if p.exists() and not a.replace:
            raise SystemExit(f"{p} exists - nothing is overwritten (add a version to the name, or --replace)")
    W, H = video_size(a.video)
    fps = video_fps(a.video) or 24.0
    quad = load_quads(a)
    q0 = quad(0)
    qw = (np.linalg.norm(q0[1] - q0[0]) + np.linalg.norm(q0[2] - q0[3])) / 2
    qh = (np.linalg.norm(q0[3] - q0[0]) + np.linalg.norm(q0[2] - q0[1])) / 2
    k = min(W * 0.94 / qw, H * 0.94 / qh)
    rw, rh = qw * k, qh * k
    R = np.float32([[(W - rw) / 2, (H - rh) / 2], [(W + rw) / 2, (H - rh) / 2], [(W + rw) / 2, (H + rh) / 2],
                    [(W - rw) / 2, (H + rh) / 2]])
    scr = Screen(a, W, H, R)
    P, L = max(2, round(a.push * fps)), max(0, round(a.lead * fps))
    tail = round(scr.end * fps)
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    enc = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", f"{fps:g}", "-i", "-", *h264(crf=15), "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    buf, n_src, keep = deque(), 0, []

    def emit(img, idx):
        enc.stdin.write(img.tobytes())
        if a.sheet:                              # small copies of the frames near the end only
            keep.append((idx, cv2.resize(img, (480, round(480 * H / W)), interpolation=cv2.INTER_AREA)))
            if len(keep) > P + L + tail + 2 * round(fps):
                keep.pop(0)
    for fr in frames(a.video, a.t0, a.t1, W, H):
        buf.append((n_src, fr))
        n_src += 1
        if len(buf) > P + L:
            i, f0 = buf.popleft()
            emit(f0, i)
    if n_src < P + 1:
        raise SystemExit(f"the shot has {n_src} frames - fewer than the push ({P}) needs")
    for i, fr in buf:                            # the last L + P frames: lead, then the push
        t = (i - n_src) / fps              # screen time (negative before the arrival)
        j = i - (n_src - P)                # 0..P-1 in the push
        if j < 0:
            emit(lead_frame(fr, quad(i), R, scr.image(t), W, H), i)
        else:
            emit(push_frame(fr, quad(i), R, smooth((j + 1) / P), scr.image(t), W, H, True), i)
    for n in range(tail):
        emit(scr.final(n / fps), n_src + n)
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg could not encode the outro")
    total = (n_src + tail) / fps
    pcm = sound(scr, n_src / fps, total, a.seed)
    wtmp = wav.with_name(wav.stem + ".tmp.wav")
    with wave.open(str(wtmp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    os.replace(wtmp, wav)
    if a.mux:
        mtmp = out.with_name(out.stem + ".mux" + out.suffix)
        r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(tmp), "-ss", f"{a.t0:.4f}", "-i", a.video, "-i", str(wav),
                            "-filter_complex", "[1:a]apad[s];[s][2:a]amix=inputs=2:normalize=0:duration=longest[a]",
                            "-map", "0:v", "-map", "[a]", "-t", f"{total:.4f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                            str(mtmp)])
        if r.returncode != 0:                   # the shot has no sound: the clicks alone
            r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(tmp), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                                "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", str(mtmp)])
        if r.returncode != 0:
            raise SystemExit("ffmpeg could not put the sound into the outro")
        os.replace(mtmp, tmp)
    os.replace(tmp, out)
    arrive = n_src / fps
    print(f"{out}  {n_src} frames of the shot (push over the last {P}) + {tail} frames on the screen = {total:.2f} s")
    print(f"{wav}  arrival {arrive:.3f} s, enter {'-' if scr.enter is None else f'{arrive + scr.enter:.3f}'} s, "
          f"rain {'-' if scr.rain_at is None else f'{arrive + scr.rain_at:.3f}'} s, off {arrive + scr.off:.3f} s")
    print("keys " + " ".join(f"{arrive + t:.3f}" for t in scr.keys))
    if a.sheet:
        pick = [img for idx, img in keep]
        sel = [pick[round(x)] for x in np.linspace(0, len(pick) - 1, 12)]
        th = round(480 * H / W)
        sh = Image.new("RGB", (4 * 480, 3 * th))
        for i, img in enumerate(sel):
            sh.paste(Image.fromarray(img), (i % 4 * 480, i // 4 * th))
        sh.save(a.sheet)
        print(f"{a.sheet}: 12 frames over the last {len(pick) / fps:.1f} s (push, screen, switch-off)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
