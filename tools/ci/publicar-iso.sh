#!/usr/bin/env bash
# Prepara la ISO de ORION OS para publicarla como release de GitHub.
#
# Por que existe: el CI construye la ISO y la deja en un artifact, pero
# `gh release list` estaba VACIO: nadie podia descargar ORION. Ademas un
# asset de release de GitHub no puede pasar de 2 GiB y la ISO pesa ~3.4 GB
# (medido: out/orion-os-0.2.0-x86_64.iso), asi que hay que partirla.
#
# Uso: publicar-iso.sh <iso> <version> <carpeta_salida>
#
# Deja en <carpeta_salida>:
#   orion-os-<version>-x86_64.iso.partNN   (partes de 1900 MiB, < 2 GiB)
#   SHA256SUMS                             (iso completa + cada parte)
#   Unir-ORION.bat                         (rearma la ISO en Windows)
#   Unir-ORION.sh                          (lo mismo en Linux)
#
# Contrato de salida (se lee, no se asume):
#   RELEASE_ARCHIVOS=OK version=<v> partes=<n> bytes=<n>
#   RELEASE_ARCHIVOS=FAIL motivo=<cual>
# exit 0 solo si imprimio RELEASE_ARCHIVOS=OK y todas las partes verifican.
set -uo pipefail

ISO="${1:?falta la iso}"
VERSION="${2:?falta la version}"
DEST="${3:?falta la carpeta de salida}"
PARTE_MB="${PARTE_MB:-1900}"

[ -f "$ISO" ] || { echo "RELEASE_ARCHIVOS=FAIL motivo=no_existe_iso"; exit 2; }
[ -d "$DEST" ] || mkdir -p "$DEST" || { echo "RELEASE_ARCHIVOS=FAIL motivo=no_se_pudo_crear_destino"; exit 2; }

NOMBRE="orion-os-${VERSION}-x86_64.iso"
TAM=$(stat -c %s "$ISO")
[ "$TAM" -gt 100000000 ] || { echo "RELEASE_ARCHIVOS=FAIL motivo=iso_muy_chica bytes=$TAM"; exit 3; }

# Limpia restos de una corrida anterior: partes viejas en el release confunden.
rm -f "$DEST/$NOMBRE".part* "$DEST/SHA256SUMS" "$DEST/Unir-ORION.bat" "$DEST/Unir-ORION.sh"

# Partir: -a 2 numeros, sufijo empezando en 01 para que el .bat ordene bien.
split -b "${PARTE_MB}M" -d -a 2 --numeric-suffixes=1 "$ISO" "$DEST/${NOMBRE}.part" \
    || { echo "RELEASE_ARCHIVOS=FAIL motivo=split"; exit 4; }
PARTES=$(ls "$DEST/${NOMBRE}".part* 2>/dev/null | wc -l)
[ "$PARTES" -ge 1 ] || { echo "RELEASE_ARCHIVOS=FAIL motivo=sin_partes"; exit 4; }

# Rearmar y comparar la huella: si no coincide, se corta antes de publicar.
(cd "$DEST" && cat "${NOMBRE}".part* > /tmp/orion-rearmada.iso)
H1=$(sha256sum "$ISO" | cut -d' ' -f1)
H2=$(sha256sum /tmp/orion-rearmada.iso | cut -d' ' -f1)
rm -f /tmp/orion-rearmada.iso
if [ "$H1" != "$H2" ]; then
    echo "RELEASE_ARCHIVOS=FAIL motivo=partes_no_rearman_la_iso"
    exit 5
fi

# SHA256SUMS: la ISO completa y cada parte.
(
  cd "$DEST" || exit 1
  echo "$H1  $NOMBRE"
  sha256sum "${NOMBRE}".part*
) > "$DEST/SHA256SUMS"

# Unir-ORION.bat: copy /b de todas las partes, en Windows.
{
  echo '@echo off'
  echo 'setlocal enabledelayedexpansion'
  echo 'cd /d "%~dp0"'
  printf 'copy /b'
  for p in "$DEST/${NOMBRE}".part*; do
      printf ' +"%s"' "$(basename "$p")"
  done
  printf ' "%s"\n' "$NOMBRE"
  echo 'if errorlevel 1 (echo ORION_UNIR=FAIL & exit /b 1)'
  echo 'certutil -hashfile "%s" SHA256' "$NOMBRE"
  echo 'echo ORION_UNIR=OK %s' "$NOMBRE"
  echo 'pause'
} > "$DEST/Unir-ORION.bat"

# Unir-ORION.sh: lo mismo en Linux.
{
  echo '#!/usr/bin/env bash'
  echo 'set -euo pipefail'
  echo 'cd "$(dirname "$0")"'
  printf 'cat'
  for p in "$DEST/${NOMBRE}".part*; do
      printf ' "%s"' "$(basename "$p")"
  done
  printf ' > "%s"\n' "$NOMBRE"
  echo "sha256sum -c SHA256SUMS"
  echo "echo ORION_UNIR=OK $NOMBRE"
} > "$DEST/Unir-ORION.sh"
chmod +x "$DEST/Unir-ORION.sh"

echo "RELEASE_ARCHIVOS=OK version=$VERSION partes=$PARTES bytes=$TAM sha256=$H1"
exit 0
