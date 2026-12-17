#!/usr/bin/env python3
"""Local web UI for the encoder. Zero third-party dependencies.

    python3 server.py            # http://127.0.0.1:8765
    python3 server.py --port 9000 --concurrency 3
"""
import argparse
import json
import mimetypes
import shutil
import os
import platform
import subprocess
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from encoder.tools import capabilities            # noqa: E402
from encoder.presets import list_presets, AUDIO_MODES, DIM_FIX_MODES, DEFAULT_OPTIONS  # noqa: E402
from encoder.probe import probe                    # noqa: E402
from encoder.command import build_plan             # noqa: E402
from encoder.queue import JobQueue                 # noqa: E402
from encoder.watch import Watcher                  # noqa: E402
from encoder.presets import TONEMAP_MODES          # noqa: E402

UI_DIR = os.path.join(HERE, "ui")
IS_MAC = platform.system() == "Darwin"
MEDIA_EXT = {".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv", ".webm", ".mts", ".m2ts", ".ts", ".wmv",
             ".mpg", ".mpeg", ".flv", ".prores", ".dv", ".r3d", ".braw", ".gif", ".png", ".jpg", ".jpeg",
             ".tif", ".tiff", ".exr", ".dpx", ".wav", ".aif", ".aiff"}

QUEUE = None
WATCH = None
SETTINGS = {"concurrency": 2}


def expand_paths(paths):
    """Accept files and folders; folders are scanned (non-recursive) for media files."""
    out = []
    for p in paths:
        p = os.path.expanduser(p.strip().strip('"').strip("'"))
        if not p:
            continue
        if os.path.isdir(p):
            for n in sorted(os.listdir(p)):
                fp = os.path.join(p, n)
                if os.path.isfile(fp) and os.path.splitext(n)[1].lower() in MEDIA_EXT and not n.startswith("."):
                    out.append(fp)
        elif os.path.isfile(p):
            out.append(p)
    # de-dup, keep order
    seen, res = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            res.append(p)
    return res


def mac_choose(kind="files"):
    """Native macOS file/folder picker via AppleScript. Returns list of POSIX paths."""
    if not IS_MAC:
        raise RuntimeError("Native picker only available on macOS; type or paste paths instead.")
    if kind == "folder":
        script = 'set f to choose folder with prompt "Choose output folder"\nreturn POSIX path of f'
    else:
        script = ('set fs to choose file with prompt "Choose media files" with multiple selections allowed\n'
                  'set out to ""\nrepeat with f in fs\nset out to out & POSIX path of f & linefeed\nend repeat\nreturn out')
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        if "User canceled" in r.stderr or "(-128)" in r.stderr:
            return []
        raise RuntimeError(r.stderr.strip())
    return [l for l in r.stdout.splitlines() if l.strip()]


PLAYER_DIR = os.path.join(HERE, "player")


def mpv_path():
    for p in (os.environ.get("MPV"), "/opt/homebrew/bin/mpv", "/usr/local/bin/mpv", shutil.which("mpv")):
        if p and os.path.isfile(p):
            return p
    return None


def player_available():
    return mpv_path() is not None


def mpv_version(mpv):
    try:
        out = subprocess.run([mpv, "--version"], capture_output=True, text=True, timeout=10).stdout
        import re
        m = re.search(r"mpv v?(\d+)\.(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    except Exception:
        return (0, 0)


def play(paths):
    mpv = mpv_path()
    if not mpv:
        raise RuntimeError("mpv not installed: brew install mpv")
    paths = [p for p in paths if p]
    if not paths:
        raise ValueError("no file")
    ver = mpv_version(mpv)
    # alpha-over-checkerboard: --alpha=blend-tiles (<=0.37) was replaced by --background=tiles (>=0.38)
    alpha_opt = "--background=tiles" if ver >= (0, 38) else "--alpha=blend-tiles"
    log = open(os.path.join(PLAYER_DIR, "mpv.log"), "w")
    args = [mpv, "--no-config", "--script=" + os.path.join(PLAYER_DIR, "info_panel.lua"),
            "--input-conf=" + os.path.join(PLAYER_DIR, "config", "input.conf"),
            "--keep-open=yes", "--force-window=yes", alpha_opt, "--osd-level=1", "--osd-font-size=26",
            "--hwdec=auto-safe", "--tone-mapping=hable", "--autofit-larger=90%x90%",
            "--screenshot-format=png", "--screenshot-high-bit-depth=yes", "--screenshot-directory=" + os.path.expanduser("~/Desktop"),
            "--title=Media Player - ${filename}"] + paths
    env = {k: v for k, v in os.environ.items() if not k.startswith("DYLD_")}
    proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    import time as _t
    _t.sleep(1.5)
    if proc.poll() is not None and proc.returncode != 0:
        log.close()
        with open(os.path.join(PLAYER_DIR, "mpv.log")) as f:
            tail = [l.strip() for l in f.readlines() if l.strip()][-3:]
        raise RuntimeError("mpv exited: " + (" | ".join(tail) or f"code {proc.returncode}"))
    return {"ok": True, "mpv": mpv, "version": ver}


def reveal(path):
    if IS_MAC:
        subprocess.Popen(["open", "-R", path])
    elif platform.system() == "Windows":
        subprocess.Popen(["explorer", "/select,", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


def browse(path):
    path = os.path.expanduser(path or "~")
    if not os.path.isdir(path):
        raise FileNotFoundError(path)
    entries = []
    for n in sorted(os.listdir(path), key=str.lower):
        if n.startswith("."):
            continue
        fp = os.path.join(path, n)
        try:
            if os.path.isdir(fp):
                entries.append({"name": n, "path": fp, "dir": True})
            elif os.path.splitext(n)[1].lower() in MEDIA_EXT:
                entries.append({"name": n, "path": fp, "dir": False, "size": os.path.getsize(fp)})
        except OSError:
            pass
    return {"path": os.path.abspath(path), "parent": os.path.dirname(os.path.abspath(path)), "entries": entries}


class Handler(BaseHTTPRequestHandler):
    server_version = "MediaEncoder/0.1"

    def log_message(self, fmt, *args):  # quieter log
        if "/api/jobs" in (args[0] if args else "") and "GET" in (args[0] if args else ""):
            return
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---- helpers ----
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode() or "{}")

    def _static(self, rel):
        rel = rel.lstrip("/") or "index.html"
        fp = os.path.normpath(os.path.join(UI_DIR, rel))
        if not fp.startswith(UI_DIR) or not os.path.isfile(fp):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        with open(fp, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ---- routes ----
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/api/status":
                caps = dict(capabilities())
                caps.pop("encoders", None)
                return self._json({"caps": caps, "presets": list_presets(), "audio_modes": AUDIO_MODES,
                                   "dim_fix_modes": DIM_FIX_MODES, "defaults": DEFAULT_OPTIONS,
                                   "tonemap_modes": TONEMAP_MODES, "watch": WATCH.status(),
                                   "player": player_available(),
                                   "is_mac": IS_MAC, "home": os.path.expanduser("~"),
                                   "concurrency": QUEUE.concurrency, "cpu_count": os.cpu_count()})
            if u.path == "/api/jobs":
                return self._json(QUEUE.list())
            if u.path.startswith("/api/jobs/"):
                j = QUEUE.get(u.path.split("/")[3])
                return self._json(j if j else {"error": "not found"}, 200 if j else 404)
            if u.path == "/api/watch":
                return self._json(WATCH.status())
            if u.path == "/api/browse":
                return self._json(browse(unquote(q.get("path", ["~"])[0])))
            if u.path.startswith("/api/"):
                return self._json({"error": "unknown endpoint"}, 404)
            if u.path == "/favicon.ico":
                self.send_response(204); self.end_headers(); return
            return self._static(u.path)
        except Exception as e:
            return self._json({"error": str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            body = self._body()
            if u.path == "/api/probe":
                paths = expand_paths(body.get("paths", []))
                res = []
                for p in paths:
                    try:
                        info = probe(p)
                        plan = build_plan(info, body.get("options") or {})
                        res.append({"path": p, "info": info.to_dict(), "plan": plan.to_dict()})
                    except Exception as e:
                        res.append({"path": p, "error": str(e)})
                return self._json(res)
            if u.path == "/api/jobs":
                paths = expand_paths(body.get("paths", []))
                opts = body.get("options") or {}
                jobs = [QUEUE.add(p, opts).to_dict() for p in paths]
                return self._json(jobs)
            if u.path.startswith("/api/jobs/") and u.path.endswith("/cancel"):
                j = QUEUE.cancel(u.path.split("/")[3])
                return self._json(j.to_dict() if j else {"error": "not found"})
            if u.path.startswith("/api/jobs/") and u.path.endswith("/remove"):
                return self._json({"ok": QUEUE.remove(u.path.split("/")[3])})
            if u.path == "/api/jobs/clear":
                QUEUE.clear_finished()
                return self._json({"ok": True})
            if u.path == "/api/pick":
                return self._json({"paths": mac_choose(body.get("kind", "files"))})
            if u.path == "/api/reveal":
                reveal(body["path"])
                return self._json({"ok": True})
            if u.path == "/api/settings":
                if "concurrency" in body:
                    QUEUE.set_concurrency(body["concurrency"])
                return self._json({"concurrency": QUEUE.concurrency})
            if u.path == "/api/watch":
                return self._json(WATCH.configure(folder=body.get("folder"), options=body.get("options"),
                                                  enabled=body.get("enabled"), recursive=body.get("recursive"),
                                                  reset_seen=bool(body.get("reset_seen"))))
            if u.path == "/api/play":
                return self._json(play(body.get("paths") or [body.get("path")]))
            if u.path == "/api/expand":
                return self._json({"paths": expand_paths(body.get("paths", []))})
            return self._json({"error": "unknown endpoint"}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 500)


def main():
    global QUEUE
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    global WATCH
    QUEUE = JobQueue(concurrency=a.concurrency)
    WATCH = Watcher(QUEUE, os.path.join(HERE, "watch_state.json"))
    caps = capabilities()
    print(f"ffmpeg: {caps['ffmpeg']} ({caps['version']})  HAP={caps['hap']}  prores_ks={caps['prores_ks']}  "
          f"VideoToolbox={caps['videotoolbox_works']}")
    if len(caps.get("all_found", [])) > 1:
        print("  other ffmpeg builds found:", ", ".join(f for f in caps["all_found"] if f != caps["ffmpeg"]))
    for n in caps["notes"]:
        print("  note:", n)
    import urllib.request
    srv = None
    port = a.port
    for attempt in range(10):
        try:
            srv = ThreadingHTTPServer((a.host, port), Handler)
            break
        except OSError:
            # is it one of ours already running? then just show it and leave
            try:
                with urllib.request.urlopen(f"http://{a.host}:{port}/api/status", timeout=2) as r:
                    if b'"presets"' in r.read():
                        url = f"http://{a.host}:{port}/"
                        print(f"Media Encoder is already running at {url} — opening it. (Quit the other window to restart.)")
                        if not a.no_browser:
                            webbrowser.open(url)
                        return
            except Exception:
                pass
            print(f"port {port} busy, trying {port + 1}")
            port += 1
    if srv is None:
        print("could not bind a port"); return
    url = f"http://{a.host}:{port}/"
    print(f"Media Encoder UI: {url}   (Ctrl+C to quit)")
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
