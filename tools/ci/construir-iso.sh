#!/bin/bash
# Construye la ISO de ORION OS dentro de Linux (runner de CI o ArchWSL).
#
# NO reimplementa el build: delega en `orion-profile/build.sh`, que es el unico
# camino probado. Ese script copia la base releng (isolinux/, grub/, efiboot/:
# los boot files NO estan versionados en el repo), superpone la capa ORION,
# corre preparar.sh y llama a mkarchiso.
#
# Antes esta receta hacia `cp airootfs + mkarchiso` y fallaba en 90 s con
# "Validating bios.syslinux": faltaban los boot files de releng.
#
# Contrato de salida (se lee, no se asume):
#   ISO=OK ruta=<archivo> bytes=<n>
#   ISO=FAIL motivo=<...>
# exit 0 solo si imprimio ISO=OK.
set -u

REPO="${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
BUILD="$REPO/orion-profile/build.sh"
OUT="${OUT:-$REPO/out}"

[ -f "$BUILD" ] || { echo "ISO=FAIL motivo=no_existe_$BUILD"; exit 2; }
command -v mkarchiso >/dev/null 2>&1 || { echo "ISO=FAIL motivo=falta_mkarchiso"; exit 2; }

mkdir -p "$OUT"
echo "ISO_STAGE=build_sh"
bash "$BUILD" 2>&1 | tee /tmp/build-sh.log
CODIGO=${PIPESTATUS[0]}
echo "BUILD_SH_EXIT=$CODIGO"

# build.sh imprime BUILD=OK / BUILD=FAIL y deja la ISO en out/.
grep -q '^BUILD=OK' /tmp/build-sh.log || {
    echo "ISO=FAIL motivo=build_sh rc=$CODIGO"
    grep -m1 '^BUILD=FAIL' /tmp/build-sh.log || true
    exit 1
}

ISO="$(ls -t "$OUT"/*.iso 2>/dev/null | head -1)"
[ -n "$ISO" ] || { echo "ISO=FAIL motivo=sin_iso_en_out"; exit 1; }
# --- Contenido real de la ISO ---------------------------------------------
# El build puede decir VOZ=OK sobre el perfil de trabajo y la ISO salir sin la
# voz (paso real: run 49616217378 en el guest dio CHK_FAIL=voz y vosk_import).
# Se mira DENTRO del airootfs.sfs, no se confia en el log del build.
TMP_CHK="$(mktemp -d)"
if bsdtar -xf "$ISO" -C "$TMP_CHK" 'arch/x86_64/airootfs.sfs' 2>/dev/null \
   || bsdtar -xf "$ISO" -C "$TMP_CHK" '*/airootfs.sfs' 2>/dev/null; then
    SFS="$(find "$TMP_CHK" -name 'airootfs.sfs' -print -quit)"
else
    SFS=""
fi
if [ -z "${SFS:-}" ] || [ ! -s "$SFS" ]; then
    rm -rf "$TMP_CHK"
    echo "ISO=FAIL motivo=no_se_pudo_leer_airootfs_sfs_de_la_iso"
    exit 1
fi
# `unsquashfs -ll` imprime las rutas con el prefijo `squashfs-root/`: hubo que
# sacarlo porque el chequeo daba TODO por faltante aunque los archivos estaban
# (run 49627831904: ISO_TIENE=squashfs-root/usr/share/orion/instalar/... y a la
# vez ISO_FALTA=usr/share/orion/instalar/...). Se compara normalizado.
LISTA="$(unsquashfs -ll "$SFS" 2>/dev/null | awk '{print $NF}' | sed 's|^squashfs-root/||; s|^\./||')"
rm -rf "$TMP_CHK"
VOZ_OK=si
for f in usr/share/orion/voz/python/vosk/libvosk.so usr/share/orion/voz/python/vosk/__init__.py \
         usr/share/orion/voz/modelo/am/final.mdl usr/share/orion/voz/piper/piper \
         usr/share/orion/instalar/paquetes-base.txt; do
    printf '%s\n' "$LISTA" | grep -qx "$f" || { VOZ_OK=no; echo "ISO_FALTA=$f"; }
done
printf '%s\n' "$LISTA" | grep -q 'usr/share/orion/voz/voces/.*\.onnx' \
    || { VOZ_OK=no; echo "ISO_FALTA=voz/voces/*.onnx"; }
# Se vuelca lo que SI hay con "orion" dentro del sfs: sin esto ya se
# perdio una corrida adivinando por que faltaba un archivo.
printf '%s\n' "$LISTA" | grep -E '^(usr/share/orion|etc/orion|etc/profile\.d/orion|usr/local/bin/orion)' \
    | head -200 | while read -r l; do echo "ISO_TIENE=$l"; done
if [ "$VOZ_OK" != "si" ]; then
    echo "ISO=FAIL motivo=contenido_incompleto (ver ISO_FALTA arriba)"
    exit 1
fi
# Modo real del binario de piper DENTRO del sfs: el guest exige `-x` y el run
# 49633068349 dio CHK_FAIL=voz con VOZ_FALTA=:piper (el nombre estaba, no el bit).
SFS_PIPER_MODO="$(unsquashfs -ll "$SFS" 2>/dev/null \
    | grep -E '(^|/)usr/share/orion/voz/piper/piper$' | awk '{print $1}' | head -1)"
echo "SFS_PIPER_MODO=${SFS_PIPER_MODO:-ausente}"
case "$SFS_PIPER_MODO" in
    *x*) : ;;
    *) echo "ISO=FAIL motivo=piper_sin_bit_x (el guest da CHK_FAIL=voz; fijarlo en profiledef.sh file_permissions)"
       exit 1 ;;
esac
echo "ISO_CONTENIDO=OK voz=si instalador=si version=si"

echo "ISO=OK ruta=$ISO bytes=$(stat -c %s "$ISO")"
exit 0
