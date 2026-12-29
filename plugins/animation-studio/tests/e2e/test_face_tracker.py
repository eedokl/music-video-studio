"""ai-video face_pass.py tracker switch, without models or GPU: a fake RetinaFace detection file (what
face_track_retina.py writes) drives the same face choice, follow and smoothing as MediaPipe - the lead face near the
middle / the --hint face, a missing frame bridged, someone else's face ignored; measure(tracker="retinaface") reads the
cached detections (no torch run), keeps its own cache next to the MediaPipe one; "auto" asks RetinaFace only where
MediaPipe lost the face near the far line; an unknown tracker is refused."""
import json

from common import Test, expect, script

FACE_PASS = script("ai-video", "face_pass.py")

DRIVER = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import cv2
import numpy as np
import face_pass as fp

d = Path(sys.argv[2])
W, H, N = 1024, 576, 30
clip = d / "c.mp4"
vw = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 24, (W, H))
for _ in range(N):
    vw.write(np.zeros((H, W, 3), np.uint8))
vw.release()
frames = fp.read_frames(clip)
dets = []
for i in range(N):
    f = [] if i == 10 else [[500 + 2 * i, 200, 60 + i, 0.99]]        # the lead walks right and comes closer
    f.append([100, 300, 70, 0.95])                                    # someone at the left edge, a bit larger
    if i == 20:
        f = [[900, 450, 65, 0.9], [100, 300, 70, 0.95]]               # the lead hidden, a far-off face instead
    dets.append(f)
(d / "c.retina.json").write_text(json.dumps({"W": W, "H": H, "frames": dets}))
out = {}
t = fp.track(frames, dets=fp.retina_faces(clip))
out["lead"] = dict(hits=t["hits"], first=t["faces_first"], face=t["face"], low=t["low"], x0=t["rows"][0]["x0"],
                   n=len(t["rows"]))
t = fp.track(frames, hint=(0.1, 0.5), dets=fp.retina_faces(clip))
out["hint"] = dict(hits=t["hits"], face=t["face"], x0=t["rows"][0]["x0"])
r = fp.measure(clip, tracker="retinaface")
out["measure"] = r
out["caches"] = sorted(p.name for p in d.glob("c.face*.json"))
# "auto": a MediaPipe result (written as its cache) that lost the face near the far line -> RetinaFace; one that lost
# a near face, or found it in most frames -> stays MediaPipe
import os, shutil, time
auto = {}
for tag, hits, low in (("lost_near_line", 12, 80), ("lost_near_face", 12, 150), ("found", 29, 80)):
    c = d / f"{tag}.mp4"
    shutil.copy(clip, c)
    shutil.copy(d / "c.retina.json", d / f"{tag}.retina.json")
    (d / f"{tag}.face.json").write_text(json.dumps(dict(v=fp.MEASURE_V, face=low + 10, low=low, hits=hits, frames=N,
                                                        hint=None, tracker="mediapipe", far=low < fp.SMALL)))
    t0 = time.time() + 5
    for p in (d / f"{tag}.retina.json", d / f"{tag}.face.json"):
        os.utime(p, (t0, t0))
    m, used = fp.measure_auto(c, log=lambda s: None)
    auto[tag] = [used, m["hits"]]
out["auto"] = auto
try:
    fp.measure(clip, tracker="bogus")
    out["bogus"] = "accepted"
except SystemExit as e:
    out["bogus"] = str(e)
# solo: one person jumping 300 px within three frames - the normal track loses the face, solo keeps it
J = [[[300 + (300 if i >= 15 else 0), 200 - (90 if 14 < i < 18 else 0), 60, .99]] if i != 7 else [] for i in range(N)]
s = fp.solo_track(frames, J)
out["solo"] = dict(hits=s["hits"], normal=fp.track(frames, dets=J)["hits"], x=s["rows"][25]["x0"] + s["rows"][25]["side"] / 2)
try:
    fp.solo_track(frames, dets)
    out["two"] = "accepted"
except SystemExit as e:
    out["two"] = str(e)
# the pass covers every frame: the crop clip is padded to LTX's 8k+1
out["length"] = [fp.pass_length(n) for n in (30, 97, 121, 124, 129)]
fp.write_crop(frames, s["rows"], d / "crop.mp4", 24)
out["crop"] = len(fp.read_frames(d / "crop.mp4"))
# anchors: best fit among those with the right face; a given anchor that does not fit stops
out["best"] = [fp.best_anchor([("a", .96, .94), ("b", .98, .88), ("c", .99, .2)]), fp.best_anchor([("a", .5, .9)]),
               fp.best_anchor([("a", .8, None)])]
rng = np.random.default_rng(1)
f0 = cv2.resize(rng.integers(0, 255, (18, 32, 3), np.uint8), (W, H))
cv2.imwrite(str(d / "good.png"), fp.first_crop(f0, s["rows"]))
cv2.imwrite(str(d / "bad.png"), 255 - fp.first_crop(f0, s["rows"]))
out["anchor"] = fp.given_anchor(d / "good.png", f0, s["rows"], d / "a.png", log=lambda x: None)["r"]
try:
    fp.given_anchor(d / "bad.png", f0, s["rows"], d / "b.png")
    out["bad"] = "accepted"
except SystemExit as e:
    out["bad"] = str(e)
# fix() end to end with a stubbed GPU: a silent video_ref take, all 30 frames changed, an old pass kept aside
import comfy
fp.identity_check = lambda *a, **k: dict(switch=None, min=None, skipped="test")
fp.retina_faces = lambda c: J
sent = {}
comfy.ensure = comfy.lock = lambda *a, **k: None
comfy.upload = lambda p, name=None: name or Path(p).name
comfy.outputs = lambda *a, **k: []
comfy.fetch_frames = lambda *a, **k: 0
def run(wf, timeout=0):
    sent["n"] = sent.get("n", 0) + 1
    sent["length"], sent["text"] = wf["30"]["inputs"]["length"], wf["20"]["inputs"]["text"]
    return {}
comfy.run = run
comfy.frames_to_mp4 = lambda src, dst, fps, crf=10: shutil.copy(d / "crop.mp4", dst)
tk = d / "take.mp4"
vw = cv2.VideoWriter(str(tk), cv2.VideoWriter_fourcc(*"mp4v"), 24, (W, H))
for _ in range(N):
    vw.write(f0)
vw.release()
f0r = fp.read_frames(tk)[0]
cv2.imwrite(str(d / "good.png"), fp.first_crop(f0r, s["rows"]))
(d / "take.json").write_text(json.dumps(dict(kind="video_ref", fps=24, prompt="x")))
wk = d / "face_pass" / "take"
wk.mkdir(parents=True)
shutil.copy(d / "crop.mp4", wk / "pass_7.mp4")
kw = dict(tracker="solo", anchor=d / "good.png", person="a man with a hat", log=lambda x: None)
r1 = fp.fix(tk, **kw)
r2 = fp.fix(tk, **kw)
out["fix"] = dict(sent, changed=r1["face_fix"]["frames_changed"], again=r2["face_fix"]["frames_changed"],
                  old=(wk / "pass_7_old1.mp4").exists())
(d / "take.json").write_text(json.dumps(dict(kind="lipsync", fps=24, prompt="x")))
try:
    fp.fix(tk, **kw)
    out["sung"] = "accepted"
except SystemExit as e:
    out["sung"] = str(e)
print("RESULT " + json.dumps(out))
'''


def run_face_tracker(ctx):
    r = ctx.py(DRIVER, deps_from=[FACE_PASS], name="face_tracker.py", args=[str(FACE_PASS.parent), str(ctx.dir)])
    line = [l for l in r.stdout.splitlines() if l.startswith("RESULT ")]
    expect(line, f"driver printed no result:\n{r.stdout[-800:]}")
    o = json.loads(line[-1][7:])
    lead, hint, m = o["lead"], o["hint"], o["measure"]
    # lead: found in 28 of 30 frames (frame 10 missing, frame 20 only other faces), two faces in the first frame
    expect(lead["n"] == 30 and lead["hits"] == 28 and lead["first"] == 2, f"lead track: {lead}")
    expect(70 <= lead["face"] <= 78 and 60 <= lead["low"] <= 66, f"lead face widths (60-89 px growing): {lead}")
    expect(lead["x0"] > 300, f"the crop follows the lead near the middle, not the left face: {lead}")
    expect(hint["hits"] == 30 and hint["face"] == 70 and hint["x0"] < 100, f"--hint 0.1 0.5 takes the left face: {hint}")
    expect(m["tracker"] == "retinaface" and m["hits"] == 28 and m["frames"] == 30 and m["far"],
           f"measure with retinaface: {m}")
    expect(o["caches"] == ["c.face.retinaface.json"], f"retinaface keeps its own cache: {o['caches']}")
    expect("unknown face tracker" in o["bogus"], f"unknown tracker: {o['bogus']}")
    a = o["auto"]
    expect(a["lost_near_line"] == ["retinaface", 28] and a["lost_near_face"][0] == "mediapipe" and
           a["found"][0] == "mediapipe", f"auto tracker rule: {a}")
    expect(o["solo"]["hits"] == 29 and o["solo"]["normal"] < 20 and abs(o["solo"]["x"] - 600) < 3, f"solo track: {o['solo']}")
    expect("second face" in o["two"], f"solo refuses two people: {o['two']}")
    expect(o["length"] == [33, 97, 121, 129, 129] and o["crop"] == 33, f"padded length: {o['length']} {o['crop']}")
    expect(o["best"] == ["b", None, "a"] and o["anchor"] > .99 and "does not fit" in o["bad"], f"anchors: {o}")
    f = o["fix"]
    expect(f["n"] == 1 and f["length"] == 33 and f["changed"] == f["again"] == 30 and f["old"] and "a man with a hat" in f["text"],
           f"fix on a silent dance take: one render, every frame, second call reuses it: {f}")
    expect("'audio'" in o["sung"], f"a sung take without its vocals still stops: {o['sung']}")
    ctx.note(f"retinaface dets: lead {lead['hits']}/30 frames, face {lead['low']:.0f}-{lead['face']:.0f} px, hint -> "
            f"left face; own cache; unknown tracker refused")


TESTS = [
    Test("face-tracker", run_face_tracker, about="ai-video face_pass.py: RetinaFace detections (fake file) drive the "
         "same face choice / follow / smoothing, own measure cache, auto rule, unknown tracker refused"),
]
