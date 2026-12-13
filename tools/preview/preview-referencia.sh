#!/usr/bin/env bash
# Preview de ORION usando las REPLICAS de las fotos de referencia.
#
# Por que cambio el flujo
# -----------------------
# `preview-aprobar.py` dibujaba el chrome con PIL: formas planas, sin el planeta
# ni los brillos. El usuario lo rechazo con razon ("no se parece en nada a la
# maqueta"). El camino correcto es lo que ya esta hecho en `replicar-todas.py`:
# componer con los pixeles de la propia foto.
#
# Este script es la puerta de entrada unica:
#   1. duplica las 4 fotos a 1920x1080;
#   2. replica cada una (escritorio compuesto con sus piezas);
#   3. extrae piezas e iconos como assets del perfil;
#   4. verifica y escribe el manifiesto.
#
# Salida en `.jarvis/preview/`:
#   replica-<slug>.png   -> el escritorio como queda, identico a la referencia
#   referencia/<slug>.png -> la foto original a 1920x1080
#   iconos.json, inventario.json -> que se extrajo
#
# Uso:
#   bash tools/preview/preview-referencia.sh
set -uo pipefail

REPO="/mnt/c/ORION OS"
SCRIPTS="$REPO/tools/preview"
SALIDA="$REPO/.jarvis/preview"

echo "=== 1. dependencias ==="
if ! python3 -c 'import PIL' 2>/dev/null; then
  echo "PIL=falta, instalando"
  bash "$SCRIPTS/preview-deps.sh" || { echo "PREVIEW=FAIL dependencias"; exit 1; }
else
  echo "PIL=OK"
fi

echo "=== 2. duplicar las fotos de referencia a 1920x1080 ==="
python3 "$SCRIPTS/duplicar-referencias.py" || {
  echo "PREVIEW=FAIL duplicar referencias"; exit 1; }

echo "=== 3. replicar cada foto con sus propios pixeles ==="
python3 "$SCRIPTS/replicar-todas.py" || {
  echo "PREVIEW=FAIL replicar (ver salida de arriba)"; exit 1; }

echo "=== 4. verificar y escribir el manifiesto ==="
python3 "$SCRIPTS/verificar-replicas.py" || {
  echo "PREVIEW=FAIL verificacion"; exit 1; }

echo "=== 5. resultados ==="
ls -la "$SALIDA"/replica-*.png 2>/dev/null | awk '{printf "  %10s  %s\n", $5, $9}'
echo "--- assets del perfil ---"
echo "  piezas:   $(find "$REPO/orion-profile/airootfs/usr/share/orion/partes" -name '*.png' 2>/dev/null | wc -l) archivos"
echo "  iconos:   $(find "$REPO/orion-profile/airootfs/usr/share/orion/iconos" -name '*.png' 2>/dev/null | wc -l) archivos"
echo "  fondos:   $(find "$REPO/orion-profile/airootfs/usr/share/orion/wallpapers" -name '*.png' 2>/dev/null | wc -l) archivos"

echo "PREVIEW=OK comparativa con las fotos de referencia, sin compilar ISO"
