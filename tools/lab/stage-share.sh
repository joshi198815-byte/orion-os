#!/usr/bin/env bash
# Prepara .jarvis/share/ con SOLO lo que el shell necesita para iterar.
#
# Por qué existe: compartir el repo completo por 9p cuelga al guest. Medido el
# 2026-12-13: con `-virtfs path=/mnt/c/ORION OS` el arranque llega a
# `Starting orion-share.service` y el serial deja de crecer (63842 B, sin
# "Finished"/"Stopped"): el mount queda esperando a un export de drvfs que
# incluye `build/` con GB y archivos NTFS que 9p recorre uno por uno.
#
# Solución: exportar un directorio angosto y estable con copias reales (no
# symlinks, que 9p no siempre sigue):
#   .jarvis/share/qml/       los .qml del shell
#   .jarvis/share/assets/    el fondo y las variantes
#   .jarvis/share/bin/       orion-shell compilado, si existe
#
# Uso: bash tools/lab/stage-share.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT=${ORION_SHARE_STAGE:-$REPO/.jarvis/share}
SHELL_DIR=$REPO/desktop/shell/orion-shell
ASSETS=$REPO/desktop/ORION_OS_Desktop_Visual_Final/assets
KIT=$REPO/desktop/ORION_OS_Brand_Kit/03_Sistema
BIN=${ORION_SHELL_BIN:-/tmp/orion-shell-build/build/orion-shell}

say() { printf '%s STAGE: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

rm -rf "$OUT"
mkdir -p "$OUT/qml" "$OUT/assets" "$OUT/bin"

say "== QML del shell =="
n=0
for f in "$SHELL_DIR"/*.qml; do
    [ -f "$f" ] || continue
    cp -f "$f" "$OUT/qml/"
    n=$((n + 1))
done
# El fondo del kit no vive en assets/ del monorepo: se copia junto para que el
# guest tenga exactamente lo que la imagen instala.
[ -f "$KIT/ORION_OS_Wallpaper_1920x1080.jpg" ] && \
    cp -f "$KIT/ORION_OS_Wallpaper_1920x1080.jpg" "$OUT/assets/"
for f in "$ASSETS"/*.svg "$ASSETS"/*.jpg "$ASSETS"/*.png; do
    [ -f "$f" ] && cp -f "$f" "$OUT/assets/"
done

say "   $n QML, $(ls -1 "$OUT/assets" 2>/dev/null | wc -l) assets"

if [ -x "$BIN" ]; then
    cp -f "$BIN" "$OUT/bin/orion-shell"
    chmod 0755 "$OUT/bin/orion-shell"
    say "   binario: $(stat -c %s "$OUT/bin/orion-shell") B"
else
    say "   AVISO: sin binario en $BIN (correr .jarvis/scripts/orion-shell-build.sh)"
fi

du -sh "$OUT" | sed 's/^/   total: /'
# Sanity: el export tiene que ser chico; si crece, 9p vuelve a colgarse.
SIZE_MB=$(du -sm "$OUT" | cut -f1)
if [ "$SIZE_MB" -gt 200 ]; then
    say "FALLA: el staging pesa ${SIZE_MB} MB, demasiado para 9p"
    exit 2
fi
echo "STAGE_RESULTADO=OK"
echo "SHARE_PATH=$OUT"
