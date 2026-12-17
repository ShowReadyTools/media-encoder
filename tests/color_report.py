#!/usr/bin/env python3
"""Colour-accuracy report: compare encoded files against a lossless master.

    python3 tests/color_report.py MASTER.mov ENCODED1.mov ENCODED2.mov ... [--frame N] [--out DIR]

Decodes one frame of each file to 16-bit RGBA (YUV files converted with their tagged matrix,
untagged HD assumed Rec.709), then reports per-channel PSNR, mean / 99th-percentile / max error
(in 8-bit steps), mean and p99 CIE76 dE (sRGB->Lab), alpha error, and a banding estimate
(distinct levels along the middle row). Writes amplified difference heatmaps to --out.
"""
import argparse, json, os, shutil, subprocess, sys
import numpy as np

FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
FP = os.environ.get("FFPROBE") or shutil.which("ffprobe") or "/opt/homebrew/opt/ffmpeg-full/bin/ffprobe"
SWS = {"bt709": "bt709", "bt2020nc": "bt2020", "bt2020c": "bt2020", "smpte170m": "smpte170m", "bt470bg": "bt470bg",
       # ffmpeg's NotchLC decoder tags its YUV planes as colorspace "gbr"/RGB + full range; the codec's
       # actual matrix is Rec.601-like (verified against lossless masters: 601 -> dE 0.6, 709 -> dE 3.5)
       "gbr": "smpte170m", "rgb": "smpte170m"}


def probe(path):
    r = subprocess.run([FP, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                       capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    return v, d.get("format", {})


def decode_frame(path, frame, width, height):
    v, _ = probe(path)
    pix = v.get("pix_fmt", "")
    is_rgb = any(t in pix for t in ("rgb", "bgr", "gbr"))
    cs = (v.get("color_space") or "").lower()
    rng = (v.get("color_range") or "").lower()
    vf = [f"select=eq(n\\,{frame})"]
    if not is_rgb:
        m = SWS.get(cs, "bt709")
        r = "pc" if rng in ("pc", "full") else "tv"
        vf.append(f"scale=in_color_matrix={m}:in_range={r}")
    vf.append(f"crop={width}:{height}:0:0")
    vf.append("format=rgba64le")
    args = [FF, "-v", "error", "-nostdin", "-i", path, "-vf", ",".join(vf), "-vframes", "1",
            "-f", "rawvideo", "-pix_fmt", "rgba64le", "pipe:1"]
    r = subprocess.run(args, capture_output=True)
    if r.returncode != 0 or len(r.stdout) < width * height * 8:
        raise RuntimeError(f"decode failed for {path}: {r.stderr.decode(errors='replace')[-300:]}")
    a = np.frombuffer(r.stdout[: width * height * 8], dtype="<u2").reshape(height, width, 4).astype(np.float64)
    return a, v


def srgb_to_lab(rgb01):
    rgb01 = np.clip(np.nan_to_num(rgb01), 0.0, 1.0)
    c = np.where(rgb01 <= 0.04045, rgb01 / 12.92, ((rgb01 + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], -1)


def psnr(a, b, peak=65535.0):
    mse = np.mean((a - b) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(peak * peak / mse)


def banding_levels(img16):
    """Distinct 8-bit-equivalent levels along a row in the top band (ramps master: the gray ramp)."""
    row = img16[img16.shape[0] // 8, :, :3].mean(axis=1)
    return len(np.unique(np.round(row / 257.0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("encoded", nargs="+")
    ap.add_argument("--frame", type=int, default=-1, help="frame index (default: middle)")
    ap.add_argument("--out", default=None, help="directory for heatmaps/report (default: next to master)")
    a = ap.parse_args()

    mv, mf = probe(a.master)
    W, H = int(mv["width"]), int(mv["height"])
    nb = int(mv.get("nb_frames") or 0) or int(float(mf.get("duration") or 1) * 25)
    frame = a.frame if a.frame >= 0 else max(0, nb // 2)
    out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(a.master)), "..", "report")
    os.makedirs(out_dir, exist_ok=True)

    M, _ = decode_frame(a.master, frame, W, H)
    m_rgb = M[..., :3]
    m_lab = srgb_to_lab(m_rgb / 65535.0)
    m_band = banding_levels(M)

    rows = []
    for path in a.encoded:
        try:
            E, ev = decode_frame(path, frame, W, H)
        except Exception as e:
            rows.append((os.path.basename(path), None, str(e)))
            continue
        e_rgb = E[..., :3]
        d = np.abs(e_rgb - m_rgb) / 257.0          # 8-bit steps
        de = np.linalg.norm(srgb_to_lab(e_rgb / 65535.0) - m_lab, axis=-1)
        da = np.abs(E[..., 3] - M[..., 3]) / 257.0
        size = os.path.getsize(path)
        rows.append((os.path.basename(path), {
            "codec": f"{ev.get('codec_name')} {ev.get('profile') or ''} {ev.get('pix_fmt')}".strip(),
            "psnr": [psnr(e_rgb[..., i], m_rgb[..., i]) for i in range(3)],
            "mean": d.mean(), "p99": np.percentile(d, 99), "max": d.max(),
            "de_mean": de.mean(), "de_p99": np.percentile(de, 99), "de_max": de.max(),
            "alpha_mean": da.mean(), "alpha_max": da.max(),
            "band": banding_levels(E),
            "MB": size / 1e6,
        }, None))
        # heatmap: amplified abs error, max over channels
        try:
            from PIL import Image
            hm = np.clip(d.max(axis=-1) * 16, 0, 255).astype(np.uint8)   # 1 step of 8-bit -> 16
            Image.fromarray(hm).save(os.path.join(out_dir, f"diff_{os.path.splitext(os.path.basename(path))[0]}.png"))
        except Exception:
            pass

    lines = []
    lines.append(f"# Colour report — master `{os.path.basename(a.master)}` frame {frame} ({W}x{H}); banding levels (master): {m_band}")
    lines.append("")
    lines.append("| file | codec | PSNR R/G/B dB | mean err | p99 err | max err | ΔE mean | ΔE p99 | ΔE max | alpha mean/max | levels | MB |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, r, err in rows:
        if err:
            lines.append(f"| {name} | ERROR | {err} |  |  |  |  |  |  |  |  |  |")
            continue
        lines.append(f"| {name} | {r['codec']} | {r['psnr'][0]:.1f}/{r['psnr'][1]:.1f}/{r['psnr'][2]:.1f} | "
                     f"{r['mean']:.2f} | {r['p99']:.1f} | {r['max']:.0f} | {r['de_mean']:.2f} | {r['de_p99']:.2f} | {r['de_max']:.1f} | "
                     f"{r['alpha_mean']:.2f}/{r['alpha_max']:.0f} | {r['band']} | {r['MB']:.1f} |")
    lines.append("")
    lines.append("err = absolute error in 8-bit steps (0-255 scale). ΔE = CIE76 in sRGB Lab (≈1 = just noticeable). "
                 "levels = distinct 8-bit luma levels across a row at 1/8 height (ramps master: higher is better, 256 = perfect).")
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(out_dir, f"report_{os.path.splitext(os.path.basename(a.master))[0]}.md"), "w") as f:
        f.write(txt + "\n")
    print(f"\nheatmaps + report in {os.path.abspath(out_dir)}")


if __name__ == "__main__":
    main()
