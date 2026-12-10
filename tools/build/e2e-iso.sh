#!/usr/bin/env bash
# ORION OS — e2e de la ISO live: la arranca en QEMU y exige evidencia de boot real.
#
# H1 de docs/roadmap/PLAN-PRODUCTO-2026-12-10.md. Un `file` que dice "ISO 9660" no
# prueba nada: este script arranca la ISO con firmware UEFI o BIOS, captura la
# consola serial y falla si el kernel no llega a initramfs/squashfs.
#
# Uso:
#   tools/build/e2e-iso.sh --firmware bios
#   tools/build/e2e-iso.sh --firmware uefi
#   tools/build/e2e-iso.sh --iso build/out/orion-os-0.1.0-amd64.iso --firmware bios --timeout 240
#
# Salida: exit 0 SOLO si imprime "RESULTADO: PASS"; el log queda en build/out/<iso>.boot-<fw>.log
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

FW="bios"
ISO=""
TIMEOUT_S=180
# Con --stop-on-init qemu se corta en cuanto la sesión arranca (no espera al timeout),
# que en TCG sobre WSL tarda minutos de reloj de VM.
STOP_ON_INIT=0
MEM_MB=2048
ACCEL="kvm"

while [ $# -gt 0 ]; do
  case "$1" in
    --firmware) FW="${2:?}"; shift 2 ;;
    --iso)      ISO="${2:?}"; shift 2 ;;
    --timeout)  TIMEOUT_S="${2:?}"; shift 2 ;;
--stop-on-init) STOP_ON_INIT=1; shift ;;
    --mem)      MEM_MB="${2:?}"; shift 2 ;;
    --tcg)      ACCEL="tcg"; shift ;;
    -h|--help)  sed -n '2,18p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "flag desconocida: $1" ;;
  esac
done

require_cmd qemu-system-x86_64

if [ -z "$ISO" ]; then
  # Nada de `for x in $(ls ...)`: la raíz del repo tiene un espacio ("ORION OS") y
  # el word-splitting partía la ruta en "OS/build/out/..." (medido en esta sesión).
  while IFS= read -r cand; do
    [ -n "$cand" ] || continue
    ISO="$cand"
    break   # ls -1t: el primero es el más reciente
  done < <(ls -1t "${ORION_OUT}"/orion-os-*-"${ORION_ARCH}".iso \
                  "${ORION_ROOT_DIR}"/build/out*/orion-os-*-"${ORION_ARCH}".iso 2>/dev/null)
fi
[ -n "$ISO" ] || die "no hay .iso; corré tools/build/build-iso.sh"
[ -f "$ISO" ] || die "ISO inexistente: $ISO"

# KVM puede existir en /dev y aun así no funcionar (WSL2 sin virtualización anidada:
# "Could not access KVM kernel module: No such device"). Se prueba de verdad.
kvm_usable() {
  timeout 8 qemu-system-x86_64 -accel kvm -display none -nodefaults -no-user-config \
    -S -qmp none >/dev/null 2>&1
  local rc=$?
  [ "$rc" -eq 124 ]   # 124 = arrancó y quedó pausado en -S: KVM sirve
}
if [ "$ACCEL" = "kvm" ]; then
  if kvm_usable; then
    log "aceleración: KVM funcional"
  elif [ "${ORION_REQUIRE_KVM:-0}" = "1" ]; then
    # Modo estricto para CI. En un host de laboratorio tiene sentido caer a TCG
    # (arranca igual, tarda más), pero en CI eso convierte un runner sin virt en
    # un timeout de 20 minutos que parece un fallo del sistema. Si se exige KVM,
    # se falla acá y se dice por qué.
    die "ORION_REQUIRE_KVM=1 y KVM no es usable (nested virt off): se niega a arrancar en TCG"
  else
    log "AVISO: KVM no usable en este host (nested virt off); se usa TCG (más lento)"
    ACCEL="tcg"
  fi
fi

qemu_args=(
  -m "$MEM_MB"
  -smp 2
  -accel "$ACCEL"
  -cdrom "$ISO"
  -boot d
  -display none
  -no-reboot
  -net none
)

case "$FW" in
  bios)
    log "firmware: BIOS legacy (SeaBIOS por defecto)"
    ;;
  uefi)
    ovmf=""
    for c in /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd \
             /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/qemu/OVMF.fd; do
      [ -f "$c" ] && { ovmf="$c"; break; }
    done
    [ -n "$ovmf" ] || die "falta OVMF (apt-get install ovmf); sin eso no puedo probar UEFI"
    log "firmware: UEFI ($ovmf)"
    qemu_args+=(-drive "if=pflash,format=raw,readonly=on,file=${ovmf}")
    ;;
  *) die "--firmware debe ser bios|uefi (recibí: $FW)" ;;
esac

# El log de la consola serial es la evidencia que hace falta cuando el arranque
# falla. Por defecto queda junto a la ISO; en CI se manda al directorio de
# evidencia con ORION_BOOT_LOG_DIR, porque el artifact sube sólo ese directorio y
# un FAIL sin la consola obliga a reproducir el problema a ciegas.
boot_dir="${ORION_BOOT_LOG_DIR:-$(dirname "$ISO")}"
mkdir -p "$boot_dir" 2>/dev/null || true
boot_log="${boot_dir}/$(basename "$ISO").boot-${FW}.log"
: > "$boot_log"
serial="file:${boot_log}"

log "arrancando (accel=${ACCEL}, timeout=${TIMEOUT_S}s) → ${boot_log}"
set +e
if [ "$STOP_ON_INIT" = "1" ]; then
  qemu-system-x86_64 "${qemu_args[@]}" -serial "$serial" -monitor none \
    >/dev/null 2>"${boot_log}.qemu-stderr" &
  qemu_pid=$!
  deadline=$(( $(date +%s) + TIMEOUT_S ))
  rc_qemu=124
  while :; do
    if grep -aqE 'Run /sbin/init|systemd\[1\]|Welcome to|login:' "$boot_log" 2>/dev/null; then
      log "init detectado en la consola: cortando qemu"
      sleep 10   # margen para que escriba el resto del arranque
      kill -TERM "$qemu_pid" 2>/dev/null || true
      sleep 2; kill -KILL "$qemu_pid" 2>/dev/null || true
      wait "$qemu_pid" 2>/dev/null || true
      rc_qemu=0
      break
    fi
    if ! kill -0 "$qemu_pid" 2>/dev/null; then wait "$qemu_pid" 2>/dev/null; rc_qemu=$?; break; fi
    if [ "$(date +%s)" -ge "$deadline" ]; then
      log "timeout de ${TIMEOUT_S}s sin llegar a init: cortando qemu"
      kill -KILL "$qemu_pid" 2>/dev/null || true
      wait "$qemu_pid" 2>/dev/null || true
      rc_qemu=124
      break
    fi
    sleep 3
  done
else
  timeout --signal=TERM --kill-after=15 "$TIMEOUT_S" \
    qemu-system-x86_64 "${qemu_args[@]}" -serial "$serial" -monitor none \
    >/dev/null 2>"${boot_log}.qemu-stderr"
  rc_qemu=$?
fi
set -e
# 124 = timeout esperado: el live no se apaga solo, lo cual es normal.
case "$rc_qemu" in
  0|124|137|143) log "qemu terminó con rc=${rc_qemu} (esperado 124)" ;;
  *) die "qemu falló con rc=${rc_qemu}; ver ${boot_log}.qemu-stderr" ;;
esac

[ -s "$boot_log" ] || die "la consola serial quedó vacía: la ISO no arrancó (${boot_log})"

# --- criterios de PASS (explícitos, sin heurística laxa) ---------------------
fail=0
check() { # nombre, patrón
  if grep -aqiE "$2" "$boot_log"; then
    log "PASS $1"
  else
    log "FAIL $1 (patrón: $2)"
    fail=1
  fi
}

check "kernel_arrancó"   'Linux version [0-9]'
check "initramfs_ok"     'casper|Unpacking the root filesystem|Mounted the root filesystem|Freeing unused kernel'
check "init_llegó"       'Run /sbin/init|systemd\[1\]|Welcome to|login:|Ubuntu [0-9]+\.[0-9]+ LTS'

if grep -aqiE 'Kernel panic|Failed to mount .* as root|not a valid root device|/bin/sh: can.t access tty' "$boot_log"; then
  log "FAIL boot_errors: panic o raíz inmontable en la consola"
  fail=1
else
  log "PASS boot_errors (sin panic ni fallo de montaje de raíz)"
fi

if [ "$fail" -ne 0 ]; then
  log "--- últimas líneas de ${boot_log} ---"
  tail -n 20 "$boot_log" || true
  printf '\nRESULTADO: FAIL firmware=%s iso=%s log=%s\n' "$FW" "$(basename "$ISO")" "$boot_log"
  exit 1
fi

printf '\nRESULTADO: PASS firmware=%s iso=%s log=%s\n' "$FW" "$(basename "$ISO")" "$boot_log"
