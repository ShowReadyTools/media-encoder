"""Watch-folder auto encode: new media files appearing in a folder are queued with fixed options."""
import json
import os
import threading
import time

MEDIA_EXT = {".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv", ".webm", ".mts", ".m2ts", ".ts", ".wmv",
             ".mpg", ".mpeg", ".flv", ".dv", ".r3d", ".braw", ".gif", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr"}


class Watcher:
    def __init__(self, queue, state_path):
        self.queue = queue
        self.state_path = state_path
        self.folder = None
        self.options = {}
        self.enabled = False
        self.recursive = False
        self.poll = 3.0
        self.settle_polls = 2            # file size must be unchanged for this many polls
        self.seen = {}                   # path -> (size, mtime) of files already queued
        self.pending = {}                # path -> (size, stable_count)
        self.last_event = ""
        self.events = []
        self.lock = threading.Lock()
        self._load()
        self.thread = threading.Thread(target=self._run, daemon=True, name="watch")
        self.thread.start()

    # ---- persistence of "already done" so restarts don't re-encode everything ----
    def _load(self):
        try:
            with open(self.state_path) as f:
                d = json.load(f)
            self.seen = {k: tuple(v) for k, v in d.get("seen", {}).items()}
            self.folder = d.get("folder")
            self.options = d.get("options", {})
            self.recursive = bool(d.get("recursive", False))
        except Exception:
            pass

    def _save(self):
        try:
            with open(self.state_path, "w") as f:
                json.dump({"seen": self.seen, "folder": self.folder, "options": self.options,
                           "recursive": self.recursive}, f)
        except Exception:
            pass

    def configure(self, folder=None, options=None, enabled=None, recursive=None, reset_seen=False):
        with self.lock:
            if folder is not None:
                folder = os.path.expanduser(folder.strip()) if folder else None
                if folder and not os.path.isdir(folder):
                    raise FileNotFoundError(f"not a folder: {folder}")
                if folder != self.folder:
                    self.pending = {}
                self.folder = folder
            if options is not None:
                self.options = dict(options)
            if recursive is not None:
                self.recursive = bool(recursive)
            if reset_seen:
                self.seen = {}
            if enabled is not None:
                if enabled and not self.folder:
                    raise ValueError("choose a folder first")
                self.enabled = bool(enabled)
                if self.enabled:
                    # files already present when enabling are NOT encoded (only new arrivals)
                    for p, st in self._scan().items():
                        self.seen.setdefault(p, st)
                    self._event(f"watching {self.folder}")
                else:
                    self._event("stopped")
            self._save()
        return self.status()

    def status(self):
        with self.lock:
            return {"enabled": self.enabled, "folder": self.folder, "options": self.options,
                    "recursive": self.recursive, "seen": len(self.seen), "pending": len(self.pending),
                    "last_event": self.last_event, "events": self.events[-20:]}

    def _event(self, msg):
        self.last_event = time.strftime("%H:%M:%S ") + msg
        self.events.append(self.last_event)
        self.events = self.events[-200:]

    def _scan(self):
        out = {}
        if not self.folder or not os.path.isdir(self.folder):
            return out
        out_dir = (self.options or {}).get("output_dir")
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")] if self.recursive else []
            if out_dir and os.path.abspath(root) == os.path.abspath(out_dir) and root != self.folder:
                continue
            for n in files:
                if n.startswith(".") or os.path.splitext(n)[1].lower() not in MEDIA_EXT:
                    continue
                p = os.path.join(root, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[p] = (st.st_size, int(st.st_mtime))
        return out

    def _is_our_output(self, path):
        """Skip files this app produced (suffix naming) when output goes to the watched folder."""
        base = os.path.splitext(os.path.basename(path))[0]
        from .presets import PRESETS
        for pr in PRESETS.values():
            if base.endswith("_" + pr["suffix"]) or ("_" + pr["suffix"] + "_") in base:
                return True
        return False

    def _run(self):
        while True:
            time.sleep(self.poll)
            try:
                with self.lock:
                    if not self.enabled or not self.folder:
                        continue
                    current = self._scan()
                    for p, (size, mtime) in current.items():
                        if p in self.seen and self.seen[p] == (size, mtime):
                            continue
                        if self._is_our_output(p):
                            self.seen[p] = (size, mtime)
                            continue
                        prev = self.pending.get(p)
                        if prev and prev[0] == size:
                            stable = prev[1] + 1
                        else:
                            stable = 0
                        self.pending[p] = (size, stable)
                        if stable >= self.settle_polls:
                            del self.pending[p]
                            self.seen[p] = (size, mtime)
                            job = self.queue.add(p, self.options)
                            self._event(f"queued {os.path.basename(p)} ({job.status})")
                            self._save()
                    for p in list(self.pending):
                        if p not in current:
                            del self.pending[p]
            except Exception as e:
                with self.lock:
                    self._event(f"error: {e}")
