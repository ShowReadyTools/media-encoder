#!/usr/bin/env bash
# Runs the app's tests. CI calls this on every PR; exit non-zero to fail the build.
# Replace the body with your project's test command. Examples:
#   python3 -m unittest discover -s tests
#   swift test
#   xcodebuild test -scheme "MyApp" -destination 'platform=macOS'
#   npm ci && npm test
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -d tests ] && ls tests/test_*.py >/dev/null 2>&1; then
  python3 -m unittest discover -s tests -v
elif [ -f Package.swift ]; then
  swift test
else
  echo "No tests yet. Add them, then update scripts/test.sh."
fi
