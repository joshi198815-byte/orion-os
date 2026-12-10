#!/usr/bin/env bash
# ORION OS — pruebas NEGATIVAS de las guardas del instalador (Fase 3 / hito H2).
#
# Una guarda que nunca se vio fallar no está verificada. Este script ejecuta el
# instalador contra casos que DEBEN ser rechazados antes de tocar el disco, y
# comprueba que el disco de prueba queda byte-idéntico (sha256 antes/después).
#
# Uso:
#   sudo tools/build/e2e-install-guards.sh [--payload <rootfs>] [--loop-test]
#
# Sale 0 sólo si todas las guardas rechazan y el disco queda intacto.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="${ORION_E2E_WORK:-/var/tmp/orion-guards}"
PAYLOAD=""
LOOP_TEST=0
while [ $# -gt 0 ]; do
  case "$1" in
    --payload)   PAYLOAD=${2:-}; shift ;;
    --loop-test) LOOP_TEST=1 ;;
    -h|--help)   sed -n '2,12p' "$0"; exit 0 ;;
    *) printf 'flag desconocida: %s\n' "$1" >&2; exit 2 ;;
  esac
  shift
done

[ "$(id -u)" -eq 0 ] || { echo "requiere root: sudo $0 $*"; exit 2; }

INSTALLER="${REPO_ROOT}/installer/orion-install.sh"
[ -r "$INSTALLER" ] || { echo "FAIL no se puede leer $INSTALLER"; exit 1; }
PAYLOAD="${PAYLOAD:-/var/tmp/orion-live/live-rootfs}"
if [ ! -d "$PAYLOAD" ]; then
  echo "FAIL payload inexistente: $PAYLOAD (corré build-base-image.sh o pasá --payload)"
  exit 1
fi

mkdir -p "$WORK"
DISK="${WORK}/guards-disk.img"
truncate -s 64M "$DISK" || { echo "FAIL truncate"; exit 1; }
# Contenido reconocible: si alguna guarda falla y el instalador escribe, el hash cambia.
head -c 1048576 /dev/urandom > "${WORK}/marker.bin" 2>/dev/null || dd if=/dev/zero of="${WORK}/marker.bin" bs=1M count=1 2>/dev/null
dd if="${WORK}/marker.bin" of="$DISK" conv=notrunc status=none 2>/dev/null
HASH_BEFORE=$(sha256sum "$DISK" | cut -d' ' -f1)

pass=0; fail=0
report() { # report <PASS|FAIL> <caso> <detalle>
  printf '%-4s %-22s %s\n' "$1" "$2" "$3"
  [ "$1" = PASS ] && pass=$((pass+1)) || fail=$((fail+1))
}

# run_guard <caso> <mensaje-esperado> <args...>
run_guard() {
  local case_name=$1 expect=$2; shift 2
  local out rc
  out=$(ORION_INSTALL_PASSWORD=guards-pw timeout 120 bash "$INSTALLER" "$@" 2>&1)
  rc=$?
  if [ "$rc" -eq 0 ]; then
    report FAIL "$case_name" "rc=0: el instalador ACEPTÓ un destino que debía rechazar"
    return
  fi
  if [ "$rc" -eq 124 ]; then
    report FAIL "$case_name" "timeout: la guarda no abortó"
    return
  fi
  if printf '%s' "$out" | grep -qaF "$expect"; then
    report PASS "$case_name" "rc=${rc} · $(printf '%s' "$out" | grep -aF "$expect" | head -n1 | cut -c1-90)"
  else
    report FAIL "$case_name" "rc=${rc} pero sin el mensaje esperado '${expect}'"
    printf '      salida: %s\n' "$(printf '%s' "$out" | tail -n2 | tr '\n' ' ' | cut -c1-160)"
  fi
}

base_args=( --hostname orion --user orion --profile desktop --payload "$PAYLOAD"
            --password-env ORION_INSTALL_PASSWORD --work-dir "${WORK}/installer" )

echo "== guardas del instalador ($(date -u +%FT%TZ))"
echo "   payload: $PAYLOAD"
echo "   disco de prueba: $DISK (sha256 ${HASH_BEFORE:0:16}…)"

# G1: sin --yes no hay confirmación implícita.
run_guard "G1_sin_yes" "operación no confirmada" \
  --disk "$DISK" "${base_args[@]}"

# G2: selección ambigua por comodín.
run_guard "G2_comodin" "selección ambigua" \
  --disk "${WORK}/*.img" "${base_args[@]}" --yes

# G3: destino inexistente.
run_guard "G3_inexistente" "el destino no existe" \
  --disk "${WORK}/no-existe.img" "${base_args[@]}" --yes

# G4: destino que no es bloque ni archivo regular (un directorio).
run_guard "G4_no_soportado" "destino no soportado" \
  --disk "$WORK" "${base_args[@]}" --yes

# G5 (opt-in, --loop-test): un loop montado no es destino válido.
if [ "$LOOP_TEST" = 1 ]; then
  LOOP_IMG="${WORK}/guards-loop.img"
  truncate -s 64M "$LOOP_IMG"
  LOOP_DEV=$(losetup --find --show "$LOOP_IMG" 2>/dev/null) || LOOP_DEV=""
  if [ -z "$LOOP_DEV" ]; then
    report FAIL "G5_loop_montado" "no se pudo crear un loop device"
  else
    mkfs.ext4 -q -F "$LOOP_DEV" >/dev/null 2>&1
    MNT="${WORK}/mnt"
    mkdir -p "$MNT"
    if mount "$LOOP_DEV" "$MNT" 2>/dev/null; then
      run_guard "G5_loop_montado" "montadas" \
        --disk "$LOOP_DEV" "${base_args[@]}" --yes
      umount "$MNT" 2>/dev/null
    else
      report FAIL "G5_loop_montado" "no se pudo montar el loop de prueba"
    fi
    losetup -d "$LOOP_DEV" 2>/dev/null
  fi
else
  echo "SKIP G5_loop_montado      (usá --loop-test)"
fi

# El disco de prueba tiene que estar intacto: las guardas no escriben.
HASH_AFTER=$(sha256sum "$DISK" | cut -d' ' -f1)
if [ "$HASH_BEFORE" = "$HASH_AFTER" ]; then
  report PASS "disco_intacto" "sha256 sin cambios (${HASH_AFTER:0:16}…)"
else
  report FAIL "disco_intacto" "el disco CAMBIÓ: ${HASH_BEFORE:0:16}… → ${HASH_AFTER:0:16}…"
fi

echo
echo "RESUMEN GUARDAS PASS=${pass} FAIL=${fail}"
[ "$fail" -eq 0 ] || exit 1
echo "GUARDAS_OK"
