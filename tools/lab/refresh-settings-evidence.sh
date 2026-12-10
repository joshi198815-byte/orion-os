#!/usr/bin/env bash
# ORION OS - regenera la evidencia in-guest del panel de Configuracion con el
# binario actual. La evidencia versionada (settings/in-guest) se colecto el
# 2026-12-09T22:04Z, ANTES de 6fcb2d4 (2026-12-10T08:08Z), que cambio lo que el
# panel muestra; la imagen build/out del 2026-12-10 08:28 si incluye ese commit,
# asi que esta corrida es la que vale.
#
# Hace lo que falta cuando /var/tmp/orion-lab se limpio (memoria: higiene de
# disco): re-stagea la imagen del lab y encadena sonda + captura + recoleccion.
set -uo pipefail

REPO="/mnt/c/ORION OS"
RT=/var/tmp/orion-lab/runtime
SRC="$REPO/build/out/orion-os-0.1.0-amd64.img"
IMG="$RT/orion-os-test.img"
LOG=/var/tmp/orion-lab/logs
mkdir -p "$RT" "$LOG"

say() { printf 'SETTINGS-REFRESH: %s\n' "$*"; }

say "== 1. imagen base =="
[ -f "$SRC" ] || { say "FAIL: falta $SRC"; exit 1; }
if [ ! -f "$IMG" ] || [ "$(stat -c %s "$IMG")" != "$(stat -c %s "$SRC")" ]; then
  say "copiando $(stat -c %s "$SRC") bytes a $IMG"
  rm -f "$IMG"
  cp --reflink=auto "$SRC" "$IMG" || cp "$SRC" "$IMG" || { say "FAIL: cp"; exit 1; }
fi
stat -c 'IMG=%n SZ=%s' "$IMG" || exit 1

say "== 2. sonda in-guest (inject + boot QEMU + captura + colecta) =="
SET_IMG="$IMG" bash "$REPO/tools/lab/settings-evidence.sh" 2>&1 | tee "$LOG/settings-refresh.log" | grep -a -E 'SETTINGS|VERDICT|SETTINGS_RUN|SETTINGS_COLLECT|FAIL' || true

grep -a -q 'SETTINGS_COLLECT=OK' "$LOG/settings-refresh.log" && {
  say "RESULTADO=OK"
  exit 0
}
say "RESULTADO=FAIL (ver $LOG/settings-refresh.log)"
exit 1
