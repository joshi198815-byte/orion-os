#!/usr/bin/env bash
# ORION OS — punto de entrada unico de verificacion del escritorio.
# Corre la bateria C++ completa (6 binarios) sin volcar cientos de lineas: deja
# el detalle en /tmp/orion-verify.log y resume EXIT + PASS/FAIL. Devuelve el
# mismo codigo que la bateria, asi sirve como verify de una sola linea.
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LOG=${ORION_VERIFY_LOG:-/tmp/orion-verify.log}

bash "$HERE/orion-desktop-cpp-tests.sh" >"$LOG" 2>&1
code=$?

pass=$(grep -c ' PASS$' "$LOG" 2>/dev/null || true)
fail=$(grep -c ' FAIL$' "$LOG" 2>/dev/null || true)
build=$(grep -m1 '^BUILD_EXIT=' "$LOG" 2>/dev/null || true)

echo "${pass:-0} tests passed, ${fail:-0} failed (${build:-BUILD_EXIT=?}, exit=$code, detalle: $LOG)"
exit "$code"
