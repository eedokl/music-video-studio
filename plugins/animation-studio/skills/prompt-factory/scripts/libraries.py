"""Set, look and best-of libraries of the prompt factory - the same pattern as the character library.

A library is a folder of items, one sub-folder per item with one json file:
  set     <set_library>/<name>/set.json        a place: word-for-word place text, light, master picture
  look    <look_library>/<name>/look.json      a look: style sentences per use (video, still, painted/photo world)
  bestof  <bestof_library>/<engine>/<id>/entry.json   a proven prompt with its still (bestof.py)

Lookup order: the project's own key (project.json "set_library" / "look_library", relative to the project folder),
then the machine config (check_tools.py --set set_library=<folder>; several folders separated by ;), then the
environment variable ANIMATION_STUDIO_SET_LIBRARY / _LOOK_LIBRARY / _BESTOF_LIBRARY.

A project may define items inline: project.json "sets": {"kitchen": {...set.json keys...}} and "looks": {...};
{"kitchen": {"library": true, "light": "..."}} takes the library item and overrides single keys.
A shot's "set" / "look" that names no item stays free text (older projects keep working).
"""
import json
import os
from pathlib import Path

FILES = {"set": "set.json", "look": "look.json", "bestof": "entry.json"}
PATH_KEYS = ("master", "refs", "still", "picture")       # file names inside an item, made absolute on load
INFO_KEYS = ("description", "source", "note")

# keys an item may carry (documentation and a typo check; unknown keys only warn)
SET_KEYS = {"place", "near", "light", "objects", "anchor", "master", "negative", "world"} | set(INFO_KEYS)
LOOK_KEYS = {"world", "video", "still", "light", "negative", "keep_style", "refs", "palette"} | set(INFO_KEYS)


def _config(key):
    try:
        import _studio
        _studio.use()
        import config
        return config.get(key) or ""
    except (ImportError, SystemExit):
        return os.environ.get(f"ANIMATION_STUDIO_{key.upper()}") or ""


def library_dirs(kind, P=None, base=None):
    own = (P or {}).get(f"{kind}_library") or []
    out = []
    for v in (own if isinstance(own, list) else [own]) + _config(f"{kind}_library").replace(os.pathsep, ";").split(";"):
        v = str(v).strip()
        if not v:
            continue
        p = Path(v)
        if not p.is_absolute() and base is not None:
            p = Path(base) / p
        if p not in out:
            out.append(p)
    return out


def names(kind, P=None, base=None):
    """{name: folder} (the first library folder wins on a name found twice)."""
    found = {}
    pattern = f"*/*/{FILES[kind]}" if kind == "bestof" else f"*/{FILES[kind]}"
    for d in library_dirs(kind, P, base):
        for f in (sorted(d.glob(pattern)) if d.is_dir() else []):
            found.setdefault(f.parent.name.lower(), f.parent)
    return found


def _absolute(item, folder):
    for k in PATH_KEYS:
        v = item.get(k)
        if isinstance(v, str) and v and not Path(v).is_absolute():
            item[k] = str(Path(folder) / v)
        elif isinstance(v, list):
            item[k] = [x if Path(x).is_absolute() else str(Path(folder) / x) for x in v]
    return item


def load_folder(kind, folder):
    f = Path(folder) / FILES[kind]
    try:
        item = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise SystemExit(f"{kind} library: {f} is not valid JSON ({e})")
    item = {k: v for k, v in item.items() if not k.startswith("_")}
    item["_name"], item["_dir"] = Path(folder).name, str(folder)
    return _absolute(item, folder)


def resolve(kind, value, P=None, base=None):
    """The item a shot names, or None (= the value is free text)."""
    if not isinstance(value, str) or not value.strip() or len(value.split()) > 3:
        return None
    key = value.strip().lower()
    inline = {str(k).lower(): v for k, v in ((P or {}).get(kind + "s") or {}).items()}
    lib = names(kind, P, base)
    if key in inline and isinstance(inline[key], dict):
        spec = dict(inline[key])
        if "library" in spec:
            src = key if spec.pop("library") is True else str(spec.get("library", key)).lower()
            if src not in lib:
                raise SystemExit(f'project.json {kind}s.{key}: "library" names "{src}", not in the {kind} library '
                                 f'({", ".join(map(str, library_dirs(kind, P, base))) or "none configured"})')
            item = load_folder(kind, lib[src])
            item.update(_absolute(spec, base) if base else spec)
            return item
        spec["_name"], spec["_dir"] = key, str(base or "")
        return _absolute(spec, base) if base else spec
    if key in lib:
        return load_folder(kind, lib[key])
    return None


def check_item(kind, item):
    """Problems of one set / look item -> list of strings."""
    errs = []
    known = SET_KEYS if kind == "set" else LOOK_KEYS
    for k in item:
        if not k.startswith("_") and k not in known and k != "library":
            errs.append(f'{kind} {item.get("_name")}: unknown key "{k}"')
    if kind == "set" and not item.get("place"):
        errs.append(f'set {item.get("_name")}: "place" (the word-for-word place text) is missing')
    if kind == "set" and item.get("light") and "light" not in item["light"].lower():
        errs.append(f'set {item.get("_name")}: "light" has no word "light" - LTX jumps scenes without one')
    if kind == "look" and not item.get("video"):
        errs.append(f'look {item.get("_name")}: "video" (style sentence of the video prompts) is missing')
    for k in ("master", "still"):
        if item.get(k) and not Path(item[k]).exists():
            errs.append(f'{kind} {item.get("_name")}: {k} picture {item[k]} is missing')
    return errs
