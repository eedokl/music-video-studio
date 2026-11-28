# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Sound effects from the takes' own sound tracks, laid on the film with the same cut as the picture (take_cut.py).

A hosted video model that sings a line again gives every take its own sound: the new voice plus the noises of the
action (paper, steps, a phone). Without the voice that is an effects track - but the model also invents a beat in
some takes. So the whole track is never mixed: only chosen windows go through, high-passed, and quiet.

  uv run take_fx.py split takes_cut.json            fx/<take>.wav: each take's sound without the voice (Demucs; GPU lock)
  uv run take_fx.py build takes_cut.json            fx_all.wav: everything on film time - for listening and finding
  uv run take_fx.py candidates takes_cut.json       fx_windows.json: where something is audible (all switched off)
  uv run take_fx.py mix takes_cut.json [--film film.mp4]    fx_pick.wav (+ <film>_fx.mp4): only the windows switched on

fx_windows.json (film seconds): [{"from": 30.0, "to": 32.7, "db": -12, "on": true, "what": "coffee pot"}]
  "db" is the level against the take's own sound (default -12: effects mixed at their own level were far too loud
  under a song); "on": false keeps a window in the list without playing it.
Rules built in: pieces the cut retimes stay silent (a stretched noise sounds wrong); each piece gets short fades;
the track is high-passed (--highpass, default 150 Hz) against an invented beat; the mix is limited.
Nobody listens here: `candidates` measures level only. Say so, and let the user choose the windows by ear
(earshot `timeline` on fx_all.wav names what it hears, as an estimate).
split needs the configured gpu_python (or uv with demucs); with other separated files put them into fx/ yourself as
<take file name without extension>.wav.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use("song-analysis")
import config  # noqa: E402
import take_cut  # noqa: E402
from media import decode, ffmpeg, has_audio  # noqa: E402

SR = 48000


def fx_file(folder, take):
    return folder / (Path(take).stem + ".wav")


def folders(a):
    cut, base = take_cut.load(a.cut)
    fx = Path(a.fx).resolve() if a.fx else base / "fx"
    return cut, base, fx


def split(a):
    cut, base, fx = folders(a)
    fx.mkdir(parents=True, exist_ok=True)
    sep = _studio.skill_dir("song-analysis") / "scripts" / "separate_vocals.py"
    run = config.gpu_runner(["demucs", "soundfile"])
    made = 0
    for t in sorted({s["take"] for s in cut["segments"]}):
        out = fx_file(fx, t)
        if out.exists():
            continue
        if not has_audio(base / t):
            print(f"{t}: no sound track")
            continue
        tmp = fx / "_sep"
        wav = tmp / (Path(t).stem + ".wav")
        tmp.mkdir(exist_ok=True)
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(base / t), "-vn", "-ar", "44100", "-ac", "2", str(wav)], check=True)
        r = subprocess.run(run + [str(sep), str(wav), "-o", str(tmp)])       # takes the GPU lock itself
        rest = tmp / "htdemucs" / wav.stem / "no_vocals.wav"
        if r.returncode or not rest.exists():
            raise SystemExit(f"take_fx: the separation of {t} failed")
        rest.replace(out)
        made += 1
        print(f"{t} -> {out.name}", flush=True)
    shutil.rmtree(fx / "_sep", ignore_errors=True)
    print(f"{made} take(s) separated into {fx}")
    return 0


def build(a):
    cut, base, fx = folders(a)
    pieces, fps, _ = take_cut.plan(cut, base)
    inputs, parts, missing = [], [], set()
    for j, p in enumerate(pieces):
        want = p["frames"] / fps
        f = fx_file(fx, p["take"])
        if p["mode"] != "natural" or not f.exists():
            if not f.exists():
                missing.add(p["take"])
            parts.append(f"anullsrc=r={SR}:cl=stereo,atrim=0:{want:.5f}[a{j}]")
            continue
        inputs += ["-i", str(f)]
        t0 = p["n0"] / fps
        parts.append(f"[{len(inputs) // 2 - 1}:a]atrim={t0:.5f}:{t0 + want:.5f},asetpts=PTS-STARTPTS,aresample={SR},"
                     f"aformat=channel_layouts=stereo,apad=whole_dur={want:.5f},atrim=0:{want:.5f},afade=t=in:d=0.03,"
                     f"afade=t=out:st={max(want - 0.05, 0):.5f}:d=0.05[a{j}]")
    if not inputs:
        raise SystemExit(f"take_fx: no effects file for any take in {fx} - run `split` first (or put <take>.wav there)")
    parts.append(f"{''.join(f'[a{j}]' for j in range(len(pieces)))}concat=n={len(pieces)}:v=0:a=1,highpass=f={a.highpass:g}[fx]")
    out = base / "fx_all.wav"
    script = fx / "_filter.txt"
    script.write_text(";\n".join(parts), encoding="utf-8")
    r = subprocess.run([ffmpeg(), "-v", "error", "-y", *inputs, take_cut.script_option(), str(script), "-map", "[fx]",
                        "-ar", str(SR), "-ac", "2", str(out)], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise SystemExit(f"take_fx: ffmpeg failed:\n{r.stderr[-1200:]}")
    silent = sum(p["mode"] != "natural" for p in pieces)
    print(f"{out.name}: {sum(p['frames'] for p in pieces) / fps:.2f} s, {len(pieces) - silent} pieces with their effects, "
          f"{silent} retimed piece(s) silent" + (f"; no effects file for: {', '.join(sorted(missing))}" if missing else ""))
    return 0


def candidates(a):
    cut, base, _ = folders(a)
    src = base / "fx_all.wav"
    if not src.exists():
        raise SystemExit("take_fx: fx_all.wav is missing - run `build` first")
    y = decode(src, 16000)
    hop = 800                                             # 50 ms
    n = len(y) // hop
    db = 20 * np.log10(np.sqrt((y[:n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1)) + 1e-9)
    floor = float(np.median(db))
    loud = db > max(floor + a.over, -50.0)
    runs, i = [], 0
    while i < n:
        if loud[i]:
            k = i
            while k + 1 < n and (loud[k + 1] or loud[k + 1:k + 7].any()):      # bridge gaps under 0.3 s
                k += 1
            runs.append((i, k))
            i = k + 1
        else:
            i += 1
    wins = [{"from": round(max(0.0, i0 * hop / 16000 - 0.1), 2), "to": round(min(n * hop / 16000, (i1 + 1) * hop / 16000 + 0.1), 2),
             "db": -12, "on": False, "what": "", "peak_db": round(float(db[i0:i1 + 1].max()), 1)} for i0, i1 in runs]
    out = Path(a.windows) if a.windows else base / "fx_windows.json"
    if out.exists() and not a.force:
        raise SystemExit(f"take_fx: {out.name} exists (it holds the user's choice) - --force replaces it")
    out.write_text(json.dumps(wins, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out.name}: {len(wins)} window(s) where the effects track is at least {a.over:g} dB over its floor ({floor:.0f} dBFS) "
          "- level only, nobody listened. All are switched off: the user picks by ear.")
    for w in wins:
        print(f"   {take_cut.mmss(w['from'])}-{take_cut.mmss(w['to'])}  peak {w['peak_db']} dBFS")
    return 0


def mix(a):
    cut, base, _ = folders(a)
    src = base / "fx_all.wav"
    wf = Path(a.windows) if a.windows else base / "fx_windows.json"
    if not src.exists() or not wf.exists():
        raise SystemExit("take_fx: fx_all.wav and fx_windows.json are needed - run `build`, then `candidates` or write the windows")
    wins = [w for w in json.loads(wf.read_text(encoding="utf-8")) if w.get("on", True)]
    if not wins:
        raise SystemExit(f"take_fx: no window in {wf.name} is switched on (\"on\": true)")
    for w in wins:
        if not w["to"] > w["from"] >= 0:
            raise SystemExit(f"take_fx: window {w} - \"to\" must be after \"from\"")
    gate = "+".join(f"between(t,{w['from']},{w['to']})*{10 ** (w.get('db', -12) / 20):.4f}" for w in wins)
    pick = base / "fx_pick.wav"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(src), "-af",
                    f"volume='{gate}':eval=frame,afade=t=in:d=0.02,alimiter=limit=0.5:level=disabled", str(pick)], check=True)
    print(f"{pick.name}: {len(wins)} window(s), levels {min(w.get('db', -12) for w in wins):g} to {max(w.get('db', -12) for w in wins):g} dB")
    if a.film:
        film = Path(a.film).resolve()
        out = film.with_name(f"{film.stem}_fx{film.suffix}")
        k = 2
        while out.exists():
            out = film.with_name(f"{film.stem}_fx_v{k}{film.suffix}")
            k += 1
        tmp = out.with_name(f".tmp.{out.name}")
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(film), "-i", str(pick), "-filter_complex",
                        "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[m]", "-map", "0:v", "-map", "[m]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", str(tmp)], check=True)
        tmp.replace(out)
        print(f"{out.name}: the film with the chosen effects under its sound (picture copied)")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("split", "build", "candidates", "mix"):
        p = sub.add_parser(name)
        p.add_argument("cut", help="the takes_cut.json of take_cut.py")
        p.add_argument("--fx", help="folder of the separated effects files (default: fx/ next to the list)")
        if name == "build":
            p.add_argument("--highpass", type=float, default=150.0, help="Hz (an invented beat sits below)")
        if name in ("candidates", "mix"):
            p.add_argument("--windows", help="default: fx_windows.json next to the list")
        if name == "candidates":
            p.add_argument("--over", type=float, default=12.0, help="dB over the floor that counts as audible")
            p.add_argument("--force", action="store_true", help="replace an existing fx_windows.json")
        if name == "mix":
            p.add_argument("--film", help="also write <film>_fx.mp4 with the effects under the film's sound")
    a = ap.parse_args()
    return {"split": split, "build": build, "candidates": candidates, "mix": mix}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
