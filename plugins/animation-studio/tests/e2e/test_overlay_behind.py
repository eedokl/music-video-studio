"""film-finish overlays.py "behind": true + ai-video near_masks.py --ref: a gag is cut out where the picture is nearer
than the spot it hangs on. The depth model is not run (no GPU job): the masks are synthetic, the rule that turns a
depth map into "nearer than this spot" is called directly."""
import subprocess

from common import SKILLS, Test, expect, ffmpeg, need, read_json, script, song_sheet, tone, write_json

NEW = script("song-analysis", "new_project.py")
OVERLAYS = script("film-finish", "overlays.py")
W, H = 1280, 720


def alpha_mean(mov, t, x0, x1, y0=0.08, y1=0.32):
    raw = subprocess.run([ffmpeg(), "-v", "error", "-ss", str(t), "-i", str(mov), "-vf", "alphaextract,format=gray",
                          "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True).stdout
    rows = [raw[y * W + int(x0 * W):y * W + int(x1 * W)] for y in range(int(y0 * H), int(y1 * H))]
    return sum(sum(r) for r in rows) / max(1, sum(len(r) for r in rows))


def run_behind(ctx):
    need("ffmpeg")
    song = tone(ctx, ctx.dir / "song.wav", 2.0)
    (ctx.dir / "lyrics.txt").write_text("five o clock\n", encoding="utf-8")
    d = ctx.dir / "film"
    ctx.uv(NEW, d, "--song", song, "--lyrics", ctx.dir / "lyrics.txt", "--language", "en")
    write_json(d / "analysis" / "song_sheet.json", song_sheet(2.0, [("five", 0.3, 0.6, 0), ("o", 0.7, 0.8, 0), ("clock", 0.9, 1.3, 0)]))
    P = read_json(d / "project.json")
    P.update({"sections": [{"name": "a", "from": 0.0, "to": 2.0}],
              "gags": [{"word": "five", "text": "FIVE", "place": "top_right", "behind": True, "duration": 1.5, "size": 110}]})
    write_json(d / "project.json", P)

    out = ctx.uv(OVERLAYS, "a", "--project", d).stdout
    mov = d / "overlays" / "a.mov"
    left, right = alpha_mean(mov, 1.0, 0.66, 0.77), alpha_mean(mov, 1.0, 0.79, 0.90)
    expect("drawn IN FRONT" in out and "near_masks.py --frames scenes/a --out masks/a --ref 0.78 0.2" in out,
           f"without masks overlays.py must say that the gag is drawn in front and how to make them:\n{out}")
    expect(left > 20 and right > 20, f"without masks the whole gag must be visible (alpha {left:.0f} / {right:.0f})")

    # masks: everything right of the gag's centre is "near" (a person standing there); and the rule behind --ref
    code = "\n".join([
        "import sys, numpy as np", "from pathlib import Path", "from PIL import Image",
        f"sys.path.insert(0, r'{SKILLS / 'ai-video' / 'scripts'}')", "import near_masks",
        "out = Path(sys.argv[1]); out.mkdir(parents=True)",
        "a = np.zeros((36, 64), np.uint8); a[:, 50:] = 255",
        "m = Image.new('RGBA', (64, 36), (255, 255, 255, 0)); m.putalpha(Image.fromarray(a))",
        "[m.save(out / f'f.{k:04d}.png') for k in range(1, 49)]",
        "d = np.full((90, 160), 60.0); d[:, 80:128] = 140.0; d[60:, :40] = 5.0",     # wall, a person, something far away
        "al = near_masks.near_of_ref(d, (0.78, 0.2))",
        "print('person', round(float(al[20, 100]), 2), 'wall', round(float(al[20, 140]), 2), 'far', round(float(al[80, 10]), 2))",
        "al = near_masks.near_of_ref(d, (0.7, 0.2), level=200)",
        "print('level', round(float(al[20, 100]), 2))"])
    r = ctx.py(code, deps_from=[OVERLAYS], name="masks.py", args=[d / "masks" / "a"]).stdout
    expect("person 1.0 wall 0.0 far 0.0" in r, f"near_of_ref: a person in front of the spot must be near, the wall and "
           f"anything farther not:\n{r}")
    expect("level 0.0" in r, f"near_of_ref with a fixed level above the person must not call it near:\n{r}")

    out = ctx.uv(OVERLAYS, "a", "--project", d).stdout
    left, right = alpha_mean(mov, 1.0, 0.66, 0.77), alpha_mean(mov, 1.0, 0.80, 0.90)
    expect("1 gag(s) behind what is near" in out and "IN FRONT" not in out, f"overlays.py did not use the masks:\n{out}")
    expect(left > 20 and right < 1, f"the gag must be cut out where the mask says near (alpha left {left:.0f}, right {right:.1f})")
    ctx.note(f"gag alpha left / right of the near edge: {left:.0f} / {right:.1f}; without masks drawn in front with a note")


TESTS = [Test("film-finish-overlay-behind", run_behind, about='overlays.py "behind": true with near masks; near_masks.py rule for --ref')]
