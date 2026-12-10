#!/usr/bin/env bash
# ORION OS - punto de entrada unico de verificacion del escritorio.
#
# Delega en tools/ci/build-shell.sh, que es el MISMO camino que corre el CI:
# compila el shell de produccion (con lo que qt_add_qml_module valida los 24
# .qml) y despues compila y ejecuta los 8 binarios de tests/cpp. Antes llamaba
# solo a orion-desktop-cpp-tests.sh, que nunca tocaba desktop/shell/orion-shell:
# un .qml invalido pasaba este verify y rompia el job del CI (verde en casa,
# rojo en Actions).
#
# No vuelca cientos de lineas: deja el detalle en $LOG y resume OK/FAIL.
# Devuelve el mismo codigo que la bateria, asi sirve como verify de una linea.
#
# Uso: bash tools/testing/orion-verify.sh
#   ORION_VERIFY_LOG  archivo de log (default /tmp/orion-verify.log)
#   ORION_CI_KEEP=1   rebuild incremental (no borra el directorio de build)
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LOG=${ORION_VERIFY_LOG:-/tmp/orion-verify.log}

bash "$HERE/../ci/build-shell.sh" >"$LOG" 2>&1
code=$?

ok=$(grep -c '^CI-SHELL: OK ' "$LOG" 2>/dev/null || true)
fail=$(grep -c '^CI-SHELL: FAIL\|^CI-SHELL: FALLO' "$LOG" 2>/dev/null || true)
shell=$(grep -m1 '^CI-SHELL: shell compilado' "$LOG" 2>/dev/null || true)
res=$(grep -m1 '^RESULTADO=' "$LOG" 2>/dev/null || true)

if [ -n "$shell" ]; then
    echo "shell: OK"
else
    echo "shell: FALLO (no se compilo)"
fi
echo "${ok:-0} tests passed, ${fail:-0} failed (${res:-RESULTADO=?}, exit=$code, detalle: $LOG)"
exit "$code"
