# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Muse Video 2 takes (Meta) on Higgsfield through the higgsfield CLI: a singer performs a piece of our own vocal,
built from reference pictures (face, costume, place). Hosted, PAID per second; pictures, prompt and vocal leave the machine.
Guide with the prompt template: references/muse.md.

  uv run muse.py cost    <work> [take ...]            price of each take + notes on its prompt (nothing is generated)
  uv run muse.py make    <work> <take>                ONE take: dry run - shows the finished prompt and the price
  uv run muse.py make    <work> <take> --send --confirm-credits 8       really generates it
  uv run muse.py fetch   <work> <take> <n>            a paid take whose download failed: get the file again (free)
  uv run muse.py keep    <work> <take> <n> [--note "why"] [--reject]    mark take n as the kept one / note a reason
  uv run muse.py upscale <work> <file ...> [--version standard|pro] [--send --confirm-credits N]
  uv run muse.py list    <work>                       what was made, kept, rejected

Nothing is sent without BOTH --send and --confirm-credits <the price the dry run printed>: the number is the user's
release for exactly this job. A job the service rejects is reported and never retried or reworded by this script.
A sung take whose prompt seconds do not fit the voice measured in the song is not sent either (vocal_times.py; the reserve
after the cut counts too). --times-ok "why" overrides it knowingly.
Login, keys and balance stay with the CLI; this script reads and stores none of them.

<work>/muse/takes.json (paths relative to <work>, times in song seconds):
  {"vocals": "stems/lead.wav", "song": "song.wav", "sheet": "analysis/song_sheet.json", "aspect": "16:9",
   "pre": 0.4, "reserve": 0.5,
   "takes": {"07": {"from": 50.3, "to": 56.5, "refs": ["refs/face.png", "refs/costume.png", "refs/place_empty.png"],
                    "prompt": "prompts/07.txt"},
             "09": {"from": 70.0, "to": 75.0, "image": "ai/start/09.png", "audio": false, "prompt": "..."}}}
  prompt      text or a .txt path. "[[50.3-53.7]]" (song seconds) becomes "0.3-3.7 s", "[[50.3]]" becomes "0.3 s".
              The closing lines (no subtitles; the sentence that makes Muse copy the vocal) are added when missing
  refs        the pictures in this order = @Image1, @Image2 ...: face sheet first, then costume, partner, empty place, and
              if needed a layout (a faceless grey sketch). THE DEFAULT for Muse: the take does not begin on a finished
              picture, because a slightly wrong face in it stays in the whole take
  image       only on purpose: a start picture = @Image1 ("refs" then count from @Image2), e.g. for a take without a
              known face in it. "cost" and "make" say so
  pick        instead of image: the start picture picked for this key in <work>/selection.json ("start")
  frame_of    instead of image: {"take": "x.mp4", "at": 3.95}, the frame of another take the cut leaves on
  audio       false = a silent take, no vocal is sent
  pre         the piece of the vocal starts this long before "from"
  reserve     the take runs at least this much longer than "to", for the cut (default 0.5; whole seconds are
              rounded up). Muse does not freeze at the end, so it needs no more; MAGI-2 does
  slice       [start, seconds]: own boundaries instead of from / to / pre / reserve
  "sheets"    (top level, optional) the film's list of sheets and when a take needs them:
              [{"name": "her dress today", "when": ["weathered white dress", "no jacket"], "file": "outfit_today"}].
              "when" = regular expressions on the prompt, "file" = a piece of the file name (or a list: one of them).
              "cost" notes a missing sheet as SHEETS, "make --send" refuses it; --sheets-ok "why" overrides knowingly
  sing        only this many seconds of the vocal, then silence up to the end of the take. Only when nothing is sung
              there: otherwise the lips are closed while the song sings on, and the reserve cannot be used in the cut
A take is 4 to 30 whole seconds. With "sheet" the words the vocal runs on into after "to" are added to the prompt, and every
lyric line of the prompt is compared with the measured words: other words, or a start more than 0.12 s off, give a note.
"song" (the full mix) gives a second file <take>_d<n>_song.mp4 with the song under the picture, to judge the lips.
Results: muse/takes/<take>_d<n>.mp4, the record with every prompt muse/log.json, upscaled files under up/.
Editing and extending clips (--mode video_edit / video_extend) are not covered: untested here.
Machine: config key `higgsfield` (as seedance.py).
"""
import argparse
import json
import math
import re
import sys
import time
import urllib.request

import _studio  # noqa: E402
_studio.use()
import higgsfield as H  # noqa: E402  (same folder: the CLI, the release, the record)
import vocal_times  # noqa: E402  (same folder: the voice in the song against the seconds in the prompt)

MODEL = "muse_video_2_0"
SHORTEST, LONGEST, SWEET, MAX_IMAGES = 4, 30, 10, 20
RESERVE = 0.5        # seconds after the cut: room to move it, nothing else. The 1.2-2 s of other engines are for a frozen end
COPY_LINE = "Copy the audio from @Audio1 exactly without any changes."
# the sentences Meta's guide lists for taking a soundtrack over unchanged
COPY = re.compile(r"(copy the audio from @audio1 (exactly without any changes|as is)|(keep|preserve) (the audio from "
                  r"@audio1 unchanged|@audio1's original audio unchanged)|use @audio1 as the (unaltered|unchanged) "
                  r"soundtrack)\.", re.I)
NO_TEXT = "No subtitles, no on-screen text."


class Work(H.Work):
    SUB = "muse"


# ------------------------------------------------------------------ the prompt
def song_marks(text, start):
    t = lambda x: f"{max(0.0, float(x) - start):.1f}"   # noqa: E731
    text = re.sub(r"\[\[([0-9.]+)\s*-\s*([0-9.]+)\]\]", lambda m: f"{t(m[1])}-{t(m[2])} s", text)
    return re.sub(r"\[\[([0-9.]+)\]\]", lambda m: f"{t(m[1])} s", text)


def close_prompt(text, with_audio, extra=""):
    """The prompt with its closing lines; the copy sentence always stands alone at the very end."""
    if with_audio:
        text = COPY.sub("", text).rstrip()
    tail = [extra] if extra else []
    if "subtitles" not in text.lower():
        tail.append(NO_TEXT if with_audio else NO_TEXT[:-1] + ", no speech.")
    out = text.rstrip() + ("\n\n" + "\n".join(tail) if tail else "")
    return out + ("\n" + COPY_LINE if with_audio else "")


def prompt_notes(text, duration, with_audio, images, start=True):
    """Known traps (references/muse.md) as notes; a tag without a file stops."""
    notes, low = [], text.lower()
    for kind, n in (("Image", images), ("Audio", int(with_audio)), ("Video", 0)):
        used = {int(x) for x in re.findall(rf"@{kind}(\d+)", text)}
        for k in sorted(used):
            if not 1 <= k <= n:
                H.stop(f"the prompt names @{kind}{k}, but the take sends {n} {kind.lower()} file(s)")
        for k in range(1, n + 1):
            if k not in used:
                notes.append(f"@{kind}{k} is sent but not named in the prompt")
    if re.search(r"@(image|audio|video)\d", re.sub(r"@(Image|Audio|Video)\d", "", text)):
        notes.append("tags are case-sensitive: write @Image1, @Audio1")
    opens = re.search(r"open(s|ing)?\s+(directly\s+)?on\s+@image\d", low)
    if start == "image":
        notes.append("starts from a finished picture: its face stays in the take, right or wrong. Muse gets references instead "
                     '("refs": face sheet, costume, empty place) unless this is on purpose')
    if start and not opens:
        notes.append('no "The clip opens directly on @Image1": without it the picture is only a reference, not the first frame')
    if not start and opens:
        notes.append('the prompt opens on a reference picture: the sheet would be the first frame. Describe the first moment in words')
    late = [x for x in re.findall(r"(\d+(?:\.\d+)?) s\b", text) if float(x) > duration + 0.05]
    if late:
        notes.append(f"seconds after the end of the {duration} s take: {', '.join(late)}")
    if with_audio:
        lines = [q.strip().lower() for q in re.findall(r'sings:?\s*"([^"]+)"', text)]
        if not lines:
            notes.append('no lyric line in the form: 0.3-3.7 s, <Name> sings: "..." - the words with their seconds hold the lips')
        for q in sorted({q for q in lines if lines.count(q) > 1}):
            notes.append(f'the line "{q}" is named twice - once per time it is sung, or she repeats it')
        if not re.search(r"space between .{1,40} and the camera stays empty|nearest to the camera", low):
            notes.append("nothing keeps the space in front of the singer empty: others may dance across the face")
    if re.search(r"past close to the camera|past the (camera|lens)|in front of the (camera|lens)", low):
        notes.append('"past close to the camera" and the like brought guests in front of the face (twice in 8 s)')
    if re.search(r"crossed fingers|crosses (her|his|their) fingers", low) and "index" not in low:
        notes.append("crossed fingers came out as a finger heart in two of four takes: describe each finger")
    if re.search(r"35\s?mm film", low):
        notes.append('"35 mm film" probably brought a black frame with round corners (3 bright indoor takes): say "looks like a modern feature film"')
    if re.search(r"\b(earrings?|border|rounded corners)\b", low):
        notes.append('naming earrings or a border calls them: "her ear lobes are bare", "the scene reaches right up to all four edges"')
    if duration > SWEET:
        notes.append(f"{duration} s: the model follows a script best up to about {SWEET} s; sung takes over 8 s are untested here")
    return notes


def plain(text):
    return re.findall(r"\w+", re.sub(r"['’]", "", text.lower()))


def line_notes(text, start, words):
    """Lyric lines with their seconds in the prompt against the measured words of the sheet."""
    notes = []
    for a, b, line in re.findall(r'([\d.]+)\s*[-–]\s*([\d.]+) s, [^":\n]{1,60} sings:?\s*"([^"]+)"', text):
        a, b = float(a), float(b)
        heard = [w for w in words if a - .15 <= w["t"] - start <= b - .04]
        said, sung = plain(line), [x for w in heard for x in plain(w["word"])]
        if re.search(r"([^\W\d_])\1\1", line.lower()):         # a long note is written long: "paaaaale" = "pale"
            said, sung = ([re.sub(r"(.)\1+", r"\1", x) for x in q] for q in (said, sung))
        if sung != said:
            notes.append(f'{a}-{b} s: the prompt has "{line}", the vocal has "{" ".join(w["word"] for w in heard) or "nothing"}" there')
        elif abs(heard[0]["t"] - start - a) > .12:
            notes.append(f'"{line}" starts at {heard[0]["t"] - start:.2f} s in the vocal, the prompt says {a} s')
    return notes


# ------------------------------------------------------------------ one take -> the job
def start_image(w, tid, s):
    if "frame_of" in s:
        return f"{w.SUB}/start/{tid}.png"
    if s.get("image"):
        return s["image"]
    if s.get("pick"):
        f = w.dir / "selection.json"
        sel = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        image = {**(sel.get("start") or {}), **((sel.get("manual") or {}).get("start") or {})}.get(s["pick"])
        if image:
            return image
        H.stop(f'take "{tid}": no start image is picked for "{s["pick"]}" yet (selection.json)')
    if s.get("refs"):
        return None
    H.stop(f'take "{tid}": "refs" (face sheet, costume, empty place) is missing')


def span(w, tid, s, with_audio):
    """(start in the song, whole seconds) of the take."""
    if "slice" in s:
        start, duration = float(s["slice"][0]), s["slice"][1]
        if duration != int(duration):
            H.stop(f'take "{tid}": "slice" needs whole seconds, not {duration}')
    else:
        get = lambda k, d: float(s.get(k, w.cfg.get(k, d)))   # noqa: E731
        if s["to"] <= s["from"]:
            H.stop(f'take "{tid}": "to" must be later than "from"')
        start = max(0.0, s["from"] - (get("pre", 0.4) if with_audio else 0.0))
        duration = max(SHORTEST, math.ceil(s["to"] + get("reserve", RESERVE) - start - 1e-6))
    if not SHORTEST <= duration <= LONGEST:
        H.stop(f'take "{tid}" would be {duration:g} s long - Muse takes are {SHORTEST} to {LONGEST} s')
    return start, int(duration)


def build(w, tid):
    """(CLI options, facts for the record, notes, prompt). Writes the prompt file, the piece of the vocal and - for a
    continuation - the start frame. Costs nothing."""
    s = w.take(tid)
    for k in ("prompt",) if "slice" in s else ("from", "to", "prompt"):
        if k not in s:
            H.stop(f'take "{tid}": "{k}" is missing')
    with_audio = s.get("audio", True)
    vocals = w.dir / w.cfg.get("vocals", "")
    if with_audio and not vocals.is_file():
        H.stop(f'take "{tid}" sings, but "vocals" (the lead vocal alone) is missing in muse/takes.json')
    start, duration = span(w, tid, s, with_audio)
    end, sing = start + duration, float(s.get("sing", duration))
    if with_audio and not 0 < sing <= duration:
        H.stop(f'take "{tid}": "sing" must be between 0 and {duration}')
    text = s["prompt"]
    if text.endswith(".txt"):
        if not (w.dir / text).is_file():
            H.stop(f'take "{tid}": prompt file {text} not found')
        text = (w.dir / text).read_text(encoding="utf-8")
    text, extra, notes = song_marks(text.strip(), start), "", []
    sheet = w.cfg.get("sheet")
    if with_audio and sing < duration:
        notes.append(f'"sing" cuts the vocal after {sing:g} s; if the song sings on there, the last {duration - sing:g} s '
                     "cannot be used in the cut (closed lips over a sung line)")
    elif with_audio and not sheet and "to" in s and start + duration - s["to"] > 0.3:
        notes.append('the vocal runs on past "to" - name the words it runs into in the prompt, or give "sheet" so they '
                     "are added")
    if with_audio and sheet and "from" in s and "to" in s:
        if not (w.dir / sheet).is_file():
            H.stop(f'"sheet": {sheet} not found')
        words = json.loads((w.dir / sheet).read_text(encoding="utf-8")).get("words", [])
        notes += line_notes(text, start, words)
        before = [x for x in words if start - 0.05 <= x["t"] < s["from"] - 0.25]
        after = [x for x in words if s["to"] - 0.05 <= x["t"] < start + sing - 0.15]
        if before:
            notes.append(f'the vocal starts inside the line before ("{" ".join(x["word"] for x in before)}"): '
                         'smaller "pre", or name these words')
        if after:
            extra = (f"From {after[0]['t'] - start:.1f} s the same singer keeps singing, while the action simply "
                     f'continues: "{" ".join(x["word"] for x in after)}"\n')
    text = close_prompt(text, with_audio, extra)
    first = start_image(w, tid, s)
    images = [*([first] if first else []), *s.get("refs", [])]
    if len(images) > MAX_IMAGES:
        H.stop(f'take "{tid}": {len(images)} pictures, Muse takes {MAX_IMAGES}')
    notes += prompt_notes(text, duration, with_audio, len(images), first and ("frame" if "frame_of" in s else "image"))

    pf, wav = w.sd / "prompts" / f"{tid}.json", w.sd / "audio" / f"{tid}.wav"
    for d in (pf.parent, wav.parent, w.sd / "start", w.sd / "takes"):
        d.mkdir(parents=True, exist_ok=True)
    if "frame_of" in s:
        src = w.dir / s["frame_of"]["take"]
        if not src.is_file():
            H.stop(f'take "{tid}": frame_of take {s["frame_of"]["take"]} not found')
        H.ffmpeg("-ss", s["frame_of"]["at"], "-i", src, "-frames:v", "1", "-update", "1", w.dir / images[0])
    for i in images:
        if not (w.dir / i).is_file():
            H.stop(f'take "{tid}": picture {i} not found')
    pf.write_text(json.dumps(text, ensure_ascii=False), encoding="utf-8")     # a JSON string: the CLI reads @file as JSON
    opts = [MODEL, "--prompt", f"@{w.rel(pf)}", "--duration", str(duration), "--aspect_ratio", w.cfg.get("aspect", "16:9")]
    for i in images:
        opts += ["--image-references", i]
    if with_audio:
        H.ffmpeg("-ss", f"{start:.3f}", "-t", f"{sing:.3f}", "-i", vocals, "-af",
                 f"afade=t=in:d=0.02,afade=t=out:st={sing - 0.05:.3f}:d=0.05,apad=whole_dur={duration}", "-t", duration,
                 "-ar", "48000", "-c:a", "pcm_s16le", wav)
        opts += ["--audio-references", w.rel(wav)]
    return opts, {"slice_from": round(start, 3), "slice_to": round(end, 3), "duration": duration,
                  "audio": bool(with_audio), "image": images[0]}, notes, text


def times(w, a_take, info, text):
    if not info["audio"]:
        return []
    return vocal_times.problems(text, w.dir / w.cfg["vocals"], info["slice_from"], info["duration"],
                                w.take(a_take).get("sing"))


def sheets(w, text, opts):
    """Sheets the prompt needs but the take does not send. "sheets" in takes.json is the film's list:
    [{"name": "her dress today", "when": ["weathered white dress"], "file": "outfit_today"}] - "when" are regular
    expressions on the prompt, "file" one or more pieces of a file name; one of them must be among the pictures."""
    sent = " ".join(str(opts[i + 1]) for i, x in enumerate(opts) if x == "--image-references")
    out = []
    for r in w.cfg.get("sheets", []):
        files = [r["file"]] if isinstance(r["file"], str) else r["file"]
        if any(re.search(m, text, re.S | re.I) for m in r["when"]) and not any(f in sent for f in files):
            out.append(f'the prompt shows "{r["name"]}", but its sheet ({" / ".join(files)}) is not among the pictures')
    return out


def sheets_gate(a, gaps):
    if not gaps or not a.send:
        return True
    if a.sheets_ok:
        print(f'   sent although a sheet is missing: {a.sheets_ok}')
        return True
    print("not sent: " + "; ".join(gaps) + '. Add the sheet to "refs" and name it in the prompt, '
          'or pass --sheets-ok "why" (a storyboard picture is no sheet: what it hides, the model invents).')
    return False


def save_take(w, entry, url):
    """Download into muse/takes and lay the song under it. A failure is recorded, never fatal: the take is paid."""
    f = w.sd / "takes" / f"{entry['take']}_d{entry['n']}.mp4"
    part = f.with_name(f.name + ".part")
    try:
        urllib.request.urlretrieve(url, part)
        part.replace(f)
    except OSError as e:
        part.unlink(missing_ok=True)
        entry["error"] = f"download failed: {e}"
        return None
    entry.pop("error", None)
    entry["file"] = w.rel(f)
    song = w.cfg.get("song")
    if song and (w.dir / song).is_file():
        out = f.with_name(f.stem + "_song.mp4")
        H.ffmpeg("-i", f, "-ss", entry["slice_from"], "-t", entry["duration"], "-i", w.dir / song, "-map", "0:v",
                 "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out)
        entry["with_song"] = w.rel(out)
    return f


# ------------------------------------------------------------------ commands
def cmd_cost(a):
    w, total, unknown = Work(a.work), 0.0, 0
    for tid in a.takes or sorted(w.takes):
        opts, info, notes, text = build(w, tid)
        notes += ["TIMES: " + x for x in times(w, tid, info, text)]
        notes += ["SHEETS: " + x for x in sheets(w, text, opts)]
        c, out = H.price(w.dir, opts)
        print(f"{tid:8s} {info['duration']:2d} s  {'%g credits' % c if c is not None else 'no price: ' + out[-120:]}")
        for n in notes:
            print(f"         note: {n}")
        total, unknown = total + (c or 0), unknown + (c is None)
    print(f"total {total:g} credits" + (f", {unknown} take(s) without a price" if unknown else "") + " (720p; nothing was generated)")


def cmd_make(a):
    w = Work(a.work)
    opts, info, notes, text = build(w, a.take)
    c, _ = H.price(w.dir, opts)
    n = 1 + max((r["n"] for r in w.log() if r.get("take") == a.take and r.get("kind") == "take"), default=0)
    while (w.sd / "takes" / f"{a.take}_d{n}.mp4").exists():         # never over an older take
        n += 1
    print(f"take {a.take} number {n}: {info['duration']} s, song {info['slice_from']:g}-{info['slice_to']:g} s"
          + ("" if info["audio"] else " (silent, no vocal is sent)"))
    for x in notes:
        print(f"   note: {x}")
    if a.show_prompt or not a.send:
        print("--- prompt ---\n" + text + "\n--------------")
    if not vocal_times.gate(a, times(w, a.take, info, text)):
        return H.EXIT_REFUSED
    if not sheets_gate(a, sheets(w, text, opts)):
        return H.EXIT_REFUSED
    if not H.release(a, c, f"take {a.take}"):
        return 0
    t0 = time.time()
    status, job, url, err = H.create(w, opts, "40m")
    entry = {"kind": "take", "take": a.take, "n": n, **info, "credits": c, "status": status, "job_id": job,
             "seconds": round(time.time() - t0), "prompt": text, **({"error": err} if err else {})}
    f = save_take(w, entry, url) if url else None
    w.add(entry)
    if status in H.REJECTED:
        print(f'REJECTED: take {a.take} ended with status "{status}". The service gives no reason. Not retried and not '
              "reworded: tell the user and let them decide.")
        return H.EXIT_REJECTED
    if url and not f:
        H.stop(f"take {a.take} was made and paid, but {entry['error']}. Get it with: fetch {a.work} {a.take} {n}", 1)
    if not f:
        H.stop(f"take {a.take}: status {status}, no file. {err}\nIt may still be running and be charged: look at the "
               "jobs on Higgsfield before sending it again.", 1)
    print(f"{entry['file']}  ({status}, {c:g} credits)" + (f"\n{entry['with_song']}  (with the song)" if "with_song" in entry else ""))
    if info["audio"]:
        print("audio in / audio out (vocal_times.py --out):")
        vocal_times.report_in_out(w.sd / "audio" / f"{a.take}.wav", f)
    print("Look at it before the next take (references/muse.md 'Checking a take'): is the face free, the gesture right, "
          "the mouth in time (mouth.py), does it move (take_motion.py)? Then `keep`, or `keep --reject --note`.")
    return 0


def cmd_fetch(a):
    w = Work(a.work)
    rec = w.log()
    r = next((r for r in rec if r.get("kind") == "take" and r["take"] == a.take and r["n"] == a.n), None)
    if not r or not r.get("job_id"):
        H.stop(f"no take {a.take} number {a.n} with a job id in muse/log.json")
    if r.get("file") and (w.dir / r["file"]).exists():
        print(f"{r['file']} is already there")
        return 0
    _, out = H.hf(w.dir, "generate", "get", r["job_id"], "--json")
    status, _, url = H.job_result(out)
    r["status"] = status or r["status"]
    f = save_take(w, r, url) if url else None
    w.save(rec)
    if not f:
        H.stop(f"status {status}, " + r.get("error", "no file yet"), 1)
    print(r["file"])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, run, *names):
        p = sub.add_parser(name)
        p.set_defaults(run=run)
        for n in ("work", *names):
            p.add_argument(n, type=int if n == "n" else str)
        return p

    add("cost", cmd_cost).add_argument("takes", nargs="*")
    m = add("make", cmd_make, "take")
    m.add_argument("--show-prompt", action="store_true")
    m.add_argument("--sheets-ok", metavar="WHY", help='send although a sheet from "sheets" in takes.json is missing')
    m.add_argument("--times-ok", metavar="WHY", help="send although the measured voice does not fit the prompt")
    H.paid(m)
    add("fetch", cmd_fetch, "take", "n")
    H.record_commands(sub, Work)
    a = ap.parse_args()
    return a.run(a) or 0


if __name__ == "__main__":
    sys.exit(main())
