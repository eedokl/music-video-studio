"""stage-3d stage_screen: a page of the project on a laptop in a 3D clip - photographed per frame before Blender
starts, laid on the screen, typed on a keyboard with single keys, with a light arc in the clip; after the page
changes only the frames whose screen picture changed are rendered again."""
import re

from common import Test, expect, need, read_json, script, write_json

FILM3D = script("animated-3d-film", "film3d.py")
RUN = script("stage-3d", "stage_run.py")
SCREEN = script("stage-3d", "stage_screen.py")

PAGE = '''<!doctype html><html><body style="margin:0;background:{bg}"><div id="x" style="font:60px sans-serif"></div>
<script>const t = parseFloat(new URLSearchParams(location.search).get("t") || "0");
document.getElementById("x").textContent = t < {late} ? "A" : "late " + t.toFixed(3);</script></body></html>
'''

SCENE = '''import stage_screen as SC
import stage_sets as sets

FRAMES = 8


def build(S):
    R = sets.office(S, mood="golden")
    sets.light_arc(S, R, [(1, "golden"), (8, "night")])
    scr = SC.screen(S, R["laptop"], "desk", emit=1.5)
    scr.glow(8, 0.7)
    kb = SC.keyboard(S, (0.4, 0.2, sets.TABLE_Z), w=0.3)
    hits = kb.type("Hi a", 2, 7)
    assert [c for _, c in hits] == list("Hi a") and hits == SC.typing("Hi a", 2, 7), hits
    f = hits[1][0]
    k = kb.keys["i"]
    assert k.lch(2).eval(f) < kb.rest["i"] - 1e-4 and abs(k.lch(2).eval(f + 6) - kb.rest["i"]) < 1e-6, "key i did not go down"
    assert kb.keys["shift"].lch(2).eval(hits[0][0]) < kb.rest["shift"], "the capital did not hold shift"
    assert kb.press("no such key", 3) is None and kb.press("enter", 99) is None
    S.shot(1, (1.2, -2.2, 1.3), (1.4, 0.4, 0.6), lens=40, fstop=4)
'''


def run_screen(ctx):
    need("ffmpeg", "blender", "browser")
    d = ctx.dir / "film"
    ctx.uv(FILM3D, "new", d, "--title", "E2E screen", "--seed", "7", "--cast", "mo:bear", "--size", "640x360")
    P = read_json(d / "project.json")
    P["clips"] = [{"name": "c01_opening", "frames": 8}]
    write_json(d / "project.json", P)
    out = ctx.uv(SCREEN, "new", d, "desk", "--size", "642x400")
    P = read_json(d / "project.json")
    expect(P.get("screens") == {"desk": {"page": "screens/desk.html", "size": [642, 400]}} and
           (d / "screens" / "desk.html").exists(), f"stage_screen.py new: {P.get('screens')}\n{out.stdout}")
    page = d / "screens" / "desk.html"
    page.write_text(PAGE.format(bg="#30c060", late=9.0), encoding="utf-8")
    (d / "scenes" / "c01_opening.py").write_text(SCENE, encoding="utf-8")
    out = ctx.uv(RUN, "film", d, "--q", "draft", timeout=900)
    pics = d / "out" / "c01_opening" / "screens" / "desk"
    ix = read_json(d / "out" / "c01_opening" / "screens" / "desk.json")
    expect(len(list(pics.glob("s_*.png"))) == 8 and len(ix["frames"]) == 8 and len(set(ix["frames"].values())) == 1,
           f"screen pictures of the first build are wrong: {sorted(p.name for p in pics.glob('*'))} {ix}")
    frames = d / "out" / "c01_opening" / "draft"
    expect(len(list(frames.glob("f_*.png"))) == 8, f"8 frames expected:\n{out.stdout[-800:]}")
    out = ctx.uv(RUN, "film", d, "--q", "draft", timeout=900)
    expect("SCREEN" not in out.stdout and "0 of 8 frames to render" in out.stdout,
           f"a second run without a change photographed or rendered again:\n{out.stdout[-800:]}")
    # the page changes from film second 0.2 on (frames 6-8): only those are photographed anew and rendered again
    mt = {p.name: p.stat().st_mtime for p in frames.glob("f_*.png")}
    page.write_text(PAGE.format(bg="#30c060", late=0.2), encoding="utf-8")
    out = ctx.uv(RUN, "film", d, "--q", "draft", timeout=900)
    newer = sorted(int(n[2:6]) for n, t in mt.items() if (frames / n).stat().st_mtime > t)
    expect("3 of 8 pictures are new" in out.stdout and re.search(r"CHANGED c01_opening 3 of 8", out.stdout)
           and newer == [6, 7, 8], f"after the page change: re-rendered {newer}\n{out.stdout[-1200:]}")
    # an unknown screen stops the build with what to do
    (d / "scenes" / "c01_opening.py").write_text(SCENE.replace('"desk", emit', '"wall", emit'), encoding="utf-8")
    out = ctx.run(["uv", "run", "--offline", RUN, "clip", d, "c01_opening", "--stills", "1"], check=False, timeout=600)
    expect(out.returncode != 0 and 'screen "wall" is not in project.json' in out.stdout,
           f"an undeclared screen was not reported:\n{out.stdout[-800:]}")


TESTS = [Test("animated-3d-film-screen", run_screen, about="stage_screen: a project page photographed per frame on a "
                                                           "laptop, keys typed, light arc; a page change re-renders "
                                                           "only its frames")]
