#!/usr/bin/env bash
# ORION OS - P7: observador del serial del guest (sin tocar QEMU).
# Uso: p7-watch.sh [segundos_por_paso] [pasos]
# Imprime un pulso por paso y al final las marcas relevantes del serial.
set -uo pipefail

LOG=${ORION_SERIAL:-/var/tmp/orion-lab/logs/serial-p7.log}
STEP=${1:-15}
N=${2:-20}

count() { grep -ac "$1" "$LOG" 2>/dev/null | head -1 || true; }

for i in $(seq 1 "$N"); do
    M=$(count 'P6MARK')
    T=$(count 'ORION_TASKBAR')
    K=$(count 'ORION_TRACKER')
    echo "t=$((i * STEP))s p6=$M taskbar=$T tracker=$K"
    if [ "$T" -ge 1 ] && [ "$M" -ge 1 ]; then break; fi
    sleep "$STEP"
done

echo "=== marcas"
grep -aE 'P6MARK|ORION_TASKBAR|ORION_TRACKER|P7TRACK|orion-shell' "$LOG" 2>/dev/null | tail -30
