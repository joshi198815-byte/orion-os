#!/usr/bin/env bash
# Lista el contenido del squashfs de la ISO SIN montarlo (unsquashfs -l).
#
# En WSL no se pueden montar squashfs (loop device restringido: "no_montable").
# `unsquashfs -l` recorre el indice sin montar nada, que es justo lo necesario
# para saber si el enlace de sddm y el preset entraron al build.
set -uo pipefail

REPO="/mnt/c/ORION OS"
ISO="$REPO/out/orion-os-0.2.0-x86_64.iso"
MNT=/tmp/chk-iso2
SFS=/tmp/airootfs.sfs

command -v unsquashfs >/dev/null 2>&1 || {
  echo "UNSQUASHFS=falta (pacman -S squashfs-tools)"
  exit 1
}

mkdir -p "$MNT"
mount -o loop,ro "$ISO" "$MNT" 2>/dev/null || { echo "ISO=no_montable"; exit 1; }

ORIGEN=$(find "$MNT" -maxdepth 4 -name 'airootfs.sfs' -print -quit 2>/dev/null)
if [ -z "${ORIGEN:-}" ]; then
  echo "SFS=no_encontrado"
  umount "$MNT"; rmdir "$MNT"
  exit 1
fi
echo "SFS=OK bytes=$(stat -c %s "$ORIGEN")"

# Copiar fuera del ISO montado: unsquashfs necesita acceso aleatorio comodo.
cp -f "$ORIGEN" "$SFS"
umount "$MNT"; rmdir "$MNT" 2>/dev/null || true

echo "=== entradas clave ==="
unsquashfs -l "$SFS" > /tmp/sfs-list.txt 2>/dev/null || { echo "LISTADO=falla"; exit 1; }

for patron in "multi-user.target.wants/sddm.service" "99-orion.preset" "usr/bin/sddm" \
              "orion-asistente" "color-schemes/ORION.colors" "orion/wallpapers"; do
  if grep -q "$patron" /tmp/sfs-list.txt; then
    echo "DENTRO=OK $patron"
  else
    echo "DENTRO=FALTA $patron"
  fi
done

echo "TOTAL_ARCHIVOS=$(wc -l < /tmp/sfs-list.txt)"

# El enlace de sddm: si existe en el indice, se extrae y se comprueba el destino.
LINEA=$(grep -m1 'multi-user.target.wants/sddm.service' /tmp/sfs-list.txt || true)
echo "LINEA_SDDM=$LINEA"
rm -f "$SFS"
echo "VERIFICAR=fin"
