"""Saved settings ("my presets"): a name -> full options dict, kept in the data folder.
Lets a tech save e.g. "disguise HAP Q, WAV split, 25p" once and pick it next time."""
import json
import os
import threading

from .sysutil import data_file

_LOCK = threading.Lock()
MAX_NAME = 60


def _path():
    return data_file("presets.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, sort_keys=True)
    os.replace(tmp, _path())


def save(name, options):
    name = (name or "").strip()[:MAX_NAME]
    if not name:
        raise ValueError("Give the preset a name.")
    if not isinstance(options, dict) or not options.get("preset"):
        raise ValueError("Nothing to save: pick a format first.")
    with _LOCK:
        d = load()
        d[name] = options
        _write(d)
        return d


def delete(name):
    with _LOCK:
        d = load()
        d.pop(name, None)
        _write(d)
        return d
