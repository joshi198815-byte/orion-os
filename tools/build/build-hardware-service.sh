#!/usr/bin/env bash
# ORION OS — compila el servicio orion-hardware (T7) fuera del arbol y corre sus
# tests. No toca ninguna instalacion: es la verificacion previa al empaquetado.
#
#   bash tools/build/build-hardware-service.sh          # build + tests propios
#   bash tools/build/build-hardware-service.sh --all    # + suite C++ completa
#
# Salida esperada: SERVICE_BUILD_EXIT=0 SERVICE_TESTS_EXIT=0 RESULTADO=PASS
set -uo pipefail

REPO=${ORION_REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
WORK=/tmp/orion-hardware-build
SRC="$REPO/services/hardware/orion-hardware"

echo "REPO=$REPO"
if [ ! -f "$SRC/CMakeLists.txt" ]; then
    echo "FALLO: falta $SRC/CMakeLists.txt"
    echo "RESULTADO=FALLO"
    exit 1
fi

rm -rf "$WORK"
mkdir -p "$WORK"

cmake -S "$SRC" -B "$WORK" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    > /tmp/orion-hardware-cmake.log 2>&1
CFG=$?
echo "SERVICE_CONFIGURE_EXIT=$CFG"
if [ "$CFG" -ne 0 ]; then
    sed -n '1,40p' /tmp/orion-hardware-cmake.log
    echo "RESULTADO=FALLO"
    exit 1
fi

cmake --build "$WORK" -j"$(nproc)" > /tmp/orion-hardware-build.log 2>&1
BLD=$?
echo "SERVICE_BUILD_EXIT=$BLD"
if [ "$BLD" -ne 0 ]; then
    sed -n '1,60p' /tmp/orion-hardware-build.log
    echo "RESULTADO=FALLO"
    exit 1
fi

ls -l "$WORK/orion-hardware" | sed 's/^/BIN /'

echo "== lectura real contra el sysfs de esta maquina (--print) =="
QT_QPA_PLATFORM=offscreen HOME=/tmp "$WORK/orion-hardware" --print
PRINT=$?
echo "SERVICE_PRINT_EXIT=$PRINT"

cd "$REPO"
ORION_REPO="$REPO" bash tools/testing/orion-desktop-cpp-tests.sh \
    > /tmp/orion-cpp-tests.log 2>&1
TESTS=$?
echo "SERVICE_TESTS_EXIT=$TESTS"
grep -E 'TEST_EXIT|RESULTADO|CHECKS=|FALLO' /tmp/orion-cpp-tests.log | sed 's/^/  /'

if [ "$TESTS" -ne 0 ]; then
    echo "RESULTADO=FALLO"
    exit "$TESTS"
fi
echo "RESULTADO=PASS"
