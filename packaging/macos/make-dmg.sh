#!/usr/bin/env bash
# make-dmg.sh <path/to/Media Encoder.app> <out.dmg>
# Drag-to-Applications disk image, built with macOS's own hdiutil (no extra tools).
set -euo pipefail
APP_PATH="$1"; OUT="$2"
STAGE="$(mktemp -d)/Media Encoder"
mkdir -p "$STAGE"
ditto "$APP_PATH" "$STAGE/$(basename "$APP_PATH")"
ln -s /Applications "$STAGE/Applications"
cat > "$STAGE/Read me first.txt" <<'TXT'
Media Encoder: install

1. Drag "Media Encoder" onto "Applications".
2. Open it from Applications.

The first time, macOS may say it can't verify the app (it isn't signed with a paid
Apple developer certificate yet). To open it anyway:
  - macOS 15 Sequoia and later: click "Done", then open System Settings > Privacy & Security,
    scroll down to "Media Encoder was blocked" and click "Open Anyway". Confirm with your password.
  - macOS 14 and earlier: right-click (or Control-click) the app, choose Open, then Open again.
You only need to do this once. After that it opens normally.

Everything the app needs is included, FFmpeg too, and it works offline.
Requires a Mac with Apple Silicon (M1 or later) and macOS 12 or later.
NotchLC needs an extra free plugin from Notch: see docs/NOTCHLC.md on the project page.
https://github.com/ShowReadyTools/media-encoder
TXT
mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"
hdiutil create -quiet -volname "Media Encoder" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$OUT"
echo "DMG: $OUT ($(du -h "$OUT" | cut -f1))"
