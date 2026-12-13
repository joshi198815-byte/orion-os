#!/usr/bin/env bash
# Punto de entrada UNICO del preview de ORION. Sin ISO, sin VM, sin compilar.
#
# Uso:
#   bash tools/preview/preview.sh              # escritorio + comparativa
#   bash tools/preview/preview.sh --todo       # escritorio, launcher y login
#   bash tools/preview/preview.sh --login      # solo pantalla de login
#
# Flujo de aprobacion:
#   1. Se edita el perfil (orion-profile/airootfs/...).
#   2. Se corre este script: 1-2 segundos, no 40 minutos.
#   3. Se mira .jarvis/preview/*.png y se aprueba o se corrige.
#   4. Recien cuando TODO esta aprobado se compila la ISO (archwsl-build.sh).
#
# Requisitos: ArchWSL con python-pillow e inter-font (los instala preview-deps.sh).
set -uo pipefail

REPO="/mnt/c/ORION OS"
DEPS="$REPO/tools/preview/preview-deps.sh"
GEN="$REPO/tools/preview/preview-aprobar.py"
SALIDA="$REPO/.jarvis/preview"

echo "=== 1. dependencias ==="
if ! python3 -c 'import PIL' 2>/dev/null; then
  echo "PIL=falta, instalando (una sola vez)"
  bash "$DEPS" || { echo "PREVIEW=FAIL dependencias"; exit 1; }
else
  echo "PIL=OK"
fi

echo "=== 2. tokens del perfil (lo que se va a ver) ==="
grep -m1 'DecorationFocus' "$REPO/orion-profile/airootfs/usr/share/color-schemes/ORION.colors" \
  || echo "AVISO: no se pudo leer el acento del esquema"
grep -m1 '^font=' "$REPO/orion-profile/airootfs/etc/skel/.config/kdeglobals" \
  || echo "AVISO: no se pudo leer la tipografia"

echo "=== 3. renders ==="
mkdir -p "$SALIDA"
ARGS=("$@")
[ "${#ARGS[@]}" -eq 0 ] && ARGS=("--todo")

python3 "$GEN" "${ARGS[@]}"
CODIGO=$?
echo "RENDER_EXIT=$CODIGO"

echo "=== 4. archivos generados ==="
ls -la "$SALIDA"/*.png 2>/dev/null | awk '{printf "  %8s  %s\n", $5, $9}'

if [ "$CODIGO" -ne 0 ]; then
  echo "PREVIEW=FALLA revisar la salida de arriba"
  exit 1
fi

echo "PREVIEW=OK carpeta=$SALIDA"
echo "Siguiente paso: revisar los PNG. Si estan bien, recien ahi compilar la ISO."
