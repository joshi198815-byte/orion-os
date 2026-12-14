#!/usr/bin/env bash
# Verifica si la ISO actual incluye la configuracion de render por SOFTWARE.
#
# Contexto: los archivos `/etc/environment` (llvmpipe, sin overrides que rompen
# Wayland) se agregaron al perfil DESPUES de que esta ISO se compilara (18:17).
# Si no estan dentro del squashfs, la pantalla negra de la VM se explica: KWin
# intenta OpenGL por hardware y sin GPU no pinta.
#
# Se usa `unsquashfs -l` (listar) porque WSL no puede montar squashfs.
set -uo pipefail

REPO="/mnt/c/ORION OS"
ISO=$(ls -t "$REPO/out/"*.iso 2>/dev/null | head -1)
MNT=/tmp/chk-env
SFS=/tmp/chk.sfs

[ -n "${ISO:-}" ] || { echo "ISO=ausente"; exit 1; }
echo "ISO=$(basename "$ISO")"
echo "ISO_BYTES=$(stat -c %s "$ISO")"
echo "ISO_FECHA=$(stat -c %y "$ISO" | cut -c1-16)"

mkdir -p "$MNT"
mount -o loop,ro "$ISO" "$MNT" 2>/dev/null || { echo "MONTAJE=FALLA"; exit 1; }
ORIGEN=$(find "$MNT" -maxdepth 4 -name 'airootfs.sfs' -print -quit 2>/dev/null)
if [ -z "${ORIGEN:-}" ]; then
  echo "SFS=no_encontrado"; umount "$MNT"; rmdir "$MNT"; exit 1
fi

cp -f "$ORIGEN" "$SFS"
umount "$MNT"; rmdir "$MNT" 2>/dev/null || true

unsquashfs -l "$SFS" > /tmp/sfs.txt 2>/dev/null || { echo "LISTADO=falla"; exit 1; }

fallas=0
echo "=== configuraciones de video ==="
for patron in "etc/environment" "root/.config/kwinrc" "etc/skel/.config/kwinrc"; do
  if grep -qx "squashfs-root/$patron" /tmp/sfs.txt 2>/dev/null; then
    echo "DENTRO=OK $patron"
  else
    echo "DENTRO=FALTA $patron"
    fallas=$((fallas + 1))
  fi
done

echo "=== enlace de sddm (lo que arranca el escritorio) ==="
if grep -q "multi-user.target.wants/sddm.service" /tmp/sfs.txt; then
  echo "SDDM_ENLACE=OK"
else
  echo "SDDM_ENLACE=FALTA"
  fallas=$((fallas + 1))
fi

echo "=== assets de ORION ==="
grep -q "orion/wallpapers" /tmp/sfs.txt && echo "WALLPAPERS=OK" || echo "WALLPAPERS=FALTA"
grep -q "orion/partes" /tmp/sfs.txt && echo "PARTES=OK" || echo "PARTES=FALTA"

echo "FALTAN=$fallas"
rm -f "$SFS"
if [ "$fallas" -gt 0 ]; then
  echo "VEREDICTO=REBUILD_NECESARIO"
else
  echo "VEREDICTO=ISO_COMPLETA"
fi
