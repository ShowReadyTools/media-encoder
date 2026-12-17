"""System check shown on first run and from the UI's "System check" button.

Each check says what was found and, when something is missing, how to fix it on
this OS. `required` checks block encoding; the rest only switch features off.
"""
import os
import shutil

from .sysutil import IS_MAC, IS_WINDOWS, data_dir
from .tools import capabilities, install_hint

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"


def _check(id_, label, status, detail="", fix="", required=False):
    return {"id": id_, "label": label, "status": status, "detail": detail, "fix": fix, "required": required}


def run_checks(player_path=None):
    caps = capabilities()
    checks = []

    ff = caps.get("ffmpeg")
    if ff:
        where = "bundled with the app" if caps.get("bundled") else ff
        checks.append(_check("ffmpeg", "FFmpeg", OK, f"{caps.get('version') or 'unknown version'} ({where})",
                             required=True))
    else:
        checks.append(_check("ffmpeg", "FFmpeg", FAIL, "No ffmpeg found.", install_hint(), required=True))

    if ff:
        checks.append(_check("hap", "HAP / HAP Alpha / HAP Q", OK if caps.get("hap") else FAIL,
                             "HAP encoder available." if caps.get("hap")
                             else "This ffmpeg was built without libsnappy, so it can't write HAP.",
                             "" if caps.get("hap") else install_hint()))
        checks.append(_check("prores", "ProRes 422 / 4444", OK if caps.get("prores_ks") else FAIL,
                             "Software ProRes encoder available." if caps.get("prores_ks")
                             else "This ffmpeg has no prores_ks encoder.",
                             "" if caps.get("prores_ks") else install_hint()))
        if IS_MAC:
            vt = caps.get("videotoolbox_works")
            checks.append(_check("videotoolbox", "Hardware ProRes (Apple Silicon)", OK if vt else INFO,
                                 "Fast hardware encoding for the ProRes 422 family." if vt
                                 else "Not available on this Mac; ProRes uses the software encoder (slower, same quality)."))
        checks.append(_check("zscale", "HDR to SDR conversion", OK if caps.get("zscale") else WARN,
                             "Available." if caps.get("zscale")
                             else "This ffmpeg has no zscale filter, so the 'HDR → SDR Rec.709' option won't work.",
                             "" if caps.get("zscale") else install_hint()))

    if IS_MAC:
        nlc = caps.get("notchlc")
        checks.append(_check("notchlc", "NotchLC (optional, Mac only)", OK if nlc else INFO,
                             caps.get("nlc_detail") or ("NotchLC plugin found." if nlc
                             else "Off. NotchLC needs Notch's free Adobe plugin, which the app can't include."),
                             "" if nlc else "Personal/test use only. Setup: https://github.com/ShowReadyTools/media-encoder/blob/main/docs/NOTCHLC.md"))
    else:
        checks.append(_check("notchlc", "NotchLC", INFO,
                             "Mac only for now. Use Adobe Media Encoder with Notch's free plugin instead.",
                             "Why, and alternatives: https://github.com/ShowReadyTools/media-encoder/blob/main/docs/NOTCHLC.md"))

    if player_path:
        checks.append(_check("player", "Player (mpv, optional)", OK, player_path))
    else:
        fix = ("brew install mpv" if IS_MAC
               else "Download mpv from https://mpv.io/installation/ and put it on your PATH." if IS_WINDOWS
               else "Install mpv with your package manager.")
        checks.append(_check("player", "Player (mpv, optional)", INFO,
                             "Not installed; the ▶ buttons stay off.", fix))

    try:
        d = data_dir()
        probe = os.path.join(d, ".write-test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        free = shutil.disk_usage(d).free
        checks.append(_check("data", "Settings folder", OK, d))
        if free < 5e9:
            checks.append(_check("disk", "Free disk space", WARN, f"{free / 1e9:.1f} GB free on the system drive.",
                                 "HAP and ProRes files are large; make room or encode to another drive."))
    except OSError as e:
        checks.append(_check("data", "Settings folder", FAIL, str(e),
                             "Set MEDIA_ENCODER_HOME to a writable folder.", required=True))

    ready = not any(c["required"] and c["status"] == FAIL for c in checks)
    problems = sum(1 for c in checks if c["status"] in (FAIL, WARN))
    return {"ready": ready, "problems": problems, "checks": checks}
