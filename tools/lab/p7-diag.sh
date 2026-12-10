#!/usr/bin/env bash
# ORION OS - diagnostico P7: por que la taskbar no muestra chips.
# Corre DENTRO de WSL como root. Imprime bloques KEY=VAL sin depender de pipes
# del lado Windows (evita el quoting de cmd.exe).
set -uo pipefail
LOG=${1:-/var/tmp/orion-lab/logs/serial-p7.log}
SER=/var/tmp/orion-lab/logs/serial-p7.log
echo "ARG=$LOG"
echo "ARG_SIZE=$(stat -c %s "$LOG" 2>/dev/null || echo ausente)"
echo "--- tail ARG:"
tail -25 "$LOG" 2>/dev/null || echo "(vacio)"
echo "SERIAL=$SER SIZE=$(stat -c %s "$SER" 2>/dev/null || echo ausente)"
echo "--- marcas P6MARK:"
grep -a 'P6MARK' "$SER" 2>/dev/null || echo "(ninguna)"
echo "--- probe (GetAll / tracker_count / lanzando / pids):"
grep -anE 'GetAll|tracker_count|lanzando|pids:' "$SER" 2>/dev/null | tail -20 || echo "(ninguna)"
echo "QEMU=$(pgrep -fc 'qemu-system-x86_64' || echo 0)"
echo "FRAMES=$(ls -1 /var/tmp/orion-lab/shots/p7-*.ppm 2>/dev/null | wc -l)"
