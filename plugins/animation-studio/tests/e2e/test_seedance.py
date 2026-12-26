"""ai-video seedance.py against a stand-in for the higgsfield CLI (a local script that logs every call, prices jobs and
answers `generate create` from a local file - no network, no account, no credits):
  - cost / make / probe / upscale without --send are dry runs: the job and its price are shown, `create` is never called
  - --send without the matching --confirm-credits is refused (exit 3), with it exactly one job is created
  - a job the service rejects (nsfw) is reported (exit 4), recorded, and not retried
  - the prompt goes through a JSON file, song-time marks become take seconds, the piece of the vocal is exactly as long
    as the take and the words it runs on into are named; a continuation take starts from a frame of another take."""
import json

from common import FPS, Test, audio_seconds, expect, need, read_json, script, song_sheet, tone, write_json

SEEDANCE = script("ai-video", "seedance.py")

FAKE = r'''import json, os, sys
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["FAKE_HF_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(a) + "\n")
model = a[2]
opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
if a[:2] == ["generate", "cost"]:
    n = {"seedance_2_5": 3 * int(opt("--duration", 0)), "seedance_2_0_mini": 2,
         "muse_video_2_0": int(opt("--duration", 0))}.get(model, 1.2)
    print(f"Estimated cost: {n:g} credits")
elif a[:2] == ["generate", "get"]:
    print(json.dumps({"id": a[2], "status": "completed", "result_url": Path(os.environ["FAKE_HF_CLIP"]).resolve().as_uri()}))
elif a[:2] == ["generate", "create"]:
    status = os.environ.get("FAKE_HF_STATUS", "completed")
    job = {"id": f"job-{sum(1 for _ in open(os.environ['FAKE_HF_LOG'], encoding='utf-8'))}", "status": status}
    if status == "completed":
        job["result_url"] = os.environ.get("FAKE_HF_URL") or Path(os.environ["FAKE_HF_CLIP"]).resolve().as_uri()
    print(json.dumps([job], indent=1))
else:
    sys.exit(2)
'''


def run_seedance(ctx):
    need("ffmpeg")
    d = ctx.dir
    (d / "seedance").mkdir()
    tone(ctx, d / "vocals.wav", 12.0)
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=854x480:r={FPS}", "-frames:v", "1", d / "start.png")
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=854x480:r={FPS}", "-frames:v", "96", "-c:v", "libx264", "-pix_fmt", "yuv420p", d / "clip.mp4")
    words = [("eins", 3.0), ("zwei", 3.6), ("drei", 4.4), ("vier", 5.9), ("fuenf", 6.4), ("sechs", 7.5)]
    write_json(d / "sheet.json", {"words": [{"word": w, "t": t, "end": t + 0.3} for w, t in words]})
    write_json(d / "seedance" / "takes.json", {
        "vocals": "vocals.wav", "sheet": "sheet.json",
        "takes": {"07": {"from": 3.0, "to": 5.6, "image": "start.png",
                         "prompt": "The woman in @Image1 sings @Audio1.\n\n[[3.5]]: she lifts the pot."},
                  "09": {"from": 6.0, "to": 9.0, "image": "start.png", "audio": False, "prompt": "@Image1 walks off."},
                  "c1": {"from": 8.0, "to": 10.0, "frame_of": {"take": "clip.mp4", "at": 1.5}, "sing": 1.0,
                         "prompt": "@Image1 sings @Audio1, then keeps her lips pressed together."}}})
    (d / "fake_hf.py").write_text(FAKE, encoding="utf-8")
    log = d / "calls.jsonl"
    log.write_text("", encoding="utf-8")
    env = {"ANIMATION_STUDIO_HIGGSFIELD": str(d / "fake_hf.py"), "FAKE_HF_LOG": str(log), "FAKE_HF_CLIP": str(d / "clip.mp4")}
    calls = lambda: [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]   # noqa: E731
    created = lambda: [c for c in calls() if c[1] == "create"]                               # noqa: E731

    def sd(*args, status=None, **kw):
        return ctx.uv(SEEDANCE, *args, env=dict(env, **({"FAKE_HF_STATUS": status} if status else {})), check=False, **kw)

    r = sd("cost", d)
    expect(r.returncode == 0 and "07" in r.stdout and "12 credits" in r.stdout and "total 36 credits" in r.stdout,
           f"cost: expected 12 credits per 4 s draft and a total of 36:\n{r.stdout}")
    r = sd("make", d, "07")
    expect(r.returncode == 0 and "DRY RUN" in r.stdout and "--confirm-credits 12" in r.stdout and not created(),
           f"make without --send must be a dry run that names the price:\n{r.stdout}")
    prompt = read_json(d / "seedance" / "prompts" / "07.json")
    expect(isinstance(prompt, str) and "0.7 s: she lifts" in prompt, f"the song-time mark was not turned into take seconds: {prompt!r}")
    expect('"vier fuenf"' in prompt and "sechs" not in prompt and "from 2.8 s" in prompt,
           f"the words the piece of the vocal runs on into are not named: {prompt!r}")
    expect(abs(audio_seconds(d / "seedance" / "audio" / "07.wav") - 4.0) < 0.02, "the piece of the vocal is not exactly as long as the take")
    for extra in (["--send"], ["--send", "--confirm-credits", "11"]):
        r = sd("make", d, "07", *extra)
        expect(r.returncode == 3 and "not sent" in r.stdout and not created(), f"make {extra} must be refused (exit 3):\n{r.stdout}")
    r = sd("make", d, "07", "09")
    expect(r.returncode == 2 and not created(), "make must take one take per call")

    r = sd("make", d, "07", "--send", "--confirm-credits", "12")
    take = d / "seedance" / "takes" / "07_d1.mp4"
    expect(r.returncode == 0 and take.exists() and len(created()) == 1 and "Look at it before the next take" in r.stdout,
           f"a released take was not made exactly once:\n{r.stdout}")
    c = created()[0]
    expect(c[2] == "seedance_2_5" and c[c.index("--prompt") + 1] == "@seedance/prompts/07.json" and "--draft" in c
           and c[c.index("--audio-references") + 1] == "seedance/audio/07.wav" and c[c.index("--start-image") + 1] == "start.png",
           f"wrong job options: {c}")
    r = sd("make", d, "07", "--send", "--confirm-credits", "12", status="nsfw")
    rec = read_json(d / "seedance" / "log.json")
    expect(r.returncode == 4 and "REJECTED" in r.stdout and "Not retried" in r.stdout and len(created()) == 2
           and rec[-1]["status"] == "nsfw" and "file" not in rec[-1] and not (d / "seedance" / "takes" / "07_d2.mp4").exists(),
           f"a rejected job must be reported once, recorded and not retried:\n{r.stdout}")

    r = sd("make", d, "09")
    c9 = [x for x in calls() if x[1] == "cost"][-1]
    expect("--audio-references" not in c9 and "no audio reference" in r.stdout, "a take with \"audio\": false still sends the vocal")
    r = sd("make", d, "c1")
    expect(r.returncode == 0 and (d / "seedance" / "start" / "c1.png").exists(), f"continuation take: no start frame from the other take:\n{r.stdout}")
    expect(abs(audio_seconds(d / "seedance" / "audio" / "c1.wav") - 4.0) < 0.02, '"sing": the piece must still be as long as the take')

    sd("keep", d, "07", "1")
    r = sd("list", d)
    expect(read_json(d / "seedance" / "log.json")[0].get("keep") is True and "KEPT" in r.stdout and "09, c1" in r.stdout,
           f"keep / list:\n{r.stdout}")

    n = len(created())
    r = sd("probe", d, "07", "--slice", "2.6:5.0")
    expect(r.returncode == 0 and "DRY RUN" in r.stdout and len(created()) == n, f"probe without --send must be a dry run:\n{r.stdout}")
    r = sd("probe", d, "07", "--slice", "2.6:5.0", "--send", "--confirm-credits", "2", status="nsfw")
    expect(r.returncode == 4 and "REJECTED" in r.stdout and len(created()) == n + 1 and created()[-1][2] == "seedance_2_0_mini",
           f"a rejected probe must say so (exit 4):\n{r.stdout}")

    r = sd("upscale", d, "seedance/takes/07_d1.mp4", "clip.mp4")
    expect(r.returncode == 0 and "DRY RUN" in r.stdout and "2.4 credits" in r.stdout and len(created()) == n + 1,
           f"upscale without --send must be a dry run with the total:\n{r.stdout}")
    r = sd("upscale", d, "seedance/takes/07_d1.mp4", "clip.mp4", "--send", "--confirm-credits", "2.4")
    ups = created()[n + 1:]
    expect(r.returncode == 0 and (d / "up" / "seedance" / "takes" / "07_d1.mp4").exists() and (d / "up" / "clip.mp4").exists()
           and len(ups) == 2 and ups[0][ups[0].index("--video-references") + 1].startswith("job-")
           and ups[1][ups[1].index("--video-references") + 1] == "clip.mp4",
           f"upscale: a take made here goes by its job id, another file by its path:\n{r.stdout}\n{ups}")
    text = json.dumps(read_json(d / "seedance" / "log.json"))
    expect("token" not in text.lower() and "balance" not in text.lower(), "the record must hold nothing about the account")
    ctx.note(f"{len(calls())} CLI calls, {len(created())} released jobs (1 take, 1 rejected take, 1 rejected probe, 2 upscales), "
             "5 dry runs and 3 refusals created nothing")


def run_engine(ctx):
    """claudia-music-video: a shot with "engine": "seedance" gets its start image jobs but no clip job; the night run
    names it and makes nothing; seedance.py makes it only with the release and hands it to the take folder."""
    need("ffmpeg")
    new, jobs_py, night = script("song-analysis", "new_project.py"), script("claudia-music-video", "jobs.py"), script("ai-video", "night_run.py")
    lines = ["Monday in the city", "another meeting waits"]
    song = tone(ctx, ctx.dir / "song.wav", 9.0)
    (ctx.dir / "lyrics.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    d = ctx.dir / "film"
    ctx.uv(new, d, "--song", song, "--lyrics", ctx.dir / "lyrics.txt", "--language", "en")
    words = [(w, 0.5 + 4.2 * li + 0.6 * k, 0.5 + 4.2 * li + 0.6 * k + 0.4, li) for li, l in enumerate(lines) for k, w in enumerate(l.split())]
    write_json(d / "analysis" / "song_sheet.json", song_sheet(9.0, words))
    (d / "analysis" / "vocals_lead.wav").write_bytes(song.read_bytes())
    for n in ("a.png", "b.png"):
        ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x64", "-frames:v", "1", d / n)
    P = read_json(d / "project.json")
    shot = {"technique": "lipsync", "lyrics": True, "idea": "test", "set": "in a glass corridor", "set_short": "in a glass corridor",
            "framing": "medium shot", "camera": "static camera", "action": "she walks towards the lens"}
    P.update({"seed": 7, "character_refs": ["a.png", "b.png"], "brief": {"wardrobe": "a grey blazer over a white top"},
              "sections": [dict(shot, name="s01", line=lines[0], **{"from": 0.3, "to": 4.5}),
                           dict(shot, name="s02", line=lines[1], engine="seedance", **{"from": 4.5, "to": 8.7})]})
    write_json(d / "project.json", P)
    out = ctx.uv(jobs_py, d, "--seeds", "1", "--start", "1", "--no-depth").stdout
    j = read_json(d / "jobs.json")
    ids = [x["id"] for x in j["jobs"]]
    expect("s01/ltx_s1" in ids and "s02/start_v1" in ids and not any(i.startswith("s02/") and "start" not in i for i in ids),
           f"the seedance shot must keep its start image job and get no clip job: {ids}")
    expect(j.get("hosted") == [{"shot": "s02", "engine": "seedance"}] and "HOSTED AND PAID" in out and "15 credits" in out,
           f"jobs.py did not name the hosted shot and its estimate:\n{out}")
    t = read_json(d / "seedance" / "takes.json")
    expect(t["vocals"] == "analysis/vocals_lead.wav" and t["deliver"] == "ai/seedance" and t["takes"]["s02"]["pick"] == "s02"
           and "@Image1 sings @Audio1" in t["takes"]["s02"]["prompt"] and lines[1] in t["takes"]["s02"]["prompt"],
           f"seedance/takes.json: {t}")
    r = ctx.uv(night, d / "jobs.json", "--status")
    expect("NOT part of this run" in r.stdout and "s02 (seedance)" in r.stdout, f"night_run does not name the hosted shot:\n{r.stdout}")

    (d / "fake_hf.py").write_text(FAKE, encoding="utf-8")
    log = d / "calls.jsonl"
    log.write_text("", encoding="utf-8")
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=854x480:r={FPS}", "-frames:v", "120", "-c:v", "libx264", "-pix_fmt", "yuv420p", d / "clip.mp4")
    env = {"ANIMATION_STUDIO_HIGGSFIELD": str(d / "fake_hf.py"), "FAKE_HF_LOG": str(log), "FAKE_HF_CLIP": str(d / "clip.mp4")}
    r = ctx.uv(SEEDANCE, "make", d, "s02", env=env, check=False)
    expect(r.returncode == 2 and "no start image is picked" in r.stdout, f"a take without a picked start image must stop:\n{r.stdout}")
    (d / "ai" / "start").mkdir(parents=True, exist_ok=True)
    ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=854x480", "-frames:v", "1", d / "ai" / "start" / "s02_v1.png")
    write_json(d / "selection.json", {"start": {"s02": "ai/start/s02_v1.png"}})
    r = ctx.uv(SEEDANCE, "make", d, "s02", env=env)
    expect("DRY RUN" in r.stdout and "15 credits" in r.stdout and "create" not in log.read_text(encoding="utf-8"),
           f"dry run of the engine shot:\n{r.stdout}")
    r = ctx.uv(SEEDANCE, "make", d, "s02", "--send", "--confirm-credits", "15", env=env)
    meta = read_json(d / "ai" / "seedance" / "s02_v1_d1.json")
    expect((d / "ai" / "seedance" / "s02_v1_d1.mp4").exists() and meta["kind"] == "seedance" and meta["shot"] == "s02"
           and abs(meta["song_start"] - 4.3) < 1e-6 and meta["fps"] == 24, f"the take was not handed to ai/seedance: {meta}")
    ctx.note("engine seedance: start image job only, hosted shot named by jobs.py and night_run, take delivered with its clip json")


TESTS = [Test("claudia-seedance-engine", run_engine, about='claudia-music-video "engine": "seedance": no clip job, release, hand-over'),
         Test("ai-video-seedance", run_seedance, about="seedance.py: dry runs, the credit release, rejected jobs - against a stand-in CLI")]
