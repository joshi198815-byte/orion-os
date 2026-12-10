#!/usr/bin/env bash
# ORION OS - P7: grep dentro de un archivo del guest sin montar la imagen.
# Uso: p7-grep-guest.sh <patron> [archivo] [tail]
set -uo pipefail

PAT=${1:-ORION_}
FILE=${2:-/home/orion/.local/state/orion/shell-stderr.log}
TAIL=${3:-25}
IMG=${ORION_LAB_IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
O=${ORION_ROOT_OFFSET:-537919488}

echo "== $FILE  patron=$PAT"
debugfs -R "cat $FILE" "$IMG?offset=$O" 2>/dev/null \
    | grep -aE "$PAT" | tail -"$TAIL"
