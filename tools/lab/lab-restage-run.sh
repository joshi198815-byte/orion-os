#!/usr/bin/env bash
# ORION OS - prepara una corrida T1: archiva la evidencia anterior, para QEMU,
# refresca el sidecar sha (el guest ensucia la copia en cada boot) y deja listo.
# Uso: tools/lab/lab-restage-run.sh <etiqueta-archivo>
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
P6="$REPO/docs/evidence/desktop-mvp/p6-dock"
LABEL=${1:-$(date -u '+%Y-%m-%dT%H%MZ')}
PREV="$P6/prev-run-$LABEL"
RT=/var/tmp/orion-lab/runtime
IMG=$RT/orion-os-test.img

echo "== 1. detener QEMU =="
pkill -f "qemu-system-x86_64 .*orion-os-test.img" 2>/dev/null || true
for i in $(seq 1 10); do
  pgrep -f "qemu-system-x86_64 .*orion-os-test.img" >/dev/null 2>&1 || break
  sleep 1
done
if pgrep -f "qemu-system-x86_64 .*orion-os-test.img" >/dev/null 2>&1; then
  echo "FAIL: QEMU sigue vivo; no se puede montar la imagen"; exit 1
fi
echo "   QEMU detenido"

echo "== 2. archivar evidencia vigente en $PREV =="
mkdir -p "$PREV"
for f in dock-ventanas.ppm dock-ventanas.png dock-window-activity.ppm \
         dock-window-activity.png dock-zoom-x4.png dock-frame-verdict.txt \
         dock-activity-verdict.txt t1-dock-verdict.txt png.txt serial-marks.txt; do
  [ -e "$P6/$f" ] && mv -f "$P6/$f" "$PREV/"
done
for f in "$P6"/desk-p6-*.ppm "$P6"/desk-p6-*.png; do
  [ -e "$f" ] && mv -f "$f" "$PREV/"
done
[ -d "$P6/in-guest" ] && mv -f "$P6/in-guest" "$PREV/in-guest"
echo "   archivados: $(ls -1 "$PREV" | tr '\n' ' ')"

echo "== 3. refrescar sidecar sha =="
bash "$REPO/tools/lab/lab-refresh-image-sha.sh" 2>&1 | tail -4
echo "PREP=DONE prev=$PREV"
