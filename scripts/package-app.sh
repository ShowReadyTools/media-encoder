#!/usr/bin/env bash
# Builds the desktop app for this OS, with FFmpeg bundled:
#   macOS   -> dist/Media Encoder.app      + release-extra/Media-Encoder-<ver>-macos-arm64.dmg
#   Windows -> dist/Media Encoder/ (portable) + release-extra/Media-Encoder-<ver>-windows-x64-Setup.exe
# Called by scripts/build.sh when PACKAGE_APP=1 (the release and package workflows set it).
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${APP_VERSION:-dev}"
NUMVER="${VERSION#v}"; [[ "$NUMVER" =~ ^[0-9] ]] || NUMVER="0.0.0"
case "$(uname -s)" in
  Darwin) OS=macos;;
  MINGW*|MSYS*|CYGWIN*) OS=windows;;
  *) echo "Desktop packaging runs on macOS or Windows; on Linux use plain build.sh."; exit 1;;
esac
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null || PY=python

echo "== ffmpeg"
if [ ! -x "vendor/ffmpeg/bin/ffmpeg" ] && [ ! -f "vendor/ffmpeg/bin/ffmpeg.exe" ]; then
  if [ "$OS" = macos ]; then bash scripts/build-ffmpeg-macos.sh; else bash scripts/fetch-ffmpeg-windows.sh; fi
fi

if [ "$OS" = macos ]; then
  echo "== NotchLC helper (our code; Notch's plugin is NOT bundled, users install it)"
  bash notchlc/host/build.sh
fi

echo "== python build tools"
"$PY" -m venv build/venv
if [ "$OS" = windows ]; then VPY=build/venv/Scripts/python.exe; else VPY=build/venv/bin/python; fi
"$VPY" -m pip install -q --upgrade pip
"$VPY" -m pip install -q -r packaging/requirements.txt

echo "== icon + version"
mkdir -p build
echo "$VERSION" > build/VERSION
"$VPY" packaging/make_icon.py build/icon.png
"$VPY" -c "from PIL import Image; Image.open('build/icon.png').save('build/icon.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"

echo "== pyinstaller"
"$VPY" -m PyInstaller packaging/MediaEncoder.spec --noconfirm --clean \
  --distpath dist --workpath build/pyinstaller

if [ "$OS" = macos ]; then
  rm -rf "dist/Media Encoder"          # keep only the .app in dist/
  BIN="dist/Media Encoder.app/Contents/MacOS/Media Encoder"
else
  BIN="dist/Media Encoder/Media Encoder.exe"
fi

echo "== selftest of the built app"
SELFTEST_OUT="$PWD/build/selftest.json" "$BIN" --selftest || { cat build/selftest.json 2>/dev/null; exit 1; }
cat build/selftest.json

echo "== installer"
mkdir -p release-extra
if [ "$OS" = macos ]; then
  bash packaging/macos/make-dmg.sh "dist/Media Encoder.app" \
    "release-extra/Media-Encoder-${VERSION}-macos-$(uname -m).dmg"
else
  ISCC="$(command -v iscc || true)"
  for p in "/c/Program Files (x86)/Inno Setup 6/ISCC.exe" "/c/Program Files/Inno Setup 6/ISCC.exe"; do
    [ -z "$ISCC" ] && [ -f "$p" ] && ISCC="$p"
  done
  if [ -z "$ISCC" ]; then choco install innosetup -y --no-progress >/dev/null; ISCC="/c/Program Files (x86)/Inno Setup 6/ISCC.exe"; fi
  "$ISCC" //Q "//DAppVersion=$NUMVER" "//DSourceDir=$(cygpath -w "$PWD/dist/Media Encoder")" \
    "//DOutDir=$(cygpath -w "$PWD/release-extra")" "//DOutName=Media-Encoder-${VERSION}-windows-x64-Setup" \
    "//DIconFile=$(cygpath -w "$PWD/build/icon.ico")" packaging/windows/MediaEncoder.iss
fi
ls -la dist release-extra
