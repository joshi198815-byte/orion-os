#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: captura periodica del framebuffer por QMP.
# Uso: lab-shot.sh <etiqueta> [segundos_espera]
set -uo pipefail
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
SER=$LOGS/serial.log
QMP=$RT/qmp.sock
TAG=${1:-t}
WAIT=${2:-0}
mkdir -p "$SHOTS"

[ "$WAIT" -gt 0 ] && sleep "$WAIT"

echo "== captura $TAG $(date -Is) =="
python3 tools/testing/qemu-lab-qmp.py --sock "$QMP" status || echo "QMP status FALLO"
rm -f "$SHOTS/$TAG.png"
python3 tools/testing/qemu-lab-qmp.py --sock "$QMP" screendump "$SHOTS/$TAG.png" \
  || echo "screendump FALLO"
if [ -f "$SHOTS/$TAG.png" ]; then
  if command -v file >/dev/null && file -b "$SHOTS/$TAG.png" | grep -qi png; then
    ls -l "$SHOTS/$TAG.png"
  else
    echo "AVISO: el screendump no es PNG segun file(1)"
    ls -l "$SHOTS/$TAG.png"
  fi
fi
echo "-- ultimas lineas de consola serie --"
tail -n 15 "$SER" 2>/dev/null | tr -d '\r'
echo "== fin captura $TAG =="
