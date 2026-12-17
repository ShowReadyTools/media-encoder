"""Build ffmpeg command lines from a MediaInfo + job options."""
import os
import re
from fractions import Fraction

from .presets import PRESETS, DEFAULT_OPTIONS, NLC_QUALITIES, HDR_TRCS
import copy
from .probe import MediaInfo
from .tools import ffmpeg_path, capabilities, nlc_host_path


class Plan:
    """What we are going to run, plus human-readable notes."""

    def __init__(self):
        self.args = []
        self.outputs = []        # list of output file paths
        self.video_out = None
        self.wav_out = None
        self.notes = []
        self.encoder = None
        self.filters = []
        self.fallback_args = None   # alternative command if hardware encoder fails
        self.pipeline = None        # for NotchLC: {"pre": [args...] or None, "producer": [...], "consumer": [...], "temp": [paths]}

    def to_dict(self):
        return {
            "args": self.args,
            "outputs": self.outputs,
            "video_out": self.video_out,
            "wav_out": self.wav_out,
            "notes": self.notes,
            "encoder": self.encoder,
            "filters": self.filters,
            "has_fallback": self.fallback_args is not None,
            "pipeline": self.pipeline is not None,
        }


def merge_options(opts):
    o = dict(DEFAULT_OPTIONS)
    o.update({k: v for k, v in (opts or {}).items() if v is not None or k in o})
    return o


def _parse_scale(s):
    if not s:
        return None
    m = re.match(r"^\s*(\d+)\s*[xX:]\s*(\d+)\s*$", str(s))
    if not m:
        raise ValueError(f"Bad scale '{s}', expected WxH")
    return int(m.group(1)), int(m.group(2))


def _fps_string(fps):
    if fps is None or fps == "" or fps == 0:
        return None
    s = str(fps).strip()
    table = {"23.976": "24000/1001", "23.98": "24000/1001", "29.97": "30000/1001", "59.94": "60000/1001"}
    if s in table:
        return table[s]
    if "/" in s:
        return s
    f = float(s)
    if abs(f - round(f)) < 1e-6:
        return str(int(round(f)))
    return str(Fraction(f).limit_denominator(1001))


def output_name(info: MediaInfo, preset, opts):
    base = os.path.splitext(os.path.basename(info.path))[0]
    out_dir = opts.get("output_dir") or os.path.dirname(os.path.abspath(info.path))
    name = (opts.get("name_template") or "{name}_{suffix}").format(name=base, suffix=preset["suffix"], preset=preset["label"])
    video_out = os.path.join(out_dir, f"{name}.{preset['ext']}")
    wav_out = os.path.join(out_dir, f"{name}.wav")
    return out_dir, video_out, wav_out


_SWS_MATRIX = {"bt709": "bt709", "bt2020nc": "bt2020", "bt2020c": "bt2020", "smpte170m": "smpte170m",
               "bt470bg": "bt470bg", "smpte240m": "smpte240m", "fcc": "fcc", "ycgco": None}


def _rgb_matrix_filter(info):
    """YUV->RGB conversion must use the source matrix (swscale defaults to 601/709 heuristics);
    matters for Rec.2020 / HDR sources going to RGB codecs (HAP, NotchLC)."""
    m = _SWS_MATRIX.get((info.color_space or "").lower())
    rng = "full" if (info.color_range or "").lower() in ("pc", "full", "jpeg") else ("limited" if info.color_range else None)
    if not m and not rng:
        return None
    parts = []
    if m:
        parts.append(f"in_color_matrix={m}")
    if rng:
        parts.append(f"in_range={rng}")
    return "scale=" + ":".join(parts)


def _uniquify(video_out, wav_out):
    """If outputs already exist, append _2, _3 ... to both names together."""
    if not (os.path.exists(video_out) or os.path.exists(wav_out)):
        return video_out, wav_out
    vroot, vext = os.path.splitext(video_out)
    wroot, wext = os.path.splitext(wav_out)
    n = 2
    while True:
        v, w = f"{vroot}_{n}{vext}", f"{wroot}_{n}{wext}"
        if not (os.path.exists(v) or os.path.exists(w)):
            return v, w
        n += 1


def build_plan(info: MediaInfo, opts=None) -> Plan:
    opts = merge_options(opts)
    preset = PRESETS[opts["preset"]]
    caps = capabilities()
    ff = ffmpeg_path()
    if not ff:
        raise RuntimeError("ffmpeg not found")
    plan = Plan()

    out_dir, video_out, wav_out = output_name(info, preset, opts)
    if not opts.get("overwrite"):
        video_out, wav_out = _uniquify(video_out, wav_out)
    plan.video_out = video_out

    # ---------- audio decisions ----------
    audio_mode = opts["audio_mode"]
    if audio_mode == "auto":
        audio_mode = "embed" if info.has_audio else "none"
    if not info.has_audio and audio_mode != "none":
        plan.notes.append("Source has no audio; audio option ignored.")
        audio_mode = "none"
    embed_audio = audio_mode in ("embed", "embed_and_wav")
    write_wav = audio_mode in ("strip_wav", "embed_and_wav")
    if write_wav:
        plan.wav_out = wav_out

    # ---------- alpha decisions ----------
    want_alpha = False
    if preset["family"] == "hap":
        want_alpha = preset["hap_format"] == "hap_alpha"
        if want_alpha and not info.has_alpha:
            plan.notes.append("HAP Alpha chosen but source has no alpha channel; alpha will be fully opaque.")
        if not want_alpha and info.has_alpha:
            plan.notes.append("Source has alpha but preset has none; alpha is discarded (composited over black).")
    else:
        if preset["alpha"]:
            a = opts.get("alpha", "auto")
            want_alpha = info.has_alpha if a == "auto" else (a == "on")
            if want_alpha and not info.has_alpha:
                plan.notes.append("Alpha forced on but source has none; alpha will be opaque.")
        elif info.has_alpha:
            plan.notes.append("Source has alpha; ProRes 422 cannot carry it (use 4444). Alpha discarded.")

    # ---------- filter chain ----------
    vf = []
    # HDR -> SDR tone-map (before anything else; afterwards the stream is Rec.709 limited-range YUV)
    if opts.get("tonemap") == "sdr709":
        trc = (info.color_trc or "").lower()
        if trc in HDR_TRCS:
            peak = "npl=100"
            vf.append("zscale=t=linear:" + peak)
            vf.append("format=gbrpf32le")
            vf.append("zscale=p=bt709")
            vf.append("tonemap=tonemap=hable:desat=0")
            vf.append("zscale=t=bt709:m=bt709:r=tv")
            vf.append("format=yuv444p16le")
            plan.notes.append(f"HDR ({trc}, {info.color_primaries}) tone-mapped to SDR Rec.709 (Hable).")
            info = copy.copy(info)          # downstream colour logic sees a 709 source
            info.color_trc, info.color_primaries, info.color_space, info.color_range = "bt709", "bt709", "bt709", "tv"
            info.pix_fmt = "yuv444p16le"
            info.warnings = [w for w in info.warnings if "transfer function" not in w]
        else:
            plan.notes.append("Tone-map requested but source is not HDR (no PQ/HLG transfer); ignored.")
    fps_s = _fps_string(opts.get("fps"))
    if fps_s:
        vf.append(f"fps={fps_s}")
        plan.notes.append(f"Conforming frame rate to {fps_s}.")
    elif info.vfr_suspect and info.fps:
        vf.append(f"fps={_fps_string(round(info.fps, 3))}")
        plan.notes.append(f"Variable frame rate detected; conforming to {info.fps:.3f} fps.")

    scale = _parse_scale(opts.get("scale"))
    w, h = info.width, info.height
    if scale:
        w, h = scale
        vf.append(f"scale={w}:{h}:flags=lanczos")
        plan.notes.append(f"Scaling to {w}x{h}.")

    multiple = 4 if preset["family"] == "hap" else 2
    if w % multiple or h % multiple:
        if opts["dim_fix"] == "scale":
            nw, nh = w - (w % multiple), h - (h % multiple)
            vf.append(f"scale={nw}:{nh}:flags=lanczos")
            plan.notes.append(f"{w}x{h} -> {nw}x{nh} (scaled to multiple of {multiple}).")
        else:
            nw = w + ((-w) % multiple)
            nh = h + ((-h) % multiple)
            color = "black@0" if want_alpha else "black"
            vf.append(f"pad={nw}:{nh}:0:0:color={color}")
            plan.notes.append(f"{w}x{h} -> {nw}x{nh} (padded to multiple of {multiple}, {'transparent' if want_alpha else 'black'} border).")
        w, h = nw, nh

    # ---------- video encoder ----------
    vargs = []
    if preset["family"] == "notchlc":
        return _build_notchlc_plan(info, opts, preset, plan, vf, w, h, want_alpha, embed_audio, write_wav, video_out, wav_out, ff)
    if preset["family"] == "hap":
        if not caps["hap"]:
            raise RuntimeError("This ffmpeg build has no HAP encoder.")
        chunks = int(opts.get("hap_chunks") or 0)
        if chunks <= 0:
            pixels = w * h
            chunks = 4 if pixels <= 1920 * 1080 else (8 if pixels <= 3840 * 2160 else 16)
        mf = _rgb_matrix_filter(info)
        if mf:
            vf.append(mf)
            plan.notes.append(f"YUV->RGB using source matrix ({info.color_space}{', ' + info.color_range + ' range' if info.color_range else ''}).")
        vf.append("format=rgba")
        vargs = ["-c:v", "hap", "-format", preset["hap_format"], "-chunks", str(chunks), "-compressor", "snappy"]
        plan.encoder = "hap"
        plan.notes.append(f"HAP chunks: {chunks} (parallel decode on the media server).")
    else:
        profile = preset["profile"]
        use_vt = (opts.get("hw", "auto") != "off" and caps.get("videotoolbox_works")
                  and profile <= 3 and not want_alpha)
        if profile >= 4:
            pix = "yuva444p10le" if want_alpha else "yuv444p10le"
        else:
            pix = "yuv422p10le"
        sw = ["-c:v", "prores_ks", "-profile:v", str(profile), "-vendor", "apl0", "-pix_fmt", pix]
        if want_alpha:
            sw += ["-alpha_bits", "16"]
        if use_vt:
            vargs = ["-c:v", "prores_videotoolbox", "-profile:v", str(profile)]
            plan.encoder = "prores_videotoolbox"
            plan.notes.append("Using Apple VideoToolbox hardware ProRes encoder (software fallback armed).")
        else:
            vargs = sw
            plan.encoder = "prores_ks"
        # Colour handling for YUV output:
        #  - source already YUV with tags  -> keep matrix, carry tags through
        #  - source RGB (png/exr/ffv1/qtrle/prores4444-rgb) or untagged -> convert with Rec.709 explicitly
        #    (swscale would otherwise default to Rec.601 and leave the file untagged -> colour shift on players)
        src_is_rgb = any(t in (info.pix_fmt or "") for t in ("rgb", "bgr", "gbr", "pal8"))
        known_ms = (info.color_space or "").lower() if (info.color_space or "").lower() not in ("", "unknown", "rgb", "gbr") else None
        target_ms = known_ms or "bt709"
        if src_is_rgb or not known_ms:
            sws_m = _SWS_MATRIX.get(target_ms, "bt709") or "bt709"
            vf.append(f"scale=out_color_matrix={sws_m}:out_range=tv")
            plan.notes.append(f"RGB->YUV conversion pinned to {target_ms} (limited range) and tagged.")
        prim = info.color_primaries if info.color_primaries not in ("", "unknown") else ("bt2020" if "2020" in target_ms else "bt709")
        trc = info.color_trc if info.color_trc not in ("", "unknown") else ("bt2020-10" if "2020" in target_ms else "bt709")
        vargs += ["-color_primaries", prim, "-color_trc", trc, "-colorspace", target_ms]

    plan.filters = vf

    # ---------- assemble ----------
    def assemble(video_args):
        args = [ff, "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats",
                "-progress", "pipe:1", "-y",
                "-i", info.path]
        # output 1: video (.mov)
        args += ["-map", "0:v:0"]
        if vf:
            args += ["-vf", ",".join(vf)]
        args += video_args
        if embed_audio:
            args += ["-map", "0:a:0", "-c:a", "pcm_s16le"]  # 16-bit LE -> QuickTime 'sowt' (disguise: "PCM 16bit"; 24-bit in24+enda not decoded)
        else:
            args += ["-an"]
        args += ["-map_metadata", "-1", "-movflags", "+write_colr", video_out]
        # output 2: wav
        if write_wav:
            args += ["-map", "0:a:0", "-vn", "-c:a", "pcm_s24le", "-rf64", "auto", wav_out]
        return args

    plan.args = assemble(vargs)
    if plan.encoder == "prores_videotoolbox":
        plan.fallback_args = assemble(sw)
    plan.outputs = [video_out] + ([wav_out] if write_wav else [])
    if embed_audio:
        plan.notes.append("Audio embedded as 16-bit PCM (sowt), per disguise spec.")
    if write_wav:
        plan.notes.append(f"Separate WAV: {os.path.basename(wav_out)}")
    return plan


def _build_notchlc_plan(info, opts, preset, plan, vf, w, h, want_alpha, embed_audio, write_wav, video_out, wav_out, ff):
    """NotchLC: ffmpeg decodes to 16-bit BGRA (bottom-left, as Premiere feeds the plugin) and pipes
    raw frames into nlc-host, which drives the NotchLC plugin's encoder + muxer."""
    host = nlc_host_path()
    if not host:
        raise RuntimeError("NotchLC host not built. Run notchlc/host/build.sh (macOS only).")
    quality = int(opts.get("nlc_quality") or 4)
    if quality not in NLC_QUALITIES:
        raise ValueError("NotchLC quality must be 1..5")
    plan.encoder = "notchlc (nlc-host)"
    plan.notes.append(f"NotchLC quality {quality} ({NLC_QUALITIES[quality]}), 16-bit input, {'with' if want_alpha else 'no'} alpha.")

    # frame rate for the container: use conformed fps if set, else source
    fps_s = None
    for f in vf:
        if f.startswith("fps="):
            fps_s = f[4:]
    if fps_s is None:
        fps_s = info.fps_str or "25/1"
    from fractions import Fraction
    try:
        fr = Fraction(fps_s).limit_denominator(1001)
    except Exception:
        fr = Fraction(25, 1)
    nb_frames = info.nb_frames or 0

    # producer: ffmpeg -> raw bgra64le bottom-left on stdout (+ optional WAV as a second output)
    mf = _rgb_matrix_filter(info)
    pvf = list(vf) + ([mf] if mf else []) + ["vflip", "format=bgra64le"]
    if mf:
        plan.notes.append(f"YUV->RGB using source matrix ({info.color_space}{', ' + info.color_range + ' range' if info.color_range else ''}).")
    if info.color_trc and info.color_trc not in ("bt709", "iec61966-2-1", "unknown", ""):
        plan.notes.append(f"HDR/log transfer '{info.color_trc}' passes through untagged (NotchLC carries no colour metadata); the server must be told.")
    producer = [ff, "-hide_banner", "-nostdin", "-loglevel", "error", "-i", info.path,
                "-map", "0:v:0", "-vf", ",".join(pvf), "-f", "rawvideo", "-pix_fmt", "bgra64le", "pipe:1"]
    if write_wav:
        producer += ["-map", "0:a:0", "-vn", "-c:a", "pcm_s24le", "-rf64", "auto", wav_out]

    consumer = [host, "--out", video_out, "--width", str(w), "--height", str(h),
                "--fps", f"{fr.numerator}/{fr.denominator}", "--frames", str(nb_frames),
                "--quality", str(quality), "--alpha", "1" if want_alpha else "0",
                "--layout", "bgra", "--origin", "bottom", "--bits", "16_32k", "--moov-early", "0"]

    pre = None
    temps = []
    if embed_audio:
        araw = video_out + ".audio.s16le"
        ch = info.channels or 2
        rate = info.sample_rate or 48000
        pre = [ff, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", info.path,
               "-map", "0:a:0", "-vn", "-f", "s16le", "-ac", str(ch), "-ar", str(rate), araw]
        consumer += ["--audio-raw", araw, "--audio-channels", str(ch), "--audio-rate", str(rate)]
        temps.append(araw)
        plan.notes.append("Audio embedded as 16-bit PCM (NotchLC plugin writer).")
    if write_wav:
        plan.notes.append(f"Separate WAV: {os.path.basename(wav_out)}")

    plan.filters = pvf
    plan.pipeline = {"pre": pre, "producer": producer, "consumer": consumer, "temp": temps}
    plan.args = producer + ["|"] + consumer      # informational
    plan.outputs = [video_out] + ([wav_out] if write_wav else [])
    return plan
