"""ai-video h3_chain.py without the GPU: the prompt check of a context chain warns about the faults that break a seam
(no full subject definition, "the same woman", a context shot without a hold, an ending word before a context shot),
--redo plans the following context shots but stops at a hard cut, and the join drops the 22 repeated frames of every
context shot and writes the seams. The takes are synthetic clips; nothing is sent to ComfyUI."""
import json

from common import Test, expect, ffprobe, need, script, write_json

CHAIN = script("ai-video", "h3_chain.py")

GOOD = ("subject_definitions:\n<Subject 1> is the young woman in <Picture 1>, black bob, white tank top.\n\n"
        "detailed_description:\n[Shot 1] She walks down a night street. She is still walking at the end.\n")
HOLD = ("subject_definitions:\n<Subject 1> is the young woman in <Picture 1>, black bob, white tank top.\n\n"
        "detailed_description:\n[Shot 1] The camera keeps the framing it arrived with and she keeps walking. "
        "From 00:02.000 the street turns into a field. She is still walking at the end.\n")


def plan(r):
    o = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
    return {s["name"]: s["render"] for s in o["shots"]}, o


def run(ctx):
    need("ffmpeg")
    d = ctx.dir
    (d / "refs").mkdir()
    ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x64", "-frames:v", "1", d / "refs" / "a.png")
    p = d / "prompts"
    p.mkdir()
    (p / "s1.txt").write_text(GOOD.replace("She is still walking at the end.", "She stops and settles."),
                              encoding="utf-8")
    (p / "s2.txt").write_text("detailed_description:\n[Shot 1] The same woman walks on through a field.\n",
                              encoding="utf-8")
    (p / "s3.txt").write_text(GOOD, encoding="utf-8")
    (p / "s4.txt").write_text(HOLD, encoding="utf-8")
    chain = d / "chain.json"
    write_json(chain, {"refs": ["refs/a.png"], "quality": "dev", "frames": 156, "out": "film.mp4",
                       "shots": [{"name": "s1", "prompt": "prompts/s1.txt"},
                                 {"name": "s2", "prompt": "prompts/s2.txt"},
                                 {"name": "s3", "prompt": "prompts/s3.txt", "mode": "shot"},
                                 {"name": "s4", "prompt": "prompts/s4.txt"}]})
    r = ctx.uv(CHAIN, chain, "--dry-run")
    w = [ln for ln in r.stdout.splitlines() if ln.startswith("WARN")]
    for name, word in (("s1", "stops"), ("s2", "subject_definitions"), ("s2", "The same woman"),
                       ("s2", "without a hold")):
        expect(any(ln.startswith(f"WARN {name}:") and word in ln for ln in w), f"no warning {name}/{word}:\n{w}")
    expect(not any(ln.startswith(("WARN s3:", "WARN s4:")) for ln in w), f"good shots must pass:\n{w}")
    todo, o = plan(r)
    expect(all(todo.values()) and (o["handover"], o["drop"]) == ("latent", 17)
           and abs(o["film_seconds"] - (158 * 4 - 39 * 2) / 24) < 0.01,
           f"new chain: all shots to render, locked latent + drop 17, film {(158 * 4 - 78) / 24:.2f} s: {o}")

    takes = d / "takes"
    takes.mkdir()
    for k, s in enumerate(("s1", "s2", "s3", "s4")):
        ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=160x90:r=24:d=10,hue=h={k * 90}", "-frames:v", "158",
               "-pix_fmt", "yuv420p", takes / f"{s}.mp4")
        write_json(takes / f"{s}.json", {"kind": "minimax_h3_ref2va", "fps": 24, "frames": 158})
    todo, o = plan(ctx.uv(CHAIN, chain, "--dry-run"))
    expect(not any(todo.values()), f"existing takes are kept: {todo}")
    expect((o["handover"], o["drop"]) == ("guide", 0) and abs(o["film_seconds"] - (158 * 4 - 22 * 2) / 24) < 0.01,
           f"a chain with takes from before the new default goes on as before: {o}")
    todo, _ = plan(ctx.uv(CHAIN, chain, "--redo", "s1", "--dry-run"))
    expect(todo == {"s1": True, "s2": True, "s3": False, "s4": False},
           f"--redo s1 redoes the context shot after it and stops at the hard cut: {todo}")
    todo, _ = plan(ctx.uv(CHAIN, chain, "--redo", "s1", "--keep-next", "--dry-run"))
    expect(todo == {"s1": True, "s2": False, "s3": False, "s4": False}, f"--keep-next: {todo}")

    ctx.uv(CHAIN, chain, "--join-only")
    film = d / "film.mp4"
    seams = json.loads((d / "film.seams.json").read_text(encoding="utf-8"))
    want = (158 * 4 - 22 * 2) / 24
    expect(film.exists() and abs(seams["seconds"] - want) < 0.01, f"film {want:.3f} s: {seams}")
    expect([s["at"] for s in seams["seams"]] == [round(158 / 24, 3), round(294 / 24, 3), round(452 / 24, 3)]
           and [s["mode"] for s in seams["seams"]] == ["context", "shot", "context"], f"seams: {seams}")
    ctx.note(f"4 warnings on 2 bad prompts, redo plan stops at the hard cut, film {seams['seconds']} s with seams "
             f"{[s['at'] for s in seams['seams']]}")



STUB = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import h3_chain, minimax_ref
from media import ffmpeg
import subprocess
from pathlib import Path
calls = []


def render(refs, prompt, out, **k):
    # seed 31 of s2 cuts hard in the middle, every other take is calm
    n = k["frames"]
    Path(out).parent.mkdir(exist_ok=True)               # as the real renderer
    src = ("color=c=black:s=320x180:r=24:d=5[a];color=c=white:s=320x180:r=24:d=9[b];[a][b]concat=n=2:v=1:a=0"
           if Path(out).stem == "s2" and k["seed"] == 31 else "color=c=gray:s=320x180:r=24:d=12")
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-filter_complex", src, "-frames:v", str(n), "-pix_fmt", "yuv420p",
                    str(out)], check=True)
    Path(out).with_suffix(".json").write_text(json.dumps({"frames": n, "seed": k["seed"], **k["meta"]}))
    assert k["keep_latent"] and (k["handover"], k["drop"]) == ("latent", 17 if k["context"] else 0), k
    calls.append([Path(out).stem, k["seed"], bool(k["audio"]), k["lock"], bool(k["context"])])


minimax_ref.render = render
sys.argv = sys.argv[1:]
code = h3_chain.main()
print("CALLS", json.dumps(calls))
print("CODE", code)
"""


def run_sung(ctx):
    need("ffmpeg")
    d = ctx.dir
    (d / "refs").mkdir()
    ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x64", "-frames:v", "1", d / "refs" / "a.png")
    # a voice (tone) from 0 to 10 s, then silence: s1 and s2 are sung, s3 is not
    ctx.ff("-f", "lavfi", "-i", "sine=f=220:d=10", "-af", "apad=whole_dur=30", d / "vocal.wav")
    p = d / "prompts"
    p.mkdir()
    for s in ("s1", "s2"):
        (p / f"{s}.txt").write_text(HOLD + "<Audio 1> is her vocal.\n", encoding="utf-8")
    (p / "s3.txt").write_text(HOLD, encoding="utf-8")
    chain = d / "chain.json"
    write_json(chain, {"refs": ["refs/a.png"], "frames": 158, "out": "film.mp4", "vocal": "vocal.wav",
                       "song": "vocal.wav", "approve": 2,
                       "shots": [{"name": s, "prompt": f"prompts/{s}.txt"} for s in ("s1", "s2", "s3")]})
    r = ctx.uv(CHAIN, chain, "--dry-run")
    expect("WARN" not in r.stdout, f"a good sung chain has no warnings:\n{r.stdout}")
    _, o = plan(r)
    expect([s["song_start"] for s in o["shots"]] == [0.0, round(119 / 24, 3), round(238 / 24, 3)]
           and [s["sung"] for s in o["shots"]] == [True, True, False], f"starts and sung shots: {o}")

    def go(*args):
        r = ctx.py(STUB, deps_from=(CHAIN,), args=(CHAIN.parent, chain, *args))
        calls = next(ln for ln in r.stdout.splitlines() if ln.startswith("CALLS"))
        return r.stdout, json.loads(calls[6:]), r.stdout.split("CODE ")[-1].strip()
    out, calls, code = go()
    expect(calls == [["s1", 31, True, "on", False], ["s2", 31, True, "on", True], ["s2", 32, True, "on", True]],
           f"s2 is rendered again after its hard cut, then the run stops for a look: {calls}")
    expect(code == "3" and "STOP before s3" in out and (d / "film_so_far.mp4").exists() and not (d / "film.mp4").exists(),
           f"stop with a preview:\n{out}")
    expect((d / "takes" / "alt" / "s2_v1.mp4").exists() and (d / "check" / "s2_sheet.jpg").exists(),
           "the take with the cut is kept in takes/alt, the sheet is there")
    out, calls, code = go("--approve", "s1")
    expect(calls == [["s3", 31, False, "off", True]] and code == "None", f"--approve goes on, s3 silent: {calls} {code}")
    probe = ctx.run([ffprobe(), "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json",
                     d / "film.mp4"])
    st = {s["codec_type"]: float(s["duration"]) for s in json.loads(probe.stdout)["streams"]}
    want = (158 * 3 - 78) / 24                          # still latent + drop 17: the takes say so
    expect(abs(st.get("video", 0) - want) < 0.05 and abs(st.get("audio", 0) - want) < 0.05, f"film with song {want}: {st}")
    out, calls, code = go("--redo", "s1", "--keep-next")
    expect(not (d / "takes" / "s1.ok").exists(), "a redone take needs a new look")
    ctx.note(f"cut take redone with seed 32, stop at 2 unseen takes, film {want:.2f} s with song")


GRAPHS = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import minimax_ref as r
kw = dict(mode="ref", keep=True, native_upscaler="up.safetensors")
hold = {"first": "f.latent", "final": "e.latent", "start": 35}
d = Path(sys.argv[2])
out = {"two": r.workflow(["a.png"], "a.wav", "p", 158, 1, "x", quality="dev", hold=hold, lock=True, **kw),
       "one": r.workflow(["a.png"], "a.wav", "p", 158, 1, "x", hold=hold, **kw),
       "off": r.workflow(["a.png"], "a.wav", "p", 158, 1, "x", quality="dev", mode="ref", context="p.mkv"),
       "start": [r.held_latents(d / "p.mp4", "dev", 0, 0, x)[1] for x in (0, 17)], "stop": []}
for args in ((d / "bare.mp4", "dev", 0, 0), (d / "p.mp4", "prod", 0, 0)):
    try:
        r.held_latents(*args)
        out["stop"].append("")
    except SystemExit as e:
        out["stop"].append(str(e))
print("GRAPHS", json.dumps(out))
"""


def run_latent(ctx):
    need("ffmpeg")
    d = ctx.dir
    for n in ("p", "bare"):
        write_json(d / f"{n}.json", {"frames": 158, "quality": "dev", "size": [1344, 768]})
    for n in ("p_first.latent", "p_final.latent"):
        (d / n).write_bytes(b"x")
    r = ctx.py(GRAPHS, deps_from=(CHAIN,), args=(CHAIN.parent, d))
    g = json.loads(next(ln for ln in r.stdout.splitlines() if ln.startswith("GRAPHS"))[7:])
    # 158 frames = 47 steps; the last 22 frames are steps 40..46, 17 frames earlier 35..41
    expect(g["start"] == [40, 35], f"first held step: {g['start']}")
    expect("no bare_first.latent" in g["stop"][0] and "cannot be resized" in g["stop"][1], f"clear stops: {g['stop']}")
    for name, samplers in (("two", {"34": "f.latent", "56": "e.latent"}), ("one", {"34": "e.latent"})):
        wf = g[name]
        for s, file in samplers.items():
            n = wf[s]["inputs"]["latent_image"][0]
            if name == "two":
                expect(wf[n]["class_type"] == "H3AudioLockOwn", f"{name}/{s}: the vocal lock comes last")
                n = wf[n]["inputs"]["latent"][0]
            expect(wf[n]["class_type"] == "LTXVConcatAVLatent", f"{name}/{s}: no hold in front of the sampler")
            join = wf[wf[wf[n]["inputs"]["video_latent"][0]]["inputs"]["samples"][0]]["inputs"]
            head, rest = wf[join["samples1"][0]]["inputs"], wf[join["samples2"][0]]["inputs"]
            expect(wf[head["samples"][0]]["inputs"]["latent"] == file and (head["index"], head["amount"]) == (35, 7)
                   and (rest["index"], rest["amount"]) == (7, 40), f"{name}/{s}: held part {head} {rest}")
        expect((wf["114"]["inputs"]["amount"], wf["115"]["inputs"]["amount"]) == (7, 40), "mask lengths")
        expect("95" in wf and ("93" in wf) == (name == "two"), f"{name}: latents of every pass are kept")
        lost = [(k, i) for k, v in wf.items() for i in v["inputs"].values()
                if isinstance(i, list) and len(i) == 2 and isinstance(i[1], int) and i[0] not in wf]
        expect(not lost, f"{name}: links to missing nodes {lost}")
    expect(not any(v["class_type"] in ("SaveLatent", "LoadLatent") for v in g["off"].values()) and "58" in g["off"],
           "the guide handover is unchanged")

    (d / "a.txt").write_text(HOLD, encoding="utf-8")
    ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x64", "-frames:v", "1", d / "a.png")
    chain = d / "chain.json"
    o = {"refs": ["a.png"], "frames": 158, "out": "film.mp4", "handover": "latent", "drop": 17,
         "shots": [{"name": "s1", "prompt": "a.txt"}, {"name": "s2", "prompt": "a.txt"},
                   {"name": "s3", "prompt": "a.txt", "mode": "shot"}]}
    write_json(chain, o)
    _, pl = plan(ctx.uv(CHAIN, chain, "--dry-run"))
    want = (158 - 17 + 158 - 22 + 158) / 24
    expect(abs(pl["film_seconds"] - want) < 0.01 and [s["song_start"] for s in pl["shots"]] ==
           [0.0, round((158 - 39) / 24, 3), round((158 - 39 + 158) / 24, 3)], f"plan with drop: {pl}")
    (d / "takes").mkdir()
    for s in ("s1", "s2", "s3"):
        ctx.ff("-f", "lavfi", "-i", "testsrc2=s=160x90:r=24:d=10", "-frames:v", "158", d / "takes" / f"{s}.mp4")
        write_json(d / "takes" / f"{s}.json", {"fps": 24, "frames": 158})
    ctx.uv(CHAIN, chain, "--join-only")
    n = ctx.run([ffprobe(), "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                 "stream=nb_read_frames", "-of", "csv=p=0", d / "film.mp4"]).stdout.strip().strip(",")
    expect(int(n) == round(want * 24), f"film has {n} frames, want {want * 24:.0f}")
    # after a shot with an end image nothing is dropped: the film has to show that picture
    new = {k: v for k, v in o.items() if k not in ("handover", "drop")}
    new["shots"] = [{"name": "e1", "prompt": "a.txt", "end_image": "a.png"}, {"name": "e2", "prompt": "a.txt"},
                    {"name": "e3", "prompt": "a.txt"}]
    write_json(chain, new)
    _, pl = plan(ctx.uv(CHAIN, chain, "--dry-run"))
    expect(pl["handover"] == "latent" and [s["drop"] for s in pl["shots"]] == [0, 0, 17]
           and abs(pl["film_seconds"] - (158 * 3 - 22 - 39) / 24) < 0.01, f"end image and drop: {pl}")
    # all takes set aside (an interrupted --redo of the first shot): still the old handover
    (d / "takes" / "alt").mkdir()
    (d / "takes" / "alt" / "e1_v1.mp4").write_bytes(b"x")
    _, pl = plan(ctx.uv(CHAIN, chain, "--dry-run"))
    expect((pl["handover"], pl["drop"]) == ("guide", 0), f"set-aside takes count too: {pl}")
    write_json(chain, {**o, "handover": "guide"})
    r = ctx.uv(CHAIN, chain, "--dry-run", check=False)
    expect(r.returncode and "drop needs" in r.stdout, f"drop without the latent handover must stop:\n{r.stdout[-300:]}")
    ctx.note(f"held steps {g['start']}, film {want:.2f} s with drop 17")


TESTS = [
    Test("h3-chain-latent", run_latent, about="minimax_ref.py / h3_chain.py: locked latent handover and 17-frame drop "
         "in the workflow of both passes, plan and join (no GPU)"),
    Test("h3-chain", run, about="ai-video h3_chain.py: context-chain prompt check, --redo plan (following context "
         "shots, stops at a hard cut), join without the 22 repeated frames + seams (synthetic takes, no GPU)"),
    Test("h3-chain-sung", run_sung, about="ai-video h3_chain.py: vocal slice per shot, automatic redo after a hard "
         "cut, stop for a look and --approve, join with the song (stubbed renderer, no GPU)"),
]
