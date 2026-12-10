"""ai-video helpers for sung takes on hosted models, without a model or the GPU:
sung_risk.py sorts three spans of a synthetic vocal (short bursts = low, a long pause inside = medium, 8.5 s of held
tone = high); even_steps.py finds the phase of the double step in a synthetic 30-fps clip whose box moves twice as far
after every fifth frame and refuses an evenly moving clip; mouth.py `moving_face` picks the face whose mouth moves out
of two tracks, also where one of the faces is missing."""
import json

from common import Test, expect, need, script

SUNG_RISK = script("ai-video", "sung_risk.py")
EVEN_STEPS = script("ai-video", "even_steps.py")
MOUTH = script("ai-video", "mouth.py")
SR = 22050


def tone(a, b, f=220):
    return f"if(between(t\\,{a}\\,{b})\\,0.5\\,0)*sin(2*PI*{f}*t)"


def run_sung_risk(ctx):
    need("ffmpeg")
    vocal = ctx.dir / "lead.wav"
    # bursts at 0.5, 2.0 and 3.5 s (0.8 s each), silence, then one held tone from 7.2 to 15.7 s
    ctx.ff("-f", "lavfi", "-i", "aevalsrc=" + "+".join([tone(0.5, 1.3), tone(2.0, 2.8), tone(3.5, 4.3), tone(7.2, 15.7, 247)])
           + f":s={SR}:d=16", vocal)
    r = ctx.uv(SUNG_RISK, "--vocal", vocal, "short=0-6", "pause=3.3-8.5", "long=6-16", "--json")
    rows = {x["name"]: x for x in json.loads(r.stdout[r.stdout.index("["):])}
    s, p, l = rows["short"], rows["pause"], rows["long"]
    expect(abs(s["sung"] - 2.4) <= 0.4 and s["risk"] == "low", f"three 0.8 s bursts: about 2.4 s sung, low: {s}")
    expect(p["pause"] > 2.5 and p["risk"] == "medium" and any("pause" in w for w in p["why"]),
           f"a 2.9 s silence inside the span: medium, with the pause named: {p}")
    expect(abs(l["sung"] - 8.5) <= 0.5 and l["risk"] == "high" and l["held"] > 5, f"8.5 s held tone: high: {l}")
    out = ctx.uv(SUNG_RISK, "--vocal", vocal, "short=0-6").stdout
    expect("risk" in out and "short" in out and "low" in out, f"table output:\n{out}")
    bad = ctx.uv(SUNG_RISK, "--vocal", vocal, "x=20-30", check=False)
    expect(bad.returncode != 0 and "outside" in (bad.stdout + bad.stderr), "a span outside the vocal must stop")
    ctx.note(f"sung {s['sung']} / {l['sung']} s -> low / high, pause {p['pause']} s -> medium, span outside refused")


STEPS_DRIVER = r'''
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy as np
import even_steps as es

d = Path(sys.argv[2])
W, H = 320, 180
def clip(name, steps):
    x, frames = 10.0, []
    for s in steps:
        f = np.zeros((H, W), np.uint8)
        f[60:120, int(x) % (W - 40):int(x) % (W - 40) + 40] = 255
        frames.append(f)
        x += s
    p = d / name
    subprocess.run([es.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "30",
                    "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(p)],
                   input=b"".join(f.tobytes() for f in frames), check=True)
    return p
wan = clip("wan.mp4", [8 if k % 5 == 3 else 4 for k in range(60)])
even = clip("even.mp4", [4] * 60)
out = {}
for name, p in (("wan", wan), ("even", even)):
    phase, share, ratio = es.find_phase(es.differences(p))
    out[name] = dict(phase=phase, share=round(share, 2), ratio=round(ratio, 2),
                     found=bool(phase is not None and share >= es.SHARE and ratio >= es.RATIO))
out["short"] = list(es.find_phase(np.ones(8)))
print("RESULT " + json.dumps(out))
'''


def run_even_steps(ctx):
    need("ffmpeg")
    r = ctx.py(STEPS_DRIVER, deps_from=[EVEN_STEPS], name="even_steps_driver.py", args=[str(EVEN_STEPS.parent), str(ctx.dir)])
    line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
    expect(line, f"driver printed no result:\n{r.stdout[-800:]}")
    o = json.loads(line[-1][7:])
    expect(o["wan"]["found"] and o["wan"]["phase"] == 3 and o["wan"]["share"] >= 0.9 and o["wan"]["ratio"] > 1.5,
           f"box moving 8 px after every fifth frame (k % 5 == 3), else 4 px: {o['wan']}")
    expect(not o["even"]["found"], f"an evenly moving box has no double step: {o['even']}")
    expect(o["short"][0] is None, f"under three groups of five frames nothing is decided: {o['short']}")
    chk = ctx.uv(EVEN_STEPS, "--check", ctx.dir / "wan.mp4", ctx.dir / "even.mp4", check=False)
    expect(chk.returncode == 2 and "% 5 == 3" in chk.stdout and "NOT the Wan 3.0 pattern" in chk.stdout,
           f"--check: the pattern named for wan.mp4, even.mp4 refused with exit code 2\n{chk.stdout}{chk.stderr}")
    ctx.note(f"phase 3 found in {o['wan']['share']:.0%} of the groups ({o['wan']['ratio']} x); even clip refused (exit 2)")


MOUTH_DRIVER = r'''
import json, math, sys
sys.path.insert(0, sys.argv[1])
import numpy as np
import mouth

rows = []
for i in range(120):
    singer = (0.30 + 0.01 * math.sin(i / 9), 0.25 + 0.2 * math.sin(i / 2.0))     # left, mouth moves
    other = (0.70, 0.05 + 0.005 * (i % 2))                                       # right, mouth almost still
    if 40 <= i < 50:
        rows.append([other])               # the singer is hidden
    elif 80 <= i < 90:
        rows.append([singer])              # the listener is hidden
    elif i == 100:
        rows.append([])
    else:
        rows.append([other, singer])       # order must not matter
track, k = mouth.moving_face(rows)
exp = [0.25 + 0.2 * math.sin(i / 2.0) for i in range(120)]
ok = [i for i in range(120) if not np.isnan(track[i])]
out = dict(k=k, missing=[i for i in range(120) if np.isnan(track[i])],
           err=float(max(abs(track[i] - exp[i]) for i in ok)))
right = [[(0.3, 0.05), (0.7, 0.3 + 0.2 * math.sin(i / 2.0))] for i in range(60)]
out["right"] = mouth.moving_face(right)[1]
out["empty"] = int(np.isnan(mouth.moving_face([[] for _ in range(20)])[0]).all())
print("RESULT " + json.dumps(out))
'''


def run_moving_face(ctx):
    r = ctx.py(MOUTH_DRIVER, deps_from=[MOUTH], name="moving_face_driver.py", args=[str(MOUTH.parent)])
    line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
    expect(line, f"driver printed no result:\n{r.stdout[-800:]}")
    o = json.loads(line[-1][7:])
    expect(o["k"] == 0 and o["err"] < 1e-9, f"the left face sings: its openness comes back unchanged: {o}")
    expect(o["missing"] == list(range(40, 50)) + [100], f"NaN exactly where the singer is not in the picture: {o['missing']}")
    expect(o["right"] == 1 and o["empty"] == 1, f"singer on the right -> track 1; no faces -> all NaN: {o}")
    ctx.note("the moving mouth is chosen on either side; a hidden singer gives NaN, a hidden listener changes nothing")


TESTS = [
    Test("sung-takes-risk", run_sung_risk, about="ai-video sung_risk.py: sung seconds, pause and held tone of a "
         "synthetic vocal -> low / medium / high; a span outside the vocal is refused"),
    Test("sung-takes-even-steps", run_even_steps, about="ai-video even_steps.py: phase of the double step found in a "
         "synthetic 30-fps clip, an even clip refused (no RIFE run)"),
    Test("sung-takes-moving-face", run_moving_face, about="ai-video mouth.py moving_face: of two faces the one whose "
         "mouth moves, with gaps"),
]
