"""ffprobe wrapper producing a compact MediaInfo summary."""
import json
import os
import struct
import subprocess
from dataclasses import dataclass, field, asdict
from fractions import Fraction
from typing import Optional, List

from .sysutil import no_window_kwargs
from .tools import ffprobe_path, clean_env

ALPHA_PIX_FMTS_HINTS = ("rgba", "argb", "abgr", "bgra", "yuva", "gbrap", "ya8", "ya16", "pal8", "rgba64", "bgra64", "ayuv")


@dataclass
class MediaInfo:
    path: str
    size_bytes: int = 0
    container: str = ""
    duration: float = 0.0           # seconds (best effort)
    width: int = 0
    height: int = 0
    fps: float = 0.0
    fps_str: str = ""
    avg_fps: float = 0.0
    vfr_suspect: bool = False
    nb_frames: int = 0              # may be an estimate
    vcodec: str = ""
    vcodec_long: str = ""
    profile: str = ""
    pix_fmt: str = ""
    bit_depth: int = 0
    has_alpha: bool = False
    color_primaries: str = ""
    color_trc: str = ""
    color_space: str = ""
    color_range: str = ""
    has_audio: bool = False
    acodec: str = ""
    channels: int = 0
    channel_layout: str = ""
    sample_rate: int = 0
    audio_bits: int = 0
    audio_streams: int = 0
    warnings: List[str] = field(default_factory=list)
    raw: Optional[dict] = None

    def to_dict(self, include_raw=False):
        d = asdict(self)
        if not include_raw:
            d.pop("raw", None)
        return d


def _frac(s):
    try:
        if not s or s in ("0/0", "N/A"):
            return 0.0
        return float(Fraction(s))
    except Exception:
        try:
            return float(s)
        except Exception:
            return 0.0


def qt_sample_depth(path, fourcc=b"nclc"):
    """QuickTime video sample-description 'depth' (24 = no alpha, 32 = alpha) for the given codec 4CC.
    Needed for NotchLC: ffmpeg's decoder always reports an alpha plane regardless of the file."""
    try:
        size = os.path.getsize(path)
        chunk = 4 * 1024 * 1024
        with open(path, "rb") as f:
            for off in (0, max(0, size - chunk)):
                f.seek(off)
                buf = f.read(chunk)
                i = buf.find(fourcc)
                while i != -1:
                    e = i - 4
                    if e >= 0 and e + 84 <= len(buf):
                        depth = struct.unpack(">H", buf[e + 82:e + 84])[0]
                        w = struct.unpack(">H", buf[e + 32:e + 34])[0]
                        if depth in (24, 32) and w > 0:
                            return depth
                    i = buf.find(fourcc, i + 1)
    except Exception:
        pass
    return None


def probe(path: str) -> MediaInfo:
    fp = ffprobe_path()
    if not fp:
        raise RuntimeError("ffprobe not found")
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    args = [fp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120, env=clean_env(), **no_window_kwargs())
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "ffprobe failed")
    data = json.loads(r.stdout or "{}")
    info = MediaInfo(path=path, raw=data)
    info.size_bytes = os.path.getsize(path)
    fmt = data.get("format", {})
    info.container = fmt.get("format_name", "")
    info.duration = float(fmt.get("duration") or 0)

    video = [s for s in data.get("streams", []) if s.get("codec_type") == "video"
             and s.get("disposition", {}).get("attached_pic", 0) == 0]
    audio = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]

    if not video:
        info.warnings.append("No video stream found.")
    else:
        v = video[0]
        info.width = int(v.get("width") or 0)
        info.height = int(v.get("height") or 0)
        info.fps_str = v.get("r_frame_rate", "")
        info.fps = _frac(v.get("r_frame_rate"))
        info.avg_fps = _frac(v.get("avg_frame_rate"))
        if info.fps and info.avg_fps and abs(info.fps - info.avg_fps) > 0.01:
            info.vfr_suspect = True
            info.warnings.append(
                f"Frame rate looks variable (nominal {info.fps:.3f}, average {info.avg_fps:.3f}). "
                "Consider conforming to a fixed frame rate.")
        info.vcodec = v.get("codec_name", "")
        info.vcodec_long = v.get("codec_long_name", "")
        info.profile = str(v.get("profile", ""))
        info.pix_fmt = v.get("pix_fmt", "") or ""
        bpr = v.get("bits_per_raw_sample")
        try:
            info.bit_depth = int(bpr) if bpr else 0
        except Exception:
            info.bit_depth = 0
        if not info.bit_depth:
            info.bit_depth = 10 if "10" in info.pix_fmt else (12 if "12" in info.pix_fmt else (16 if "16" in info.pix_fmt else 8))
        info.has_alpha = any(h in info.pix_fmt for h in ALPHA_PIX_FMTS_HINTS)
        # ProRes 4444 reports yuv444p10le even when alpha exists; check alpha_mode / profile
        if not info.has_alpha and info.vcodec == "prores" and "4444" in info.profile:
            tags = v.get("tags", {}) or {}
            if str(tags.get("alpha_mode", "")) == "1" or str(v.get("side_data_list", "")).find("alpha") >= 0:
                info.has_alpha = True
        if not info.has_alpha and info.vcodec in ("hap",) and str(v.get("codec_tag_string", "")).lower() in ("hap5", "hapa"):
            info.has_alpha = True
        if info.vcodec == "notchlc":
            depth = qt_sample_depth(path)
            if depth is not None:
                info.has_alpha = (depth == 32)
        info.color_primaries = v.get("color_primaries", "") or ""
        info.color_trc = v.get("color_transfer", "") or ""
        info.color_space = v.get("color_space", "") or ""
        info.color_range = v.get("color_range", "") or ""
        nbf = v.get("nb_frames")
        try:
            info.nb_frames = int(nbf) if nbf and nbf != "N/A" else 0
        except Exception:
            info.nb_frames = 0
        if not info.duration:
            info.duration = float(v.get("duration") or 0)
        if not info.nb_frames and info.duration and info.fps:
            info.nb_frames = int(round(info.duration * (info.avg_fps or info.fps)))
        if info.width % 4 or info.height % 4:
            info.warnings.append(
                f"{info.width}x{info.height} is not a multiple of 4; HAP will need padding or scaling.")
        if info.width % 2 or info.height % 2:
            info.warnings.append("Odd dimensions: 4:2:2 ProRes needs even width/height; will pad/scale.")
        if info.color_trc and info.color_trc not in ("bt709", "iec61966-2-1", "unknown", ""):
            info.warnings.append(f"Non-standard transfer function '{info.color_trc}' (HDR/log?). Output will not be tone-mapped.")

    info.audio_streams = len(audio)
    if audio:
        a = audio[0]
        info.has_audio = True
        info.acodec = a.get("codec_name", "")
        info.channels = int(a.get("channels") or 0)
        info.channel_layout = a.get("channel_layout", "") or ""
        info.sample_rate = int(a.get("sample_rate") or 0)
        try:
            info.audio_bits = int(a.get("bits_per_raw_sample") or a.get("bits_per_sample") or 0)
        except Exception:
            info.audio_bits = 0
        if len(audio) > 1:
            info.warnings.append(f"{len(audio)} audio streams; only the first is used.")
    return info
