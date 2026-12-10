#!/usr/bin/env bash
# Arranque de la ISO de ORION OS para CI (hito H5).
#
# Construye la ISO y la arranca en QEMU con los dos firmwares, BIOS y UEFI,
# exigiendo que la consola llegue a `orion login:`. Reusa `tools/build/e2e-iso.sh`,
# que es el mismo E2E que se corre a mano: si el de CI y el local divergen, el de
# CI no prueba nada.
#
# Cadena de construcción (importa: la primera versión de este script asumía que
# `build-base-image.sh` dejaba un `.img`, y no lo hace):
#   build-base-image.sh  -> rootfs completo (${ORION_WORK}/rootfs), NO un .img
#   build-iso.sh --from-rootfs <ese rootfs> -> .iso en ${ORION_OUT}
# Los dos exigen root. `build/` está en .gitignore, así que en un runner limpio no
# hay nada preconstruido: hay que recorrer la cadena entera.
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
MIN_ISO_BYTES=10485760  # 10 MiB

# El E2E cae a TCG si KVM no sirve; en CI eso es un timeout disfrazado de fallo
# del sistema. Modo estricto: `e2e-iso.sh` falla con motivo si no hay KVM real.
export ORION_REQUIRE_KVM=1

log()  { printf '[iso-boot] %s\n' "$*"; }
die()  { printf '[iso-boot] ERROR: %s\n' "$*" >&2; exit 1; }
warn() { printf '[iso-boot] AVISO: %s\n' "$*" >&2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --iso)         ISO="${2:?}"; shift 2 ;;
    --only)        ONLY="${2:?}"; shift 2 ;;
    --timeout)     BOOT_TIMEOUT="${2:?}"; shift 2 ;;
    --skip-build)  SKIP_BUILD=1; shift ;;
    -h|--help)     sed -n '2,24p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *)             die "argumento desconocido: $1" ;;
  esac
done

case "$ONLY" in
  ""|bios|uefi) ;;
  *) die "--only debe ser bios|uefi (recibí: $ONLY)" ;;
esac

mkdir -p "$EVIDENCE_DIR"

# ------------------------------------------- 1. validaciones baratas primero
# Un argumento incoherente o una ISO que no existe tienen que fallar sin gastar
# una construcción de 20 minutos.
if [ "$SKIP_BUILD" -eq 1 ] && [ -z "$ISO" ]; then
  die "--skip-build requiere --iso"
fi
check_iso() {
  local path=$1
  [ -f "$path" ] || die "la ISO indicada no existe: $path"
  local bytes
  bytes=$(stat -c %s "$path")
  # Un xorriso que muere a mitad deja un .iso de pocos KB: arrancarlo y reportar
  # PASS sería un falso verde.
  [ "$bytes" -gt "$MIN_ISO_BYTES" ] \
    || die "la ISO pesa ${bytes} bytes: demasiado poco para ser un live real"
  printf '%s' "$bytes"
}
ISO_BYTES=""
if [ -n "$ISO" ]; then
  ISO_BYTES=$(check_iso "$ISO")
  log "ISO dada: $ISO ($((ISO_BYTES / 1048576)) MiB)"
fi

# ------------------------------------------------------- 2. herramientas
# Antes de nada: sin qemu no hay arranque y sin xorriso no hay ISO.
for cmd in qemu-system-x86_64 xorriso stat; do
  command -v "$cmd" >/dev/null 2>&1 || die "falta $cmd en el runner"
done

# El chequeo funcional de KVM lo hace `e2e-iso.sh` con su propia `kvm_usable()`
# (rc=124 sobre `qemu -accel kvm -S`), en modo estricto. Duplicar la sonda acá
# sólo crearía dos criterios que pueden divergir; lo que sí se verifica es que el
# nodo exista y sea legible, porque ese es el error que produce el runner.
[ -e /dev/kvm ] || die "no existe /dev/kvm: el runner no tiene virtualización anidada habilitada"
[ -r /dev/kvm ] || die "/dev/kvm existe pero no es legible: falta el paso de permisos del workflow"
log "/dev/kvm presente y legible"

# ------------------------------------------------------------ 3. construir
if [ -z "$ISO" ]; then
  [ -f tools/build/build-iso.sh ] || die "no existe tools/build/build-iso.sh"

  SUDO=""
  if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null 2>&1 || die "hace falta root o sudo para construir la ISO"
    sudo -n true 2>/dev/null || die "sudo no está disponible sin contraseña en este runner"
    SUDO="sudo -n"
  fi

  # build-iso.sh sin `--from-rootfs` autodetecta un `.img`; en un checkout limpio
  # no hay ninguno y muere ("no hay .img en build/out*"). El rootfs lo produce
  # build-base-image.sh, y su ruta la define lib/common.sh: se pregunta en vez de
  # repetir la fórmula acá, para no divergir si cambia.
  ROOTFS=$($SUDO bash -c 'source tools/build/lib/common.sh; printf "%s" "$ORION_ROOTFS"')
  if [ -d "$ROOTFS" ]; then
    log "reusando rootfs existente: $ROOTFS"
  else
    [ -f tools/build/build-base-image.sh ] || die "no existe tools/build/build-base-image.sh"
    log "construyendo el rootfs base (log: ${EVIDENCE_DIR}/build-base.log)"
    if ! $SUDO bash tools/build/build-base-image.sh >"${EVIDENCE_DIR}/build-base.log" 2>&1; then
      tail -n 40 "${EVIDENCE_DIR}/build-base.log" >&2 || true
      die "build-base-image.sh falló; log en ${EVIDENCE_DIR}/build-base.log"
    fi
    [ -d "$ROOTFS" ] \
      || die "build-base-image.sh terminó rc=0 pero no dejó el rootfs en $ROOTFS"
    log "rootfs base listo: $ROOTFS"
  fi

  log "construyendo la ISO desde el rootfs (log: ${EVIDENCE_DIR}/build-iso.log)"
  if ! $SUDO bash tools/build/build-iso.sh --from-rootfs "$ROOTFS" \
       >"${EVIDENCE_DIR}/build-iso.log" 2>&1; then
    tail -n 40 "${EVIDENCE_DIR}/build-iso.log" >&2 || true
    die "la construcción de la ISO falló (rc!=0); log en ${EVIDENCE_DIR}/build-iso.log"
  fi

  # Los artefactos los escribe root; el resto del job (y upload-artifact) corre
  # como el usuario del runner.
  if [ -n "$SUDO" ] && [ -d build ]; then
    sudo -n chown -R "$(id -u):$(id -g)" build 2>/dev/null || warn "no pude recuperar el owner de build/"
  fi

  ISO=$(compgen -G 'build/out*/*.iso' | sort | tail -n1 || true)
  [ -n "$ISO" ] || die "no encontré ninguna ISO en build/out* tras construirla"
  ISO_BYTES=$(check_iso "$ISO")
  log "ISO: $ISO ($((ISO_BYTES / 1048576)) MiB)"
fi

# --------------------------------------------------------- 4. arranque real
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

# ------------------------------------------------------------- 5. veredicto
{
  echo "ISO=${ISO}"
  echo "ISO_BYTES=${ISO_BYTES}"
  echo "TIMEOUT_S=${BOOT_TIMEOUT}"
  echo "KVM=strict"
  for line in "${RESULTS[@]}"; do echo "RESULTADO ${line}"; done
  if [ "$rc_total" -eq 0 ]; then echo "ISO_BOOT=PASS"; else echo "ISO_BOOT=FAIL"; fi
} | tee "${EVIDENCE_DIR}/summary.txt"

exit "$rc_total"
