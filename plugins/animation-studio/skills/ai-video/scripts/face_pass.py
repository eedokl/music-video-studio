# /// script
# requires-python = "==3.12.*"
# dependencies = ["mediapipe==1.2.3", "numpy==2.5.4", "onnxruntime==1.32.0", "opencv-python-headless==5.0.0.93"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Far-face pass: rebuild a small face in a finished clip with LTX-2.3 and the Lightricks pixel upscaler IC-LoRA.

LTX-2.3 (and 2.5, same encoder) works on a 32x smaller latent grid. A face under ~90 px at 1024x576 lies on 1-3 grid
cells and is invented anew in every frame: smeared, half-closed, crooked eyes, while the start image was clean. This
pass (test "D2" of "Du bist die Maschine", 2026-11-25; five ways compared, see claudia-music-video lessons.md):
  1. track the face (MediaPipe, also in cut-outs around the last position - its detector misses faces under ~1/10 of
     the picture width; optional tracker="retinaface": face_track_retina.py, CPU PyTorch in its own uv environment,
     for faces under ~40 px, profiles, crowds, fast pans), smooth it, a square crop that follows the face size (face ~ 1/FACTOR of the crop) -> 512 px
  2. LTX-2.3 generates the crop anew at 1024 px from full noise, guided by the crop itself (IC-LoRA "pixel spatial
     upscaler x2", 8 distilled steps), with the clean face of the START IMAGE pinned on frame 0 (identity anchor) and
     the shot's vocals riding along (the lips stay in time: r 0.68 against 0.65 on the test shot)
  2b. before that, two checks on the CPU: the anchor must show the face the clip starts with (anchor_check), and
     the track must stay on one person (identity_check, ArcFace via face_id.py when face_id_model is configured):
     where it goes over to someone else the pass stops and the original is kept from that frame on
  3. the result is colour-matched to the original crop (LAB mean/std in the face ellipse) and blended back with a
     feathered ellipse - hair, body and background stay the original pixels; where the take comes close (face over
     SMALL px) the pass fades out to the original by FADE_TO px: a near face is fine in the clip, the pass only added
     freckles and make-up there
Costs ~1.6 s GPU per frame (a 7-s clip 4-6 min) + ~30 s CPU. Side effects seen: the face looks a little more
made-up (eyeliner, fuller lips), a hair streak near the face can widen, more skin texture - compare with the clip.

Needs: ComfyUI with the LTX-2.3 checkpoint (role ltx23) and the LoRA file of role ltx23_upscale_x2 (assets/models.json,
models/loras), the clip's json (image = start image, audio = vocals, prompt), config face_landmarker, ffmpeg.

  uv run face_pass.py who <clip.mp4> [...] [--ref face.jpg] [--hint x y] [--any-face]   lead check only (CPU): is
        the tracked face the person the pass is for? (fix runs the same check first and stops on a wrong face)
  uv run face_pass.py still <start.png> [...] [--width 1344]   face widths in start images before the take is made
  uv run face_pass.py measure <clip.mp4> [...] [--tracker auto|retinaface]   face width (px, scaled to 1024 wide)
  uv run face_pass.py anchor <clip.mp4> --ref face.jpg [--tracker solo] [--variants 3]   when the start image does not
        show the pose of frame 0 (h3-motion and reference takes): paints the reference face onto the clip's own first
        face crop (Qwen-Image 2.1, about 15 s per picture), measures the variants, prints the best -> LOOK at it, then:
  uv run face_pass.py fix <clip.mp4> [-o out.mp4] [--hint x y] [--seed 7] [--redo] [--tracker retinaface|solo]
        [--anchor painted.png] [--person "a woman with a black bob, blue eyes"]
        -> <clip>_g.mp4 + json (the clip's json plus "face_fix") + <clip>_g.sheet.jpg (top original, bottom fixed);
           the generated crop is kept in <clip dir>/face_pass/<clip stem>/pass_<seed>.mp4 - a second call only
           blends it in again (no GPU) unless --redo
  from face_pass import measure, fix
--tracker solo: a dance or a jump with ONE person in the picture. RetinaFace without the "someone else's face" jump
limit: on a dance take (2026-12-29) the other two kept the face in 56 and 90 of 124 frames, solo in 121.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import clips  # noqa: E402
from cvio import imread, video_capture  # noqa: E402
from mouth import landmarker_model  # noqa: E402

SIZE = 512             # crop side fed to LTX (the result comes back at 2 x SIZE)
FACTOR = 3.4           # crop side = face width x FACTOR: the head needs context (2.6 squeezed the face in one test)
SMALL = 85             # face width (px at 1024 wide, 10th percentile of the take) below which a face counts as "far"
FADE_TO = 130          # face width from which the original clip is shown again (soft blend between SMALL and this)
SEED = 7
STILL_NEAR = 110       # `still`: largest face in a start image under this (px at 1344 wide) = a hint, not a rule: an
                       # H3 dev take likely comes out soft there (measured 2026-12-20: "Drück auf Start" 90-120 px fine
                       # raw; "Schrei den Regen an" / "Nachtschicht im Spiegel" 33-60 px soft, face pass on most takes)
ANCHOR_R = 0.70        # anchor check: grey correlation (64 px) of the start-image crop with the clip's own first face crop;
                       # measured 2026-12-19 on 51 takes: fitting anchors 0.71-1.00, broken first frames at 0.03-0.66
TRACKERS = ("mediapipe", "retinaface", "solo")
SOLO_OTHERS = 0.05     # solo: a second face of similar size in more than this share of the frames = not a solo, stop
AUTO_HITS = 0.9        # "auto": MediaPipe found the face in fewer frames than this share ...
AUTO_NEAR = 110        # ... and the face's small part is under this (px) - near the "far" line: ask RetinaFace
MEASURE_V = 2          # bump when the tracking changes: cached <clip>.face.json files are measured again
SAME_MIN = 0.15        # identity check: ArcFace similarity to the face of the first frames below this ...
SAME_RUN = 4           # ... in this many measured frames in a row = the track went over to another person
SAME_STEP = 6          # every n-th frame is measured (CPU, ~0.3 s each)
LEAD_MIN = 0.15        # lead check: tracked face vs the lead's reference under this = someone else, nothing rendered
LEAD_MARGIN = 0.08     # ... another face of the first frame this much more like the reference = track that one
# measured 2026-12-20 on 8 takes of "Drück auf Start": the track that jumped from the woman to the man beside her fell
# to -0.03..0.08 and stayed there; the right face turning away, singing or in a profile never went under 0.22
CKPT, GEMMA, UPSCALER = "ltx23", "gemma3_te", "ltx23_upscale_x2"
SIGMAS = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
EYES = ("Sharp, detailed, symmetric eyes with clear irises and natural eyelids, steady gaze, natural skin texture, "
        "natural light make-up.")
# eyeshadow / glitter: under coloured club light the pass invented make-up (maschine_dance s06 glitter eyeshadow,
# s08 strong eye make-up - 2 of 9 fixes dropped; natural light: 3 of 3 fine)
NEG_EYES = ("blurry eyes, smeared eyes, asymmetric eyes, crossed eyes, half-closed eyes, heavy eyeliner, heavy make-up, "
            "eyeshadow, coloured eyeshadow, glitter, glitter make-up, smoky eyes, deformed face")
_state = {}


# ---------------------------------------------------------------- tracking

def read_frames(path):
    cap = video_capture(path)
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        out.append(f)
    cap.release()
    return out


def _landmarker():
    if "lm" not in _state:
        from mediapipe.tasks.python import BaseOptions, vision
        _state["lm"] = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=landmarker_model()), num_faces=4,
            min_face_detection_confidence=0.4, min_face_presence_confidence=0.4))
    return _state["lm"]


def _faces(bgr, x=0, y=0, side=None, to=SIZE):
    """Faces in a square window (x, y, side) of the picture, scaled up to `to` px first: [(cx, cy, width)] in picture
    pixels. width = horizontal extent of the face mesh (cheek to cheek)."""
    import cv2
    import mediapipe as mp
    H, W = bgr.shape[:2]
    if side is None:
        win, k = bgr, 1.0
    else:
        win = bgr[y:y + side, x:x + side]
        k = to / side
        win = cv2.resize(win, (to, to), interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
    h, w = win.shape[:2]
    r = _landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB,
                                      data=np.ascontiguousarray(cv2.cvtColor(win, cv2.COLOR_BGR2RGB))))
    out = []
    for f in r.face_landmarks or []:
        p = np.array([[q.x * w, q.y * h] for q in f], np.float32)
        lo, hi = p.min(0), p.max(0)
        out.append((x + (lo[0] + hi[0]) / 2 / k, y + (lo[1] + hi[1]) / 2 / k, (hi[0] - lo[0]) / k))
    return out


def _window(cx, cy, side, W, H):
    side = int(min(side, W, H))
    return (int(min(max(cx - side / 2, 0), W - side)), int(min(max(cy - side / 2, 0), H - side)), side)


def _first(bgr, hint=None):
    """(the lead face, number of faces) of the first frame, among all faces found (_all_faces)."""
    H, W = bgr.shape[:2]
    return _choose(_all_faces(bgr), hint, W, H)


def _all_faces(bgr):
    """[(cx, cy, width)] of every face in the picture: whole picture + overlapping cut-outs, doubles dropped."""
    H, W = bgr.shape[:2]
    found = _faces(bgr)
    side = int(min(H, W) * 0.5)
    for y in np.linspace(0, H - side, 3).astype(int):
        for x in np.linspace(0, W - side, max(2, int(np.ceil(2 * W / side)) - 1)).astype(int):
            for c in _faces(bgr, int(x), int(y), side):
                if all(abs(c[0] - o[0]) + abs(c[1] - o[1]) > 0.5 * max(c[2], o[2]) for o in found):
                    found.append(c)
    return found


def _choose(found, hint, W, H):
    """(the lead face, number of faces) among the faces of the first frame."""
    if not found:
        return None, 0
    if hint is None:                     # several faces: the lead is framed near the middle (two-shots, people around)
        big = max(c[2] for c in found)
        found = [c for c in found if c[2] >= 0.5 * big]
        hint = (0.5, 0.35)
    hx, hy = hint[0] * W, hint[1] * H
    return min(found, key=lambda c: abs(c[0] - hx) + abs(c[1] - hy)), len(found)


def still_faces(image, width=1344):
    """Faces of a start image, widths scaled to the take's width (H3 dev = 1344): [(width px, cx 0-1, cy 0-1)], the
    largest first. Whole picture + overlapping cut-outs, so faces far under 1/10 of the width are found too."""
    bgr = imread(image)
    if bgr is None:
        raise SystemExit(f"cannot read {image}")
    H, W = bgr.shape[:2]
    found = _all_faces(bgr)
    k = width / W
    return [(round(w * k), round(cx / W, 2), round(cy / H, 2)) for cx, cy, w in sorted(found, key=lambda f: -f[2])]


def retina_faces(clip):
    """All faces of every frame from RetinaFace (face_track_retina.py in its own uv environment, CPU):
    [[(cx, cy, width), ...] per frame]. Cached next to the clip (<clip>.retina.json)."""
    import config
    clip = Path(clip)
    cf = clip.with_suffix(".retina.json")
    if not (cf.exists() and cf.stat().st_mtime >= clip.stat().st_mtime):
        script = Path(__file__).resolve().parent / "face_track_retina.py"
        subprocess.run(config.script_cmd(script) + [str(clip), "-o", str(cf)], check=True)
    return [[tuple(d[:3]) for d in f] for f in json.loads(cf.read_text(encoding="utf-8"))["frames"]]


def _smooth(boxes, win):
    n = len(boxes)
    idx = [i for i, b in enumerate(boxes) if b]
    arr = np.array([boxes[i] for i in idx], float)
    full = np.stack([np.interp(range(n), idx, arr[:, k]) for k in range(3)], 1)
    if n < 3:
        return full
    win = min(win, n - (1 - n % 2))
    k = np.ones(win) / win
    pad = np.pad(full, ((win // 2, win // 2), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, j], k, mode="valid") for j in range(3)], 1)


def track(frames, hint=None, factor=FACTOR, dets=None):
    """Per frame {x0, y0, side, face} of a square crop around the face; None when no face is found at all.
    MediaPipe: the search window follows the last position (6 face widths, at least 160 px), so a small face is found
    at 512 px. dets = all faces per frame from another tracker (retina_faces) instead - same choice and smoothing."""
    H, W = frames[0].shape[:2]
    first = (lambda i: _choose(dets[i], hint, W, H)) if dets else (lambda i: _first(frames[i], hint))
    prev, n_first = first(0)
    if prev is None:
        for i in range(1, min(12, len(frames))):                # face hidden at the very start: try a few frames
            prev, n_first = first(i)
            if prev:
                break
    if prev is None:
        return None
    boxes = []
    for i, f in enumerate(frames):
        if dets:
            found = dets[i] if i < len(dets) else []
        else:
            x, y, s = _window(prev[0], prev[1], max(6 * prev[2], 160), W, H)
            found = _faces(f, x, y, s)
        best = min(found, key=lambda c: abs(c[0] - prev[0]) + abs(c[1] - prev[1])) if found else None
        if best and abs(best[0] - prev[0]) + abs(best[1] - prev[1]) > max(60, 1.2 * prev[2]):
            best = None                                         # someone else's face
        if best:
            prev = best
        boxes.append(best)
    hits = sum(b is not None for b in boxes)
    if hits < max(3, len(frames) // 4):
        return None
    return _rows(_smooth(boxes, 9), factor, W, H, hits, n_first)


def _rows(tr, factor, W, H, hits, n_first):
    """Smoothed face boxes -> the square crop of every frame + the numbers of the track."""
    fw = _smooth([tuple(t) for t in tr], 25)[:, 2]              # face size changes slowly: no zoom pumping
    rows = []
    for (cx, cy, _), w in zip(tr, fw):
        side = int(np.clip(round(w * factor), 64, min(W, H)))
        x0 = int(round(min(max(cx - side / 2, 0), W - side)))
        y0 = int(round(min(max(cy - side * 0.45, 0), H - side)))
        rows.append(dict(x0=x0, y0=y0, side=side, face=round(float(w), 1)))
    return dict(rows=rows, hits=hits, faces_first=n_first, W=W, H=H, frames=len(rows),
                face=round(float(np.median(fw)) * 1024 / W, 1), low=round(float(np.percentile(fw, 10)) * 1024 / W, 1))


def solo_track(frames, dets, hint=None, factor=FACTOR):
    """track() for ONE person who moves fast (dance, jump): every detection counts, however far the face jumped since
    the frame before, and the smoothing is short (3 frames) so the crop does not lag behind. A second face as large
    as half the lead's in more than SOLO_OTHERS of the frames stops it."""
    H, W = frames[0].shape[:2]
    dets = [dets[i] if i < len(dets) else [] for i in range(len(frames))]
    others = sum(sum(c[2] >= 0.5 * max(q[2] for q in d) for c in d) > 1 for d in dets if d)
    if others > SOLO_OTHERS * len(frames):
        raise SystemExit(f"tracker solo: a second face in {others} of {len(frames)} frames - solo is for one person; use "
                         "retinaface with --hint")
    prev, boxes = None, []
    for d in dets:
        best = None
        if d:
            best = _choose(d, hint, W, H)[0] if prev is None else min(
                d, key=lambda c: abs(c[0] - prev[0]) + abs(c[1] - prev[1]))
            prev = best
        boxes.append(best)
    hits = sum(b is not None for b in boxes)
    if hits < max(3, len(frames) // 4):
        return None
    return _rows(_smooth(boxes, 3), factor, W, H, hits, len(dets[0]))


def _track(clip, frames, hint, tracker):
    if tracker not in TRACKERS:
        raise SystemExit(f"unknown face tracker {tracker!r} - one of {', '.join(TRACKERS)}")
    if tracker == "solo":
        return solo_track(frames, retina_faces(clip), hint)
    return track(frames, hint, dets=retina_faces(clip) if tracker == "retinaface" else None)


def measure_auto(clip, hint=None, tracker="auto", log=print):
    """(measure, tracker used). tracker "auto": MediaPipe, and RetinaFace only where MediaPipe found no face or lost it
    (face in < AUTO_HITS of the frames) while the face is near the far line (small part < AUTO_NEAR px) - there a
    profile or a turned head can decide "far" or not. A near face MediaPipe loses for a moment stays with MediaPipe."""
    if tracker != "auto":
        return measure(clip, hint, tracker), tracker
    m = measure(clip, hint)
    lost = m["face"] is None or (m.get("frames") and m["hits"] < AUTO_HITS * m["frames"] and m["low"] < AUTO_NEAR)
    if not lost:
        return m, "mediapipe"
    why = "no face" if m["face"] is None else f"face in {m['hits']}/{m['frames']} frames, small part {m['low']:.0f} px"
    log(f"  {Path(clip).name}: MediaPipe {why} - measuring again with RetinaFace (CPU)")
    r = measure(clip, hint, "retinaface")
    return (r, "retinaface") if r["face"] is not None else (m, "mediapipe")


def measure(clip, hint=None, tracker="mediapipe"):
    """{"face": median face width, "low": 10th percentile (px scaled to a 1024-wide picture; None = no face found),
    "hits": frames with a face, "far": low < SMALL}. A face that grows during the take counts by its small part.
    Cached next to the clip (<clip>.face.json, other trackers <clip>.face.<tracker>.json)."""
    clip = Path(clip)
    cf = clip.with_suffix(".face.json" if tracker == "mediapipe" else f".face.{tracker}.json")
    if cf.exists() and cf.stat().st_mtime >= clip.stat().st_mtime:
        r = json.loads(cf.read_text(encoding="utf-8"))
        if r.get("v") == MEASURE_V and r.get("hint") == hint and r.get("tracker", "mediapipe") == tracker:
            return r
    frames = read_frames(clip)
    t = _track(clip, frames, hint, tracker)
    r = dict(v=MEASURE_V, face=t["face"] if t else None, low=t["low"] if t else None, hits=t["hits"] if t else 0,
             frames=len(frames), hint=hint, tracker=tracker)
    r["far"] = r["low"] is not None and r["low"] < SMALL
    cf.write_text(json.dumps(r), encoding="utf-8")
    return r


# ---------------------------------------------------------------- crop / paste

def lead_refs(meta, ref=None):
    """Reference pictures of the face the pass is for: --ref, else the clip json's "lead_ref", else the first
    character reference of a reference-mode take (minimax_ref.py: refs[0] = start image, refs[1] = Subject 1)."""
    if ref:
        refs = ref if isinstance(ref, (list, tuple)) else str(ref).split(";")
    elif meta.get("lead_ref"):
        refs = meta["lead_ref"] if isinstance(meta["lead_ref"], list) else [meta["lead_ref"]]
    else:
        refs = (meta.get("refs") or [])[1:2] if meta.get("kind", "").endswith("ref2va") else []
    return [str(p) for p in refs if Path(p).exists()]


def _vec_at(frame, cx, cy, w):
    """ArcFace unit vector of the face at (cx, cy, width) - a crop of FACTOR face widths, scaled to SIZE."""
    import cv2
    import face_id
    H, W = frame.shape[:2]
    x, y, s = _window(cx, cy, max(w * FACTOR, 64), W, H)
    fs = face_id.faces(cv2.resize(frame[y:y + s, x:x + s], (SIZE, SIZE), interpolation=cv2.INTER_CUBIC))
    return max(fs, key=lambda q: q[1])[0] if fs else None


def _tracked_sim(frames, rows, ref, upto=48):
    """Mean similarity of the tracked face to the reference over the first `upto` frames (None = no face read)."""
    sims = []
    for i in range(0, min(upto, len(frames), len(rows)), SAME_STEP):
        r = rows[i]
        v = _vec_at(frames[i], r["x0"] + r["side"] / 2, r["y0"] + r["side"] * 0.45, r["side"] / FACTOR)
        if v is not None:
            sims.append(float(v @ ref))
    return round(float(np.mean(sims)), 3) if sims else None


def who_sheet(frames, rows, out, label=""):
    """The tracked face at four points of the take (5, 35, 65, 95 %) - looked at before any GPU time is spent."""
    import cv2
    cells = []
    for x in (0.05, 0.35, 0.65, 0.95):
        i = min(int(len(rows) * x), len(rows) - 1)
        r = rows[i]
        s = r["side"]
        c = cv2.resize(frames[i][r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (200, 200), interpolation=cv2.INTER_AREA)
        cv2.putText(c, f"f{i}", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        cells.append(c)
    im = np.hstack(cells)
    if label:
        cv2.putText(im, label, (6, 192), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 214, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(out), im, [cv2.IMWRITE_JPEG_QUALITY, 90])


def lead_check(clip, frames, t, hint, meta, ref=None, tracker="mediapipe", any_face=False, log=print):
    """WHO is the pass for? Runs before every pass (CPU). "Nachtschicht im Spiegel" (2026-12-24): with several people
    in the picture the face nearest the middle was taken - in ~10 of 33 takes an extra, a colleague or the man beside
    her got the pass, the singer stayed soft. Now:
      - with a reference of the lead face (--ref / clip json lead_ref / Subject 1 of a reference take) and face_id:
        every face of the first frame is compared; if another face is clearly more like the reference than the
        tracked one, the track is made again on that face; a tracked face under LEAD_MIN stops the pass
      - without a reference: several faces and no --hint stop the pass (say which face: --hint x y, --ref, or
        --any-face to accept the face nearest the middle)
    Returns (t, info); info goes into the clip json. Always writes <clip dir>/face_pass/<stem>/who.jpg."""
    import face_id
    W, H = t["W"], t["H"]
    refs = lead_refs(meta, ref)
    info = dict(refs=[Path(r).name for r in refs], faces_first=t["faces_first"], hint=hint, sim=None, moved=False)
    if refs and face_id.available():
        rv = face_id.reference(refs)
        if rv is not None:
            if hint is None and t["faces_first"] > 1:
                i0 = next((i for i, r in enumerate(t["rows"]) if r), 0)
                cands = []
                for cx, cy, w in _all_faces(frames[i0]):
                    v = _vec_at(frames[i0], cx, cy, w)
                    if v is not None:
                        cands.append((float(v @ rv), cx, cy))
                now = _tracked_sim(frames, t["rows"], rv, upto=12)
                if cands:
                    best = max(cands)
                    if best[0] >= LEAD_MIN and (now is None or best[0] - now >= LEAD_MARGIN):
                        hint = [round(best[1] / W, 3), round(best[2] / H, 3)]
                        log(f"  lead check: the tracked face looks less like {info['refs'][0]} ({now}) than the face "
                            f"at {hint[0]:.2f},{hint[1]:.2f} ({best[0]:.2f}) - tracking that one")
                        t2 = _track(clip, frames, hint, tracker)
                        if t2 is not None:
                            t, info["moved"], info["hint"] = t2, True, hint
            info["sim"] = _tracked_sim(frames, t["rows"], rv)
        else:
            log(f"  lead check: no face found in the reference {refs}")
    who = clip.parent / "face_pass" / clip.stem / "who.jpg"
    who_sheet(frames, t["rows"], who, f"{clip.stem}  sim {info['sim']}" if info["sim"] is not None else clip.stem)
    if info["sim"] is not None:
        if info["sim"] < LEAD_MIN and not any_face:
            raise SystemExit(f"{clip.name}: lead check - the tracked face is not {info['refs'][0]} (similarity "
                             f"{info['sim']} < {LEAD_MIN}; sheet {who}). Give --hint x y on the right face or --ref "
                             f"with the person the pass is for; nothing rendered")
        log(f"  lead check: tracked face vs {info['refs'][0]}: {info['sim']} ({who.name})")
    elif t["faces_first"] > 1 and hint is None and not any_face:
        raise SystemExit(f"{clip.name}: lead check - {t['faces_first']} faces in the first frame and no reference to "
                         f"say which one (sheet {who}). Give --ref <the person's face>, --hint x y, or --any-face for "
                         f"the face nearest the middle; nothing rendered")
    elif t["faces_first"] > 1 and hint is None:
        log(f"  lead check: {t['faces_first']} faces, --any-face: the one nearest the middle ({who.name})")
    return t, info


def identity_check(frames, rows, log=print):
    """Does the track stay on one person? With two people close together (a two-shot, someone leaning in) the tracker
    can go over to the other face when the first one turns away - the anchor check (frame 0) passes and the pass
    then paints the start face onto the other person (S24 of "Drück auf Start": woman -> man from frame ~100).
    ArcFace (face_id.py, config face_id_model) on every SAME_STEP-th crop, against the mean of the first 24 frames.
    Returns {"switch": first frame of the other person or None, "min": lowest similarity, "skipped": reason};
    without a face_id model the check is skipped and says so."""
    import cv2
    import face_id
    if not face_id.available():
        log("  identity check skipped: no face_id_model configured (check_tools.py --set face_id_model=...) - "
            "with two people in the picture look at the sheet for a jump to the other face")
        return dict(switch=None, min=None, skipped="no face_id_model")
    sims = []
    for i in range(0, min(len(frames), len(rows)), SAME_STEP):
        r = rows[i]
        s = r["side"]
        c = cv2.resize(frames[i][r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
        fs = face_id.faces(c)
        sims.append((i, max(fs, key=lambda q: q[1])[0] if fs else None))   # the crop is centred on the tracked face
    first = [v for i, v in sims if i < 24 and v is not None]
    if not first:
        log("  identity check skipped: no face for ArcFace in the first 24 frames")
        return dict(switch=None, min=None, skipped="no face at the start")
    ref = np.mean(first, 0)
    ref /= np.linalg.norm(ref) + 1e-9
    vals = [(i, float(v @ ref)) for i, v in sims if v is not None]
    run, switch, last_same = [], None, 0
    for i, k in vals:
        run = run + [i] if k < SAME_MIN else []
        if k >= SAME_MIN:
            last_same = i
        if len(run) >= SAME_RUN:
            switch = last_same + SAME_STEP      # the frames without a face before the other person are lost too
            break
    low = min(k for _, k in vals)
    if switch is not None:
        log(f"  IDENTITY CHECK: the track goes over to another person (first person last seen at frame {last_same}, "
            f"similarity under {SAME_MIN} in {SAME_RUN} measured frames in a row from frame {run[0]}) - the pass stops "
            f"at frame {switch}, the original is kept from there on; look at the sheet, maybe use the original take "
            f"or --hint")
    else:
        log(f"  identity check: one person all through (lowest similarity {low:.2f})")
    return dict(switch=switch, min=round(low, 3), skipped=None)


def _writer(out, w, h, fps, audio_from=None):
    from media import ffmpeg
    cmd = [ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps),
           "-i", "-"]
    if audio_from:
        cmd += ["-i", str(audio_from), "-map", "0:v", "-map", "1:a?", "-c:a", "copy", "-shortest"]
    cmd += ["-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p", str(out)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def pass_length(n):
    """LTX renders 8k+1 frames and cuts every other length down: 124 frames came back as 121 and the last three showed
    the old face. The pass renders the next length up instead."""
    return (n - 1 + 7) // 8 * 8 + 1


def write_crop(frames, rows, out, fps):
    """The face crop as a clip of pass_length() frames; the extra ones play the end backwards and are not used."""
    import cv2
    n = min(len(frames), len(rows))
    order = list(range(n)) + [max(n - 2 - i, 0) for i in range(pass_length(n) - n)]
    frames, rows = [frames[i] for i in order], [rows[i] for i in order]
    p = _writer(out, SIZE, SIZE, fps)
    for f, r in zip(frames, rows):
        s = r["side"]
        p.stdin.write(cv2.resize(f[r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (SIZE, SIZE),
                                 interpolation=cv2.INTER_LANCZOS4).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed writing the face crop")


def start_crop(image, rows, W, H, out):
    import cv2
    im = imread(image)
    if im is None:
        raise SystemExit(f"start image not readable: {image}")
    im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LANCZOS4)
    r = rows[0]
    s = r["side"]
    cv2.imwrite(str(out), cv2.resize(im[r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (SIZE, SIZE),
                                     interpolation=cv2.INTER_LANCZOS4))


def anchor_check(frame0, rows, out, log=print):
    """The anchor must show the face the clip starts with. A reference take (or a take whose first frame is not the
    start image) can put another pose or plain background there, and the pinned first frame then drags a wrong face
    through the first 5-10 frames. Compares the anchor with the clip's own first face crop BEFORE anything is
    rendered; below ANCHOR_R the clip's own crop becomes the anchor (neutral: no broken start, less identity help).
    Returns {"r": correlation, "source": "start image" | "clip"}."""
    import cv2
    r = rows[0]
    s = r["side"]
    own = cv2.resize(frame0[r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (SIZE, SIZE), interpolation=cv2.INTER_LANCZOS4)
    g = lambda x: cv2.resize(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), (64, 64), interpolation=cv2.INTER_AREA).astype(np.float64)
    a, b = g(imread(out)).ravel(), g(own).ravel()
    k = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0
    if k < ANCHOR_R:
        cv2.imwrite(str(out), own)
        log(f"  anchor check: the start image's face crop does not fit the first frame (r {k:.2f} < {ANCHOR_R}) - "
            f"the clip's own first face crop is the anchor")
        return dict(r=round(k, 3), source="clip")
    log(f"  anchor check: ok (r {k:.2f})")
    return dict(r=round(k, 3), source="start image")


def first_crop(frame0, rows, size=1024):
    import cv2
    r = rows[0]
    s = r["side"]
    return cv2.resize(frame0[r["y0"]:r["y0"] + s, r["x0"]:r["x0"] + s], (size, size), interpolation=cv2.INTER_LANCZOS4)


ANCHOR_PROMPT = ("Sharp photo of the person of image 2 in the exact pose, framing, head size, head position, clothes, light and "
                 "background of image 1. Keep the composition of image 1 unchanged. The face is the face of image 2: the "
                 "same eyes, skin, nose, jaw and lips, lips only slightly parted. Hair and hair accessories exactly where "
                 "they are in image 1. In focus, natural skin.")
ANCHOR_SAME = 0.40      # ArcFace similarity a painted anchor must reach (pilot: 0.88-0.94)


def best_anchor(rated):
    """[(path, r, sim or None)] -> the path that lies best on the clip's first crop among those that fit it (ANCHOR_R)
    and show the reference face (ANCHOR_SAME; sim None = no face_id_model, not judged); None when none does."""
    ok = [x for x in rated if x[1] >= ANCHOR_R and (x[2] is None or x[2] >= ANCHOR_SAME)]
    return max(ok, key=lambda x: x[1])[0] if ok else None


def paint_anchor(clip, ref, tracker="solo", hint=None, variants=3, seed=1, prompt=ANCHOR_PROMPT, log=print):
    """An anchor for takes that do not begin with their start image: the clip's own first face crop with the face of
    ref, by qwen21.py (research licence, see there). Writes face_pass/<clip>/first.png + anchor_v<n>.png (older ones
    are kept) -> path of the best or None. The pose must fit frame 0 and the face the reference - look at it anyway."""
    import cv2
    import face_id
    clip = Path(clip)
    if not Path(ref).is_file():
        raise SystemExit(f"no reference picture {ref}")
    frames = read_frames(clip)
    t = _track(clip, frames, hint, tracker)
    if t is None:
        raise SystemExit(f"{clip.name}: no face found to track")
    work = clip.parent / "face_pass" / clip.stem
    work.mkdir(parents=True, exist_ok=True)
    first = work / "first.png"
    cv2.imwrite(str(first), first_crop(frames[0], t["rows"]))
    import qwen21
    rv = face_id.reference([str(ref)]) if face_id.available() else None
    old = [int(m.group(1)) for p in work.glob("anchor_v*.png") if (m := re.fullmatch(r"anchor_v(\d+)", p.stem))]
    rated = []
    for i in range(variants):
        out = work / f"anchor_v{max(old, default=0) + 1 + i}.png"
        qwen21.edit([first, ref], prompt, out, 1024, 1024, seed + i)
        im = imread(out)
        fs = face_id.faces(im) if rv is not None else []
        sim = None if rv is None else round(float(max(fs, key=lambda q: q[1])[0] @ rv), 2) if fs else 0.0
        rated.append((out, round(_likeness(im, first_crop(frames[0], t["rows"])), 2), sim))
        log(f"  {out.name}: fits frame 0 r {rated[-1][1]}, face like the reference {sim}")
    best = best_anchor(rated)
    log(f"  best: {best} - look at it next to {first.name}, then fix --anchor" if best else
        f"  none fits (r >= {ANCHOR_R}, face >= {ANCHOR_SAME}) - another --seed or a sharper --ref")
    return best


def _likeness(a, b):
    """Grey correlation of two pictures at 64 px."""
    import cv2
    a, b = (cv2.resize(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), (64, 64), interpolation=cv2.INTER_AREA).astype(
        np.float64).ravel() for x in (a, b))
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0


def given_anchor(anchor, frame0, rows, out, log=print):
    """--anchor: the picture becomes the anchor or the pass stops - never a silent change to the clip's own face."""
    import cv2
    im = imread(anchor)
    if im is None:
        raise SystemExit(f"anchor not readable: {anchor}")
    im = cv2.resize(im, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    k = _likeness(im, first_crop(frame0, rows, SIZE))
    if k < ANCHOR_R:
        raise SystemExit(f"the anchor {Path(anchor).name} does not fit the clip's first face crop (r {k:.2f} < {ANCHOR_R}) - "
                         "made with another --tracker? `face_pass.py anchor` paints one; nothing rendered")
    cv2.imwrite(str(out), im)
    log(f"  anchor check: {Path(anchor).name} fits (r {k:.2f})")
    return dict(r=round(k, 3), source=str(anchor))


def _mask(side):
    import cv2
    m = np.zeros((side, side), np.float32)
    cv2.ellipse(m, (side // 2, int(side * 0.47)), (int(side * 0.30), int(side * 0.38)), 0, 0, 360, 1.0, -1)
    k = max(3, int(side * 0.12) | 1)
    return cv2.GaussianBlur(m, (k, k), 0)[..., None]


def _match(src, ref, m):
    import cv2
    a = cv2.cvtColor(src, cv2.COLOR_BGR2LAB).astype(np.float32)
    b = cv2.cvtColor(ref, cv2.COLOR_BGR2LAB).astype(np.float32)
    w = m[..., 0] > 0.5
    for c in range(3):
        sa, sb = a[..., c][w], b[..., c][w]
        a[..., c] = (a[..., c] - sa.mean()) / (sa.std() + 1e-5) * sb.std() + sb.mean()
    return cv2.cvtColor(np.clip(a, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)


def weight(face):
    """How much of the pass is shown at a face width (px at 1024 wide): all of it while the face is far, fading out
    to the original clip by FADE_TO - a near face is fine in the original, the pass only adds freckles and make-up
    there (a take zooming in from 78 to 225 px, 2026-11-25)."""
    return float(np.clip((FADE_TO - face) / (FADE_TO - SMALL), 0.0, 1.0))


def stop_weight(i, stop, fade=SAME_STEP):
    """1 before the frame `stop` (identity switch), fading to 0 over `fade` frames before it; 1 when stop is None."""
    if stop is None:
        return 1.0
    return float(np.clip((stop - i) / fade, 0.0, 1.0))


def paste(clip, frames, rows, crops, out, fps, stop=None):
    """Blend the processed crops back into the clip frames (colour-matched, feathered ellipse); the clip's own sound
    track (if any) is copied. stop = frame from which the original is kept (identity switch)."""
    import cv2
    H, W = frames[0].shape[:2]
    tmp = Path(out).with_name(Path(out).stem + ".encoding.mp4")
    p = _writer(tmp, W, H, fps, audio_from=clip)
    n = min(len(frames), len(crops))
    for i, f in enumerate(frames):
        k = weight(rows[i]["face"] * 1024 / W) * stop_weight(i, stop) if i < n else 0.0
        if k > 0:
            r, f = rows[i], f.copy()
            s, x0, y0 = r["side"], r["x0"], r["y0"]
            m = _mask(s)
            orig = f[y0:y0 + s, x0:x0 + s]
            new = _match(cv2.resize(crops[i], (s, s), interpolation=cv2.INTER_AREA), orig, m)
            m = m * k                                           # fade only after the colour match (it reads m > 0.5)
            f[y0:y0 + s, x0:x0 + s] = (new * m + orig * (1 - m)).astype(np.uint8)
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed writing the face-fixed clip")
    tmp.replace(out)
    return n


def sheet(before, after, rows, out, cols=7, cell=200):
    """Before/after sheet: tight face crops at `cols` frames, top row the clip, bottom row the pass."""
    import cv2
    n = min(len(before), len(after))
    idx = np.linspace(2, n - 3, cols).astype(int)
    lines = []
    for fr in (before, after):
        cells = []
        for i in idx:
            r = rows[i]
            t = int(r["side"] * 0.6)
            x, y = r["x0"] + (r["side"] - t) // 2, r["y0"] + int(r["side"] * 0.12)
            c = cv2.resize(fr[i][y:y + t, x:x + t], (cell, cell), interpolation=cv2.INTER_CUBIC)
            cv2.putText(c, f"f{i}", (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(c)
        lines.append(np.hstack(cells))
    cv2.imwrite(str(out), np.vstack(lines), [cv2.IMWRITE_JPEG_QUALITY, 90])


# ---------------------------------------------------------------- LTX workflow

def crop_prompt(meta, person=None):
    """Prompt for the face crop from the clip's prompt: the person, the sung words, sharp eyes - no scene, no framing.
    person: the description to use instead of the one found in the clip's prompt."""
    p = meta.get("prompt", "")
    m = re.search(r"\b(an? (?:woman|man|girl|boy)\b.*?)(?:, (?:she|he) |\. )", p)
    person = person or (m.group(1).rstrip(" ,") if m else "the person")
    he = bool(re.match(r"an? (man|boy)\b", person))
    w = re.search(r'words "([^"]+)"', p)
    sing = (f' {"He" if he else "She"} sings the words "{w.group(1)}", {"his" if he else "her"} lips clearly form every '
            f'word.') if w else ""
    return f"Close-up portrait of {person}, the face fills the frame.{sing} {EYES} Cinematic photographic 35mm film look."


def workflow(video, img, wav, frames, prompt, neg, seed, prefix, lora_strength=1.0):
    """The crop video is the IC-LoRA reference (half size); the clip is generated at 2 x SIZE from full noise with
    the start-image face on frame 0 and the vocals fixed (audio latent noise mask 0)."""
    import comfy_models
    ckpt = comfy_models.file(CKPT)
    big = 2 * SIZE
    dur = frames / clips.LTX_FPS
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "LTXAVTextEncoderLoader", "inputs": {"text_encoder": comfy_models.file(GEMMA),
                                                                "ckpt_name": ckpt, "device": "default"}},
        "3": {"class_type": "LTXVAudioVAELoader", "inputs": {"ckpt_name": ckpt}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": comfy_models.file(UPSCALER),
                                                             "strength_model": lora_strength}},
        "5": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "6": {"class_type": "GetVideoComponents", "inputs": {"video": ["5", 0]}},
        "8": {"class_type": "GetICLoRAParameters", "inputs": {"iclora_model": ["4", 0]}},
        "10": {"class_type": "LoadImage", "inputs": {"image": img}},
        "11": {"class_type": "ImageScale", "inputs": {"image": ["10", 0], "upscale_method": "lanczos", "width": big,
                                                      "height": big, "crop": "center"}},
        "12": {"class_type": "LTXVPreprocess", "inputs": {"image": ["11", 0], "img_compression": 18}},
        "20": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "21": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": neg}},
        "22": {"class_type": "LTXVConditioning", "inputs": {"positive": ["20", 0], "negative": ["21", 0],
                                                           "frame_rate": float(clips.LTX_FPS)}},
        "30": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": big, "height": big, "length": frames,
                                                               "batch_size": 1}},
        "31": {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": ["1", 2], "image": ["12", 0], "latent": ["30", 0],
                                                                "strength": 1.0, "bypass": False}},
        "32": {"class_type": "LTXVAddGuide", "inputs": {"positive": ["22", 0], "negative": ["22", 1], "vae": ["1", 2],
                                                        "latent": ["31", 0], "image": ["6", 0], "frame_idx": 0,
                                                        "strength": 1.0, "iclora_parameters": ["8", 0]}},
        "40": {"class_type": "LoadAudio", "inputs": {"audio": wav}},
        "41": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["40", 0], "start_index": 0.0, "duration": dur}},
        "42": {"class_type": "LTXVAudioVAEEncode", "inputs": {"audio": ["41", 0], "audio_vae": ["3", 0]}},
        "43": {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": big, "height": big}},
        "44": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["42", 0], "mask": ["43", 0]}},
        "45": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["32", 2], "audio_latent": ["44", 0]}},
        "50": {"class_type": "CFGGuider", "inputs": {"model": ["4", 0], "positive": ["32", 0], "negative": ["32", 1],
                                                    "cfg": 1.0}},
        "51": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "52": {"class_type": "ManualSigmas", "inputs": {"sigmas": SIGMAS}},
        "53": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "54": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["53", 0], "guider": ["50", 0],
                                                                  "sampler": ["51", 0], "sigmas": ["52", 0],
                                                                  "latent_image": ["45", 0]}},
        "55": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["54", 0]}},
        "56": {"class_type": "LTXVCropGuides", "inputs": {"positive": ["32", 0], "negative": ["32", 1],
                                                          "latent": ["55", 0]}},
        "60": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["56", 2], "vae": ["1", 2], "tile_size": 768,
                                                         "overlap": 64, "temporal_size": 4096, "temporal_overlap": 4}},
        "70": {"class_type": "SaveImage", "inputs": {"images": ["60", 0], "filename_prefix": prefix}},
    }
    return wf


def who(clip, hint=None, ref=None, tracker="mediapipe", any_face=False, log=print):
    """Only the lead check of a clip (CPU, nothing rendered): {"ok", "lead": info, "sheet", "why"} - to run over a
    whole batch before the passes."""
    clip = Path(clip)
    meta = clips.read_meta(clip)
    frames = read_frames(clip)
    t = _track(clip, frames, hint, tracker)
    sheet_p = clip.parent / "face_pass" / clip.stem / "who.jpg"
    sheet_p.parent.mkdir(parents=True, exist_ok=True)
    if t is None:
        return dict(ok=False, lead=None, sheet=None, why="no face found to track")
    try:
        _, info = lead_check(clip, frames, t, hint, meta, ref, tracker, any_face, log)
        return dict(ok=True, lead=info, sheet=str(sheet_p), why="")
    except SystemExit as e:
        return dict(ok=False, lead=None, sheet=str(sheet_p), why=str(e))


def fix(clip, out=None, hint=None, seed=SEED, redo=False, prompt=None, log=print, tracker="mediapipe", ref=None,
        any_face=False, anchor=None, person=None):
    """Run the pass on one clip -> out (default <clip>_g.mp4) + json + sheet. The generated face crop is kept in
    <clip dir>/face_pass/<clip stem>/pass_<seed>.mp4: a second call only blends again (no GPU) unless redo=True.
    Before anything is rendered the lead check (lead_check) makes sure the tracked face is the person the pass is
    for: ref = reference picture(s) of that face (default: the clip json's lead_ref / Subject 1 of a reference take);
    any_face=True accepts the face nearest the middle when no reference can decide.
    tracker "solo": one dancing person - an unlike face does not stop the pass, it is what the pass repairs.
    anchor: a picture of the first face crop to use instead of the start image (paint_anchor)."""
    import cv2
    clip = Path(clip)
    out = Path(out) if out else clip.with_name(clip.stem + "_g.mp4")
    meta = clips.read_meta(clip)
    silent = meta.get("kind") == "video_ref" and not meta.get("audio")        # these takes are silent by design
    for k in ("image", "audio"):
        if (k == "image" and anchor) or (k == "audio" and silent):
            continue
        if not meta.get(k) or not Path(meta[k]).exists():
            raise SystemExit(f"{clip.name}: the clip json has no usable '{k}' - the pass needs the start image and the "
                             f"shot's vocals")
    work = clip.parent / "face_pass" / clip.stem
    work.mkdir(parents=True, exist_ok=True)
    frames = read_frames(clip)
    fps = int(meta.get("fps", clips.LTX_FPS))
    t = _track(clip, frames, hint, tracker)
    if t is None:
        raise SystemExit(f"{clip.name}: no face found to track")
    t, lead = lead_check(clip, frames, t, hint, meta, ref, tracker, any_face or tracker == "solo", log)
    (work / "lead.json").write_text(json.dumps(lead), encoding="utf-8")
    (work / "track.json").write_text(json.dumps(t, indent=0), encoding="utf-8")
    ident = identity_check(frames, t["rows"], log)
    (work / "identity.json").write_text(json.dumps(ident), encoding="utf-8")
    if ident["switch"] is not None and ident["switch"] < 24:
        raise SystemExit(f"{clip.name}: the track leaves the first person at frame {ident['switch']} - give --hint x y "
                         f"on the right face, nothing rendered")
    done, made = work / f"pass_{seed}.mp4", work / f"pass_{seed}.json"
    if anchor and not Path(anchor).is_file():
        raise SystemExit(f"no anchor {anchor}")
    recipe = dict(tracker=tracker, hint=list(hint) if hint else None,
                  anchor=hashlib.sha256(Path(anchor).read_bytes()).hexdigest() if anchor else None)
    if done.exists() and not redo:       # a kept pass fits only the track and anchor it was made with
        before = json.loads(made.read_text(encoding="utf-8")) if made.exists() else None
        if before != recipe if before else (anchor or tracker == "solo"):
            i = 1
            while (work / f"pass_{seed}_old{i}.mp4").exists():
                i += 1
            done.replace(work / f"pass_{seed}_old{i}.mp4")
            log(f"  the kept pass was made with another track or anchor - kept as pass_{seed}_old{i}.mp4, rendering anew")
    gpu = 0
    if redo or not done.exists():
        import comfy
        write_crop(frames, t["rows"], work / "crop.mp4", fps)
        if anchor:
            used = given_anchor(anchor, frames[0], t["rows"], work / "start_crop.png", log)
        else:
            start_crop(meta["image"], t["rows"], t["W"], t["H"], work / "start_crop.png")
            used = anchor_check(frames[0], t["rows"], work / "start_crop.png", log)
        (work / "anchor.json").write_text(json.dumps(used), encoding="utf-8")
        length = pass_length(len(frames))
        sound = meta.get("audio")
        if silent:
            import minimax_ref
            sound = minimax_ref.silence(work / "silence.wav", length / fps)
            log("  the take is silent: the pass runs on silence")
        comfy.ensure()
        comfy.lock("face_pass", "comfy:ltx23")
        tag = re.sub(r"[^A-Za-z0-9_.-]", "_", f"face_{clip.stem}_{seed}")
        t0 = time.time()
        wf = workflow(comfy.upload(work / "crop.mp4", f"{tag}.mp4"), comfy.upload(work / "start_crop.png", f"{tag}.png"),
                      comfy.upload(sound, f"{tag}.wav"), length, prompt or crop_prompt(meta, person),
                      ", ".join(x for x in (meta.get("negative"), NEG_EYES) if x), seed,
                      f"animation-studio/face_pass/{tag}")
        hist = comfy.run(wf, timeout=3600)
        fdir = work / "frames"
        comfy.fetch_frames(comfy.outputs(hist, "70"), fdir)
        comfy.frames_to_mp4(fdir, done, fps, crf=10)
        shutil.rmtree(fdir, ignore_errors=True)
        made.write_text(json.dumps(recipe), encoding="utf-8")
        gpu = round(time.time() - t0)
    n = paste(clip, frames, t["rows"], read_frames(done), out, fps, stop=ident["switch"])
    sheet(frames, read_frames(out), t["rows"], out.with_suffix(".sheet.jpg"))
    shown = sum(weight(r["face"] * 1024 / t["W"]) * stop_weight(i, ident["switch"]) > 0
                for i, r in enumerate(t["rows"][:n]))
    meta.update(face_fix=dict(method="ltx23 ic-lora upscale x2 + start-face anchor", seed=seed, tracker=tracker, face=t["face"],
                              low=t["low"], frames=n, frames_changed=shown, fade=[SMALL, FADE_TO], gpu_s=gpu,
                              anchor=json.loads((work / "anchor.json").read_text(encoding="utf-8"))
                              if (work / "anchor.json").exists() else None, identity=ident, lead=lead),
                face_fix_from=clip.name)
    clips.meta_path(out).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  {clip.name} -> {out.name}: face {t['low']:.0f}-{t['face']:.0f} px, {shown} of {n} frames changed, "
        + (f"{gpu} s GPU" if gpu else "pass reused (no GPU)"))
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("clips", nargs="+")
    m.add_argument("--tracker", choices=TRACKERS + ("auto",), default="mediapipe")
    f = sub.add_parser("fix")
    f.add_argument("clip")
    f.add_argument("-o", "--out")
    f.add_argument("--hint", type=float, nargs=2, help="face position in the first frame (x y as 0-1)")
    f.add_argument("--seed", type=int, default=SEED)
    f.add_argument("--redo", action="store_true", help="generate the face again (else a kept pass is only re-blended)")
    f.add_argument("--tracker", choices=TRACKERS, default="mediapipe",
                   help="retinaface: CPU PyTorch tracker for tiny faces / profiles / crowds (face_track_retina.py); "
                        "solo: the same for one dancing or jumping person")
    f.add_argument("--anchor", help="picture of the first face crop to pin on frame 0 (see the anchor command)")
    f.add_argument("--person", help='the person in words, e.g. "a woman with a black bob, blue eyes, freckles" '
                                    "(default: taken from the clip's prompt)")
    f.add_argument("--ref", help="reference picture(s) of the face the pass is for, ';'-separated (lead check)")
    f.add_argument("--any-face", action="store_true",
                   help="several faces and no reference: accept the face nearest the middle")
    n = sub.add_parser("anchor", help="paint the reference face onto the clip's first face crop (GPU, ~15 s a picture)")
    n.add_argument("clip")
    n.add_argument("--ref", required=True, help="one large picture of the face")
    n.add_argument("--tracker", choices=TRACKERS, default="solo", help="the same as in the fix that follows")
    n.add_argument("--hint", type=float, nargs=2)
    n.add_argument("--variants", type=int, default=3)
    n.add_argument("--seed", type=int, default=1)
    w = sub.add_parser("who", help="lead check only (CPU): is the tracked face the person the pass is for?")
    w.add_argument("clips", nargs="+")
    w.add_argument("--hint", type=float, nargs=2)
    w.add_argument("--ref")
    w.add_argument("--any-face", action="store_true")
    w.add_argument("--tracker", choices=TRACKERS, default="mediapipe")
    s = sub.add_parser("still", help="face widths in start images, scaled to the take width (before rendering)")
    s.add_argument("images", nargs="+")
    s.add_argument("--width", type=int, default=1344, help="width of the take (H3 dev 1344, prod 1920, prem 2048)")
    a = ap.parse_args()
    if a.cmd == "who":
        bad = 0
        for c in a.clips:
            r = who(c, a.hint, a.ref, a.tracker, a.any_face, log=lambda s: None)
            bad += not r["ok"]
            l = r["lead"] or {}
            v = (f"ok   sim {l.get('sim')}" + ("  (moved to another face)" if l.get("moved") else "")) if r["ok"] \
                else "STOP " + r["why"].split(" - ", 1)[-1][:90]
            print(f"{v:60s} {c}")
        raise SystemExit(1 if bad else 0)
    if a.cmd == "anchor":
        raise SystemExit(0 if paint_anchor(a.clip, a.ref, a.tracker, a.hint, a.variants, a.seed) else 1)
    if a.cmd == "still":
        near = STILL_NEAR * a.width / 1344
        for p in a.images:
            fs = still_faces(p, a.width)
            if not fs:
                print(f"{'no face':38s}{p}")
                continue
            note = "" if fs[0][0] >= near else "small: sung take likely soft - closer, or plan the face pass"
            faces = " ".join(f"{w}px@{cx:.2f},{cy:.2f}" for w, cx, cy in fs[:4])
            print(f"{faces:38s} {note:60s} {p}")
    elif a.cmd == "measure":
        for c in a.clips:
            r, used = measure_auto(c, tracker=a.tracker)
            v = "no face" if r["face"] is None else (f"median {r['face']:5.0f} px, small part {r['low']:5.0f} px, "
                                                      f"{r['hits']}/{r.get('frames', '?')} frames, {used} ")
            print(f"{v:38s}{'far' if r['far'] else '':5s}{c}")
    else:
        fix(a.clip, a.out, a.hint, a.seed, a.redo, tracker=a.tracker, ref=a.ref, any_face=a.any_face, anchor=a.anchor,
            person=a.person)


if __name__ == "__main__":
    main()
