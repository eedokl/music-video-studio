"""film-finish light_points.py, sparkle_swarm.py, match_take.py and the fixed end image of the H3 scripts (ai-video
minimax.py / minimax_ref.py / h3_chain.py --end-image), all on synthetic input. Lights: dark before "at", on after it,
moving with the body, nothing outside the zone, sound and frame count kept, a glint goes out again on a still. Dust:
only near its path and only while it flies, --only on black. Match: colour distance to the reference falls, a light
change inside the shot is reported. End image: the workflow graph carries it in BOTH passes; nothing is sent."""
import json
import sys

from common import SKILLS, Test, expect, ffmpeg, ffprobe, need, script, write_json

FF = "film-finish"


def grey(ctx, path, t, box):
    """Mean brightness (0-255) of box = w:h:x:y at second t."""
    import subprocess
    r = subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t}", "-i", str(path), "-frames:v", "1", "-vf",
                        f"crop={box},scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    expect(len(r.stdout) == 1, f"no frame of {path} at {t}")
    return r.stdout[0]


def run_layers(ctx):
    need("ffmpeg")
    d = ctx.dir
    # a body (grey box with a pattern) that moves 24 px to the right in 2 s; the lit picture shows it at its start place
    body = "drawbox=x=0:y=0:w=640:h=360:color=0x202020:t=fill"
    ctx.ff("-f", "lavfi", "-i", "color=c=0x202020:s=640x360:r=24:d=2", "-f", "lavfi", "-i",
           "mandelbrot=s=200x240:r=24,hue=s=0,eq=brightness=-0.35:contrast=0.35,trim=end_frame=1,loop=47:1:0,setpts=N/24/TB",
           "-f", "lavfi", "-i", "sine=f=330:r=48000:d=2", "-filter_complex", "[0:v][1:v]overlay=x='220+5*t':y=60:shortest=1[v]",
           "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", "-c:a", "aac", d / "take.mp4")
    ctx.ff("-i", d / "take.mp4", "-frames:v", "1", "-vf",
           "drawbox=x=300:y=150:w=5:h=5:color=white:t=fill,drawbox=x=30:y=30:w=5:h=5:color=white:t=fill", d / "lit.png")
    zone = [[.35, .2], [.65, .2], [.65, .8], [.35, .8]]
    write_json(d / "lights.json", {"points": [{"lit": "lit.png", "zone": zone, "at": 1.0, "ramp": .1, "max_shift": .05}]})
    ctx.uv(script(FF, "light_points.py"), d / "take.mp4", d / "lights.json", "-o", d / "lights.mp4")
    lamp = "7:7:299:149"
    was, dark = grey(ctx, d / "take.mp4", .8, lamp), grey(ctx, d / "lights.mp4", .8, lamp)
    expect(abs(was - dark) <= 4, f"light on before its time: {was} -> {dark}")
    late = "7:7:307:149"                                       # the body has moved about 8-9 px by 1.75 s
    was, lit = grey(ctx, d / "take.mp4", 1.75, late), grey(ctx, d / "lights.mp4", 1.75, late)
    expect(lit - was > 50, f"the light should be on and have moved with the body: {was} -> {lit}")
    out = grey(ctx, d / "lights.mp4", 1.75, "20:20:22:22") - grey(ctx, d / "take.mp4", 1.75, "20:20:22:22")
    expect(abs(out) <= 2, f"the lamp outside the zone must stay off: {out}")
    c = rgb(d / "lights.mp4", .5, "20:20:100:100")
    expect(max(c) - min(c) <= 1, f"a neutral grey must stay neutral, got {c}")
    p = ctx.run([ffmpeg(), "-hide_banner", "-i", d / "lights.mp4"], check=False).stdout
    expect("Audio:" in p, "light_points.py dropped the sound")

    # a still with a glint that goes out again, and a push
    write_json(d / "glint.json", {"seconds": 1.5, "push": .02, "glints": [
        {"path": [[0, .8, .5]], "amp": [[.2, 0], [.5, 1], [.9, 0]], "r": .02}]})
    ctx.uv(script(FF, "light_points.py"), d / "lit.png", d / "glint.json", "-o", d / "glint.mp4")
    g = [grey(ctx, d / "glint.mp4", t, "16:16:504:172") for t in (.1, .5, 1.2)]
    expect(g[1] > g[0] + 60 and abs(g[2] - g[0]) < 6, f"glint off / on / off again: {g}")
    r = ctx.uv(script(FF, "light_points.py"), d / "lit.png", write(d / "none.json", {
        "seconds": 1, "points": [{"lit": "lit.png", "zone": [[.7, .1], [.9, .1], [.9, .3]]}]}), "-o", d / "no.mp4", check=False)
    expect(r.returncode and "no lights found" in r.stdout and not (d / "no.mp4").exists(), f"empty zone must stop:\n{r.stdout[-300:]}")

    # dust: along the path while it flies, nowhere else; reproducible
    write_json(d / "dust.json", {"swarms": [{"path": [[.3, .1, .2], [.7, .3, .3], [1.1, .3, .8]], "amount": 14}],
                                 "edges": [{"path": [[.5, .7, .9, .3], [1.0, .7, .9, .7]]}]})
    ctx.uv(script(FF, "sparkle_swarm.py"), d / "take.mp4", d / "dust.json", "-o", d / "dust.mp4", "--only")
    near = [grey(ctx, d / "dust.mp4", t, "80:80:150:68") for t in (.1, .75)]
    expect(near[0] <= 2 and near[1] > 8, f"swarm only while it flies: {near}")
    expect(grey(ctx, d / "dust.mp4", .75, "60:60:300:290") <= 2, "dust away from every path")
    expect(grey(ctx, d / "dust.mp4", .75, "128:50:448:155") > 4, "no sparks at the edge")
    r = ctx.uv(script(FF, "sparkle_swarm.py"), d / "take.mp4", write(d / "bad.json", {
        "swarms": [{"path": [[1, .1, .1], [.5, .2, .2]]}]}), "-o", d / "no.mp4", check=False)
    expect(r.returncode and "times must rise" in r.stdout, f"falling times must stop:\n{r.stdout[-300:]}")

    # match: a darker, more colourful copy comes back to its source; a light that goes on is reported
    ctx.ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=1,eq=contrast=0.7", "-pix_fmt", "yuv420p", d / "ref.mp4")
    ctx.ff("-i", d / "ref.mp4", "-vf", "eq=brightness=-0.12:saturation=1.3,unsharp=5:5:1.5", d / "hard.mp4")
    o = ctx.uv(script(FF, "match_take.py"), d / "hard.mp4", "--ref", d / "ref.mp4", "-o", d / "matched.mp4", "--lut",
               d / "c.cube").stdout
    a, b = (float(x) for x in o.split("colour distance ")[1].split(" of")[0].split(" -> "))
    expect(a > 10 and b < a * .45, f"colour distance should fall with strength 0.75: {o}")
    now, want, before = (grey(ctx, d / f, .5, "640:360:0:0") for f in ("matched.mp4", "ref.mp4", "hard.mp4"))
    expect(abs(now - want) < abs(before - want) * .5, f"picture brightness {before} -> {now}, reference {want}")
    expect((d / "c.cube").read_text().startswith("LUT_1D_SIZE 256"), "no LUT written")
    ctx.ff("-i", d / "ref.mp4", "-vf", "eq=brightness='if(gt(t,0.5),0,-0.4)':eval=frame", d / "switch.mp4")
    o = ctx.uv(script(FF, "match_take.py"), d / "switch.mp4", "--ref", d / "ref.mp4", "-o", d / "m2.mp4").stdout
    expect("changes inside the shot" in o, f"light going on inside the shot not reported:\n{o}")
    ctx.uv(script(FF, "match_take.py"), d / "lit.png", "--ref", d / "ref.mp4", "-o", d / "lit_look.png")
    expect((d / "lit_look.png").stat().st_size > 1000, "picture output")


def rgb(path, t, box):
    import subprocess
    return list(subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{t}", "-i", str(path), "-frames:v", "1", "-vf",
                                f"crop={box},scale=1:1:flags=area+accurate_rnd,format=rgb24", "-f", "rawvideo", "-"],
                               capture_output=True).stdout)


def write(path, data):
    write_json(path, data)
    return path


def run_end_image(ctx):
    need("ffmpeg")
    d = ctx.dir
    for n in ("start", "end"):
        ctx.ff("-f", "lavfi", "-i", "color=c=gray:s=64x36", "-frames:v", "1", d / f"{n}.png")
    ctx.ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "6", d / "a.wav")
    sys.path.insert(0, str(SKILLS / "ai-video" / "scripts"))
    code = ("import json,sys; sys.path.insert(0, sys.argv[1]); import minimax, minimax_ref as r\n"
            "print(json.dumps([minimax.workflow('s.png','a.wav','p',124,1,'x',quality=q,end=e) for q in (None,'dev') for e in (None,'e.png')]"
            " + [r.workflow(['f.png'],'a.wav','p',124,1,'x',quality='dev',mode=m,context=c,end='e.png') "
            "for m,c in (('ref','p.mkv'),('silence',None))]))")
    (d / "graphs.py").write_text("# /// script\n# requires-python = \">=3.12\"\n# dependencies = [\"numpy==2.5.4\"]\n# [tool.uv]\n"
                                 "# exclude-newer = \"2026-11-14T00:00:00Z\"\n# ///\n" + code, encoding="utf-8")
    g = json.loads(ctx.uv(d / "graphs.py", SKILLS / "ai-video" / "scripts").stdout.strip().splitlines()[-1])
    expect("last_frame" not in json.dumps(g[0]) + json.dumps(g[2]), "an end image without being asked for")
    for wf, nodes in ((g[1], ("20",)), (g[3], ("20", "50"))):
        for n in nodes:
            expect(wf[wf[n]["inputs"]["last_frame"][0]]["inputs"]["image"] == "e.png", f"node {n} lacks the end image")
    for wf, context in ((g[4], True), (g[5], False)):
        for guider, latent in (("30", "20"), ("53", "50")):
            chain, n = [], wf[guider]["inputs"]["conditioning"][0]
            while wf[n]["class_type"] == "MiniMaxH3AddGuide":
                chain.append(wf[n]["inputs"])
                n = wf[n]["inputs"]["positive"][0]
            expect(n == latent and chain[0]["frame_idx"] == -1 and chain[0]["latent"] == [latent, 1]
                   and wf[chain[0]["image"][0]]["inputs"]["image"] == "e.png", f"guider {guider}: end anchor wrong: {chain}")
            starts = [c for c in chain if c["frame_idx"] == 0 and "image" in c]
            expect(len(starts) == context, f"guider {guider}: context anchor lost or invented: {chain}")
    M = script("ai-video", "minimax.py")
    r = ctx.uv(M, d / "start.png", d / "a.wav", "p", "-o", d / "o.mp4", "--end-image", d / "missing.png", "--dry-run", check=False)
    expect(r.returncode and "not found" in r.stdout, f"missing end image must stop:\n{r.stdout[-300:]}")
    ctx.uv(M, d / "start.png", d / "a.wav", "p", "-o", d / "o.mp4", "--quality", "dev", "--end-image", d / "end.png", "--dry-run")
    ctx.uv(script("ai-video", "minimax_ref.py"), "p", "-o", d / "o.mp4", "--ref", d / "start.png", "--quality", "dev",
           "--end-image", d / "end.png", "--dry-run")
    prompt = "subject_definitions:\n<Subject 1> is the woman in <Picture 1>.\n\ndetailed_description:\n[Shot 1] She walks.\n"
    chain = write(d / "chain.json", {"refs": ["start.png"], "shots": [{"name": "s1", "prompt": prompt, "end_image": "end.png"}]})
    o = ctx.uv(script("ai-video", "h3_chain.py"), chain, "--dry-run").stdout
    expect("end.png" in o, f"h3_chain.py lost the end image:\n{o}")
    expect(not (d / "o.mp4").exists(), "something was rendered")


TESTS = [Test("take-layers", run_layers, about="light_points.py, sparkle_swarm.py, match_take.py on a synthetic take"),
         Test("h3-end-image", run_end_image, about="the fixed end image in the H3 workflows (both passes) and the chain; no GPU")]
