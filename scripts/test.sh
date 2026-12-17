#!/usr/bin/env bash
# Smoke tests for every PR: the code compiles, every module imports, the CLI starts.
# Runs on a clean Linux runner without ffmpeg, so nothing here may need ffmpeg.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== compile"
python3 -m compileall -q encoder server.py tests player 2>/dev/null || python3 -m compileall -q encoder server.py

echo "== import every encoder module"
python3 - <<'PY'
import importlib, pkgutil, encoder
for m in pkgutil.iter_modules(encoder.__path__):
    importlib.import_module(f"encoder.{m.name}")
    print("  ok", m.name)
PY

echo "== CLI starts"
python3 -m encoder.cli --help >/dev/null && echo "  ok encoder.cli --help"

if ls tests/test_*.py >/dev/null 2>&1; then
  echo "== unit tests"
  python3 -m unittest discover -s tests -v
fi
