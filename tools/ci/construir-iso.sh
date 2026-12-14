#!/bin/bash
# Construye la ISO de ORION OS dentro de Linux (runner de CI o ArchWSL).
#
# Contrato de salida (se lee, no se asume):
#   ISO=OK ruta=<archivo> bytes=<n>
#   ISO=FAIL motivo=<...>
# exit 0 solo si imprimio ISO=OK.
#
# Por que existe: en Windows los symlinks no se pueden versionar (git "Function
# not implemented") y mkarchiso necesita el perfil con enlaces reales. Por eso
# el perfil se copia a un directorio Linux, se corre preparar.sh y recien ahi
# se construye.
set -u

REPO="${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
SRC="$REPO/orion-profile"
WORK="${WORK:-/tmp/orion-build}"
OUT="${OUT:-$REPO/out}"

[ -d "$SRC" ] || { echo "ISO=FAIL motivo=no_existe_$SRC"; exit 2; }
[ -f "$SRC/profiledef.sh" ] || { echo "ISO=FAIL motivo=falta_profiledef"; exit 2; }
[ -f "$SRC/preparar.sh" ] || { echo "ISO=FAIL motivo=falta_preparar_sh"; exit 2; }
command -v mkarchiso >/dev/null 2>&1 || { echo "ISO=FAIL motivo=falta_mkarchiso"; exit 2; }

echo "ISO_STAGE=copiando_perfil"
rm -rf "$WORK"
mkdir -p "$WORK/profile" "$OUT"
cp -a "$SRC/." "$WORK/profile/"
chmod +x "$WORK/profile/profiledef.sh"
[ -f "$WORK/profile/usr/local/bin/orion-live-setup" ] && \
    chmod 755 "$WORK/profile/usr/local/bin/orion-live-setup"

echo "ISO_STAGE=preparar archivos=$(find "$WORK/profile" -type f | wc -l)"
bash "$SRC/preparar.sh" "$WORK/profile" || { echo "ISO=FAIL motivo=preparar_sh rc=$?"; exit 3; }

ENLACE="$WORK/profile/airootfs/etc/systemd/system/multi-user.target.wants/sddm.service"
[ -L "$ENLACE" ] || { echo "ISO=FAIL motivo=sin_enlace_sddm"; exit 5; }
echo "SDDM_ENLACE=OK destino=$(readlink "$ENLACE")"

AUTOLOGIN="$WORK/profile/airootfs/etc/systemd/system/multi-user.target.wants/orion-live-setup.service"
if [ -L "$AUTOLOGIN" ]; then
    echo "LIVE_SETUP_ENLACE=OK"
else
    echo "LIVE_SETUP_ENLACE=FALTA (el live no autologuearia a usuario normal)"
    exit 6
fi

echo "ISO_STAGE=mkarchiso"
mkarchiso -v -w "$WORK/mkwork" -o "$OUT" "$WORK/profile"
CODIGO=$?
echo "MKARCHISO_EXIT=$CODIGO"

ISO="$(ls -t "$OUT"/*.iso 2>/dev/null | head -1)"
if [ "$CODIGO" -ne 0 ] || [ -z "$ISO" ]; then
    echo "ISO=FAIL motivo=mkarchiso rc=$CODIGO"
    exit 1
fi
echo "ISO=OK ruta=$ISO bytes=$(stat -c %s "$ISO")"
exit 0
