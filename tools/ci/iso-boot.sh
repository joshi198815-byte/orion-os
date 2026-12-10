#!/usr/bin/env bash
# Arranque de la ISO de ORION OS para CI (hito H5).
#
# Construye la ISO (o usa una ya construida) y la arranca en QEMU con los dos
# firmwares, BIOS y UEFI, exigiendo que la consola llegue a `orion login:`.
# Reusa `tools/build/e2e-iso.sh`, que es el mismo E2E que se corre a mano: si el
# de CI y el local divergen, el de CI no prueba nada.
#
# Requisitos en el runner: qemu-system-x86_64, OVMF, y **KVM accesible**. Sin
# /dev/kvm el arranque cae a emulación pura y no termina en el timeout: eso se
# detecta antes de gastar 20 minutos y falla con un mensaje explícito, en vez de
# reportar "sin evidencia" como si fuera un fallo del sistema.
#
# Uso:
#   tools/ci/iso-boot.sh                      # construye y arranca bios+uefi
#   tools/ci/iso-boot.sh --iso ruta.iso       # arranca una ISO ya construida
#   tools/ci/iso-boot.sh --only uefi          # solo un firmware
#   tools/ci/iso-boot.sh --skip-build         # exige --iso presente
set -uo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$REPO_ROOT" || exit 1

ISO=""
ONLY=""
SKIP_BUILD=0
BOOT_TIMEOUT="${ORION_CI_BOOT_TIMEOUT:-300}"
EVIDENCE_DIR="${ORION_CI_EVIDENCE:-build/ci-evidence}"

log()  { printf '[iso-boot] %s\n' "$*"; }
die()  { printf '[iso-boot] ERROR: %s\n' "$*" >&2; exit 1; }
warn() { printf '[iso-boot] AVISO: %s\n' "$*" >&2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --iso)         ISO="${2:?}"; shift 2 ;;
    --only)        ONLY="${2:?}"; shift 2 ;;
    --timeout)     BOOT_TIMEOUT="${2:?}"; shift 2 ;;
    --skip-build)  SKIP_BUILD=1; shift ;;
    -h|--help)     sed -n '2,26p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *)             die "argumento desconocido: $1" ;;
  esac
done

case "$ONLY" in
  ""|bios|uefi) ;;
  *) die "--only debe ser bios|uefi (recibí: $ONLY)" ;;
esac

mkdir -p "$EVIDENCE_DIR" || die "no pude crear $EVIDENCE_DIR"

# ---------------------------------------------------------------- 1. KVM real
# No se simula: si no hay aceleración, el arranque a emulación pura no llega a
# init dentro del timeout y el job quedaría en rojo por el entorno, no por el
# sistema. Falla acá, con el motivo.
[ -e /dev/kvm ] || die "no existe /dev/kvm: el runner no tiene virtualización anidada habilitada"
[ -r /dev/kvm ] || die "/dev/kvm existe pero no es legible: falta el paso de permisos del workflow"
KVM_CHECK=$(timeout 10 qemu-system-x86_64 -accel kvm -display none -nodefaults \
  -no-user-config -machine q35 -cpu host -m 128 -S -qmp stdio <<< '{"execute":"qmp_capabilities"}' 2>&1)
if grep -q 'Could not access KVM kernel module\|KVM not supported\|failed to initialize KVM' <<<"$KVM_CHECK"; then
  die "QEMU no puede usar KVM aunque /dev/kvm existe: $(head -n1 <<<"$KVM_CHECK")"
fi
log "KVM OK"

for cmd in qemu-system-x86_64 xorriso; do
  command -v "$cmd" >/dev/null 2>&1 || die "falta $cmd en el runner"
done

# ------------------------------------------------------------ 2. ISO a probar
if [ "$SKIP_BUILD" -eq 1 ] && [ -z "$ISO" ]; then
  die "--skip-build requiere --iso"
fi

if [ -z "$ISO" ]; then
  [ -f tools/build/build-iso.sh ] || die "no existe tools/build/build-iso.sh"
  log "construyendo la ISO (log: ${EVIDENCE_DIR}/build-iso.log)"
  if ! bash tools/build/build-iso.sh >"${EVIDENCE_DIR}/build-iso.log" 2>&1; then
    tail -n 40 "${EVIDENCE_DIR}/build-iso.log" >&2 || true
    die "la construcción de la ISO falló (rc!=0); log en ${EVIDENCE_DIR}/build-iso.log"
  fi
  ISO=$(find build/out -maxdepth 2 -name 'orion-os-*.iso' -newer tools/build/build-iso.sh 2>/dev/null | head -n1)
  [ -n "$ISO" ] || ISO=$(find build/out -maxdepth 2 -name 'orion-os-*.iso' 2>/dev/null | sort | tail -n1)
fi

[ -n "$ISO" ] || die "no encontré ninguna ISO en build/out"
[ -f "$ISO" ] || die "la ISO indicada no existe: $ISO"
ISO_BYTES=$(stat -c %s "$ISO" 2>/dev/null || echo 0)
[ "$ISO_BYTES" -gt 10485760 ] || die "la ISO pesa ${ISO_BYTES} bytes: demasiado poco para ser un live real"
log "ISO: $ISO ($((ISO_BYTES / 1048576)) MiB)"

# --------------------------------------------------------- 3. Arranque real
FW_LIST="bios uefi"
[ -n "$ONLY" ] && FW_LIST="$ONLY"

rc_total=0
declare -a RESULTS=()
for fw in $FW_LIST; do
  log "=== arranque $fw (timeout ${BOOT_TIMEOUT}s) ==="
  boot_log="${EVIDENCE_DIR}/boot-${fw}.log"
  set +e
  bash tools/build/e2e-iso.sh --iso "$ISO" --firmware "$fw" --timeout "$BOOT_TIMEOUT" \
    >"$boot_log" 2>&1
  rc=$?
  set -e
  # El E2E imprime su propio veredicto; el rc sólo confirma que no se cayó antes.
  if [ "$rc" -eq 0 ] && grep -q 'RESULTADO: PASS' "$boot_log"; then
    RESULTS+=("PASS $fw")
    log "PASS $fw"
  else
    RESULTS+=("FAIL $fw (rc=$rc)")
    log "FAIL $fw (rc=$rc) — últimas líneas:"
    tail -n 20 "$boot_log" >&2 || true
    rc_total=1
  fi
done

# ------------------------------------------------------------- 4. Veredicto
{
  echo "ISO=${ISO}"
  echo "ISO_BYTES=${ISO_BYTES}"
  echo "TIMEOUT_S=${BOOT_TIMEOUT}"
  for line in "${RESULTS[@]}"; do echo "RESULTADO ${line}"; done
  if [ "$rc_total" -eq 0 ]; then echo "ISO_BOOT=PASS"; else echo "ISO_BOOT=FAIL"; fi
} | tee "${EVIDENCE_DIR}/summary.txt"

exit "$rc_total"
