#!/usr/bin/env bash
# Builds a small, LGPL-only, statically linked ffmpeg + ffprobe for macOS into
# vendor/ffmpeg/bin, with exactly what Media Encoder needs:
#   HAP (libsnappy, BSD), HDR->SDR (libzimg, WTFPL), VideoToolbox hardware ProRes,
#   and FFmpeg's own decoders/encoders (ProRes, PCM, H.264/HEVC decode, ...).
# No GPL parts (no x264/x265), so the bundle stays LGPL 2.1+.
#
# CI caches vendor/ffmpeg by this script's hash, so this only runs when it changes.
# --disable-autodetect keeps Homebrew libraries on the build machine from sneaking in as
# dylib dependencies; the check at the end fails the build if any do.
# Needs: Xcode command line tools, cmake, pkg-config, autoconf, automake, libtool, nasm (Intel only).
set -euo pipefail
cd "$(dirname "$0")/.."

FFMPEG_VERSION="${FFMPEG_VERSION:-n8.1.4}"
SNAPPY_VERSION="${SNAPPY_VERSION:-1.2.2}"
ZIMG_VERSION="${ZIMG_VERSION:-release-3.0.6}"
ARCH="$(uname -m)"
MIN_MACOS="${MACOSX_DEPLOYMENT_TARGET:-12.0}"
export MACOSX_DEPLOYMENT_TARGET="$MIN_MACOS"

ROOT="$PWD"
WORK="${FFMPEG_WORK:-$ROOT/build/ffmpeg-src}"
PREFIX="$WORK/prefix"
OUT="$ROOT/vendor/ffmpeg"
JOBS="$(sysctl -n hw.ncpu 2>/dev/null || echo 4)"
mkdir -p "$WORK" "$PREFIX"
export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig"

fetch() {  # fetch <git url> <tag> <dir>
  [ -d "$WORK/$3" ] || git clone -q --depth 1 --branch "$2" "$1" "$WORK/$3"
}

echo "== snappy $SNAPPY_VERSION"
fetch https://github.com/google/snappy.git "$SNAPPY_VERSION" snappy
cmake -S "$WORK/snappy" -B "$WORK/snappy/build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_OSX_ARCHITECTURES="$ARCH" -DBUILD_SHARED_LIBS=OFF \
  -DSNAPPY_BUILD_TESTS=OFF -DSNAPPY_BUILD_BENCHMARKS=OFF >/dev/null
cmake --build "$WORK/snappy/build" -j "$JOBS" >/dev/null
cmake --install "$WORK/snappy/build" >/dev/null

echo "== zimg $ZIMG_VERSION"
fetch https://github.com/sekrit-twc/zimg.git "$ZIMG_VERSION" zimg
( cd "$WORK/zimg" && git submodule update -q --init --depth 1
  ./autogen.sh >/dev/null
  ./configure -q --prefix="$PREFIX" --disable-shared --enable-static
  make -s -j "$JOBS" >/dev/null && make -s install >/dev/null )

# macOS has no libstdc++ any more: C++ deps must link libc++ instead.
if [ "$(uname)" = "Darwin" ]; then
  sed -i.bak 's/-lstdc++/-lc++/g' "$PREFIX"/lib/pkgconfig/*.pc
fi

echo "== ffmpeg $FFMPEG_VERSION"
fetch https://github.com/FFmpeg/FFmpeg.git "$FFMPEG_VERSION" ffmpeg
cd "$WORK/ffmpeg"
# FFmpeg links snappy (C++) with -lstdc++, which macOS no longer has; use libc++.
sed -i.bak 's/-lsnappy -lstdc++/-lsnappy -lc++/' configure
./configure \
  --prefix="$PREFIX" --arch="$ARCH" --cc=clang \
  --pkg-config-flags=--static \
  --extra-cflags="-I$PREFIX/include -mmacosx-version-min=$MIN_MACOS" \
  --extra-ldflags="-L$PREFIX/lib -mmacosx-version-min=$MIN_MACOS" \
  --disable-gpl --disable-nonfree \
  --disable-shared --enable-static \
  --disable-doc --disable-ffplay --disable-debug \
  --disable-autodetect \
  --enable-zlib --enable-bzlib --enable-iconv \
  --enable-libsnappy --enable-libzimg \
  --enable-videotoolbox --enable-audiotoolbox \
  --extra-libs="-liconv" \
  --extra-version=media-encoder ${FFMPEG_EXTRA_CONFIGURE:-} >/dev/null || { tail -30 ffbuild/config.log; exit 1; }
make -s -j "$JOBS" >/dev/null
cd "$ROOT"

rm -rf "$OUT" && mkdir -p "$OUT/bin"
cp "$WORK/ffmpeg/ffmpeg" "$WORK/ffmpeg/ffprobe" "$OUT/bin/"
strip "$OUT/bin/ffmpeg" "$OUT/bin/ffprobe"

# License and where the source is (LGPL: users must be able to get it)
cp "$WORK/ffmpeg/COPYING.LGPLv2.1" "$OUT/LICENSE-FFmpeg-LGPL.txt"
cp "$WORK/snappy/COPYING" "$OUT/LICENSE-snappy.txt"
cp "$WORK/zimg/COPYING" "$OUT/LICENSE-zimg.txt"
cat > "$OUT/README.txt" <<TXT
This folder contains FFmpeg ($FFMPEG_VERSION), built by Media Encoder's CI from unmodified source.
FFmpeg is licensed under the LGPL; LGPL version 2.1 or later; see LICENSE-FFmpeg-LGPL.txt.
Source:  https://github.com/FFmpeg/FFmpeg/tree/$FFMPEG_VERSION
Build script (configure flags): https://github.com/ShowReadyTools/media-encoder/blob/main/scripts/build-ffmpeg-macos.sh
Also included: snappy $SNAPPY_VERSION (BSD, https://github.com/google/snappy),
zimg $ZIMG_VERSION (WTFPL, https://github.com/sekrit-twc/zimg).
Only change: configure links snappy and zimg with libc++ instead of libstdc++ (macOS has no libstdc++).
TXT

echo "== check"
"$OUT/bin/ffmpeg" -hide_banner -version | head -1
"$OUT/bin/ffmpeg" -hide_banner -encoders | grep -E " (hap|prores_ks|prores_videotoolbox|pcm_s16le) " 
"$OUT/bin/ffmpeg" -hide_banner -filters | grep -E " zscale "
otool -L "$OUT/bin/ffmpeg" | tail -n +2 | grep -v -E "/System/Library|/usr/lib/" && { echo "unexpected dylib dependency"; exit 1; } || true
echo "ffmpeg ready in $OUT"
