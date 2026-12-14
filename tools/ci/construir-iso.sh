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
echo "ISO=OK ruta=$ISO bytes=$(stat -c %s "$ISO")"
exit 0
