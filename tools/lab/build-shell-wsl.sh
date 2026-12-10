#!/usr/bin/env bash
# Compila ORION Shell en el huésped WSL (Qt 6.10 + WaylandClient + LayerShellQt).
set -euo pipefail
SRC="/mnt/c/ORION OS/desktop/shell/orion-shell"
BUILD="${BUILD:-/var/tmp/orion-shell-build}"
JOBS="$(nproc)"

rm -rf "$BUILD"
mkdir -p "$BUILD"
cd "$BUILD"

cmake -S "$SRC" -B "$BUILD" -G Ninja \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DCMAKE_INSTALL_PREFIX=/usr/local 2>&1 | tail -25

ninja -C "$BUILD" -j "$JOBS" 2>&1 | tail -40

echo "== artefactos =="
ls -la "$BUILD"/orion-shell 2>/dev/null || true
