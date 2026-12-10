#!/usr/bin/env bash
# ORION OS — suite de verificación con salida de UNA sola línea.
#
# Corre la suite completa (pytest + validador del repositorio), guarda la salida
# íntegra en build/logs/checks.log y emite a stdout un único veredicto compacto:
#
#   RESULT: PASS - pytest rc=0 (32 passed, 9 skipped, ...) - validate_repo rc=0 (RESUMEN 7/7 ...)
#
# Motivo: los wrappers que parsean la salida combinada (CI, agentes) truncan el
# stdout largo y pierden la línea de resumen; una línea final no se puede
# truncar parcialmente sin que el veredicto desaparezca. Los conteos se copian
# del log, nunca se inventan. Sale 0 sólo si AMBOS comandos salen 0.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO"
mkdir -p build/logs
LOG="build/logs/checks.log"
: > "$LOG"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1; then PY=$c; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "RESULT: FAIL - no hay python en PATH"
  exit 2
fi

# pytest es opcional: el CI y el validador usan unittest. Si pytest no está
# instalado (típico en un host Linux recién provisionado) se corre unittest,
# que ejecuta los mismos tests. Nunca se reporta PASS sin haber corrido nada.
if "$PY" -c 'import pytest' >/dev/null 2>&1; then
  RUNNER="pytest"
  printf '=== pytest (%s) inicio %s\n' "$PY" "$(date -Is)" >> "$LOG"
  "$PY" -m pytest --tb=short >> "$LOG" 2>&1
  rc_pytest=$?
else
  RUNNER="unittest"
  printf '=== unittest (%s, pytest no instalado) inicio %s\n' "$PY" "$(date -Is)" >> "$LOG"
  "$PY" -m unittest discover -s tests -t . -v >> "$LOG" 2>&1
  rc_pytest=$?
fi

printf '\n=== validate_repo inicio %s\n' "$(date -Is)" >> "$LOG"
"$PY" tools/testing/validate_repo.py >> "$LOG" 2>&1
rc_valid=$?

# Conteos REALES, extraídos del log (según el runner que se haya usado).
case "$RUNNER" in
  pytest)   test_line=$(grep -aE '[0-9]+ (passed|failed|error).* in [0-9.]+s' "$LOG" | tail -n 1) ;;
  *)        test_line=$(grep -aE '^Ran [0-9]+ tests? in ' "$LOG" | tail -n 1) ;;
esac
valid_line=$(grep -aE '^RESUMEN [0-9]+/[0-9]+' "$LOG" | tail -n 1)

if [ "$rc_pytest" -eq 0 ] && [ "$rc_valid" -eq 0 ]; then
  printf 'RESULT: PASS - %s rc=%s (%s) - validate_repo rc=%s (%s)\n' \
    "$RUNNER" "$rc_pytest" "${test_line:-sin resumen}" \
    "$rc_valid" "${valid_line:-sin resumen}"
  exit 0
fi

printf 'RESULT: FAIL - %s rc=%s - validate_repo rc=%s - log: %s\n' \
  "$RUNNER" "$rc_pytest" "$rc_valid" "$LOG"
grep -aE '^(FAILED|ERROR)' "$LOG" | head -n 10
exit 1
