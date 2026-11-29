# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Second audio language: the same film with a second song version (e.g. the English one) as audio track 2.

  python second_audio.py --project . --song song_en.wav --language en [--title English] [--offset 10.5]
                         [--tempo auto|1.0057] [--video film.mp4]

The other version is never cut (lesson from "Prompts!": cutting it into sections to fit the picture sounded
chopped; the listener preferred the original song, even where it does not match the mouths exactly). It is shifted
as a whole by one offset, found by cross-correlating the onset envelopes of both versions:
  - with the full source song of the project (project.json "source": {"path": ...}) both full songs are compared
    (choruses repeat - an excerpt alone can lock onto the wrong chorus)
  - otherwise the project's song.wav excerpt is searched in the other version (warns about repeats)
The offset is then measured again in windows along the song (song-analysis time_lag.py). A second version that was
generated anew rarely runs parallel: the one this was learned on ran 0.57 % slower with a shorter intro - 2.30 s
ahead at the first verse, 1.17 s at the last chorus. One shift then leaves more than half a second at both ends.
The script says so (DRIFTS) and takes the shift with the smallest largest error; with
  --tempo auto     the other version is also played faster or slower by the measured amount (resampled: 0.6 % is
                   10 cent, nobody hears it; it is still not cut) - that film then fitted within 0.15 s everywhere
  --tempo 1.0057   the same with a given speed (the offset is measured for it; or pass --offset as well:
                   other seconds = project seconds * speed + offset)
What no shift and no tempo repairs: spoken parts (an announcement sits freely on the music, 2-3 s off) and lines
the other singer phrases differently (a held pick-up, a shorter last note) - see references/second-language.md
and language_check.py.
The same sound effects (analysis/sounds.wav) are mixed in. Picture, mouths and lyrics stay in the first language.
Onset envelopes are computed in numpy (spectral flux of a log-mel spectrogram) - no librosa needed:
  uv run second_audio.py ...
Output: <video stem>_<lang>.mp4 next to the video: track 1 = original (default), track 2 = the other language,
both tagged with ISO 639-2 language codes; decode-checked. cache/audio_<lang>.json keeps speed and offset.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use("song-analysis")
import time_lag  # noqa: E402
from encode import place  # noqa: E402
from media import check_video, duration, ffmpeg  # noqa: E402
from song_project import Project  # noqa: E402

ISO = {"de": "deu", "en": "eng", "fr": "fra", "es": "spa", "it": "ita", "nl": "nld", "pl": "pol", "pt": "por",
       "ja": "jpn", "zh": "zho", "ko": "kor", "tr": "tur", "sv": "swe", "da": "dan", "no": "nor", "fi": "fin"}
NAMES = {"de": "Deutsch", "en": "English", "fr": "Français", "es": "Español", "it": "Italiano"}
FPS = time_lag.FPS


def along(ref, other, lag):
    """The lag in windows along the song: on the low band (bass drum and bass keep time best), on every band when
    the low band gives too few clear windows. -> (lag used in frames, kept windows, fit or None)"""
    for band in ("low", None):
        used, _pts, kept = time_lag.along(time_lag.onsets(ref, band), time_lag.onsets(other, band), lag)
        if len(kept) >= 4:
            return used, kept, time_lag.fit(kept)
    return lag, [], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--song", required=True, help="the other language version of the song")
    ap.add_argument("--language", required=True, help="ISO 639-1 code of the other version, e.g. en")
    ap.add_argument("--title")
    ap.add_argument("--offset", type=float, help="force: other-version seconds = project seconds * speed + offset")
    ap.add_argument("--tempo", default="off", help="off (default), auto, or a speed like 1.0057: play the other "
                                                   "version that much faster so it stays on the picture")
    ap.add_argument("--video", default="film.mp4")
    a = ap.parse_args()
    if a.tempo not in ("off", "auto"):
        try:
            given = float(a.tempo)
        except ValueError:
            raise SystemExit("--tempo: off, auto or a number like 1.0057")
        if not 0.9 <= given <= 1.1:
            raise SystemExit(f"--tempo {given}: a speed change of more than 10 % is another song, not a tempo fit")
    else:
        given = None
    P = Project(a.project)
    video = P.dir / a.video
    if not video.exists():
        raise SystemExit(f"{video.name} missing - build the film first")
    speed, notes = given or 1.0, []
    if a.offset is not None:
        off = a.offset
        how = "given"
        if a.tempo == "auto":
            raise SystemExit("--tempo auto measures its own offset: drop --offset, or give the speed as a number")
    else:
        src = P.get("source", {}) or {}
        full = Path(src["path"]) if src.get("path") and Path(src["path"]).exists() else None
        other = time_lag.onsets(a.song)
        if full is not None:                      # compare the full songs, then shift by the excerpt start
            ref, start_in_ref = full, float(src.get("from", 0.0))
            lag, score = time_lag.best_lag(time_lag.onsets(full), other, int(-30 * FPS), int(30 * FPS))
            how = f"full songs, score {score:.2f}"
        else:
            ref, start_in_ref = P.song, 0.0
            ex = time_lag.onsets(P.song)
            lag, score = time_lag.best_lag(ex, other, 0, len(other) - len(ex))
            how = f"excerpt only (score {score:.2f}) - choruses repeat; pass --offset or source.path if it looks wrong"
        off = lag / FPS + start_in_ref
        used, kept, f = along(ref, a.song, lag)
        if f is not None and used != lag and f["shift_error"] <= time_lag.STEADY:
            off = f["shift"] + start_in_ref           # the whole-song correlation had locked wrongly
            how += f"; corrected from {lag / FPS:+.2f} s by the windows"
        if f is None:
            notes.append("too few clear windows to check whether the offset stays the same along the song")
        elif given is not None:                   # the user's speed: the offset that goes with it
            g = np.array([p[1] - (given - 1) * p[0] for p in kept])
            base = float((g.max() + g.min()) / 2)
            off = base + start_in_ref * given
            notes.append(f"speed {given:.5f} given: fits within {float((g.max() - g.min()) / 2):.2f} s")
        elif f["shift_error"] > time_lag.STEADY:
            m = {"lag": lag / FPS, "score": float(score), "points": kept, "kept": kept, "band": "low", **f}
            notes += time_lag.report(m, "the film's song", "the other version")[1:]
            if a.tempo == "auto":
                speed = f["speed"]
                off = f["offset"] + start_in_ref * speed
                how += f"; tempo x{speed:.5f}"
            else:
                off = f["shift"] + start_in_ref
                how += "; DRIFTS - one shift is a compromise"
                notes.append("  -> run again with --tempo auto to keep it on the picture (resampled, not cut)")
        elif a.tempo == "auto":
            notes.append(f"steady within {f['shift_error']:.2f} s - no tempo change needed")
    t_start = min(s["from"] for s in P.sections()) if P.sections() else 0.0
    dur = duration(video)
    start = (off + t_start * speed) / speed        # where the film's first frame lies in the (re-timed) other version
    pre = max(0.0, -start)
    retime = f"aresample=48000,asetrate={48000 * speed:.3f},aresample=48000," if speed != 1.0 else ""
    trim = f"{retime}atrim=start={max(start, 0):.4f},asetpts=PTS-STARTPTS"
    pad = f",adelay={int(pre * 1000)}|{int(pre * 1000)}" if pre > 0 else ""
    other_wav = P.cache / f"audio_{a.language}.wav"
    graph = f"[0:a]{trim}{pad},apad,atrim=end={dur:.3f},aresample=48000,aformat=channel_layouts=stereo[o]"
    inputs = ["-i", a.song]
    sounds = P.analysis / "sounds.wav"
    if sounds.exists():                            # the same sound effects as the original track
        inputs += ["-i", str(sounds)]
        graph += (f";[1:a]atrim=start={t_start:.4f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[s];"
                  "[o][s]amix=inputs=2:duration=first:normalize=0[o2]")
        out_label = "[o2]"
    else:
        out_label = "[o]"
    subprocess.run([ffmpeg(), "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", out_label,
                    "-c:a", "pcm_s16le", str(other_wav)], check=True)
    over = duration(a.song) / speed - start - dur
    if over > 0.3:
        notes.append(f"the other version runs {over:.1f} s past the film's end and stops there - hold the last picture "
                     "that long if its ending matters")
    lang1 = P.get("language", "de")
    lang1 = lang1 if lang1 in ISO else "de"
    tmp = P.cache / f"multilang_{a.language}_tmp.mp4"
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(video), "-i", str(other_wav), "-map", "0:v", "-map", "0:a",
                    "-map", "1:a", "-c:v", "copy", "-c:a:0", "copy", "-c:a:1", "aac", "-b:a:1", "192k", "-shortest",
                    "-metadata:s:a:0", f"language={ISO[lang1]}", "-metadata:s:a:0", f"title={NAMES.get(lang1, lang1)}",
                    "-metadata:s:a:1", f"language={ISO.get(a.language, a.language)}",
                    "-metadata:s:a:1", f"title={a.title or NAMES.get(a.language, a.language)}",
                    "-disposition:a:0", "default", "-disposition:a:1", "0", str(tmp)], check=True)
    out = place(tmp, video.with_name(f"{video.stem}_{a.language}.mp4"))
    err = check_video(out)
    (P.cache / f"audio_{a.language}.json").write_text(json.dumps(
        {"language": a.language, "speed": speed, "offset": off, "how": how,
         "meaning": "other-version seconds = project seconds * speed + offset"}, indent=1), encoding="utf-8")
    print(f"offset {off:+.3f} s ({how}); -> {out.name}: track 1 {lang1}, track 2 {a.language}; "
          f"{'0 decode errors' if not err else err[:200]}")
    for n in notes:
        print(n)


if __name__ == "__main__":
    main()
