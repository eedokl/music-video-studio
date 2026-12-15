"""stage-3d acting for a tired figure: a hop that lands on a raised thing, a yawn, lying down, sleep, getting up -
checked on the channels inside the scene, and one frame of the lying figure is rendered."""
from common import Test, expect, need, read_json, script, write_json

FILM3D = script("animated-3d-film", "film3d.py")
RUN = script("stage-3d", "stage_run.py")

SCENE = '''import stage_actor as K
import stage_sets as sets

FRAMES = 120


def build(S):
    sets.office(S, mood="night")
    mo = K.cast(S, {"mo": "bear"})["mo"]
    mo.at(1, 0.0, -1.6, 180, ease="hold")
    mo.hop(4, h=0.3, dur=10, to=(0.4, -1.6), to_z=0.12)                 # onto a step 12 cm up
    assert abs(mo.root.lch(2).eval(14) - 0.12) < 1e-6 and mo.root.lch(2).eval(4) == 0.0, "hop(to_z) did not land up there"
    mo.hop(18, h=0.2, dur=8, to=(0.0, -1.6), to_z=0.0)
    assert abs(mo.root.lch(2).eval(30)) < 1e-6, "the hop back did not reach the floor"
    lids = [c for c, _ in mo._lids()]
    open0 = lids[0].base(30)                    # base(): without the random blinks
    mouth0 = mo.mouth_ch.eval(30)
    end = mo.yawn(32, dur=30)
    assert end == 62 and mo.mouth_ch.eval(46) > 1.0 and lids[0].eval(46) < 0.3 * open0, "no yawn at frame 46"
    assert abs(mo.mouth_ch.eval(64) - mouth0) < 1e-6 and abs(lids[0].base(64) - open0) < 1e-6, "the yawn did not end"
    assert mo.head.rch(0).eval(46) < mo.head.rch(0).eval(64) - 8, "the head did not go back and return"   # (idle drift)
    down = mo.lie_down(66, dur=20)
    assert down == 86 and abs(mo.sq.rch(0).eval(86) + 90) < 1e-6, "not on its back"
    assert abs(mo.sq.lch(2).eval(86) - mo.back) < 1e-3 and mo.sq.lch(2).eval(66) == 0.0, "the back is not on the ground"
    assert mo.off_floor(80) and not mo.off_floor(60)
    mo.sleep(88, 100)
    assert lids[0].eval(96) < 0.3 * open0 and abs(lids[0].base(108) - open0) < 1e-6, "asleep: eyes shut, then open"
    up = mo.get_up(102, dur=16)
    assert up == 118 and abs(mo.sq.rch(0).eval(118)) < 1e-6 and abs(mo.sq.lch(2).eval(119)) < 1e-3, "not up again"
    assert not mo.off_floor(118)
    S.shot(1, (2.2, -4.2, 0.9), (0.0, -1.4, 0.3), lens=40, fstop=5.6)
'''


def run_acting(ctx):
    need("blender")
    d = ctx.dir / "film"
    ctx.uv(FILM3D, "new", d, "--title", "E2E acting", "--seed", "7", "--cast", "mo:bear", "--size", "640x360")
    P = read_json(d / "project.json")
    P["clips"] = [{"name": "c01_opening", "frames": 120}]
    write_json(d / "project.json", P)
    (d / "scenes" / "c01_opening.py").write_text(SCENE, encoding="utf-8")
    out = ctx.uv(RUN, "clip", d, "c01_opening", "--stills", "46,92", timeout=900)
    stills = sorted(p.name for p in (d / "out" / "c01_opening").glob("stills*/f_*.png"))
    expect(stills == ["f_0046.png", "f_0092.png"], f"stills of the yawn and of the sleeping figure: {stills}\n"
                                                    f"{out.stdout[-1200:]}")


TESTS = [Test("stage-3d-acting", run_acting, about="acting: hop onto a raised thing, yawn, lie down, sleep, get up")]
