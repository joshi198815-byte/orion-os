#!/usr/bin/env bash
# ORION OS - P7: ¿esta el script de KWin que publica las ventanas en la imagen?
#
# Si falta, KWinWindowsBackend::scriptPath() devuelve {} y startPublisher() no
# puede cargar nada: el tracker del shell queda vacio para siempre y la taskbar
# nunca pinta chips, aunque kate/konsole abran ventanas de verdad. Es
# exactamente el sintoma medido (P6MARK windows_missing + P7TRACK none).
set -uo pipefail

IMG=${ORION_LAB_IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
O=${ORION_ROOT_OFFSET:-537919488}
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

echo "IMG=$IMG"
echo "--- rutas candidatas que busca scriptPath() (en orden) ---"
# Deben coincidir EXACTAMENTE con KWinWindowsBackend::scriptPath() en
# kwinwindows.cpp: primero /usr/share/kwin/scripts (donde KWin busca scripts),
# despues la copia propia en /usr/share/orion/kwin (respaldo).
for p in /usr/share/kwin/scripts/orion-windows \
         /usr/local/share/kwin/scripts/orion-windows \
         /usr/share/orion/kwin/orion-windows \
         /usr/local/share/orion/kwin/orion-windows; do
    M=$(debugfs -R "cat $p/metadata.json" "$IMG?offset=$O" 2>/dev/null | head -3 || true)
    J=$(debugfs -R "cat $p/contents/code/main.js" "$IMG?offset=$O" 2>/dev/null | head -1 || true)
    if [ -n "$M" ]; then
        echo "  PRESENTE $p (main.js=$([ -n "$J" ] && echo SI || echo NO))"
        printf '%s\n' "$M" | sed 's/^/    /'
    else
        echo "  AUSENTE  $p"
    fi
done

echo "--- contenido del repo (fuente de verdad) ---"
ls -1 "$REPO/desktop/shell/orion-shell/kwin/orion-windows" 2>/dev/null || echo "  (falta en el repo)"

echo "--- ¿alguien copia ese script al rootfs en el build? ---"
grep -rn 'orion-windows\|kwin/orion' "$REPO/tools/build/"*.sh "$REPO/tools/graphical/"*.sh 2>/dev/null | head -10 || echo "  (nadie lo copia)"
echo "CHK_KWINSCRIPT_DONE"
