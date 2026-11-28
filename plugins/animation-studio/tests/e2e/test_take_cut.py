"""film-finish take_cut.py: a film cut from two synthetic takes whose every frame says which frame it is (a bar that
moves 4 px per frame) - natural pieces, a seam inside a take, a soft slow-down, a designed jump, a raw slow-down;
then the reports (freezes, seams, trace), a part of the film, the fit crop, the takes' own sound and the refusals."""
import subprocess

from common import (FPS, Test, audio_samples, expect, expect_film, ffmpeg, first_loud, has_audio, loudest, need,
                    read_json, script, tone, video_frames, write_json)

CUT = script("film-finish", "take_cut.py")
FX = script("film-finish", "take_fx.py")
W, H, STEP, BAR = 480, 180, 4, 40          # an even step: 4:2:0 video places the bar on even pixels only


def take(ctx, out, frames, reverse=False, sound=None):
    """A white bar on black: in frame n its left edge is at 4n px (reverse: 440 - 4n)."""
    x = f"{W - BAR}-n*{STEP}" if reverse else f"n*{STEP}"
    a = ["-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}", "-f", "lavfi", "-i", f"color=white:s={BAR}x{H}:r={FPS}"]
    if sound:
        a += ["-f", "lavfi", "-i", f"sine=f={sound}:r=48000"]
    a += ["-filter_complex", f"[0][1]overlay=x='{x}':y=0[v]", "-map", "[v]"]
    if sound:
        a += ["-map", "2:a", "-c:a", "aac", "-shortest"]
    ctx.ff(*a, "-frames:v", frames, "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", out)


def bar_frames(path, reverse=False):
    """The take frame every film frame shows, read from where the bar is (a fraction for in-between pictures)."""
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"scale={W}:1:flags=area,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    out = []
    for k in range(len(raw) // W):
        row = raw[k * W:(k + 1) * W]
        s = sum(row)
        left = sum(i * v for i, v in enumerate(row)) / s + 0.5 - BAR / 2 if s else -1
        out.append((W - BAR - left) / STEP if reverse else left / STEP)
    return out


def run_take_cut(ctx):
    need("ffmpeg")
    d = ctx.dir
    (d / "takes").mkdir()
    take(ctx, d / "takes" / "a.mp4", 96, sound=440)
    take(ctx, d / "takes" / "b.mp4", 93, reverse=True)
    tone(ctx, d / "song.wav", 8.0, loud_from=3.0)
    segs = [{"take": "takes/a.mp4", "from": 0.0, "to": 1.03, "in": 0.21},                     # frames 5..29
            {"take": "takes/a.mp4", "from": 1.03, "to": 2.01, "in": 1.25},                    # joins: 30..52
            {"take": "takes/a.mp4", "from": 2.01, "to": 3.5, "in": 2.21, "out": 2.96},        # soft: 53..70 in 36 frames
            {"take": "takes/a.mp4", "from": 3.5, "to": 4.0, "in": 2.96},                      # joins: 71..82
            {"take": "takes/b.mp4", "from": 4.0, "to": 5.0},                                  # 0..23
            {"take": "takes/b.mp4", "from": 5.0, "to": 6.0, "in": 2.0},                       # a designed jump: 48..71
            {"take": "takes/b.mp4", "from": 6.0, "to": 7.0, "in": 3.0, "out": 3.5, "mode": "raw"}]   # 72..83, each twice
    cut = {"fps": FPS, "size": [W, H], "song": "song.wav", "segments": segs}
    write_json(d / "takes_cut.json", cut)

    out = ctx.uv(CUT, "cut", d / "takes_cut.json", "--sound", "both").stdout
    film = d / "takes_cut.mp4"
    expect_film(ctx, film, 168)
    expect("168 of 168 frames ok" in out, f"take_cut.py cut did not confirm the frame count:\n{out}")
    other = d / "takes_cut_takesound.mp4"
    expect(other.exists() and has_audio(other) and video_frames(other) == 168, "the version with the takes' own sound is missing or wrong")

    pos = bar_frames(film)
    ra, rb = bar_frames(d / "takes" / "a.mp4"), bar_frames(d / "takes" / "b.mp4", reverse=True)   # the takes, measured the same way
    for k in range(48):                                   # two natural pieces of one take, joined on the frame
        expect(abs(pos[k] - ra[5 + k]) < 0.4, f"film frame {k} shows take frame {pos[k]:.2f}, expected {ra[5 + k]:.2f} "
               "(natural pieces of one take must join on frame numbers)")
    for k in range(84, 96):
        expect(abs(pos[k] - ra[71 + k - 84]) < 0.4, f"film frame {k} shows take frame {pos[k]:.2f}, expected {ra[71 + k - 84]:.2f}")
    soft = pos[48:84]
    steps = [b - a for a, b in zip(pos[47:84], pos[48:85])]            # includes the step in and the step out
    expect(abs(soft[0] - ra[53]) < 0.6, f"the soft piece starts on take frame {soft[0]:.2f}, expected {ra[53]:.2f}")
    expect(min(steps) > -0.2 and max(steps) < 1.3, f"the soft piece runs backwards or skips: steps {min(steps):.2f}..{max(steps):.2f}")
    expect(sum(steps[:3]) / 3 > 0.7 and sum(steps[-3:]) / 3 > 0.7, f"the soft piece does not enter and leave at about "
           f"normal speed: {[round(s, 2) for s in steps[:3]]} ... {[round(s, 2) for s in steps[-3:]]}")
    expect(min(steps[14:22]) < 0.5, f"the soft piece is not slowest in the middle: {[round(s, 2) for s in steps[14:22]]}")
    posb = bar_frames(film, reverse=True)
    for k in range(96, 144):
        want = k - 96 if k < 120 else 48 + k - 120
        expect(abs(posb[k] - rb[want]) < 0.4, f"film frame {k} shows take b frame {posb[k]:.2f}, expected {rb[want]:.2f}")
    for k in range(144, 168):
        want = 72 + (k - 144) // 2
        expect(abs(posb[k] - rb[want]) < 0.4, f"raw slow-down: film frame {k} shows take frame {posb[k]:.2f}, expected {rb[want]:.2f}")

    r = ctx.uv(CUT, "freezes", film, check=False)
    times = [float(x.split()[0]) for x in r.stdout.splitlines() if " s  frame " in x]
    expect(r.returncode == 1 and times and min(times) >= 6.0, "freezes must report the repeated frames of the raw "
           f"piece (from 6 s on) and nothing before it:\n{r.stdout}")
    r = ctx.uv(CUT, "seams", d / "takes_cut.json", film, check=False)
    expect(r.returncode == 0 and r.stdout.count("  jump  ") == 1 and r.stdout.count("  smooth  ") == 4
           and "from 2.00 to 2.00" not in r.stdout and "<<" not in r.stdout,
           f"seams: expected 4 smooth seams and 1 designed jump, none flagged:\n{r.stdout}")
    r = ctx.uv(CUT, "trace", film, d / "takes" / "a.mp4", "--from", 0, "--to", 4, check=False)
    expect(r.returncode == 0 and "96 film frames, 0 flagged" in r.stdout, f"trace flags a clean cut:\n{r.stdout[-1500:]}")

    # a part of the film is cut on the film's own frame grid: the same pictures as in the whole film
    write_json(d / "fit.json", dict(cut, fit={"takes/b.mp4": [450, 160, W, H]}))
    ctx.uv(CUT, "cut", d / "takes_cut.json", "--from", 4, "--to", 6, "-o", d / "part.mp4")
    expect_film(ctx, d / "part.mp4", 48)
    part = bar_frames(d / "part.mp4", reverse=True)
    expect(all(abs(p - q) < 0.4 for p, q in zip(part, posb[96:144])), "a part cut with --from/--to differs from the whole film")
    ctx.uv(CUT, "cut", d / "fit.json", "--from", 4, "--to", 6, "--sound", "takes", "-o", d / "part.mp4")
    expect_film(ctx, d / "part_v2.mp4", 48)               # an existing output is never overwritten
    fitted = bar_frames(d / "part_v2.mp4", reverse=True)
    expect(fitted[0] < part[0] - 2, f'"fit" did not crop and enlarge the take (bar at {fitted[0]:.2f} vs {part[0]:.2f})')

    late = {"take": "takes/b.mp4", "from": 7.0, "to": 8.0, "in": 3.5}        # needs take frames 84..107, the take has 93
    for wrong, word in ((segs + [late], "too early"), (segs[:-1] + [dict(segs[-1], mode="smooth")], "unknown mode"),
                        (segs[:-1] + [dict(segs[-1], **{"from": 6.2})], "without a gap")):
        write_json(d / "bad.json", dict(cut, segments=wrong))
        r = ctx.uv(CUT, "cut", d / "bad.json", check=False)
        expect(r.returncode == 2 and word in r.stdout, f"a wrong list must stop with exit 2 and '{word}':\n{r.stdout[-600:]}")
    expect(not (d / "bad.mp4").exists(), "a refused list still wrote a film")
    # the effects track: each take's noises on film time with the same cut, retimed pieces silent, chosen windows only
    (d / "fx").mkdir()
    for name, bursts in (("a", [1.0]), ("b", [0.5, 3.2])):       # 3.2 s of take b lies in the raw (retimed) piece
        expr = "+".join(f"0.5*sin(2*PI*2000*t)*between(t\\,{x}\\,{x + 0.3})" for x in bursts)
        ctx.ff("-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d=4", "-ac", "2", d / "fx" / f"{name}.wav")
    out = ctx.uv(FX, "build", d / "takes_cut.json").stdout
    expect("5 pieces with their effects, 2 retimed piece(s) silent" in out, f"take_fx.py build:\n{out}")
    fx = audio_samples(d / "fx_all.wav")
    expect(abs(len(fx) / 48000 - 7.0) < 0.02, f"fx_all.wav is {len(fx) / 48000:.2f} s, the film 7.00 s")
    t_a, t_b = first_loud(fx, 48000, 3000), first_loud(fx, 48000, 3000, 2.0)
    expect(t_a is not None and abs(t_a - 19 / 24) < 0.03, f"the noise of take a (take second 1.0 = film frame 19) sits at {t_a}")
    expect(t_b is not None and abs(t_b - 4.5) < 0.03, f"the noise of take b sits at {t_b}, expected 4.5 s")
    expect(loudest(fx, 48000, 5.9, 7.0)[1] < 300, "a retimed piece must stay silent in the effects track")
    out = ctx.uv(FX, "candidates", d / "takes_cut.json").stdout
    wins = read_json(d / "fx_windows.json")
    expect(len(wins) == 2 and not any(w["on"] for w in wins) and wins[0]["from"] <= 0.8 <= wins[0]["to"] and "nobody listened" in out,
           f"candidates: expected the two noises as windows, all switched off:\n{out}")
    r = ctx.uv(FX, "mix", d / "takes_cut.json", check=False)
    expect(r.returncode != 0 and "switched on" in r.stdout, "mix with every window off must refuse")
    wins[0]["on"] = True
    write_json(d / "fx_windows.json", wins)
    ctx.uv(FX, "mix", d / "takes_cut.json", "--film", film)
    pick = audio_samples(d / "fx_pick.wav")
    level = loudest(pick, 48000, 0.7, 1.2)[1] / loudest(fx, 48000, 0.7, 1.2)[1]
    expect(0.2 < level < 0.3, f"a window at -12 dB should play at a quarter of the level, got {level:.2f}")
    expect(loudest(pick, 48000, 4.0, 5.2)[1] < 100, "a window that is switched off plays")
    expect_film(ctx, d / "takes_cut_fx.mp4", 168)
    ctx.note(f"168 frames exact, pieces of one take joined on the frame, soft piece steps {min(steps):.2f}..{max(steps):.2f}, "
             f"raw piece doubled, 1 jump + 4 smooth seams, part and fit cuts, 3 refusals; effects track on film time, 1 of 2 windows mixed")


TESTS = [Test("film-finish-take-cut", run_take_cut, about="take_cut.py: frame-exact cut from takes, soft / raw retime, seam reports; take_fx.py effects track")]
