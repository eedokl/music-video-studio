# /// script
# requires-python = ">=3.12"
# dependencies = []
# [tool.uv]
# exclude-newer = "2026-11-14T00:00:00Z"
# ///
"""Scene catalogue for H3 prompts: our scene profiles (assets/h3_scene_profiles.json, own words) and, on a machine
that has it, a local copy of a third-party template catalogue (T8mars' case_templates, browse only - never shipped).

  uv run scene_catalog.py list [--source official|t8-directional|case] [--fit high]
  uv run scene_catalog.py search <words...>            # profiles and templates whose text holds all words
  uv run scene_catalog.py show <id>                    # rules, snippet, notes of one entry
  uv run scene_catalog.py snippet <id>                 # the lines to give the prompt writer (profile rules)
  uv run scene_catalog.py serve [--port 8195] [--open] # the page: filter, search, GIF previews, copy

Third-party templates: config key h3_case_catalog = folder of a clone of T8mars/comfyui-minimax-h3-prompt-enhancer-T8
(reads case_templates/catalog.json and web/js/assets/t8-case-previews/; English labels from labels_en.json in that
folder when present). That repository is "All rights reserved": its templates are read on this machine for private
browsing and ideas, never copied into a plugin, prompt library or published text.
"""
import argparse
import json
import re
import socket
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import _studio

_studio.use()
import config  # noqa: E402

HERE = Path(__file__).resolve().parent
PROFILES = HERE.parent / "assets" / "h3_scene_profiles.json"
PAGE = HERE.parent / "assets" / "scene_catalog.html"
PREVIEW_DIRS = {"t8": ("web", "js", "assets", "t8-case-previews"),        # files named in its manifest.json
                "official": ("web", "js", "assets", "official-previews")}  # <skill name>.gif of MiniMax's 8 skills


def load_profiles(root=None):
    data = json.loads(PROFILES.read_text(encoding="utf-8"))
    out = []
    for p in data["profiles"]:
        e = {**p, "kind": "profile", "previews": []}
        if root is not None and p["source"] == "official":
            name = p["source_ref"].rsplit("/", 1)[-1]
            if (root.joinpath(*PREVIEW_DIRS["official"]) / f"{name}.gif").exists():
                e["previews"] = [f"official/{name}"]
        out.append(e)
    return out, data.get("rewrite_levels", {})


def case_root():
    v = config.get("h3_case_catalog")
    if not v:
        return None
    root = Path(v)
    return root if (root / "case_templates" / "catalog.json").exists() else None


def load_cases(root):
    """Templates of the local third-party catalogue as entries for the page; [] when not configured."""
    if root is None:
        return []
    cat = json.loads((root / "case_templates" / "catalog.json").read_text(encoding="utf-8"))
    labels_path = root / "labels_en.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}
    man_path = root.joinpath(*PREVIEW_DIRS["t8"]) / "manifest.json"
    files = {}
    if man_path.exists():
        for m in json.loads(man_path.read_text(encoding="utf-8")).get("previews", []):
            files.setdefault(m.get("source_sha256"), m.get("file", ""))
    out = []
    for t in cat.get("templates", []):
        en = labels.get(t["id"], {})
        cat_zh, _, title_zh = t["label"].partition("｜")
        dna = t.get("creative_dna") or ""
        dna = dna.split("\n", 1)[1] if dna.startswith("Reusable Creative DNA") else dna
        previews = [files.get(p.get("sha256"), "").removesuffix(".gif") for p in t.get("previews", [])]
        out.append({
            "id": t["id"], "kind": "case", "source": "case",
            "name": (f"{en['category']}: {en['title']}" if en else t["label"]),
            "category": en.get("category") or cat_zh, "label_zh": t["label"],
            "when": en.get("summary") or t.get("summary", ""),
            "summary_zh": t.get("summary", ""),
            "input_format": t.get("input_format", ""),
            "rules": t.get("required_anchors", []),
            "dna": dna.strip(),
            "previews": [f"t8/{h}" for h in previews if h and (root.joinpath(*PREVIEW_DIRS["t8"]) / f"{h}.gif").exists()][:3],
            "fit": "", "source_ref": "T8mars case template (All rights reserved - private browsing only)",
        })
    return out


def all_entries():
    root = case_root()
    profiles, levels = load_profiles(root)
    return profiles + load_cases(root), levels


def text_of(e):
    return " ".join(str(e.get(k, "")) for k in ("id", "name", "category", "when", "summary_zh", "label_zh", "dna",
                                                  "snippet", "ours", "input_format")) + " " + " ".join(e.get("rules", []))


def find(entries, ident):
    hit = [e for e in entries if e["id"] == ident] or [e for e in entries if e["id"].startswith(ident)]
    if not hit:
        raise SystemExit(f"no entry '{ident}' - see `scene_catalog.py list`")
    return hit[0]


def snippet_text(e):
    lines = [f"Scene profile: {e['name']} (apply inside the official H3 format; user intent, locked lines, "
             f"duration and hard limits come first)."]
    lines += [f"- {r}" for r in e.get("rules", [])]
    if e.get("snippet"):
        lines.append(f"Example sentence: {e['snippet']}")
    if e["kind"] == "case":
        lines.append("(Third-party template: use its mechanism as an idea only, write the prompt in your own words.)")
    return "\n".join(lines)


def cmd_list(a):
    entries, _ = all_entries()
    for e in entries:
        if a.source and e["source"] != a.source:
            continue
        if a.fit and e.get("fit") != a.fit:
            continue
        fit = f"[{e['fit']}]" if e.get("fit") else ""
        print(f"{e['id']:<44} {e['source']:<15} {fit:<9} {e['name']}")


def cmd_search(a):
    entries, _ = all_entries()
    pats = [re.compile(r"(?<![a-z])" + re.escape(w.lower())) for w in a.words]      # word starts, "rain" not "train"
    n = 0
    for e in entries:
        t = text_of(e).lower()
        if all(p.search(t) for p in pats):
            n += 1
            print(f"{e['id']:<44} {e['source']:<15} {e['name']}")
    print(f"{n} found")


def cmd_show(a):
    entries, levels = all_entries()
    e = find(entries, a.id)
    print(f"{e['name']}  ({e['source']}; {e.get('source_ref', '')})")
    for k in ("when", "label_zh", "summary_zh", "input_format"):
        if e.get(k):
            print(f"{k}: {e[k]}")
    print("rules:")
    for r in e.get("rules", []):
        print(f"  - {r}")
    for k in ("snippet", "ours", "dna"):
        if e.get(k):
            print(f"{k}: {e[k]}")


def cmd_snippet(a):
    entries, _ = all_entries()
    print(snippet_text(find(entries, a.id)))


class OwnPortServer(ThreadingHTTPServer):
    """Exclusive port on Windows (a second server must fail with 'port in use', not answer with an old page)."""
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def cmd_serve(a):
    root = case_root()
    allowed_hosts = {"127.0.0.1", "localhost"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def host_ok(self):
            port_ = self.server.server_address[1]
            return self.headers.get("Host", "") in {f"{h}:{port_}" for h in allowed_hosts}

        def send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if ctype.startswith(("text/html", "application/json"))
                             else "max-age=86400")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.host_ok():
                return self.send(403, b"open the page at 127.0.0.1 / localhost", "text/plain")
            p = urllib.parse.unquote(self.path.split("?")[0])
            if p in ("/", "/index.html"):
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if p == "/api/catalog":
                entries, levels = all_entries()
                for e in entries:
                    e["copy"] = snippet_text(e)
                body = json.dumps({"entries": entries, "levels": levels, "cases": root is not None},
                                  ensure_ascii=False).encode("utf-8")
                return self.send(200, body, "application/json; charset=utf-8")
            m = re.match(r"^/preview/(t8|official)/([0-9a-z-]{1,80})\.gif$", p)
            if m and root is not None:
                f = root.joinpath(*PREVIEW_DIRS[m.group(1)]) / f"{m.group(2)}.gif"
                if f.exists():
                    return self.send(200, f.read_bytes(), "image/gif")
            return self.send(404, b"not found", "text/plain")

    try:
        srv = OwnPortServer(("127.0.0.1", a.port), H)
    except OSError as exc:
        raise SystemExit(f"port {a.port} is in use ({exc}) - another catalogue page is running, or use --port")
    url = f"http://127.0.0.1:{a.port}/"
    print(f"scene catalogue: {url}" + ("" if root else "  (third-party templates: config key h3_case_catalog not set)"))
    if a.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list")
    s.add_argument("--source", choices=["official", "t8-directional", "case"])
    s.add_argument("--fit", choices=["high", "medium", "low"])
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("search")
    s.add_argument("words", nargs="+")
    s.set_defaults(fn=cmd_search)
    s = sub.add_parser("show")
    s.add_argument("id")
    s.set_defaults(fn=cmd_show)
    s = sub.add_parser("snippet")
    s.add_argument("id")
    s.set_defaults(fn=cmd_snippet)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8195)
    s.add_argument("--open", action="store_true")
    s.set_defaults(fn=cmd_serve)
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    a.fn(a)


if __name__ == "__main__":
    main()
