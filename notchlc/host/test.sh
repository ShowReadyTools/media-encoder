#!/bin/bash
# Smoke test: encode the synthetic samples to NotchLC, then decode-verify with ffmpeg and measure PSNR.
set -e
set +e
cd "$(dirname "$0")"
FF=/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg
FP=/opt/homebrew/opt/ffmpeg-full/bin/ffprobe
HOST=./build/nlc-host
S=../../samples
OUT=$S/out_nlc; mkdir -p "$OUT"

# foundation logging: only active when this config exists (also read by the Adobe plugins, harmless)
CFG="$HOME/Library/Application Support/CodecFoundation"
LOG="$(pwd)/nlc-host.log"
mkdir -p "$CFG"
cat > "$CFG/config.json" <<EOF2
{ "logging": { "path": "$LOG", "threshold": "debug", "style": "shortWithThreadName" },
  "exporter": { "initialWorkers": 1, "maxWorkers": 4 } }
EOF2
: > "$LOG"
ONLY=${1:-all}

enc() {  # enc <input> <output> <w> <h> <fps> <frames> <alpha 0|1> [extra host args]
  local in=$1 out=$2 w=$3 h=$4 fps=$5 n=$6 alpha=$7; shift 7
  echo "== $in -> $out"
  "$FF" -v error -i "$in" -f rawvideo -pix_fmt bgra64le -vf vflip - \
    | "$HOST" --out "$out" --width $w --height $h --fps $fps --frames $n --alpha $alpha --bits 16_32k "$@"
  echo "-- probe:"
  "$FP" -v error -show_entries stream=codec_name,codec_tag_string,width,height,pix_fmt,r_frame_rate,nb_frames,channels,sample_rate:format=duration,size -of compact=p=0 "$out"
  echo "-- decode check + PSNR vs source:"
  "$FF" -v error -i "$in" -i "$out" -lavfi "[0:v]format=rgba[a];[1:v]format=rgba[b];[a][b]psnr" -f null - 2>&1 | tail -1 || true
  echo
}

# 1) 1080p25 with stereo audio (audio via dispatchAudio)
[ "$ONLY" = all ] || [ "$ONLY" = 1 ] && {
"$FF" -v error -y -i $S/test_1080p25_stereo.mp4 -vn -f s16le -ac 2 -ar 48000 "$OUT/a.raw"
enc $S/test_1080p25_stereo.mp4 "$OUT/test_1080p25_NLC.mov" 1920 1080 25/1 75 0 \
    --audio-raw "$OUT/a.raw" --audio-channels 2 --audio-rate 48000
}

# 2) 1366x768 with alpha, 30p
[ "$ONLY" = all ] || [ "$ONLY" = 2 ] && enc $S/test_1366x768_alpha.mov "$OUT/test_1366x768_alpha_NLC.mov" 1366 768 30/1 90 1

# 3) UHD 50p, best quality
[ "$ONLY" = all ] || [ "$ONLY" = 3 ] && enc $S/test_uhd50_mono.mp4 "$OUT/test_uhd50_NLC_q5.mov" 3840 2160 50/1 100 0 --quality 5

ls -la "$OUT"
echo; echo "== foundation log (last 40 lines):"; tail -40 "$LOG"
