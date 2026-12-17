"""Checks GitHub Releases for a newer version (once per launch, cached, silent when offline).
Nothing is downloaded or installed automatically: the UI shows a banner with a link."""
import json
import os
import re
import time
import urllib.request

REPO = "ShowReadyTools/media-encoder"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases/latest"
_CACHE = {"at": 0.0, "result": None}
TTL = 6 * 3600


def _parse(v):
    m = re.match(r"^v?(\d+)\.(\d+)(?:\.(\d+))?(?:-(.+))?$", (v or "").strip())
    if not m:
        return None
    major, minor, patch, pre = m.groups()
    # a pre-release sorts before the release with the same number
    return (int(major), int(minor), int(patch or 0), 0 if pre else 1, pre or "")


def is_newer(latest, current):
    a, b = _parse(latest), _parse(current)
    return bool(a and b and a > b)


def check(current, timeout=4.0):
    """{'available': bool, 'latest': 'v1.2.0', 'url': ..., 'notes': ...}. Never raises."""
    res = {"available": False, "current": current, "latest": None, "url": RELEASES}
    if os.environ.get("MEDIA_ENCODER_NO_UPDATE_CHECK") or not _parse(current):
        return res   # disabled, or a dev build from source
    now = time.time()
    if _CACHE["result"] is not None and now - _CACHE["at"] < TTL:
        return _CACHE["result"]
    try:
        req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "media-encoder-update-check"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            rel = json.load(r)
        latest = rel.get("tag_name")
        res.update(latest=latest, url=rel.get("html_url") or RELEASES,
                   available=is_newer(latest, current) and not rel.get("draft"),
                   notes=(rel.get("body") or "")[:1500])
    except Exception:
        pass   # offline or rate-limited: say nothing
    _CACHE.update(at=now, result=res)
    return res
