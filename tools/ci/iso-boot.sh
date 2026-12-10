#!/usr/bin/env bash
# Arranque de la ISO de ORION OS para CI (hito H5).
#
# Construye la ISO y la arranca en QEMU con los dos firmwares, BIOS y UEFI,
# exigiendo que la consola llegue a `orion login:`. Reusa `tools/build/e2e-iso.sh`,
# que es el mismo E2E que se corre a mano: si el de CI y el local divergen, el de
# CI no prueba nada.
#
# Un runner de GitHub llega vacío: `build/` está en .gitignore, así que NO hay
# `.img` previo y `build-iso.sh` no tiene de qué sacar el rootfs. El orden real es
# `build-base-image.sh` (genera el .img) → `build-iso.sh` (genera la .iso). Los dos
# exigen root, de ahí la elevación explícita.
#
# Uso:
#   tools/ci/iso-boot.sh                      # construye y arranca bios+uefi
#   tools/ci/iso-boot.sh --iso ruta.iso       # arranca una ISO ya construida
#   tools/ci/iso-boot.sh --only uefi          # solo un firmware
#   tools/ci/iso-boot.sh --skip-build         # exige --iso presente
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$REPO_ROOT"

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
    -h|--help)     sed -n '2,25p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *)             die "argumento desconocido: $1" ;;
  esac
done

case "$ONLY" in
  ""|bios|uefi) ;;
  *) die "--only debe ser bios|uefi (recibí: $ONLY)" ;;
esac

mkdir -p "$EVIDENCE_DIR"

# ------------------------------------------- 0. validaciones baratas primero
# Un argumento incoherente tiene que fallar sin gastar una sonda de QEMU ni una
# construcción de 20 minutos.
if [ "$SKIP_BUILD" -eq 1 ] && [ -z "$ISO" ]; then
  die "--skip-build requiere --iso"
fi
if [ -n "$ISO" ]; then
  [ -f "$ISO" ] || die "la ISO indicada no existe: $ISO"
  ISO_BYTES=$(stat -c %s "$ISO")
  # Un xorriso que muere a mitad deja un .iso de pocos KB: arrancarlo y reportar
  # PASS sería un falso verde.
  [ "$ISO_BYTES" -gt 10485760 ] \
    || die "la ISO pesa ${ISO_BYTES} bytes: demasiado poco para ser un live real"
  log "ISO: $ISO ($((ISO_BYTES / 1048576)) MiB)"
fi

# ------------------------------------------------------- 1. herramientas
# Antes de cualquier sonda: si falta qemu, el probe de KVM "pasaría" con un
# "No such file or directory" que ningún patrón matchea y cantaría KVM OK.
for cmd in qemu-system-x86_64 xorriso stat; do
  command -v "$cmd" >/dev/null 2>&1 || die "falta $cmd en el runner"
done

# ---------------------------------------------------------------- 1. KVM real
# No se simula: si no hay aceleración, el arranque a emulación pura no llega a
# init dentro del timeout y el job quedaría en rojo por el entorno, no por el
# sistema. Falla acá, con el motivo.
[ -e /dev/kvm ] || die "no existe /dev/kvm: el runner no tiene virtualización anidada habilitada"
[ -r /dev/kvm ] || die "/dev/kvm existe pero no es legible: falta el paso de permisos del workflow"
KVM_CHECK=$(timeout 10 qemu-system-x86_64 -accel kvm -display none -nodefaults \
  -no-user-config -machine q35 -cpu host -m 128 -S -qmp stdio \
  <<< '{"execute":"qmp_capabilities"}' 2>&1 || true)
if grep -qE 'Could not access KVM kernel module|KVM not supported|failed to initialize KVM' \
   <<<"$KVM_CHECK"; then
  die "QEMU no puede usar KVM aunque /dev/kvm existe: $(head -n1 <<<"$KVM_CHECK")"
fi
log "KVM OK"

# ------------------------------------------------------------ 3. ISO a construir
if [ -z "$ISO" ]; then
  [ -f tools/build/build-iso.sh ] || die "no existe tools/build/build-iso.sh"

  # `build-iso.sh` exige root y un rootfs de origen. En un checkout limpio no hay
  # ni imagen ni rootfs (build/ está gitignored), así que se construye primero el
  # .img con build-base-image.sh y después la ISO a partir de él.
  SUDO=""
  if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null 2>&1 || die "hace falta root o sudo para construir la ISO"
    sudo -n true 2>/dev/null || die "sudo no está disponible sin contraseña en este runner"
    SUDO="sudo -n"
  fi

  if ! compgen -G 'build/out*/*.img' >/dev/null 2>&1; then
    [ -f tools/build/build-base-image.sh ] || die "no hay .img y falta tools/build/build-base-image.sh"
    log "no hay .img en build/out*: construyendo la imagen base (log: ${EVIDENCE_DIR}/build-base.log)"
    if ! $SUDO bash tools/build/build-base-image.sh >"${EVIDENCE_DIR}/build-base.log" 2>&1; then
      tail -n 40 "${EVIDENCE_DIR}/build-base.log" >&2 || true
      die "build-base-image.sh falló; log en ${EVIDENCE_DIR}/build-base.log"
    fi
    compgen -G 'build/out*/*.img' >/dev/null 2>&1 \
      || die "build-base-image.sh terminó rc=0 pero no dejó ningún .img en build/out*"
    log "imagen base construida: $(compgen -G 'build/out*/*.img' | head -n1)"
  else
    log "reusando imagen existente: $(compgen -G 'build/out*/*.img' | head -n1)"
  fi

  log "construyendo la ISO (log: ${EVIDENCE_DIR}/build-iso.log)"
  if ! $SUDO bash tools/build/build-iso.sh >"${EVIDENCE_DIR}/build-iso.log" 2>&1; then
    tail -n 40 "${EVIDENCE_DIR}/build-iso.log" >&2 || true
    die "la construcción de la ISO falló (rc!=0); log en ${EVIDENCE_DIR}/build-iso.log"
  fi

  # Los artefactos los escribe root; el resto del job (y upload-artifact) corre
  # como el usuario del runner.
  if [ -n "$SUDO" ] && [ -d build ]; then
    sudo -n chown -R "$(id -u):$(id -g)" build 2>/dev/null || warn "no pude recuperar el owner de build/"
  fi

  ISO=$(compgen -G 'build/out*/*.iso' | sort | tail -n1 || true)
fi

[ -n "$ISO" ] || die "no encontré ninguna ISO en build/out*"
# La ISO recién construida se revalida acá: el bloque barato sólo cubre --iso.
[ -f "$ISO" ] || die "la ISO indicada no existe: $ISO"
ISO_BYTES=$(stat -c %s "$ISO")
[ "$ISO_BYTES" -gt 10485760 ] \
  || die "la ISO pesa ${ISO_BYTES} bytes: demasiado poco para ser un live real"

# --------------------------------------------------------- 4. Arranque real
FW_LIST="bios uefi"
if [ -n "$ONLY" ]; then
  FW_LIST="$ONLY"
fi

rc_total=0
declare -a RESULTS=()
for fw in $FW_LIST; do
  log "=== arranque $fw (timeout ${BOOT_TIMEOUT}s) ==="
  boot_log="${EVIDENCE_DIR}/boot-${fw}.log"
  rc=0
  bash tools/build/e2e-iso.sh --iso "$ISO" --firmware "$fw" --timeout "$BOOT_TIMEOUT" \
    >"$boot_log" 2>&1 || rc=$?
  # rc=0 no alcanza: el E2E tiene que haber impreso su veredicto.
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

# ------------------------------------------------------------- 5. Veredicto
{
  echo "ISO=${ISO}"
  echo "ISO_BYTES=${ISO_BYTES}"
  echo "TIMEOUT_S=${BOOT_TIMEOUT}"
  for line in "${RESULTS[@]}"; do echo "RESULTADO ${line}"; done
  if [ "$rc_total" -eq 0 ]; then echo "ISO_BOOT=PASS"; else echo "ISO_BOOT=FAIL"; fi
} | tee "${EVIDENCE_DIR}/summary.txt"

exit "$rc_total"
