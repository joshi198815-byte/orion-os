#!/usr/bin/env bash
# ORION OS — arranca la imagen en QEMU/OVMF (UEFI) y captura la consola serie.
#   ./tools/build/run-qemu.sh [--timeout 180] [--wait-login] [--image <ruta>]
# Sale 0 si la secuencia de arranque esperada aparece antes del timeout.
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

TIMEOUT=180
WAIT_LOGIN=0
IMG="${ORION_OUT}/${ORION_IMAGE_BASENAME}.img"
while [ $# -gt 0 ]; do
  case "$1" in
    --timeout) TIMEOUT=$2; shift ;;
    --wait-login) WAIT_LOGIN=1 ;;
    --image) IMG=$2; shift ;;
    *) die "flag desconocida: $1" ;;
  esac
  shift
done

require_cmd qemu-system-x86_64 timeout
[ -f "$IMG" ] || die "no existe la imagen ${IMG}: corré build.sh"

OVMF_CODE=""
for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd; do
  [ -f "$c" ] && { OVMF_CODE=$c; break; }
done
[ -n "$OVMF_CODE" ] || die "no encontré el firmware OVMF (paquete ovmf)"

OVMF_VARS_SRC=""
for c in /usr/share/OVMF/OVMF_VARS_4M.fd /usr/share/OVMF/OVMF_VARS.fd; do
  [ -f "$c" ] && { OVMF_VARS_SRC=$c; break; }
done

mkdir -p "${ORION_WORK}/qemu"
VARS="${ORION_WORK}/qemu/OVMF_VARS.fd"
[ -n "$OVMF_VARS_SRC" ] && cp -f "$OVMF_VARS_SRC" "$VARS"
CONSOLE="${ORION_WORK}/qemu/console.log"
DISK="${ORION_WORK}/qemu/disk.img"
cp -f "$IMG" "$DISK"
LOGIN_OK="${ORION_WORK}/qemu/login.ok"

log "firmware: ${OVMF_CODE}"
log "imagen:   ${DISK}"
log "consola:  ${CONSOLE}"
log "timeout:  ${TIMEOUT}s"

qemu_args=(
  -machine q35,accel=tcg -cpu max -smp 2 -m 2048
  -drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}"
  -drive "if=virtio,format=raw,file=${DISK}"
  -netdev user,id=net0 -device virtio-net-pci,netdev=net0
  -nographic -no-reboot
  -serial mon:stdio
)
[ -n "$OVMF_VARS_SRC" ] && qemu_args+=( -drive "if=pflash,format=raw,file=${VARS}" )

rm -f "$CONSOLE" "$LOGIN_OK"
: > "$CONSOLE"
qemu-system-x86_64 "${qemu_args[@]}" >>"$CONSOLE" 2>&1 &
QPID=$!
stop_qemu() {
  kill "$QPID" 2>/dev/null || true
  wait "$QPID" 2>/dev/null || true
}
trap stop_qemu EXIT INT TERM

# Espera activa: corta en cuanto aparece el prompt de login (no depende del timeout).
deadline=$(( $(date +%s) + TIMEOUT ))
while :; do
  if grep -qE "${ORION_HOSTNAME} login:|login:" "$CONSOLE"; then break; fi
  kill -0 "$QPID" 2>/dev/null || { log "QEMU terminó antes de llegar al login"; break; }
  [ "$(date +%s)" -ge "$deadline" ] && { log "timeout (${TIMEOUT}s) sin prompt de login"; break; }
  sleep 2
done
stop_qemu
trap - EXIT INT TERM

if grep -qE "${ORION_HOSTNAME} login:|login:" "$CONSOLE"; then
  echo "LOGIN_OK" > "$LOGIN_OK"
  log "arranque correcto: prompt de login detectado"
else
  rm -f "$LOGIN_OK"
  log "no se detectó login en ${CONSOLE}"
fi
grep -aE "Linux version|EFI stub|systemd\[1\]|Reached target|login:" "$CONSOLE" \
  | sed -e 's/\x1b\[[0-9;]*[a-zA-Z]//g' -e 's/\r//g' | tail -n 20 || true
[ -f "$LOGIN_OK" ]
