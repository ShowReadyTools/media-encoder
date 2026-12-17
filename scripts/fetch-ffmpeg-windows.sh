#!/usr/bin/env bash
# Puts an LGPL ffmpeg.exe + ffprobe.exe for Windows (x64) into vendor/ffmpeg/bin.
# Source: BtbN/FFmpeg-Builds "lgpl" release builds, which include libsnappy (HAP) and
# libzimg (HDR->SDR) and leave out GPL-only parts. Runs in Git Bash on the Windows runner.
set -euo pipefail
cd "$(dirname "$0")/.."

FFMPEG_BRANCH="${FFMPEG_BRANCH:-8.1}"
NAME="ffmpeg-n${FFMPEG_BRANCH}-latest-win64-lgpl-${FFMPEG_BRANCH}"
URL="${FFMPEG_WIN_URL:-https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/${NAME}.zip}"
OUT="vendor/ffmpeg"
TMP="build/ffmpeg-win"

rm -rf "$TMP" "$OUT" && mkdir -p "$TMP" "$OUT/bin"
echo "== download $URL"
curl -fsSL --retry 3 -o "$TMP/ffmpeg.zip" "$URL"
SHA=$( (sha256sum "$TMP/ffmpeg.zip" 2>/dev/null || shasum -a 256 "$TMP/ffmpeg.zip") | cut -d' ' -f1)
echo "   sha256 $SHA"
(cd "$TMP" && (unzip -q ffmpeg.zip || 7z x -y ffmpeg.zip >/dev/null))
SRC="$(dirname "$(find "$TMP" -name ffmpeg.exe | head -1)")"
cp "$SRC/ffmpeg.exe" "$SRC/ffprobe.exe" "$OUT/bin/"
cp "$SRC/../LICENSE.txt" "$OUT/LICENSE-FFmpeg-LGPL.txt" 2>/dev/null || true
VER="$("$OUT/bin/ffmpeg.exe" -hide_banner -version | head -1)"
cat > "$OUT/README.txt" <<TXT
This folder contains FFmpeg for Windows: $VER
Prebuilt LGPL build from https://github.com/BtbN/FFmpeg-Builds (file ${NAME}.zip, sha256 $SHA).
This build is licensed under the LGPL version 3 (BtbN builds use --enable-version3); see LICENSE-FFmpeg-LGPL.txt.
Source code: https://github.com/FFmpeg/FFmpeg/tree/release/${FFMPEG_BRANCH}
Build scripts and the exact library versions: https://github.com/BtbN/FFmpeg-Builds
TXT

echo "== check"
echo "$VER"
"$OUT/bin/ffmpeg.exe" -hide_banner -encoders | grep -E " (hap|prores_ks|pcm_s16le) "
"$OUT/bin/ffmpeg.exe" -hide_banner -filters | grep -E " zscale "
"$OUT/bin/ffmpeg.exe" -hide_banner -version | grep -q -- "--enable-gpl" && { echo "GPL build, refusing"; exit 1; } || true
echo "ffmpeg ready in $OUT"
