#!/usr/bin/env bash
# Fails if the repo tracks compiled binaries or archives. Releases are built by CI.
set -euo pipefail
cd "$(dirname "$0")/.."
bad=$(git ls-files | grep -Ei '\.(exe|dll|dylib|so|msi|dmg|pkg|zip|7z|rar|app/.*)$' || true)
# Mach-O / ELF / PE executables without an extension
while IFS= read -r f; do
  [ -f "$f" ] || continue
  magic=$(head -c 4 "$f" | od -An -tx1 | tr -d ' \n')
  case "$magic" in
    cffaedfe|cefaedfe|cafebabe|7f454c46|4d5a*) bad="$bad"$'\n'"$f";;
  esac
done < <(git ls-files)
bad=$(echo "$bad" | sed '/^$/d')
if [ -n "$bad" ]; then
  echo "These files look like binaries. Remove them; CI builds releases from source:"
  echo "$bad"
  exit 1
fi
echo "No committed binaries."
