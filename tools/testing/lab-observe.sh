#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: observacion del arranque grafico.
# Uso: lab-observe.sh <etiqueta> [segundos_espera]
set -uo pipefail
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
SER=$LOGS/serial-c.log
QMP=$RT/qmp.sock
HERE=$(dirname "$(readlink -f "$0")")
TAG=${1:-t}
WAIT=${2:-0}

mkdir -p "$SHOTS"
[ "$WAIT" -gt 0 ] && sleep "$WAIT"

echo "== $TAG @ $(date -Is) =="
python3 "$HERE/qemu-lab-qmp.py" --sock "$QMP" status || echo "QMP status FALLO"
if python3 "$HERE/qemu-lab-qmp.py" --sock "$QMP" screendump "$SHOTS/$TAG.png"; then
  echo "captura: $SHOTS/$TAG.png ($(stat -c %s "$SHOTS/$TAG.png" 2>/dev/null) B, $(file -b "$SHOTS/$TAG.png" 2>/dev/null))"
fi
echo "-- serial: $(wc -c <"$SER" 2>/dev/null) bytes --"
tail -c 3000 "$SER" 2>/dev/null | tr -d '\r' | grep -v '^\s*$' | tail -25
echo "-- marcadores en serie --"
for pat in 'orion-session' 'kwin_wayland' 'orion-shell' 'Wayland' 'wayland' 'Failed to start' 'error' 'ERROR' 'PAM' 'graphical.target' 'Reached target' 'seatd' 'drm'; do
  n=$(grep -c -i -- "$pat" "$SER" 2>/dev/null || true)
  [ "${n:-0}" -gt 0 ] && echo "  $pat: $n"
done
echo "== fin $TAG =="
