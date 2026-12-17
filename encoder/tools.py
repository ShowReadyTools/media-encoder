"""Locate ffmpeg/ffprobe and report their capabilities.

Several ffmpeg builds may exist on a machine; Homebrew's plain `ffmpeg` no longer
includes libsnappy (so no HAP encoder) while `ffmpeg-full` does, keg-only under
/opt/homebrew/opt/ffmpeg-full. Packaged builds of the app carry their own ffmpeg in
vendor/ffmpeg/bin. We scan all candidates and prefer a HAP-capable one; among equally
capable builds the bundled one wins, so every install runs the tested ffmpeg.
"""
import os
import subprocess
import tempfile
from functools import lru_cache

from .sysutil import IS_MAC, IS_WINDOWS, app_root, exe, no_window_kwargs

BUNDLED_DIR = os.path.join(app_root(), "vendor", "ffmpeg", "bin")

if IS_WINDOWS:
    _local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    CANDIDATE_DIRS = [
        BUNDLED_DIR,
        os.path.join(_local, "Microsoft", "WinGet", "Links"),   # winget install ffmpeg
        os.path.expanduser("~\\scoop\\shims"),                 # scoop install ffmpeg
        "C:\\ProgramData\\chocolatey\\bin",                     # choco install ffmpeg
        "C:\\ffmpeg\\bin",
    ]
else:
    CANDIDATE_DIRS = [
        BUNDLED_DIR,
        "/opt/homebrew/opt/ffmpeg-full/bin",   # Homebrew ffmpeg-full (Apple Silicon), keg-only
        "/usr/local/opt/ffmpeg-full/bin",      # Homebrew ffmpeg-full (Intel), keg-only
        "/opt/homebrew/bin",                   # Homebrew (Apple Silicon)
        "/usr/local/bin",                      # Homebrew (Intel) / manual installs
        "/opt/local/bin",                      # MacPorts
        os.path.expanduser("~/bin"),
        os.path.expanduser("~/.local/bin"),
    ]


def install_hint():
    """One line telling the user how to get a HAP-capable ffmpeg on this OS."""
    if IS_MAC:
        return "Install a HAP-capable ffmpeg: brew install ffmpeg-full (plain 'ffmpeg' has no HAP)."
    if IS_WINDOWS:
        return "Install ffmpeg: winget install Gyan.FFmpeg (the 'full' build includes HAP)."
    return "Install an ffmpeg built with libsnappy (HAP), e.g. a BtbN static build."


def clean_env():
    """Environment for child processes with dyld hijack variables removed.

    Shell profiles sometimes export DYLD_LIBRARY_PATH / DYLD_FALLBACK_LIBRARY_PATH
    (e.g. pointing into a Python venv); that makes Homebrew binaries load the wrong
    libomp/libssl and crash with 'Symbol not found'. ffmpeg never needs them.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("DYLD_") and not k.startswith("LD_")}
    env.setdefault("PATH", "/usr/bin:/bin")
    return env


def _run(args, timeout=30):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=clean_env(), **no_window_kwargs())


def _candidates(name):
    """All executables called `name`, in preference order, de-duplicated by real path."""
    paths = []
    name = exe(name)
    env = os.environ.get(name.upper().replace(".EXE", ""))
    if env:
        paths.append(env)
    for d in CANDIDATE_DIRS:
        paths.append(os.path.join(d, name))
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d:
            paths.append(os.path.join(d, name))
    seen, out = set(), []
    for p in paths:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            rp = os.path.realpath(p)
            if rp not in seen:
                seen.add(rp)
                out.append(p)
    return out


def _encoders(ff):
    try:
        enc = _run([ff, "-hide_banner", "-encoders"]).stdout
    except Exception:
        return []
    names = []
    for line in enc.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0][0] in "VAS" and len(parts[0]) == 6 and parts[1] != "=":
            names.append(parts[1])
    return names


def _has_filter(ff, name):
    try:
        out = _run([ff, "-hide_banner", "-filters"]).stdout
    except Exception:
        return False
    return any(len(l.split()) >= 2 and l.split()[1] == name for l in out.splitlines())


def _version(ff):
    try:
        out = _run([ff, "-version"]).stdout
        return out.splitlines()[0].replace("ffmpeg version ", "").split(" Copyright")[0]
    except Exception:
        return None


@lru_cache(maxsize=1)
def _select():
    """Pick the best ffmpeg: prefer one with a HAP encoder, then prores_ks."""
    cands = _candidates("ffmpeg")
    scored = []
    for ff in cands:
        enc = _encoders(ff)
        score = (("hap" in enc) * 2) + (("prores_ks" in enc) * 1)
        scored.append((score, ff, enc))
    if not scored:
        return None, [], []
    scored.sort(key=lambda t: -t[0])   # stable: keeps preference order among equals
    best = scored[0]
    return best[1], best[2], [(s, f) for s, f, _ in scored]


def ffmpeg_path():
    return _select()[0]


def ffprobe_path():
    ff = ffmpeg_path()
    if ff:
        sibling = os.path.join(os.path.dirname(ff), exe("ffprobe"))
        if os.path.isfile(sibling):
            return sibling
    c = _candidates("ffprobe")
    return c[0] if c else None


NLC_HOST = os.path.join(app_root(), "notchlc", "host", "build", "nlc-host")


def nlc_host_path():
    """Path to the NotchLC host binary if it is built (macOS only), else None."""
    env = os.environ.get("NLC_HOST")
    if env and os.path.isfile(env):
        return env
    if os.path.isfile(NLC_HOST) and os.access(NLC_HOST, os.X_OK):
        return NLC_HOST
    return None


def notchlc_status():
    """(usable, detail). The helper alone isn't enough: it needs Notch's plugin, which the
    user installs. `nlc-host --info` loads the plugin and reports the codec, so run it."""
    host = nlc_host_path()
    if not IS_MAC:
        return False, "Mac only."
    if not host:
        return False, "The NotchLC helper (nlc-host) isn't part of this build."
    try:
        r = _run([host, "--info"], timeout=60)
    except Exception as e:
        return False, f"nlc-host failed to start: {e}"
    out = (r.stdout + r.stderr).strip()
    if r.returncode == 0:
        return True, out.splitlines()[0] if out else "NotchLC plugin found."
    if "not found" in out:
        return False, ("Notch's NotchLC Adobe plugin isn't installed (looked in /Library/Application Support/Adobe/"
                       "Common/Plug-ins/…/MediaCore). Install it, or set NOTCHLC_PLUGIN to its .bundle.")
    return False, "The NotchLC plugin was found but couldn't be used: " + (out.splitlines()[-1] if out else f"exit {r.returncode}")


@lru_cache(maxsize=1)
def capabilities():  # call refresh() to re-scan
    """Return a dict describing the available ffmpeg build."""
    ff, encoders, all_found = _select()
    caps = {
        "ffmpeg": ff,
        "ffprobe": ffprobe_path(),
        "version": None,
        "encoders": encoders,
        "hap": "hap" in encoders,
        "prores_ks": "prores_ks" in encoders,
        "prores_videotoolbox": "prores_videotoolbox" in encoders,
        "videotoolbox_works": False,
        "all_found": [f for _, f in all_found],
        "notchlc": False,
        "nlc_host": nlc_host_path(),
        "nlc_detail": "",
        "bundled": False,
        "zscale": False,
        "notes": [],
    }
    if not ff:
        caps["notes"].append("ffmpeg not found. " + install_hint())
        return caps
    caps["bundled"] = os.path.realpath(os.path.dirname(ff)) == os.path.realpath(BUNDLED_DIR)
    caps["version"] = _version(ff)
    caps["notchlc"], caps["nlc_detail"] = notchlc_status()
    caps["zscale"] = _has_filter(ff, "zscale")
    if not caps["hap"]:
        caps["notes"].append(
            "This ffmpeg has no HAP encoder (built without libsnappy). "
            + install_hint() + " Then restart the app.")
    if caps["prores_videotoolbox"]:
        caps["videotoolbox_works"] = _selftest_videotoolbox(ff)
        if not caps["videotoolbox_works"]:
            caps["notes"].append("prores_videotoolbox listed but failed a self-test; using prores_ks (software).")
    return caps


def _selftest_videotoolbox(ff):
    """Encode a few frames with the hardware ProRes encoder to confirm it really works."""
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "t.mov")
        args = [ff, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=256x144:rate=25:duration=0.2",
                "-c:v", "prores_videotoolbox", "-profile:v", "3", out]
        try:
            r = _run(args, timeout=60)
            return r.returncode == 0 and os.path.getsize(out) > 0
        except Exception:
            return False


def refresh():
    """Forget the cached ffmpeg choice, e.g. after the user installed one."""
    _select.cache_clear()
    capabilities.cache_clear()
