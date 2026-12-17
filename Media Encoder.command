#!/bin/bash
# Double-click launcher for macOS. Starts the local server and opens the UI in your browser.
cd "$(dirname "$0")"
# shell profiles that export DYLD_* break Homebrew binaries (wrong libomp/libssl); ffmpeg never needs them
unset DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH DYLD_INSERT_LIBRARIES
export PATH="/opt/homebrew/opt/ffmpeg-full/bin:/usr/local/opt/ffmpeg-full/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

has_hap() { "$1" -hide_banner -encoders 2>/dev/null | grep -q " hap "; }
FF="$(command -v ffmpeg || true)"
if [ -z "$FF" ] || ! has_hap "$FF"; then
  echo "No HAP-capable ffmpeg found (Homebrew's plain 'ffmpeg' has no libsnappy)."
  if command -v brew >/dev/null 2>&1; then
    echo "Installing ffmpeg-full with Homebrew (one-time, prebuilt)..."
    brew install ffmpeg-full
  else
    echo "Install Homebrew first (https://brew.sh), then run:  brew install ffmpeg-full"
    read -n 1 -s -r -p "Press any key to close."
    exit 1
  fi
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found. Run:  xcode-select --install   (or: brew install python)"
  read -n 1 -s -r -p "Press any key to close."
  exit 1
fi

echo "Starting Media Encoder... close this window (or press Ctrl+C) to quit."
exec python3 server.py "$@"
