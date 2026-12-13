#!/usr/bin/env bash
# Instala lo que necesitan los dos previews y reporta que hay disponible.
#
# - python-pillow: el render compuesto (garantizado, sin Plasma).
# - plasma-workspace: provee `startplasma-x11`; sin el paquete, plasmashell
#   arranca solo y no pinta nada (medido: PNG de un solo color).
set -uo pipefail

LOG=/tmp/orion-preview-deps.log
: > "$LOG"

echo "=== antes ==="
for b in startplasma-x11 plasmashell; do
  command -v "$b" >/dev/null 2>&1 && echo "BIN_${b}=OK" || echo "BIN_${b}=FALTA"
done
python3 -c 'import PIL; print("PIL=" + PIL.__version__)' 2>/dev/null || echo "PIL=falta"

FALTAN=()
python3 -c 'import PIL' 2>/dev/null || FALTAN+=(python-pillow)
command -v startplasma-x11 >/dev/null 2>&1 || FALTAN+=(plasma-workspace)

if [ "${#FALTAN[@]}" -gt 0 ]; then
  echo "INSTALANDO=${FALTAN[*]}"
  if ! pacman -S --noconfirm --needed "${FALTAN[@]}" >>"$LOG" 2>&1; then
    echo "DEPS=FAIL"
    tail -20 "$LOG"
    exit 1
  fi
fi

echo "=== despues ==="
ok=0
python3 -c 'import PIL; print("PIL=" + PIL.__version__)' 2>/dev/null && ok=$((ok+1)) || echo "PIL=falta"
command -v startplasma-x11 >/dev/null 2>&1 && { echo "BIN_startplasma=OK"; ok=$((ok+1)); } || echo "BIN_startplasma=FALTA"
command -v plasmashell >/dev/null 2>&1 && echo "BIN_plasmashell=OK" || echo "BIN_plasmashell=FALTA"
command -v Xvfb >/dev/null 2>&1 && echo "BIN_Xvfb=OK" || echo "BIN_Xvfb=FALTA"
command -v import >/dev/null 2>&1 && echo "BIN_import=OK" || echo "BIN_import=FALTA"

echo "DEPS_OK_COUNT=$ok"
[ "$ok" -ge 1 ] || { echo "DEPS=FAIL nada disponible"; exit 1; }
echo "DEPS=OK"
