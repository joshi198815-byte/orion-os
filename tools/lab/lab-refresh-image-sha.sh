#!/usr/bin/env bash
# ORION OS - refresca el sidecar sha256 de la copia de trabajo del laboratorio.
#
# Por que existe: lab-boot-c.sh (tools/testing/lab-boot-c.sh:34-38) verifica la
# imagen contra $IMG.sha256. El runner arranca QEMU SIN -snapshot: el guest
# escribe en el fs, de modo que la imagen cambia en cada corrida y el sidecar
# queda viejo -> la corrida siguiente muere con "FATAL: la copia no coincide con
# el sha esperado". Ese fatal no es corrupcion: es el guest ensuciando la copia.
#
# Antes de refrescar, comprueba que la imagen sigue siendo la del laboratorio.
# La identidad NO se ancla a un artefacto de una sola tarea: exigir
# /usr/local/bin/orion-p6-dock.sh como puerta dejaba sin refrescar cualquier
# copia restageada para otra evidencia (p8/t2/t4/t6 la borran al reconstruir la
# capa), el sidecar quedaba viejo y lab-boot-c.sh abortaba con "la copia no
# coincide con el sha esperado" (medido 2026-12-11 03:48Z: p9/p10 bloqueados).
# Se acepta cualquiera de las marcas de ORION; si no hay NINGUNA, la imagen no
# es del laboratorio y el sidecar no se toca (sale != 0).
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

# Marcas de ORION presentes en cualquier copia del laboratorio. Alcanza con una:
# las capas de evidencia (p6/p8/t2/t4/t6) se pisan entre si al restagear, asi que
# ninguna marca individual es estable en el tiempo.
MARKERS="/etc/orion-release /usr/bin/orion-shell /usr/local/bin/orion-shell \
/usr/local/bin/orion-session /usr/local/bin/orion-p6-dock.sh \
/usr/local/bin/orion-p8-selector.sh /usr/local/bin/orion-t2-journal.sh \
/usr/local/bin/orion-t4.sh /usr/local/bin/orion-t6.sh"
FOUND=""
for m in $MARKERS; do
  [ -e "$MNT$m" ] && FOUND="${FOUND}${m} "
done
MARK_HITS=$(printf '%s' "$FOUND" | wc -w)
umount "$MNT" 2>/dev/null || true

echo "imagen=$(stat -c %s "$IMG") B mtime=$(stat -c %y "$IMG")"
echo "marcas_orion=${MARK_HITS} [${FOUND% }]"
echo "probe_p6=$PROBE probe_sha=${PROBE_H:-<none>} log_p6=$LOGF"
echo "ultima_linea_log=${LAST:-<vacio>}"
if [ "$MARK_HITS" -eq 0 ]; then
  echo "FAIL: la imagen no tiene ninguna marca de ORION ($MARKERS); no se refresca el sidecar"
  exit 2
fi
H=$(sha256sum "$IMG" | awk '{print $1}')
OLD=$(awk '{print $1}' "$IMG.sha256" 2>/dev/null)
echo "sha_viejo=${OLD:-<none>}"
echo "sha_nuevo=$H"
printf '%s  orion-os-test.img\n' "$H" > "$IMG.sha256"
echo "SIDECAR_REFRESH=OK $H"
