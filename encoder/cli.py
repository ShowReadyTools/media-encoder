"""Command-line batch encoder.

    python3 -m encoder.cli -p hap_q --audio strip_wav clip1.mp4 clip2.mov
"""
import argparse
import json
import sys
import threading
import time

from .presets import PRESET_ORDER, AUDIO_MODES, DIM_FIX_MODES
from .probe import probe
from .command import build_plan
from .tools import capabilities
from . import runner


def main(argv=None):
    ap = argparse.ArgumentParser(description="FFmpeg media-server encoder (HAP / ProRes)")
    ap.add_argument("files", nargs="*")
    ap.add_argument("-p", "--preset", default="hap_q", choices=PRESET_ORDER)
    ap.add_argument("--audio", default="auto", choices=list(AUDIO_MODES))
    ap.add_argument("--dim-fix", default="pad", choices=list(DIM_FIX_MODES))
    ap.add_argument("--chunks", type=int, default=0, help="HAP chunks (0=auto)")
    ap.add_argument("--fps", default=None)
    ap.add_argument("--scale", default=None, help="WxH")
    ap.add_argument("-o", "--output-dir", default=None)
    ap.add_argument("--name", default="{name}_{suffix}", help="output name template")
    ap.add_argument("--no-hw", action="store_true", help="disable VideoToolbox")
    ap.add_argument("--alpha", default="auto", choices=["auto", "on", "off"])
    ap.add_argument("--nlc-quality", type=int, default=4, help="NotchLC quality 1..5")
    ap.add_argument("--tonemap", default="off", choices=["off", "sdr709"], help="HDR PQ/HLG -> SDR Rec.709")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--probe", action="store_true", help="only print media info")
    ap.add_argument("--dry-run", action="store_true", help="print the ffmpeg command and exit")
    ap.add_argument("--caps", action="store_true", help="print ffmpeg capabilities")
    a = ap.parse_args(argv)

    if a.caps:
        print(json.dumps(capabilities(), indent=2))
        return 0
    if not a.files:
        ap.error("no input files")

    opts = {"preset": a.preset, "audio_mode": a.audio, "dim_fix": a.dim_fix, "hap_chunks": a.chunks,
            "fps": a.fps, "scale": a.scale, "output_dir": a.output_dir, "name_template": a.name,
            "hw": "off" if a.no_hw else "auto", "alpha": a.alpha, "overwrite": a.overwrite,
            "nlc_quality": a.nlc_quality, "tonemap": a.tonemap}
    rc = 0
    for f in a.files:
        try:
            info = probe(f)
        except Exception as e:
            print(f"!! {f}: {e}", file=sys.stderr)
            rc = 1
            continue
        if a.probe:
            print(json.dumps(info.to_dict(), indent=2))
            continue
        plan = build_plan(info, opts)
        print(f"== {f}")
        print(f"   {info.width}x{info.height} {info.fps:.3f}fps {info.vcodec} {info.pix_fmt}"
              f"{' +alpha' if info.has_alpha else ''} | audio: {info.acodec or 'none'} {info.channels}ch | {info.duration:.2f}s")
        for n in info.warnings + plan.notes:
            print(f"   - {n}")
        print(f"   -> {plan.video_out}" + (f"\n   -> {plan.wav_out}" if plan.wav_out else ""))
        if a.dry_run:
            print("   $ " + " ".join(_q(x) for x in plan.args))
            continue

        def on_progress(p):
            eta = p.get("eta")
            eta_s = f" eta {int(eta)//60:02d}:{int(eta)%60:02d}" if eta else ""
            sys.stdout.write(f"\r   {p.get('percent', 0):5.1f}%  frame {p.get('frame', 0)}  {p.get('fps', 0):.1f} fps  {p.get('speed', '')}{eta_s}   ")
            sys.stdout.flush()
        if plan.pipeline:
            res = runner.run_pipeline(plan.pipeline, info.duration, info.nb_frames, on_progress, threading.Event())
        else:
            res = runner.run(plan.args, info.duration, on_progress, threading.Event(), fallback_args=plan.fallback_args)
        sys.stdout.write("\n")
        if res.ok:
            print(f"   done in {res.elapsed:.1f}s" + (" (software fallback)" if res.used_fallback else ""))
        else:
            print(f"   FAILED: {res.error}")
            rc = 1
    return rc


def _q(s):
    return f"'{s}'" if " " in s else s


if __name__ == "__main__":
    sys.exit(main())
