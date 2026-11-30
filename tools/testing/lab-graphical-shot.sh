#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: captura + estado del arranque grafico (QMP).
# Uso: lab-graphical-shot.sh <etiqueta> [segundos_espera]
set -uo pipefail
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
SER=$LOGS/serial-gui.log
QMP=$RT/qmp-gui.sock
HERE=$(dirname "$(readlink -f "$0")")
TAG=${1:-t}
WAIT=${2:-0}

mkdir -p "$SHOTS"
[ "$WAIT" -gt 0 ] && sleep "$WAIT"

echo "== $TAG @ $(date -Is) =="
echo "-- proceso --"
pgrep -af 'qemu-system-x86_64 .*orion-os-' || echo "  (ninguno)"
echo "-- QMP status --"
python3 "$HERE/qemu-lab-qmp.py" --sock "$QMP" status 2>&1 || echo "  QMP no responde"
if python3 "$HERE/qemu-lab-qmp.py" --sock "$QMP" screendump "$SHOTS/$TAG.png" 2>&1; then
  echo "-- captura --"
  echo "  $SHOTS/$TAG.png $(stat -c %s "$SHOTS/$TAG.png" 2>/dev/null) B $(file -b "$SHOTS/$TAG.png" 2>/dev/null)"
fi
echo "-- serial: $(wc -c <"$SER" 2>/dev/null || echo 0) bytes --"
echo "-- marcadores --"
for pat in 'Linux version' 'systemd[1]' 'multi-user.target' 'orion-graphical.target' 'orion-session' 'kwin_wayland' 'orion-shell' 'login:' 'Failed to start' 'Kernel panic' 'drm' 'virtio_gpu'; do
  n=$(grep -c -aF -- "$pat" "$SER" 2>/dev/null || true)
  [ "${n:-0}" -gt 0 ] && echo "  $pat: $n"
done
echo "-- ultimas 20 lineas --"
tail -c 4000 "$SER" 2>/dev/null | sed 's/\r//' | grep -v '^[[:space:]]*$' | tail -20
echo "== fin $TAG =="
