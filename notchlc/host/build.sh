#!/bin/bash
# Build nlc-host on macOS (Apple Silicon). Needs Xcode command line tools: xcode-select --install
set -e
cd "$(dirname "$0")"
mkdir -p build
FLAGS="-std=c++17 -O2 -arch arm64 -mmacosx-version-min=13.0 -Wall -Wno-unused-function"

echo "[1/2] driver"
clang++ $FLAGS -Iinclude -dynamiclib -undefined dynamic_lookup \
    -install_name @rpath/libnlcdriver.dylib \
    -o build/libnlcdriver.dylib src/driver.cpp

echo "[2/2] host"
clang++ $FLAGS -o build/nlc-host src/host.cpp

codesign --force -s - build/libnlcdriver.dylib build/nlc-host >/dev/null 2>&1 || true
echo "built: build/nlc-host"
echo
echo "try:  ./build/nlc-host --info"
