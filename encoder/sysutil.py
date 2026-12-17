"""Small cross-platform helpers: where the app keeps its files, how child processes
are started and stopped, and native file pickers.

Everything here must keep working both from a source checkout (python3 server.py)
and from a packaged app (PyInstaller), where the app's own folder is read-only.
"""
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import threading

SYSTEM = platform.system()
IS_MAC = SYSTEM == "Darwin"
IS_WINDOWS = SYSTEM == "Windows"

APP_NAME = "Media Encoder"


def app_root():
    """Folder holding the app's own files (ui/, player/, notchlc/, vendor/).

    In a PyInstaller bundle that is sys._MEIPASS; from source it is the repo root.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def exe(name):
    """Executable file name for this OS ('ffmpeg' -> 'ffmpeg.exe' on Windows)."""
    return name + ".exe" if IS_WINDOWS and not name.lower().endswith(".exe") else name


def data_dir():
    """Writable per-user folder for settings, watch-folder state, presets and logs.

    MEDIA_ENCODER_HOME overrides it (handy for tests and portable installs).
    """
    d = os.environ.get("MEDIA_ENCODER_HOME")
    if not d:
        if IS_MAC:
            d = os.path.expanduser(f"~/Library/Application Support/{APP_NAME}")
        elif IS_WINDOWS:
            d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
        else:
            d = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                             "media-encoder")
    os.makedirs(d, exist_ok=True)
    return d


def data_file(name, legacy=None):
    """Path of a file in data_dir(). If `legacy` (an old in-repo location) exists and the
    new file does not, it is moved over once so existing state is kept."""
    path = os.path.join(data_dir(), name)
    if legacy and os.path.isfile(legacy) and not os.path.exists(path):
        try:
            shutil.move(legacy, path)
        except OSError:
            pass
    return path


def logs_dir():
    d = os.path.join(data_dir(), "logs")
    os.makedirs(d, exist_ok=True)
    return d


# ---- child processes --------------------------------------------------------

def popen_kwargs():
    """Start a child in its own process group, without a console window on Windows,
    so it can be stopped as a whole (ffmpeg | nlc-host pipelines)."""
    if IS_WINDOWS:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return {"creationflags": flags}
    return {"start_new_session": True}


def no_window_kwargs():
    """For short-lived helpers (ffprobe, -encoders): hide the console flash on Windows."""
    if IS_WINDOWS:
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def stop_process(proc, grace=3.0):
    """Stop a child (and its group): SIGTERM first so ffmpeg can close the file, then
    SIGKILL if it is still busy after `grace` seconds (large ProRes frames are slow)."""
    if proc.poll() is not None:
        return
    _terminate(proc)
    if not IS_WINDOWS and grace is not None:
        def force():
            try:
                proc.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except Exception:
                    proc.kill()
        threading.Thread(target=force, daemon=True).start()


def _terminate(proc):
    try:
        if IS_WINDOWS:
            # taskkill /T stops the whole tree (ffmpeg and anything it started)
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           capture_output=True, **no_window_kwargs())
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass


def reveal(path):
    """Show a file in Finder / Explorer."""
    if IS_MAC:
        subprocess.Popen(["open", "-R", path])
    elif IS_WINDOWS:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


# ---- native pickers ---------------------------------------------------------

def has_native_picker():
    return IS_MAC or IS_WINDOWS


def choose(kind="files"):
    """Native file/folder picker. Returns a list of paths ([] if cancelled)."""
    if IS_MAC:
        return _choose_mac(kind)
    if IS_WINDOWS:
        return _choose_windows(kind)
    raise RuntimeError("No native picker on this system; use Browse… or paste paths instead.")


def _choose_mac(kind):
    if kind == "folder":
        script = 'set f to choose folder with prompt "Choose a folder"\nreturn POSIX path of f'
    else:
        script = ('set fs to choose file with prompt "Choose media files" with multiple selections allowed\n'
                  'set out to ""\nrepeat with f in fs\nset out to out & POSIX path of f & linefeed\nend repeat\nreturn out')
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        if "User canceled" in r.stderr or "(-128)" in r.stderr:
            return []
        raise RuntimeError(r.stderr.strip())
    return [l.rstrip("/") if kind == "folder" else l for l in r.stdout.splitlines() if l.strip()]


_PS_FILES = r"""
Add-Type -AssemblyName System.Windows.Forms
$d = New-Object System.Windows.Forms.OpenFileDialog
$d.Title = 'Choose media files'
$d.Multiselect = $true
$d.Filter = 'Media files|*.mov;*.mp4;*.m4v;*.mxf;*.avi;*.mkv;*.webm;*.mts;*.m2ts;*.ts;*.wmv;*.mpg;*.mpeg;*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.exr;*.dpx;*.wav;*.aif;*.aiff|All files|*.*'
$owner = New-Object System.Windows.Forms.Form -Property @{TopMost=$true}
if ($d.ShowDialog($owner) -eq 'OK') { $d.FileNames | ConvertTo-Json -Compress }
"""

_PS_FOLDER = r"""
Add-Type -AssemblyName System.Windows.Forms
$d = New-Object System.Windows.Forms.FolderBrowserDialog
$d.Description = 'Choose a folder'
$d.UseDescriptionForTitle = $true
$owner = New-Object System.Windows.Forms.Form -Property @{TopMost=$true}
if ($d.ShowDialog($owner) -eq 'OK') { ConvertTo-Json -Compress @($d.SelectedPath) }
"""


def _choose_windows(kind):
    script = _PS_FOLDER if kind == "folder" else _PS_FILES
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=600, **no_window_kwargs())
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "file picker failed")
    out = r.stdout.strip()
    if not out:
        return []
    paths = json.loads(out)
    return [paths] if isinstance(paths, str) else list(paths)
