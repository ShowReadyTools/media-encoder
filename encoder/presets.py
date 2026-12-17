"""Output presets. Each preset maps to an ffmpeg video encoder configuration."""

PRESETS = {
    # ---- HAP family (Vidvox) ----
    "hap": {
        "label": "HAP",
        "group": "HAP",
        "family": "hap",
        "hap_format": "hap",
        "alpha": False,
        "ext": "mov",
        "suffix": "HAP",
        "desc": "DXT1. Smallest, fastest. No alpha.",
    },
    "hap_alpha": {
        "label": "HAP Alpha",
        "group": "HAP",
        "family": "hap",
        "hap_format": "hap_alpha",
        "alpha": True,
        "ext": "mov",
        "suffix": "HAPA",
        "desc": "DXT5. HAP with alpha channel.",
    },
    "hap_q": {
        "label": "HAP Q",
        "group": "HAP",
        "family": "hap",
        "hap_format": "hap_q",
        "alpha": False,
        "ext": "mov",
        "suffix": "HAPQ",
        "desc": "DXT5-YCoCg. Best HAP quality, ~2x size of HAP. No alpha.",
    },
    # ---- NotchLC (via the free Adobe plugin's encoder, driven by notchlc/host/nlc-host) ----
    "notchlc": {
        "label": "NotchLC",
        "group": "NotchLC",
        "family": "notchlc",
        "alpha": True,
        "ext": "mov",
        "suffix": "NLC",
        "desc": "10-bit GPU codec. Quality 1-5 (Good..Best). Alpha auto.",
    },
    # ---- ProRes family (Apple) ----
    "prores_proxy": {"label": "ProRes 422 Proxy", "group": "ProRes", "family": "prores", "profile": 0,
                     "alpha": False, "ext": "mov", "suffix": "PRX", "desc": "Lowest bitrate 422."},
    "prores_lt": {"label": "ProRes 422 LT", "group": "ProRes", "family": "prores", "profile": 1,
                  "alpha": False, "ext": "mov", "suffix": "LT", "desc": "Light 422."},
    "prores_422": {"label": "ProRes 422", "group": "ProRes", "family": "prores", "profile": 2,
                   "alpha": False, "ext": "mov", "suffix": "422", "desc": "Standard 422."},
    "prores_hq": {"label": "ProRes 422 HQ", "group": "ProRes", "family": "prores", "profile": 3,
                  "alpha": False, "ext": "mov", "suffix": "422HQ", "desc": "High quality 422."},
    "prores_4444": {"label": "ProRes 4444", "group": "ProRes", "family": "prores", "profile": 4,
                    "alpha": True, "ext": "mov", "suffix": "4444", "desc": "4:4:4 with optional alpha."},
    "prores_4444xq": {"label": "ProRes 4444 XQ", "group": "ProRes", "family": "prores", "profile": 5,
                      "alpha": True, "ext": "mov", "suffix": "4444XQ", "desc": "Highest quality, very large."},
}

PRESET_ORDER = ["hap", "hap_alpha", "hap_q", "notchlc",
                "prores_proxy", "prores_lt", "prores_422", "prores_hq", "prores_4444", "prores_4444xq"]

AUDIO_MODES = {
    "auto": "Embed audio if the source has it",
    "embed": "Embed audio in the .mov (16-bit PCM)",
    "strip_wav": "No audio in .mov, write separate .wav",
    "embed_and_wav": "Embed audio AND write separate .wav",
    "none": "Drop audio entirely",
}

DIM_FIX_MODES = {
    "pad": "Pad to a multiple of 4 (keeps every source pixel, adds up to 3px border)",
    "scale": "Scale down to a multiple of 4 (loses up to 3px, no border)",
}

DEFAULT_OPTIONS = {
    "preset": "hap_q",
    "audio_mode": "auto",
    "dim_fix": "pad",
    "hap_chunks": 0,          # 0 = auto
    "fps": None,              # e.g. 25, 29.97, 30, 50, 59.94, 60 — None keeps source
    "scale": None,            # "WxH" or None
    "output_dir": None,       # None = next to source
    "name_template": "{name}_{suffix}",
    "hw": "auto",             # auto | off  (VideoToolbox for ProRes 422 family)
    "overwrite": False,
    "alpha": "auto",          # auto | on | off  (ProRes 4444 / NotchLC; HAP decided by preset)
    "nlc_quality": 4,         # NotchLC: 1 Good, 2 Very Good, 3 Excellent, 4 Optimal, 5 Best
    "tonemap": "off",         # off | sdr709  (HDR PQ/HLG + Rec.2020 -> SDR Rec.709, Hable curve)
}

TONEMAP_MODES = {"off": "Off (pass HDR values through)", "sdr709": "HDR \u2192 SDR Rec.709 (Hable tone-map)"}
HDR_TRCS = ("smpte2084", "arib-std-b67")

NLC_QUALITIES = {1: "Good", 2: "Very Good", 3: "Excellent", 4: "Optimal", 5: "Best"}


def list_presets():
    return [dict(id=k, **PRESETS[k]) for k in PRESET_ORDER]
