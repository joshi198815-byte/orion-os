#!/usr/bin/env bash
# Estado del repack de la ISO de diagnostico. Verifica cabecera CD001 real.
set -uo pipefail

ISO=/root/orion-diag.iso
LOG=/root/patch-diag.log

echo "XORRISO=$(pgrep -f xorriso >/dev/null 2>&1 && echo corriendo || echo fin)"

if [ -f "$ISO" ]; then
  echo "ISO_BYTES=$(stat -c %s "$ISO")"
  CAB=$(dd if="$ISO" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
  echo "CABECERA=[$CAB]"
else
  echo "ISO=ausente"
fi

if [ -f "$LOG" ]; then
  echo "--- log ---"
  tail -3 "$LOG" | tr -d '\0'
fi
echo "FIN=ok"
