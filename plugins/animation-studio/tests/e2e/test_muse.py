"""ai-video muse.py against the stand-in for the higgsfield CLI of test_seedance.py (no network, no account, no credits):
  - cost / make / upscale without the release create nothing; a wrong price is refused (exit 3)
  - the prompt: song seconds become take seconds, the closing lines are added once with the copy sentence last, the
    words the vocal runs on into are named; known traps give notes, a tag without a file stops
  - the piece of the vocal starts "pre" before the line and is exactly as long as the take
  - a take never lands on an older one, gets a copy with the song, and a failed download can be fetched later
  - a rejected job is reported (exit 4) and not retried."""
import json

from common import FPS, Test, audio_seconds, expect, need, read_json, script, tone, write_json
from test_seedance import FAKE

MUSE = script("ai-video", "muse.py")
COPY = "Copy the audio from @Audio1 exactly without any changes."


def run_muse(ctx):
    need("ffmpeg")
    d = ctx.dir
    (d / "muse").mkdir()
    tone(ctx, d / "lead.wav", 20.0)
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=1280x720:r={FPS}", "-frames:v", "1", d / "start.png")
    ctx.ff("-f", "lavfi", "-i", f"testsrc2=s=1280x720:r={FPS}", "-frames:v", "144", "-c:v", "libx264", "-pix_fmt", "yuv420p", d / "clip.mp4")
    words = [("eins", 3.0), ("zwei", 4.5), ("drei", 6.6), ("vier", 7.4), ("fuenf", 9.5)]
    write_json(d / "sheet.json", {"words": [{"word": w, "t": t, "end": t + 0.3} for w, t in words]})
    good = ('The clip opens directly on @Image1 and is one continuous shot, no cuts.\n[[3.0-5.2]], Mara sings: "eins zwei"\n'
            "Mara is always the person nearest to the camera.")
    write_json(d / "muse" / "takes.json", {
        "vocals": "lead.wav", "song": "lead.wav", "sheet": "sheet.json",
        "takes": {"07": {"from": 3.0, "to": 6.4, "image": "start.png", "prompt": good},
                  "08": {"slice": [3, 5], "image": "start.png",
                         "prompt": f'{COPY}\n@Image1. Mara sings: "eins". Mara sings: "eins". Crossed fingers. Guests spin past close '
                                   "to the camera. 7.5 s: she bows.\nNo subtitles."},
                  "09": {"from": 6.0, "to": 9.0, "image": "start.png", "audio": False, "prompt": "Opens on @Image1. She walks."},
                  "10": {"from": 6.0, "to": 9.0, "image": "start.png", "prompt": "@Image2 sings @Audio1"},
                  "11": {"from": 1.0, "to": 40.0, "image": "start.png", "prompt": "@Image1"},
                  "12": {"from": 8.0, "to": 10.0, "frame_of": {"take": "clip.mp4", "at": 1.5}, "sing": 1.0, "prompt": good}}})
    (d / "fake_hf.py").write_text(FAKE, encoding="utf-8")
    log = d / "calls.jsonl"
    log.write_text("", encoding="utf-8")
    env = {"ANIMATION_STUDIO_HIGGSFIELD": str(d / "fake_hf.py"), "FAKE_HF_LOG": str(log), "FAKE_HF_CLIP": str(d / "clip.mp4")}
    calls = lambda: [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]   # noqa: E731
    created = lambda: [c for c in calls() if c[1] == "create"]                               # noqa: E731

    def mu(*args, **extra):
        return ctx.uv(MUSE, *args, env={**env, **extra}, check=False)

    # 3.0 - 0.4 .. 6.4 + 1.5 = 5.3 s -> 6 whole seconds, song 2.6 - 8.6
    r = mu("make", d, "07")
    expect(r.returncode == 0 and "DRY RUN" in r.stdout and "--confirm-credits 6" in r.stdout and "note:" not in r.stdout
           and not created(), f"dry run of a clean take:\n{r.stdout}")
    p = read_json(d / "muse" / "prompts" / "07.json")
    expect('0.4-2.6 s, Mara sings: "eins zwei"' in p and 'From 4.0 s the same singer keeps singing' in p and '"drei vier"' in p
           and "fuenf" not in p and p.endswith("No subtitles, no on-screen text.\n" + COPY), f"prompt: {p!r}")
    expect(abs(audio_seconds(d / "muse" / "audio" / "07.wav") - 6.0) < 0.02, "the vocal is not exactly as long as the take")

    r = mu("cost", d, "08", "09", "12")
    p = read_json(d / "muse" / "prompts" / "08.json")
    expect(p.count(COPY) == 1 and p.endswith(COPY) and p.lower().count("no subtitles") == 1, f"closing lines: {p!r}")
    for word in ("opens directly", "named twice", "finger heart", "guests in front", "in front of the singer",
                 "after the end of the 5 s take: 7.5"):
        expect(word in r.stdout, f'no note about "{word}":\n{r.stdout}')
    p9 = read_json(d / "muse" / "prompts" / "09.json")
    c9 = next(c for c in calls() if "@muse/prompts/09.json" in c)
    expect("no speech" in p9 and "@Audio1" not in p9 and "--audio-references" not in c9, f"silent take: {p9!r} {c9}")
    expect((d / "muse" / "start" / "12.png").exists() and abs(audio_seconds(d / "muse" / "audio" / "12.wav") - 4.0) < 0.02,
           "continuation take: start frame or the length of the vocal with \"sing\"")
    expect("@Image2" in mu("make", d, "10").stdout and mu("make", d, "10").returncode == 2, "a tag without a file must stop")
    expect("4 to 30 s" in mu("make", d, "11").stdout, "a take over 30 s must stop")

    for extra in (["--send"], ["--send", "--confirm-credits", "5"]):
        r = mu("make", d, "07", *extra)
        expect(r.returncode == 3 and "not sent" in r.stdout and not created(), f"make {extra} must be refused:\n{r.stdout}")
    (d / "muse" / "takes" / "07_d1.mp4").write_bytes(b"an older take")
    send = ("--send", "--confirm-credits", "6")
    r = mu("make", d, "07", *send)
    c, rec = created()[0], read_json(d / "muse" / "log.json")
    expect(r.returncode == 0 and len(created()) == 1 and (d / "muse" / "takes" / "07_d2.mp4").exists()
           and (d / "muse" / "takes" / "07_d1.mp4").read_bytes() == b"an older take"
           and abs(audio_seconds(d / "muse" / "takes" / "07_d2_song.mp4") - 6.0) < 0.1, f"a released take:\n{r.stdout}")
    expect(c[2] == "muse_video_2_0" and c[c.index("--duration") + 1] == "6" and c[c.index("--image-references") + 1] == "start.png"
           and c[c.index("--audio-references") + 1] == "muse/audio/07.wav" and rec[-1]["prompt"].endswith(COPY), f"job {c}\n{rec[-1]}")

    r = mu("make", d, "07", *send, FAKE_HF_URL=(d / "gone.mp4").as_uri())
    expect(r.returncode == 1 and "fetch" in r.stdout and read_json(d / "muse" / "log.json")[-1]["job_id"],
           f"a failed download must keep the paid job in the record:\n{r.stdout}")
    r = mu("fetch", d, "07", "3")
    expect(r.returncode == 0 and (d / "muse" / "takes" / "07_d3.mp4").exists() and len(created()) == 2
           and "error" not in read_json(d / "muse" / "log.json")[-1], f"fetch:\n{r.stdout}")
    r = mu("make", d, "07", *send, FAKE_HF_STATUS="nsfw")
    expect(r.returncode == 4 and "Not retried" in r.stdout and len(created()) == 3, f"a rejected job:\n{r.stdout}")

    mu("keep", d, "07", "2", "--note", "good turn")
    r = mu("list", d)
    expect("KEPT good turn" in r.stdout and "08, 09" in r.stdout, f"keep / list:\n{r.stdout}")
    r = mu("upscale", d, "muse/takes/07_d2.mp4")
    expect("DRY RUN" in r.stdout and len(created()) == 3 and calls()[-1][calls()[-1].index("--video-references") + 1].startswith("job-"),
           f"upscale without a release:\n{r.stdout}")
    ctx.note("prompt closing, notes, vocal length, release, no overwriting, fetch after a failed download, rejected job")


TESTS = [Test("ai-video-muse", run_muse, about="muse.py: prompt, vocal, release, fetch, rejected jobs - against a stand-in CLI")]
