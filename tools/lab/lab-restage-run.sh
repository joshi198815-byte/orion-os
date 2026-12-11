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

# La copia de trabajo tiene que salir de la imagen GRAFICA
# (build/out-graphical): build/out/orion-os-0.1.0-amd64.img se armo sin Qt6, sin
# kwin_wayland y sin orion-shell, y arranca a consola (medido 2026-12-11:
# 559 binarios, 0 libQt6, frames 1280x800 de texto a peak 47%). Con la copia
# equivocada el pipeline no mide el Dock, mide fbcon.
GRAPH_IMG=${ORION_STAGE_IMG:-$REPO/build/out-graphical/orion-os-0.1.0-amd64.img}
if [ -f "$GRAPH_IMG" ] && [ "${ORION_STAGE_IMG:-}" != "keep" ]; then
    echo "== 2b. re-stage de la copia de trabajo desde $GRAPH_IMG =="
    cp "$GRAPH_IMG" "$IMG" || { echo "FAIL: no se pudo copiar $GRAPH_IMG"; exit 1; }
    echo "   copia: $(stat -c %s "$IMG") B"
    # La copia se ensucia en cada arranque (QEMU cache=writeback sobre una
    # imagen que el guest remonta rw). Medido 2026-12-11 00:38Z: el frame del
    # fbcon mostraba "EXT4-fs error (device vda2): ext4_validate_inode_bitmap
    # ... Corrupt inode bitmap" seguido de "Remounting filesystem read-only", y
    # la sesion grafica no llegaba a arrancar (0 P6MARK en 4 min). Se repara
    # ANTES de inyectar, mientras nadie la tiene montada.
    LOOP=$(losetup -f --show -o 537919488 "$IMG" 2>/dev/null)
    if [ -n "$LOOP" ]; then
        echo "== 2c. e2fsck de la copia de trabajo ($LOOP) =="
        e2fsck -f -y "$LOOP" 2>&1 | tail -6 | sed 's/^/   /'
        losetup -d "$LOOP" 2>/dev/null || true
    fi
fi

echo "== 3. refrescar sidecar sha =="
bash "$REPO/tools/lab/lab-refresh-image-sha.sh" 2>&1 | tail -4
echo "PREP=DONE prev=$PREV"
