# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa==1.0.1", "numpy==2.5.4"]
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Before paying for a sung take: how risky is this piece of the vocal for a hosted video model's lip sync?

Measured on the lead-vocal stem only (free, no model): a take keeps time as long as little of it is really sung.
Twelve Happy Wan takes of one film (2026-12): every good take had under 4.5 s of voiced singing, the middling one
5.7 s, every bad one 7-10 s - whatever the length of the take. Chorus and legato (few note entries, long held notes,
a choir behind the voice) and a long pause inside a take were risky as well (references/sung-takes.md).

  uv run sung_risk.py --vocal lead.wav [--backing backing.wav] T30a=153.6-160.6 T30b=160.6-167.1 [--json]
  uv run sung_risk.py --project <song project> T30a=153.6-160.6        (analysis/vocals_lead.wav, vocals_backing.wav)
  uv run sung_risk.py --vocal piece.wav                                (no span: the whole file is one take)

Per span (song seconds from-to):
  sung     seconds with a pitched voice (pYIN) above the level threshold (15 % of the stem's 99th percentile)
  entries  note entries per sung second (onsets); under 2 = legato, the model finds nothing to hold on to
  held     longest note with a steady pitch, and the share of the sung time in notes longer than 0.5 s
  pause    longest silence between the first and the last sung moment of the span
  backing  level of the backing vocals against the lead while she sings (with --backing)
  risk     low / medium / high with the reasons - a rule of thumb from those twelve takes, not a promise: it puts
           the four bad ones on high and the middling one on medium, calls one good take with a 4.5 s pause medium
           and misses one whose second line came 0.2-0.4 s late. Legato counts only from 4.5 s of singing.
Exit code 0 always; the table is advice. The pitch tracking takes about one second per second of span.
Rules that no measurement replaces: at most two lines per take (one for Wan 3.0), and name only words in the prompt
that can be heard in the piece.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

import _studio  # noqa: E402
_studio.use()
import media  # noqa: E402

SR, HOP = 22050, 256
SUNG_HIGH, SUNG_MID, PAUSE_MAX, ENTRIES_MIN, HELD_SHARE, BACKING_MAX = 7.0, 4.5, 2.5, 2.0, 0.3, 0.5
MARGIN = 0.5      # pitch is tracked this far around a span


def level(y):
    import librosa
    return librosa.feature.rms(y=y, hop_length=HOP)[0]


def onsets(y):
    import librosa
    return librosa.onset.onset_detect(y=y, sr=SR, hop_length=HOP, units="time", backtrack=False, delta=0.08)


def measure(y, env, on, t0, t1, backing_env=None):
    """One span of the stem y -> the measurements (see the module text)."""
    import librosa
    thr = 0.15 * np.percentile(env, 99)
    a = max(0.0, t0 - MARGIN)
    seg = y[int(a * SR):int((t1 + MARGIN) * SR)]
    f0, vflag, _ = librosa.pyin(seg, fmin=120, fmax=900, sr=SR, hop_length=HOP)
    t = a + np.arange(len(f0)) * HOP / SR
    m = (t >= t0) & (t < t1)
    k0 = int(round(a * SR / HOP))
    e = env[k0:k0 + len(f0)]
    e = np.pad(e, (0, len(f0) - len(e)))
    voiced = (vflag & (e > thr))[m]
    step = HOP / SR
    sung = float(voiced.sum() * step)
    midi = librosa.hz_to_midi(np.nan_to_num(f0[m], nan=1.0))
    runs, cur = [], 0
    for i in range(1, len(midi)):
        if voiced[i] and voiced[i - 1] and abs(midi[i] - midi[i - 1]) < 0.35:
            cur += 1
        else:
            if cur:
                runs.append(cur * step)
            cur = 0
    if cur:
        runs.append(cur * step)
    idx = np.nonzero(voiced)[0]
    pause = float(np.diff(idx).max() * step) if len(idx) > 1 else 0.0
    out = dict(length=round(t1 - t0, 2), sung=round(sung, 1),
               entries=round(int(((on >= t0) & (on < t1)).sum()) / max(sung, 1e-6), 2),
               held=round(max(runs, default=0.0), 2),
               held_share=round(sum(r for r in runs if r > 0.5) / max(sung, 1e-6), 2),
               pause=round(pause if pause >= 0.3 else 0.0, 2))
    if backing_env is not None:
        b = backing_env[k0:k0 + len(f0)]
        b = np.pad(b, (0, len(f0) - len(b)))[m][voiced]
        lead = float(np.sqrt((e[m][voiced] ** 2).mean())) if voiced.any() else 0.0
        out["backing"] = round(float(np.sqrt((b ** 2).mean())) / lead, 2) if lead > 0 else 0.0
    return out


def risk(m):
    points, why = 0, []
    if m["sung"] >= SUNG_HIGH:
        points += 3
        why.append(f"{m['sung']} s sung (every take with 7 s or more slid)")
    elif m["sung"] >= SUNG_MID:
        points += 1
        why.append(f"{m['sung']} s sung (good takes stayed under {SUNG_MID})")
    if m["pause"] > PAUSE_MAX:
        points += 1
        why.append(f"pause of {m['pause']} s inside the take")
    if m["sung"] >= SUNG_MID and m["entries"] < ENTRIES_MIN and m["held_share"] >= HELD_SHARE:
        points += 1
        why.append(f"legato: {m['entries']} entries/s, {int(m['held_share'] * 100)} % in held notes")
    if m.get("backing", 0) >= BACKING_MAX:
        points += 1
        why.append(f"choir behind the voice ({m['backing']} of the lead)")
    if m["sung"] < 0.3:
        why.append("nothing sung in this span")
    return ("low" if points == 0 else "medium" if points <= 2 else "high"), why


def spans(args, total):
    out = []
    for s in args:
        try:
            name, r = s.split("=")
            a, b = (float(x) for x in r.split("-"))
        except ValueError:
            sys.exit(f"sung_risk: span '{s}' is not name=from-to (song seconds), e.g. T30a=153.6-160.6")
        if not 0 <= a < b <= total + 0.5:
            sys.exit(f"sung_risk: span {s} lies outside the vocal (0-{total:.1f} s)")
        out.append((name, a, b))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spans", nargs="*", help="name=from-to in song seconds; none = the whole file")
    ap.add_argument("--vocal", help="lead-vocal stem (or the piece cut for one take)")
    ap.add_argument("--backing", help="backing-vocal stem")
    ap.add_argument("--project", help="song project: analysis/vocals_lead.wav (+ vocals_backing.wav)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    vocal, backing = a.vocal, a.backing
    if a.project and not vocal:
        an = Path(a.project) / "analysis"
        vocal = an / "vocals_lead.wav"
        backing = backing or (an / "vocals_backing.wav" if (an / "vocals_backing.wav").exists() else None)
    if not vocal or not Path(vocal).exists():
        sys.exit(f"sung_risk: lead vocal not found ({vocal}) - give --vocal <stem> or --project <song project>")
    if backing and not Path(backing).exists():
        sys.exit(f"sung_risk: backing vocal not found ({backing})")
    y = media.decode(vocal, SR)
    total = len(y) / SR
    todo = spans(a.spans, total) or [(Path(vocal).stem, 0.0, total)]
    env, on = level(y), onsets(y)
    back = level(media.decode(backing, SR)) if backing else None
    rows = []
    for name, t0, t1 in todo:
        m = measure(y, env, on, t0, t1, back)
        lvl, why = risk(m)
        rows.append(dict(name=name, **{"from": t0, "to": t1}, **m, risk=lvl, why=why))
    if a.json:
        print(json.dumps(rows, indent=1))
        return
    print(f"{'take':10s} {'song':>13s} {'len':>5s} {'sung':>5s} {'entr/s':>6s} {'held':>5s} {'share':>5s} {'pause':>5s}"
          + (f" {'back':>5s}" if back is not None else "") + "  risk")
    for r in rows:
        print(f"{r['name']:10s} {r['from']:6.1f}-{r['to']:6.1f} {r['length']:5.1f} {r['sung']:5.1f} {r['entries']:6.2f} "
              f"{r['held']:5.2f} {r['held_share']:5.2f} {r['pause']:5.2f}"
              + (f" {r['backing']:5.2f}" if back is not None else "") + f"  {r['risk']:6s} {'; '.join(r['why'])}")


if __name__ == "__main__":
    main()
