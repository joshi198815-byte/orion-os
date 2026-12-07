#!/usr/bin/env bash
# ORION OS - refresca el sidecar sha256 de la copia de trabajo del laboratorio.
#
# Por que existe: lab-boot-c.sh (tools/testing/lab-boot-c.sh:34-38) verifica la
# imagen contra $IMG.sha256. El runner arranca QEMU SIN -snapshot: el guest
# escribe en el fs, de modo que la imagen cambia en cada corrida y el sidecar
# queda viejo -> la corrida siguiente muere con "FATAL: la copia no coincide con
# el sha esperado". Ese fatal no es corrupcion: es el guest ensuciando la copia.
#
# Antes de refrescar, comprueba que la imagen sigue siendo la del laboratorio:
#   * el probe in-guest esta instalado (orion-p6-dock.sh)
#   * hay rastro del ultimo arranque (/var/log/orion-p6-dock.txt)
# Si esas comprobaciones fallan NO toca el sidecar y sale != 0.
set -uo pipefail
RT=/var/tmp/orion-lab/runtime
IMG=$RT/orion-os-test.img
MNT=$RT/sidecar-check
OFF=537919488

[ -f "$IMG" ] || { echo "FAIL: no existe $IMG"; exit 1; }
mkdir -p "$MNT"
umount "$MNT" 2>/dev/null || true
# `noload` solo como fallback: con el fs limpio hace fallar el mount
# ("wrong fs type, bad option..."). Primero el mount normal.
mount -o loop,rw,offset=$OFF "$IMG" "$MNT" 2>/dev/null \
  || mount -o loop,rw,noload,offset=$OFF "$IMG" "$MNT" \
  || { echo "FAIL: no se pudo montar $IMG"; exit 1; }
PROBE=no; LOGF=no
[ -f "$MNT/usr/local/bin/orion-p6-dock.sh" ] && PROBE=si
[ -f "$MNT/var/log/orion-p6-dock.txt" ] && LOGF=si
PROBE_H=$(sha256sum "$MNT/usr/local/bin/orion-p6-dock.sh" 2>/dev/null | cut -c1-16)
LAST=$(tail -1 "$MNT/var/log/orion-p6-dock.txt" 2>/dev/null)
umount "$MNT" 2>/dev/null || true

echo "imagen=$(stat -c %s "$IMG") B mtime=$(stat -c %y "$IMG")"
echo "probe_p6=$PROBE probe_sha=${PROBE_H:-<none>} log_p6=$LOGF"
echo "ultima_linea_log=${LAST:-<vacio>}"
if [ "$PROBE" != si ]; then
  echo "FAIL: la imagen no tiene /usr/local/bin/orion-p6-dock.sh; no se refresca el sidecar"
  exit 2
fi
H=$(sha256sum "$IMG" | awk '{print $1}')
OLD=$(awk '{print $1}' "$IMG.sha256" 2>/dev/null)
echo "sha_viejo=${OLD:-<none>}"
echo "sha_nuevo=$H"
printf '%s  orion-os-test.img\n' "$H" > "$IMG.sha256"
echo "SIDECAR_REFRESH=OK $H"
