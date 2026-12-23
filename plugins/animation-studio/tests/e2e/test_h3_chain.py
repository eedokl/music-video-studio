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
    expect(all(todo.values()) and abs(o["film_seconds"] - (158 * 4 - 22 * 2) / 24) < 0.01,
           f"fresh chain: all shots to render, film {(158 * 4 - 44) / 24:.2f} s: {o}")

    takes = d / "takes"
    takes.mkdir()
    for k, s in enumerate(("s1", "s2", "s3", "s4")):
        ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=160x90:r=24:d=10,hue=h={k * 90}", "-frames:v", "158",
               "-pix_fmt", "yuv420p", takes / f"{s}.mp4")
        write_json(takes / f"{s}.json", {"kind": "minimax_h3_ref2va", "fps": 24, "frames": 158})
    todo, _ = plan(ctx.uv(CHAIN, chain, "--dry-run"))
    expect(not any(todo.values()), f"existing takes are kept: {todo}")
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
    Path(out).with_suffix(".json").write_text(json.dumps({"frames": n, "seed": k["seed"]}))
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
    expect([s["song_start"] for s in o["shots"]] == [0.0, round(136 / 24, 3), round(272 / 24, 3)]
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
    want = (158 * 3 - 44) / 24
    expect(abs(st.get("video", 0) - want) < 0.05 and abs(st.get("audio", 0) - want) < 0.05, f"film with song {want}: {st}")
    out, calls, code = go("--redo", "s1", "--keep-next")
    expect(not (d / "takes" / "s1.ok").exists(), "a redone take needs a new look")
    ctx.note(f"cut take redone with seed 32, stop at 2 unseen takes, film {want:.2f} s with song")


TESTS = [
    Test("h3-chain", run, about="ai-video h3_chain.py: context-chain prompt check, --redo plan (following context "
         "shots, stops at a hard cut), join without the 22 repeated frames + seams (synthetic takes, no GPU)"),
    Test("h3-chain-sung", run_sung, about="ai-video h3_chain.py: vocal slice per shot, automatic redo after a hard "
         "cut, stop for a look and --approve, join with the song (stubbed renderer, no GPU)"),
]
