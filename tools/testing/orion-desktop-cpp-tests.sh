#!/usr/bin/env bash
# ORION OS — corre los tests C++ del escritorio en WSL (o en el guest).
# Compila src/applauncher.cpp con el main() de prueba y lo ejecuta contra un
# catálogo .desktop temporal. No toca ninguna instalación.
#
# Uso: bash .jarvis/scripts/orion-desktop-cpp-tests.sh
set -uo pipefail

REPO_WIN=${ORION_REPO:-/mnt/c/ORION\ OS}
WORK=/tmp/orion-desktop-cpp-tests

echo "== sync =="
rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$REPO_WIN/tests/cpp/." "$WORK/" 2>/dev/null || {
    echo "FALLO: no se pudo copiar tests/cpp"; exit 1;
}
SHELL_DIR="$REPO_WIN/desktop/shell/orion-shell"

echo "== configure =="
cmake -S "$WORK" -B "$WORK/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DORION_SHELL_DIR="$SHELL_DIR" > /tmp/orion-cpp-cmake.log 2>&1
CFG=$?
echo "CONFIGURE_EXIT=$CFG"
if [ "$CFG" -ne 0 ]; then
    tail -20 /tmp/orion-cpp-cmake.log
    exit 1
fi

echo "== build =="
cmake --build "$WORK/build" -j"$(nproc)" > /tmp/orion-cpp-build.log 2>&1
BLD=$?
echo "BUILD_EXIT=$BLD"
if [ "$BLD" -ne 0 ]; then
    tail -25 /tmp/orion-cpp-build.log
    exit 1
fi

echo "== run =="
cd "$WORK/build"
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-applauncher
RUN=$?
echo "TEST_EXIT=$RUN"
if [ "$RUN" -ne 0 ]; then
    echo "RESULTADO=FALLO"
    exit "$RUN"
fi
echo "RESULTADO=PASS"
