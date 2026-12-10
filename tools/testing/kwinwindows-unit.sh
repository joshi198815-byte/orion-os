#!/usr/bin/env bash
# ORION OS - compila y corre tests/cpp/test_kwinwindows_dbus.cpp SIN cmake.
#
# Por que existe: el runner oficial (tools/testing/orion-desktop-cpp-tests.sh)
# hace un cmake completo de todo el shell para correr un solo binario de prueba,
# y en el host eso excede cualquier presupuesto de shell. Este script compila
# solo los 3 .cpp + 2 moc que ese test necesita y lo ejecuta bajo un bus de
# sesion, que es lo unico que la prueba pide (QDBusConnection::sessionBus()).
#
# Uso: bash tools/testing/kwinwindows-unit.sh [--keep]
#   Imprime PASO=<n> FALLO=<n> RESULTADO=PASS|FAIL y sale con el rc del test.
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
SHELL_DIR=$REPO/desktop/shell/orion-shell
SRC=$SHELL_DIR/src
TEST=$REPO/tests/cpp/test_kwinwindows_dbus.cpp
W=${ORION_KWTEST_DIR:-/var/tmp/orion-kwtest}
Q=${ORION_QT_INC:-/usr/include/x86_64-linux-gnu/qt6}
MOC=${ORION_MOC:-/usr/lib/qt6/libexec/moc}
BIN=$W/test-kwinwindows-dbus

[ -f "$TEST" ] || { echo "FAIL: falta $TEST"; exit 2; }
[ -x "$MOC" ] || MOC=$(command -v moc6 || true)
[ -x "$MOC" ] || { echo "FAIL: no encontre moc de Qt6"; exit 2; }

mkdir -p "$W" || exit 2
INC=(-I "$SRC" -I "$REPO/tests/cpp" -I "$W"
     -I "$Q" -I "$Q/QtCore" -I "$Q/QtDBus" -I "$Q/QtGui" -I "$Q/QtQml" -I "$Q/QtQmlIntegration")

# Los moc de las clases QObject del sujeto y el del propio test (lo incluye como
# "test_kwinwindows_dbus.moc" desde su directorio de salida).
"$MOC" -I "$SRC" "$SRC/kwinwindows.h" -o "$W/moc_kwinwindows.cpp" || { echo "FAIL: moc kwinwindows"; exit 2; }
"$MOC" -I "$SRC" "$SRC/windowtracker.h" -o "$W/moc_windowtracker.cpp" || { echo "FAIL: moc windowtracker"; exit 2; }
"$MOC" -I "$SRC" -I "$REPO/tests/cpp" -o "$W/test_kwinwindows_dbus.moc" "$TEST" || { echo "FAIL: moc test"; exit 2; }

echo "== compilando =="
if ! g++ -std=c++17 -fPIC -O0 "${INC[@]}" \
        "$TEST" "$SRC/kwinwindows.cpp" "$SRC/windowtracker.cpp" \
        "$W/moc_kwinwindows.cpp" "$W/moc_windowtracker.cpp" \
        -o "$BIN" -lQt6Core -lQt6DBus -lQt6Gui -lQt6Qml >"$W/build.log" 2>&1; then
    echo "BUILD=FAIL"; head -20 "$W/build.log"; exit 2
fi
echo "BUILD=OK"

echo "== ejecutando =="
LOG=$W/run.log
( cd "$W" && QT_QPA_PLATFORM=offscreen HOME="$W" \
    dbus-run-session -- "./$(basename "$BIN")" >"$LOG" 2>&1 )
RC=$?

PASS=$(grep -ac 'PASS' "$LOG" 2>/dev/null || echo 0)
FALLO=$(grep -ac 'FAIL ' "$LOG" 2>/dev/null || echo 0)
echo "PASO=$PASS FALLO=$FALLO"
grep -a 'FAIL ' "$LOG" 2>/dev/null | cut -c1-140
tail -n 2 "$LOG" 2>/dev/null

if [ "$RC" -eq 0 ]; then
    echo "RESULTADO=PASS"; exit 0
fi
echo "RESULTADO=FAIL (rc=$RC) log=$LOG"
exit 1
