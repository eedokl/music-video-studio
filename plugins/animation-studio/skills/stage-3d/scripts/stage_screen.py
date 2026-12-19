# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Screens that show a real page, and keyboards that are typed on - for 3D films (stage-3d).

A screen in the picture is a small web page of the project that draws itself as a pure function of the film time:
the page reads `?t=<film second>` and shows what is on the screen at that moment - nothing runs, nothing is
recorded. It is photographed once per frame with a headless browser and laid on the screen as a self-lit picture.
Changing the page re-renders only the frames whose screen picture changed.

project.json:
  "screens": {"desk": {"page": "screens/desk.html", "size": [1280, 800]}}
      page   an HTML file of the project (its folder may hold css, js, fonts, images - no network)
      size   the pixel size of the screen picture; give it the proportions of the screen it is shown on
      t0     optional: the page second at frame 1 of the FILM (default 0)
      at     optional: {"<clip>": page second at that clip's frame 1} for clips that do not follow the film time
             (a flashback to an earlier state of the screen, clips rendered out of a longer story)

The page is opened as  page.html?t=<film second>&clip=<clip>&f=<clip frame>&frames=<clip frames>&fps=24
and must be complete when it has loaded (set the state from `t` in a script at the end of the body; no
transitions, no timers, no animation that runs by itself).

Command line (uv):
  stage_screen.py new <project> <name> [--size 1280x800]     a starter page + the "screens" entry
  stage_screen.py capture <project> [--clips a,b] [--only desk] [--workers 6] [--again]
      photographs the missing or outdated screen pictures -> out/<clip>/screens/<name>/s_####.png + <name>.json
      (stage_run.py does this by itself before it starts Blender)
  stage_screen.py show <project> <name> <clip> <frame>       prints the URL of that frame (open it in a browser)

In a scene module (Blender):
  import stage_screen as SC
  scr = SC.screen(S, R["laptop"], "desk", emit=1.2)     # a prop with a screen (laptop, monitor), or
  scr = SC.screen(S, node, "desk", size=(0.6, 0.375))   # any Node: a picture of that size (metres) in front of it
  scr.glow(f, 0.6)                                      # brightness over time (a channel, eased like any other)
  kb = SC.keyboard(S, (0, 0, 0.5), w=0.30)              # a keyboard with single keys
  hits = kb.type("Make it a film.", 24, 120)            # keys go down in time -> [(frame, character), ...]
  kb.press("enter", 130) ; kb.key_pos("enter")          # one key; where it is (world), e.g. for a hand or a hop
`SC.typing(text, f0, f1)` gives the same frames without Blender (for the sound, or to write them into the page).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
FPS = 24
VERSION = 1
STARTER = HERE.parent / "assets" / "screen" / "page.html"

# keyboard rows (what the caps print is not modelled - the row and column of a character is what counts)
LAYOUTS = {
    "us": ["`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./"],
    "de": ["^1234567890ß´", "qwertzuiopü+", "asdfghjklöä#", "yxcvbnm,.-"],
}
SHIFTED = {"us": dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./")),
           "de": dict(zip('°!"§$%&/()=?`*\':;_>', "^1234567890ß´+#.,-<"))}


# ------------------------------------------------------------------ time
def typing(text, f0, f1):
    """[(frame, character)]: when each character of text is typed between f0 and f1 (even, like a steady typist)"""
    n = max(1, len(text))
    return [(int(round(f0 + (k + 0.5) / n * (f1 - f0))), ch) for k, ch in enumerate(text)]


def clip_start(P, clip):
    """the film frame (0-based) on which a clip starts: the frames of the clips before it"""
    n = 0
    for c in P.get("clips", []):
        if c.get("name") == clip:
            return n
        n += int(c["frames"])
    raise SystemExit(f"clip '{clip}' is not in project.json \"clips\"")


def page_time(P, name, clip, f):
    """the page second of clip frame f (1-based)"""
    s = P["screens"][name]
    if clip in (s.get("at") or {}):
        return float(s["at"][clip]) + (f - 1) / FPS
    return float(s.get("t0", 0.0)) + (clip_start(P, clip) + f - 1) / FPS


def _spec(P, name):
    s = (P.get("screens") or {}).get(name)
    if not isinstance(s, dict) or not s.get("page"):
        have = ", ".join(sorted(P.get("screens") or {})) or "none"
        raise SystemExit(f'screen "{name}" is not in project.json "screens" (there: {have}) - add '
                         f'"screens": {{"{name}": {{"page": "screens/{name}.html", "size": [1280, 800]}}}} '
                         f"(stage_screen.py new <project> {name})")
    size = s.get("size") or [1280, 800]
    return s["page"], (int(size[0]), int(size[1]))


def folder(project, clip, name):
    return Path(project) / "out" / clip / "screens" / name


def index_path(project, clip, name):
    return Path(project) / "out" / clip / "screens" / f"{name}.json"


def url(project, P, name, clip, f, frames):
    page, _ = _spec(P, name)
    return (f"{(Path(project) / page).resolve().as_uri()}?t={page_time(P, name, clip, f):.5f}&clip={clip}&f={f}"
            f"&frames={frames}&fps={FPS}")


# ------------------------------------------------------------------ capture (any Python, started with uv)
def _page_files(project, page):
    """every file the page may read: its folder, without the folders of other tools"""
    root = (Path(project) / page).resolve().parent
    return sorted(p for p in root.rglob("*") if p.is_file() and ".derived" not in p.parts)


def _load_project(project):
    pj = Path(project) / "project.json"
    try:
        return json.loads(pj.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"{pj}: {e}") from None


def _wait_for(path, wait=20.0):
    """Newer browsers (Edge 159) return from the command line at once and write the picture a moment later: wait
    until the file is there and has stopped growing."""
    t0, last = time.time(), -1
    while time.time() - t0 < wait:
        size = path.stat().st_size if path.exists() else 0
        if size > 200 and size == last:
            return
        last = size
        time.sleep(0.15)


def _shoot(browser, profile, link, size, target):
    tmp = target.with_name(target.stem + ".new.png")
    for _ in range(3):
        if tmp.exists():
            tmp.unlink()
        try:
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                            "--force-device-scale-factor=1", "--virtual-time-budget=2000",
                            f"--user-data-dir={profile}", f"--window-size={size[0]},{size[1]}",
                            f"--screenshot={tmp}", link],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        except subprocess.TimeoutExpired:
            continue
        _wait_for(tmp)
        if tmp.exists() and tmp.stat().st_size > 200:
            data = tmp.read_bytes()
            h = hashlib.sha1(data).hexdigest()[:12]
            if target.exists() and target.read_bytes() == data:
                tmp.unlink()                    # same picture: keep the old file (and its time) untouched
            else:
                os.replace(tmp, target)
            return h
    return None


def capture(project, clip, only=None, workers=6, again=False, quiet=False):
    """photograph the screens of one clip that are missing or outdated; returns the number of new pictures"""
    import _studio
    _studio.use()
    import config
    import derived
    project = Path(project).resolve()
    P = _load_project(project)
    frames = next((int(c["frames"]) for c in P.get("clips", []) if c.get("name") == clip), None)
    if frames is None:
        raise SystemExit(f"clip '{clip}' is not in project.json \"clips\"")
    done = 0
    for name in sorted(P.get("screens") or {}):
        if only and name not in only:
            continue
        page, size = _spec(P, name)
        if not (project / page).exists():
            raise SystemExit(f'screen "{name}": the page {project / page} is missing (stage_screen.py new)')
        spec = {"name": name, "size": list(size), "clip": clip, "frames": frames, "fps": FPS, "version": VERSION,
                "t": [round(page_time(P, name, clip, 1), 5), round(page_time(P, name, clip, frames), 5)]}
        key = derived.key(_page_files(project, page), spec)
        out, ix = folder(project, clip, name), index_path(project, clip, name)
        old = {}
        if ix.exists():
            try:
                old = json.loads(ix.read_text(encoding="utf-8"))
            except ValueError:
                old = {}
        have = all((out / f"s_{f:04d}.png").exists() for f in range(1, frames + 1))
        if not again and have and old.get("key") == key:
            continue
        out.mkdir(parents=True, exist_ok=True)
        browser = config.need("browser")
        tmp = Path(tempfile.mkdtemp(prefix="stage_screen_"))
        if not quiet:
            print(f"SCREEN {clip} {name}: photographing {frames} pictures {size[0]}x{size[1]} ...", flush=True)

        def chain(k, name=name, size=size, out=out, tmp=tmp):
            res = {}
            for f in range(1 + k, frames + 1, workers):
                res[f] = _shoot(browser, tmp / f"p{k}", url(project, P, name, clip, f, frames), size,
                                out / f"s_{f:04d}.png")
            return res

        hashes = {}
        try:
            with ThreadPoolExecutor(workers) as ex:
                for res in ex.map(chain, range(workers)):
                    hashes.update(res)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        bad = sorted(f for f, h in hashes.items() if h is None)
        if bad:
            raise SystemExit(f'screen "{name}", clip {clip}: the browser gave no picture for frames {bad[:12]}'
                             f"{' ...' if len(bad) > 12 else ''} - open one in a browser: "
                             f"{url(project, P, name, clip, bad[0], frames)}")
        for p in out.glob("s_*.png"):                      # a shorter clip: pictures beyond its end
            if p.stem[2:].isdigit() and int(p.stem[2:]) > frames:
                p.unlink()
        changed = sum(1 for f, h in hashes.items() if (old.get("frames") or {}).get(str(f)) != h)
        derived.write_text(ix, json.dumps({"key": key, "size": list(size), "frames": {str(f): hashes[f] for f in
                                                                                       sorted(hashes)}}))
        done += changed
        if not quiet:
            print(f"SCREEN {clip} {name}: {changed} of {frames} pictures are new", flush=True)
    return done


def indexes(project, clip, P=None):
    """the index files of a clip's screens (part of what its frames are made from)"""
    P = P or _load_project(project)
    return [index_path(project, clip, n) for n in sorted(P.get("screens") or {}) if index_path(project, clip, n).exists()]


def _new(project, name, size):
    project = Path(project).resolve()
    P = _load_project(project)
    page = project / "screens" / f"{name}.html"
    if page.exists():
        raise SystemExit(f"{page} exists - edit it")
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(STARTER.read_text(encoding="utf-8").replace("{{NAME}}", name).replace("{{W}}", str(size[0]))
                    .replace("{{H}}", str(size[1])), encoding="utf-8")
    P.setdefault("screens", {})[name] = {"page": f"screens/{name}.html", "size": list(size)}
    tmp = (project / "project.json").with_name("project.json.tmp")
    tmp.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, project / "project.json")
    print(f'wrote {page} and project.json "screens".{name} - the page shows the film time; make it your screen. '
          f"In a scene: SC.screen(S, laptop, \"{name}\")")


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Screens of a 3D film: a page per screen, photographed per frame.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="a starter page and the project.json entry")
    n.add_argument("project"), n.add_argument("name"), n.add_argument("--size", default="1280x800")
    c = sub.add_parser("capture", help="photograph missing or outdated screen pictures")
    c.add_argument("project"), c.add_argument("--clips"), c.add_argument("--only")
    c.add_argument("--workers", type=int, default=6), c.add_argument("--again", action="store_true")
    s = sub.add_parser("show", help="the URL of one frame")
    s.add_argument("project"), s.add_argument("name"), s.add_argument("clip"), s.add_argument("frame", type=int)
    a = ap.parse_args()
    if a.cmd == "new":
        w, h = (int(x) for x in a.size.lower().split("x"))
        _new(a.project, a.name, (w, h))
    elif a.cmd == "capture":
        P = _load_project(a.project)
        if not P.get("screens"):
            raise SystemExit('project.json has no "screens" (stage_screen.py new <project> <name>)')
        clips = a.clips.split(",") if a.clips else [c["name"] for c in P.get("clips", [])]
        total = sum(capture(a.project, c, only=a.only.split(",") if a.only else None, workers=a.workers,
                            again=a.again) for c in clips)
        print(f"{total} new screen pictures")
    else:
        P = _load_project(a.project)
        frames = next((int(c["frames"]) for c in P.get("clips", []) if c.get("name") == a.clip), 0)
        print(url(Path(a.project).resolve(), P, a.name, a.clip, a.frame, frames))


# ------------------------------------------------------------------ in the scene (Blender)
class Screen:
    """a screen picture in the scene: .obj (the lit plane), .mat, .frames; glow(f, v) keys its brightness"""

    def __init__(self, S, obj, mat, path, default):
        self.S, self.obj, self.mat, self._path, self._default = S, obj, mat, path, default

    def glow(self, f, v, ease="io"):
        self.S.ch(self.mat.node_tree, self._path, 0, default=self._default).key(f, v, ease)
        return self


def _socket(node, name):
    for i, s in enumerate(node.inputs):
        if s.name == name:
            return f'nodes["{node.name}"].inputs[{i}].default_value'
    raise KeyError(name)


def screen(S, target, name, size=None, emit=1.0, rough=0.22, gap=0.0015):
    """Put the project screen `name` on `target`: a prop that has a screen (stage_props laptop / monitor - the size
    is taken from it) or any Node (then give size=(width, height) in metres; the picture stands in front of the
    node, facing -Y of it). emit: brightness of the picture (1.0 reads as a lit display in a dim room; in a sunny
    room raise it to 2-3, at night lower it to 0.5-0.8 or white blows out). Returns a Screen."""
    import bpy
    import stage_core as C
    project = Path(C.PROJECT)
    P = _load_project(project)
    _, px = _spec(P, name)
    ix = index_path(project, S.name, name)
    if not ix.exists():
        raise SystemExit(f'screen "{name}": no pictures for clip {S.name} - render through stage_run.py (it '
                         f"photographs them) or run stage_screen.py capture <project> --clips {S.name}")
    index = json.loads(ix.read_text(encoding="utf-8"))
    anchor = getattr(target, "screen", None) or target          # a prop's screen anchor, or the node itself
    if size is None:
        par = target.obj
        cand = [o for o in bpy.data.objects if o.name in (par.name + "_lscr", par.name + "_scr")]
        if not cand:
            raise SystemExit(f'screen "{name}": give size=(width, height) in metres - {par.name} has no screen of its own')
        d = cand[0].dimensions
        size = (d.x, d.z)
        cand[0].hide_render = True
        cand[0].hide_viewport = True
    if abs(size[0] / size[1] - px[0] / px[1]) > 0.02 * px[0] / px[1]:
        print(f'SCREEN "{name}": the picture is {px[0]}x{px[1]} ({px[0] / px[1]:.3f}) but the screen is '
              f"{size[0]:.3f} x {size[1]:.3f} m ({size[0] / size[1]:.3f}) - it will be stretched; make project.json "
              f'"screens".{name}.size fit, e.g. [{px[0]}, {int(round(px[0] * size[1] / size[0] / 2)) * 2}]', flush=True)
    mname = f"screen_{name}_{len([m for m in bpy.data.materials if m.name.startswith('screen_' + name)])}"
    m, nt, b = C._new_mat(mname)
    img = bpy.data.images.load(str(folder(project, S.name, name) / "s_0001.png"), check_existing=False)
    img.source = "SEQUENCE"
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = img
    tx.extension = "EXTEND"
    tx.image_user.frame_start = 1
    tx.image_user.frame_offset = 0
    tx.image_user.frame_duration = S.frames
    tx.image_user.use_auto_refresh = True
    nt.links.new(tx.outputs["Color"], b.inputs["Emission Color"])
    C._set(b, **{"Base Color": (0.012, 0.012, 0.014, 1.0), "Roughness": rough, "Emission Strength": emit,
                 "Coat Weight": 0.3, "Coat Roughness": 0.06})
    # an unconnected node that carries a number made from each frame's picture: the per-frame fingerprint of the
    # clip (stage_frames.py) sees node values, not picture files - so only frames whose screen changed re-render
    st = nt.nodes.new("ShaderNodeMath")
    st.name = "screen_stamp"
    ch = S.ch(nt, _socket(st, "Value"), 0, default=0.0)
    last = None
    for f in range(1, S.frames + 1):
        h = (index.get("frames") or {}).get(str(f))
        if h is None:
            raise SystemExit(f'screen "{name}": picture {f} of clip {S.name} is missing - stage_screen.py capture')
        if h != last:
            ch.key(f, float(int(h[:5], 16)), "hold")      # a whole number: survives the rounding of the fingerprint
            last = h
    pl = C.plane(f"{anchor.obj.name}_{name}_pic", size[0], size[1], (0, -gap, 0), m, anchor)
    return Screen(S, pl, m, _socket(b, "Emission Strength"), emit)


class Keyboard:
    """keyboard(S, ...) - .node (group), .keys {character or name: Node}, type(), press(), key_pos()"""

    def __init__(self, S, node, keys, travel, layout):
        self.S, self.node, self.keys, self.travel, self.layout = S, node, keys, travel, layout
        self.rest = {k: n.obj.location.z for k, n in keys.items()}

    def _key(self, ch):
        c = ch.lower()
        if c in self.keys:
            return c
        c = SHIFTED[self.layout].get(ch)
        return c if c in self.keys else None

    def press(self, key, f, hold=2):
        """key (a character or "space", "enter", "shift", "back") goes down on frame f and comes back up"""
        k = self._key(key) if key not in self.keys else key
        if k is None or f + hold + 2 < 1 or f > self.S.frames:        # no such key, or outside the clip
            return None
        n, z = self.keys[k], self.rest[k]
        n.loc(max(1, f - 1), z=z, ease="hold")
        n.loc(f, z=z - self.travel, ease="lin")
        n.loc(f + hold, z=z - self.travel, ease="hold")
        n.loc(f + hold + 2, z=z, ease="out")
        return f

    def type(self, text, f0, f1):
        """the keys of text go down one after the other between f0 and f1; capitals hold shift.
        Returns [(frame, character)] of the keys that exist - e.g. for the sound of each key."""
        hits = []
        for f, ch in typing(text, f0, f1):
            k = "space" if ch == " " else self._key(ch)
            if k is None:
                continue
            if ch != " " and (ch.isupper() or ch in SHIFTED[self.layout]):
                self.press("shift", f, hold=3)
            self.press(k, f)
            hits.append((f, ch))
        return hits

    def key_pos(self, key):
        """world position of the top of a key (at rest)"""
        import bpy
        k = self._key(key) if key not in self.keys else key
        bpy.context.view_layer.update()
        return self.keys[k].obj.matrix_world.translation.copy()


def _rows(layout):
    """the five rows as [(key name, width in key pitches, legend)]; every row is 15 pitches wide"""
    ch = LAYOUTS[layout]
    cap = lambda c: (c, 1.0, c.upper())                                                          # noqa: E731
    rows = [[cap(c) for c in ch[0]] + [("back", 15.0 - len(ch[0]), "<-")],
            [("tab", 1.5, "tab")] + [cap(c) for c in ch[1]],
            [("caps", 1.75, "caps")] + [cap(c) for c in ch[2]],
            [("shift", 2.25, "shift")] + [cap(c) for c in ch[3]] + [("shift_r", 12.75 - len(ch[3]), "shift")],
            [("ctrl", 1.25, "ctrl"), ("fn", 1.0, "fn"), ("win", 1.25, ""), ("alt", 1.25, "alt"), ("space", 5.5, ""),
             ("altgr", 1.25, "alt"), ("ctrl_r", 1.25, "ctrl"), ("left", 0.75, "<"), ("down", 0.75, "v"),
             ("right", 0.75, ">")]]
    if len(ch[1]) < 13:                                 # ISO: the enter key takes the end of two rows
        rows[1].append(("enter", 13.5 - len(ch[1]), "enter"))
        rows[2].append(("enter_low", 13.25 - len(ch[2]), ""))
    else:
        rows[1][-1] = (ch[1][-1], 1.5, ch[1][-1].upper())
        rows[2].append(("enter", 13.25 - len(ch[2]), "enter"))
    return rows


def keyboard(S, loc=(0, 0, 0), w=0.30, rot_z=0, parent=None, name="keys", layout="us", body=None, cap=None,
             base=True, legends=True, on=None):
    """A keyboard with single keys that can be pressed, built like a laptop keyboard: low caps with rounded edges
    and a clear gap between them in a dark well, staggered rows, wide tab / caps / shift / enter / backspace keys, a
    bottom row with space bar and arrows, a printed legend on every cap (legends=False leaves them out).
    w = width in metres (on a laptop deck: about 0.86 of the laptop's width with base=False, which leaves the tray
    out so the well lies on the deck). The rows run along +X, the space bar is on the -Y side (towards the user).
    Keys: every character of the layout ("us" / "de"), "space", "enter", "shift", "back", "tab", "caps", "ctrl",
    "alt", "fn", "left", "down", "right". body / cap: own materials for the tray and the caps.
    on = a laptop of stage_props: the keyboard takes the place and width of the laptop's flat key panel (which is
    hidden), sits at its far edge and gets a trackpad in front; loc, w, parent and base are then not needed."""
    import bpy
    import stage_core as C
    import stage_props as PR
    pad = None
    if on is not None:
        par = on.obj if hasattr(on, "obj") else on
        flat = bpy.data.objects.get(par.name + "_keys")
        if flat is None:
            raise SystemExit(f"keyboard(on=...): {par.name} has no key panel ({par.name}_keys) - give loc and w instead")
        flat.hide_render = flat.hide_viewport = True
        fw, fd, fz = flat.dimensions.x, flat.dimensions.y, flat.location.z - flat.dimensions.z / 2
        w = min(fw, 3.0 * fd * 0.72)                 # five rows are w / 3 deep; leave room for the trackpad
        far = flat.location.y + fd / 2
        loc, parent, base = (flat.location.x, far - w / 6 - w / 90, fz), on, False
        front = flat.location.y - fd / 2
        room = (far - w / 3 - w / 45) - front
        if room > w * 0.06:
            pad = (w * 0.34, room * 0.82, front + room * 0.5 - loc[1])
    u = w / 15.0                                    # one key pitch
    gap, kh = u * 0.17, u * 0.11
    C.mat("key_cap", "#2A2D32", rough=0.42, coat=0.15)
    C.mat("key_well", "#101214", rough=0.7)
    C.mat("key_tray", "#3A3F46", rough=0.5)
    C.mat("key_legend", "#E9EAE6", rough=0.5, emit=0.25)
    g = PR.grp(S, name, loc, parent, (0, 0, rot_z))
    z0 = 0.0
    if base:
        C.box(name + "_tray", (w + u * 0.9, u * 5.9, u * 0.45), (0, 0, u * 0.225), body or "key_tray", g, bevel=u * 0.12)
        z0 = u * 0.45
    C.box(name + "_well", (w + gap, u * 5 + gap, u * 0.03), (0, 0, z0 + u * 0.015), "key_well", g, bevel=0)
    if pad:
        C.mat("key_pad", "#4A4F57", rough=0.3, coat=0.3)
        C.box(name + "_pad", (pad[0], pad[1], u * 0.03), (0, pad[2], z0 + u * 0.015), "key_pad", g, bevel=0)
    z0 += u * 0.03 + kh * 0.75                      # the caps stand a little out of the well
    keys = {}
    for r, row in enumerate(_rows(layout)):
        x = -w / 2
        for key, width, legend in row:
            o = C.box(f"{name}_k_{len(keys):02d}", (width * u - gap, u - gap, kh), (x + width * u / 2, (2 - r) * u, z0),
                      cap or "key_cap", g, bevel=u * 0.045, seg=2)
            keys[key] = C.Node(S, o)
            if legends and legend:
                small = len(legend) > 1
                C.text(f"{name}_t_{len(keys):02d}", legend, u * (0.2 if small else 0.34), "key_legend",
                       ((-(width * u - gap) / 2 + u * 0.14) if small else 0.0, -u * 0.2 if small else 0.0,
                        kh / 2 + u * 0.004), o, rot=(0, 0, 0), extrude=0.0, align="LEFT" if small else "CENTER")
            x += width * u
    return Keyboard(S, g, keys, kh * 0.6, layout)


if __name__ == "__main__":
    main()
