#!/usr/bin/env bash
# Builds the app into dist/. CI runs it on every PR; the release workflow runs it
# on a version tag (APP_VERSION=v1.2.0) and zips whatever ends up in dist/.
#
# Put exactly one thing in dist/ (an .app bundle, or a folder named after the app)
# so the release zip unpacks cleanly. Adapt the section for your project type.
set -euo pipefail
cd "$(dirname "$0")/.."

APP="$(python3 -c 'import json;print(json.load(open("app.json"))["name"])')"
VERSION="${APP_VERSION:-dev}"
rm -rf dist release-extra && mkdir -p dist
[ "${PACKAGE_APP:-}" = "1" ] || rm -rf build   # keep build/ffmpeg-src between local app builds

if ls *.xcodeproj >/dev/null 2>&1; then
  # --- Xcode app ----------------------------------------------------------
  SCHEME="${SCHEME:-$APP}"
  xcodebuild -scheme "$SCHEME" -configuration Release \
    -derivedDataPath build CODE_SIGN_IDENTITY="-" \
    MARKETING_VERSION="${VERSION#v}" build
  cp -R "build/Build/Products/Release/$APP.app" dist/

elif [ -f Package.swift ]; then
  # --- Swift package (command-line tool) -----------------------------------
  swift build -c release
  mkdir -p "dist/$APP"
  cp ".build/release/$(swift package describe --type json | python3 -c 'import json,sys;print([p["name"] for p in json.load(sys.stdin)["products"]][0])')" "dist/$APP/"

elif [ "${PACKAGE_APP:-}" = "1" ] && [ -f packaging/MediaEncoder.spec ]; then
  # --- Desktop app with bundled FFmpeg (macOS .app + DMG, Windows exe + installer)
  bash ./scripts/package-app.sh

else
  # --- Script app (Python, shell, HTML UI, …): ship the tracked source ------
  # Everything git tracks, minus repo plumbing. Edit EXCLUDE to taste.
  EXCLUDE='^(\.github/|scripts/|tests/|docs/|packaging/|\.gitignore$|app\.json$)'
  mkdir -p "dist/$APP"
  git ls-files | grep -Ev "$EXCLUDE" | while IFS= read -r f; do
    mkdir -p "dist/$APP/$(dirname "$f")"
    cp -p "$f" "dist/$APP/$f"
  done
fi

# Let the app know its own version (used for the update check).
if [ -d "dist/$APP.app" ]; then
  : # .app bundles carry it in Info.plist
elif [ "${PACKAGE_APP:-}" = "1" ]; then
  : # packaged app: scripts/package-app.sh bundles build/VERSION
else
  echo "$VERSION" > "dist/$APP/VERSION"
fi

# Optional: sign + notarize on release builds when the secrets are set.
if [ -n "${MACOS_CERT_P12_BASE64:-}" ] && [ "$(uname)" = "Darwin" ]; then
  bash ./scripts/sign-macos.sh
fi

echo "Built $APP $VERSION:" && ls -la dist
