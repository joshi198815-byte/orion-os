#!/usr/bin/env bash
# Estado del arranque final: captura + marcadores del serial, en una pasada.
#
# Rapido a proposito: sin `du`, con timeout acotado en la captura. Devuelve
# COLORES, que es la evidencia de si el escritorio PINTO o sigue en negro.
set -uo pipefail

QMP=/tmp/orion-final-qmp.sock
CAP="/mnt/c/ORION OS/.jarvis/escritorio-real.png"
SERIAL=/root/orion-final-serial.log

echo "QEMU=$(pgrep -f qemu-system-x86_64 >/dev/null 2>&1 && echo VIVO || echo MUERTO)"

if [ -S "$QMP" ]; then
  timeout 40 python3 "/mnt/c/ORION OS/.jarvis/scripts/capturar-qmp.py" \
    --socket "$QMP" --salida "$CAP" 2>&1 | tail -1
  if [ -f "$CAP" ]; then
    echo "COLORES=$(convert "$CAP" -format %k info: 2>/dev/null || echo 0)"
    echo "BYTES=$(stat -c %s "$CAP")"
  fi
else
  echo "CAPTURA=sin_qmp"
fi

if [ -f "$SERIAL" ]; then
  tr -d '\0' < "$SERIAL" | sed 's/\x1b\[[0-9;]*[a-zA-Z]//g' > /tmp/fs.txt
  echo "LINEAS_SERIAL=$(wc -l < /tmp/fs.txt)"
  for m in sddm Xorg kwin_wayland Graphics plasmashell Failed; do
    echo "  ${m}=$(grep -ac "$m" /tmp/fs.txt 2>/dev/null || echo 0)"
  done
  echo "--- ultimas 3 ---"
  grep -vE '^\s*$' /tmp/fs.txt | tail -3 | cut -c1-110
else
  echo "SERIAL=ausente"
fi
echo "FIN=ok"
