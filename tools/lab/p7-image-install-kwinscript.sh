#!/usr/bin/env bash
# ORION OS - P7: instala el publicador de ventanas (orion-windows) DENTRO de la
# imagen de runtime, sin reconstruirla.
#
# Por que existe: `p7-kwinscript-check.sh` demostro que las 4 rutas que busca
# KWinWindowsBackend::scriptPath() estan AUSENTES en
# /var/tmp/orion-lab/runtime/orion-os-test.img. Sin el script, el shell no puede
# cargar el publicador y el WindowTracker queda vacio para siempre (sintoma:
# TASKBAR_CHIPS=2 pero TRACKER_OPENED=0). install-graphical.sh lo copia durante
# el build, pero la imagen de runtime actual no lo tiene.
#
# Monta la imagen en rw (NO ro: tras cada QEMU el fs queda "sucio" y ro falla),
# copia el script a las dos rutas reales y desmonta. Idempotente.
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
IMG=${ORION_LAB_IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
O=${ORION_ROOT_OFFSET:-537919488}
SRC="$REPO/desktop/shell/orion-shell/kwin/orion-windows"
MNT=${ORION_MNT:-/var/tmp/orion-lab/mnt-p7}

[ -f "$IMG" ] || { echo "FAIL: imagen ausente $IMG"; exit 1; }
[ -f "$SRC/metadata.json" ] && [ -f "$SRC/contents/code/main.js" ] \
    || { echo "FAIL: fuente incompleta $SRC"; exit 1; }

mkdir -p "$MNT"
if mountpoint -q "$MNT"; then
    umount "$MNT" 2>/dev/null || { echo "FAIL: no pude desmontar $MNT"; exit 1; }
fi

echo "MOUNT $IMG offset=$O -> $MNT"
mount -o rw,loop,offset="$O" "$IMG" "$MNT" \
    || { echo "FAIL: mount rw fallo (fs sucio?)"; exit 1; }

ok=0
for dest in /usr/share/kwin/scripts/orion-windows \
            /usr/share/orion/kwin/orion-windows; do
    install -d -m 0755 "$MNT$dest/contents/code" \
        && install -m 0644 "$SRC/metadata.json" "$MNT$dest/metadata.json" \
        && install -m 0644 "$SRC/contents/code/main.js" "$MNT$dest/contents/code/main.js" \
        && { echo "  INSTALADO $dest"; ok=$((ok+1)); } \
        || echo "  FAIL $dest"
done

sync
umount "$MNT" || { echo "FAIL: umount fallo; correr 'umount $MNT' a mano"; exit 1; }

if [ "$ok" -eq 2 ]; then
    echo "KWINSCRIPT_INSTALL=OK ($ok/2 rutas)"
    exit 0
else
    echo "KWINSCRIPT_INSTALL=FAIL ($ok/2 rutas)"
    exit 1
fi
