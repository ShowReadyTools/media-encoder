#!/bin/bash
# Media Player: mpv (FFmpeg decoders) + info panel. Double-click, or drop files onto this launcher via Finder's "Open with".
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
unset DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH
if ! command -v mpv >/dev/null 2>&1; then
  echo "mpv not found."; if command -v brew >/dev/null 2>&1; then echo "Installing (one-time)..."; brew install mpv; else echo "Install Homebrew, then: brew install mpv"; read -n1 -s -r -p "Press any key"; exit 1; fi
fi
FILES=("$@")
if [ ${#FILES[@]} -eq 0 ]; then
  SEL=$(osascript -e 'set fs to choose file with prompt "Open media files" with multiple selections allowed
set out to ""
repeat with f in fs
set out to out & POSIX path of f & linefeed
end repeat
return out' 2>/dev/null)
  [ -z "$SEL" ] && exit 0
  IFS=$'\n' read -r -d '' -a FILES <<< "$SEL"
fi
MINOR=$(mpv --version | head -1 | sed -E 's/^mpv v?[0-9]+\.([0-9]+).*/\1/')
if [ "${MINOR:-0}" -ge 38 ]; then ALPHA="--background=tiles"; else ALPHA="--alpha=blend-tiles"; fi
exec mpv --config-dir="$(pwd)/config" --script="$(pwd)/info_panel.lua" $ALPHA --title='Media Player - ${filename}' "${FILES[@]}" 2>"$(pwd)/mpv.log"
