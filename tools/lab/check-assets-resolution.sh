#!/usr/bin/env bash
# ORION OS - comprueba que AssetPaths resuelve el fondo con los assets
# INSTALADOS (rootfs), sin arrancar QEMU.
#
# Por que: el escritorio se veia negro con los wallpapers presentes en
# /usr/share/orion/assets/wallpapers. Adivinar entre "ruta mal", "Image sin
# source" o "compositor" cuesta ~8 min por corrida. El shell ya imprime
# `assets source=... wallpaper=... resolved=0/1` al arrancar: con
# ORION_ASSET_ROOT apuntando al rootfs, una corrida offscreen da el dato en 2 s.
#
# Uso: bash tools/lab/check-assets-resolution.sh [ROOTFS]
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ROOTFS=${1:-/var/tmp/orion-lab/rootfs}
ASSETS="$ROOTFS/usr/share/orion/assets"
BIN=${ORION_SHELL_BIN:-/tmp/orion-shell-build/build/orion-shell}
FAIL=0

echo "ASSETS=$ASSETS"
[ -d "$ASSETS/wallpapers" ] || { echo "FALLA sin $ASSETS/wallpapers"; exit 2; }
ls -1 "$ASSETS/wallpapers" | sed 's/^/  /'
[ -x "$BIN" ] || { echo "FALLA sin binario $BIN"; exit 2; }

# El default del shell tiene que ser la imagen del kit, no el SVG plano.
DEFAULT=$(grep -o 'm_wallpaper = QStringLiteral("[^"]*")' "$REPO/desktop/shell/orion-shell/src/settingsservice.h" | sed 's/.*("//; s/")//')
echo "DEFAULT_WALLPAPER=$DEFAULT"
[ -f "$ASSETS/wallpapers/$DEFAULT.jpg" ] || [ -f "$ASSETS/wallpapers/$DEFAULT.svg" ] \
    || { echo "FALLA el default $DEFAULT no esta instalado"; FAIL=1; }

# El binario, con el rootfs como raiz de assets, tiene que decir resolved=1 y
# nombrar un archivo que exista.
OUT=$(cd "$REPO" && QT_QPA_PLATFORM=offscreen ORION_ASSET_ROOT="$ASSETS" \
    timeout 25 "$BIN" 2>&1 | grep -a 'assets source=' | head -1)
echo "SHELL_DIAG=${OUT:-<sin linea assets>}"
case "$OUT" in
    *resolved=1*) : ;;
    *) echo "FALLA el shell no resolvio los assets"; FAIL=1 ;;
esac
WALL=$(printf '%s\n' "$OUT" | sed -n 's/.*wallpaper=\([^ ]*\) resolved=.*/\1/p')
echo "WALLPAPER_RESUELTO=${WALL:-<vacio>}"
[ -n "$WALL" ] && [ -f "$WALL" ] || { echo "FALLA wallpaper resuelto no existe"; FAIL=1; }

[ "$FAIL" -eq 0 ] && echo "RESULTADO=OK"
exit "$FAIL"
