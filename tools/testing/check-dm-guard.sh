#!/usr/bin/env bash
# Verifica el guard de display-manager de tools/build/build-base-image.sh
# (ADR-0007): sin DM el build sigue e imprime DM_ABSENT=SI; con el symlink
# display-manager.service el build corta con exit 1; con solo el binario avisa.
set -uo pipefail

REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
SRC="$REPO/tools/build/build-base-image.sh"
[ -f "$SRC" ] || { echo "FAIL: no existe $SRC"; exit 1; }

# Extrae el bloque real del script (no una copia): desde el `step` del guard
# hasta la linea que imprime DM_ABSENT=SI, y cierra el `else`.
BLOCK="$(mktemp)"
sed -n '/^step "guard de display-manager (ADR-0007)"/,/DM_ABSENT=SI/p' "$SRC" > "$BLOCK"
grep -q 'DM_ABSENT=SI' "$BLOCK" || { echo "FAIL: no se pudo extraer el bloque guard"; exit 1; }
echo 'fi' >> "$BLOCK"

run_case() { # $1=rootfs $2=caso
  ORION_ROOTFS="$1" bash -c '
    set -uo pipefail
    ORION_ROOTFS="${ORION_ROOTFS:?}"
    log() { echo "[build] $*"; }
    step() { echo "== $*"; }
    source "'"$BLOCK"'"
  ' 2>&1
  echo "RC=$?"
}

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
A="$TMP/a"; mkdir -p "$A/etc/systemd/system" "$A/usr/bin"
B="$TMP/b"; mkdir -p "$B/etc/systemd/system" "$B/usr/bin"
: > "$B/etc/systemd/system/display-manager.service"
C="$TMP/c"; mkdir -p "$C/etc/systemd/system" "$C/usr/sbin"
: > "$C/usr/sbin/sddm"

OUT_A="$(run_case "$A" sin-dm)"
OUT_B="$(run_case "$B" con-symlink)"
OUT_C="$(run_case "$C" solo-binario)"

FAIL=0
echo "--- A (sin DM) ---"; echo "$OUT_A"
echo "$OUT_A" | grep -q 'DM_ABSENT=SI' || { echo "FAIL: A no imprime DM_ABSENT=SI"; FAIL=1; }
echo "$OUT_A" | grep -q 'RC=0'            || { echo "FAIL: A no termina con RC=0"; FAIL=1; }

echo "--- B (symlink) ---"; echo "$OUT_B"
echo "$OUT_B" | grep -q 'RC=1'            || { echo "FAIL: B no corta con RC=1"; FAIL=1; }
echo "$OUT_B" | grep -q 'display-manager.service presente' || { echo "FAIL: B no explica el motivo"; FAIL=1; }

echo "--- C (solo binario) ---"; echo "$OUT_C"
echo "$OUT_C" | grep -q 'DM_ABSENT=NO'    || { echo "FAIL: C no avisa DM_ABSENT=NO"; FAIL=1; }
echo "$OUT_C" | grep -q 'RC=0'            || { echo "FAIL: C no sigue adelante"; FAIL=1; }

if [ "$FAIL" -eq 0 ]; then
  echo "RESULTADO=PASS (guard DM: 3/3 casos)"
  exit 0
fi
echo "RESULTADO=FAIL"
exit 1
