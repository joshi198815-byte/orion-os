#!/usr/bin/env bash
# Arranque de la ISO de ORION OS para CI (hito H5).
#
# Construye la ISO y la arranca en QEMU con los dos firmwares, BIOS y UEFI,
# exigiendo que la consola llegue a `orion login:`. Reusa `tools/build/e2e-iso.sh`,
# que es el mismo E2E que se corre a mano: si el de CI y el local divergen, el de
# CI no prueba nada.
#
# Cadena de construcción (importa: una versión anterior asumía que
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
#   tools/ci/iso-boot.sh --allow-tcg          # permite TCG (hosts sin KVM)
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$REPO_ROOT"

ISO=""
ONLY=""
SKIP_BUILD=0
# Modo estricto por defecto: el E2E cae a TCG si KVM no sirve, y en CI eso es un
# timeout de 20 minutos disfrazado de fallo del sistema. `--allow-tcg` lo relaja
# para poder probar el script en un host de laboratorio.
REQUIRE_KVM="${ORION_REQUIRE_KVM:-1}"
BOOT_TIMEOUT="${ORION_CI_BOOT_TIMEOUT:-300}"
EVIDENCE_DIR="${ORION_CI_EVIDENCE:-build/ci-evidence}"
MIN_ISO_BYTES=10485760  # 10 MiB

log()  { printf '[iso-boot] %s\n' "$*"; }
die()  { printf '[iso-boot] ERROR: %s\n' "$*" >&2; exit 1; }
warn() { printf '[iso-boot] AVISO: %s\n' "$*" >&2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --iso)         ISO="${2:?}"; shift 2 ;;
    --only)        ONLY="${2:?}"; shift 2 ;;
    --timeout)     BOOT_TIMEOUT="${2:?}"; shift 2 ;;
    --skip-build)  SKIP_BUILD=1; shift ;;
    --allow-tcg)   REQUIRE_KVM=0; shift ;;
    -h|--help)     sed -n '2,/^set -euo pipefail$/p' "${BASH_SOURCE[0]}" | sed '$d'; exit 0 ;;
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
  local path=$1 bytes
  [ -f "$path" ] || die "la ISO indicada no existe: $path"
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

# ---------------------------------------------------------------- 3. KVM
# El chequeo funcional lo hace `e2e-iso.sh` con su `kvm_usable()` (rc=124 sobre
# `qemu -accel kvm -S`), en modo estricto. Duplicar la sonda acá crearía dos
# criterios que pueden divergir; lo que se verifica es que el nodo exista y sea
# legible, que es el error real que produce el runner.
if [ "$REQUIRE_KVM" = "1" ]; then
  [ -e /dev/kvm ] || die "no existe /dev/kvm: el runner no tiene virtualización anidada habilitada"
  [ -r /dev/kvm ] || die "/dev/kvm existe pero no es legible: falta el paso de permisos del workflow"
  log "/dev/kvm presente y legible (modo estricto)"
else
  warn "--allow-tcg: no se exige /dev/kvm; el arranque puede caer a TCG y tardar mucho más"
fi
export ORION_REQUIRE_KVM="$REQUIRE_KVM"

# ------------------------------------------------------------ 4. construir
if [ -z "$ISO" ]; then
  [ -f tools/build/build-iso.sh ] || die "no existe tools/build/build-iso.sh"

  SUDO=""
  if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null 2>&1 || die "hace falta root o sudo para construir la ISO"
    sudo -n true 2>/dev/null || die "sudo no está disponible sin contraseña en este runner"
    SUDO="sudo -n"
  fi

  # Las rutas las define lib/common.sh: se preguntan en vez de repetir la fórmula,
  # para que no divergan si cambia. `sudo` descarta el entorno, así que los
  # override del usuario (ORION_WORK/ORION_OUT) se pasan explícitos: sin eso, un
  # ORION_WORK apuntado a ext4 se ignoraría en silencio.
  # Se parsea por etiqueta y no por número de línea: si common.sh emite cualquier
  # cosa al sourcearse, `sed -n 1p` devolvería basura y la ruta quedaría mal.
  BUILD_VARS=$($SUDO bash -c 'source tools/build/lib/common.sh; printf "ROOTFS=%s\nOUT=%s\n" "$ORION_ROOTFS" "$ORION_OUT"') \
    || die "no pude leer ORION_ROOTFS/ORION_OUT de lib/common.sh"
  ROOTFS=$(printf '%s\n' "$BUILD_VARS" | sed -n 's/^ROOTFS=//p' | head -n 1)
  OUT_DIR=$(printf '%s\n' "$BUILD_VARS" | sed -n 's/^OUT=//p' | head -n 1)
  if [ -z "$ROOTFS" ] || [ -z "$OUT_DIR" ]; then
    die "lib/common.sh no definió ORION_ROOTFS/ORION_OUT (¿VERSION ilegible?)"
  fi

  # Un rootfs a medias (build abortado) pasa el chequeo de build-iso.sh, que sólo
  # mira usr/bin/apt-get. Sin kernel instalado la ISO arranca y no bootea.
  rootfs_ok() {
    [ -d "$ROOTFS" ] && [ -x "$ROOTFS/usr/bin/apt-get" ] \
      && [ -n "$(ls -A "$ROOTFS/lib/modules" 2>/dev/null)" ]
  }

  if rootfs_ok; then
    log "reusando rootfs existente: $ROOTFS"
  else
    [ -f tools/build/build-base-image.sh ] || die "no existe tools/build/build-base-image.sh"
    log "construyendo el rootfs base (log: ${EVIDENCE_DIR}/build-base.log)"
    if ! $SUDO env ORION_WORK="${ORION_WORK:-}" ORION_OUT="${ORION_OUT:-}" \
         bash tools/build/build-base-image.sh >"${EVIDENCE_DIR}/build-base.log" 2>&1; then
      tail -n 40 "${EVIDENCE_DIR}/build-base.log" >&2 || true
      die "build-base-image.sh falló; log en ${EVIDENCE_DIR}/build-base.log"
    fi
    rootfs_ok || die "build-base-image.sh terminó rc=0 pero el rootfs quedó incompleto en $ROOTFS (falta kernel en lib/modules o usr/bin/apt-get)"
    log "rootfs base listo: $ROOTFS"
  fi

  log "construyendo la ISO desde el rootfs (log: ${EVIDENCE_DIR}/build-iso.log)"
  if ! $SUDO env ORION_WORK="${ORION_WORK:-}" ORION_OUT="${ORION_OUT:-}" \
       bash tools/build/build-iso.sh --from-rootfs "$ROOTFS" \
       >"${EVIDENCE_DIR}/build-iso.log" 2>&1; then
    tail -n 40 "${EVIDENCE_DIR}/build-iso.log" >&2 || true
    die "la construcción de la ISO falló (rc!=0); log en ${EVIDENCE_DIR}/build-iso.log"
  fi

  # Sólo el artefacto: `chown -R build` incluiría el rootfs y le cambiaría el
  # owner a /bin/su, sudo y passwd. Como el rootfs se reusa entre corridas, la
  # segunda ISO saldría con setuid roto.
  if [ -n "$SUDO" ] && [ -d "$OUT_DIR" ]; then
    sudo -n chown -R "$(id -u):$(id -g)" "$OUT_DIR" 2>/dev/null \
      || warn "no pude recuperar el owner de $OUT_DIR"
  fi

  # `ls -1t` = la ISO más reciente. Un `sort | tail` elige el path mayor, que no
  # es lo mismo si coexisten out/ y out-graphical/.
  ISO=$(ls -1t "$OUT_DIR"/orion-os-*.iso 2>/dev/null | head -n 1 || true)
  [ -n "$ISO" ] || die "no encontré ninguna ISO en $OUT_DIR tras construirla"
  ISO_BYTES=$(check_iso "$ISO")
  log "ISO: $ISO ($((ISO_BYTES / 1048576)) MiB)"
fi

# --------------------------------------------------------- 5. arranque real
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
  ORION_BOOT_LOG_DIR="$EVIDENCE_DIR" \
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

# ------------------------------------------------------------- 6. veredicto
{
  echo "ISO=${ISO}"
  echo "ISO_BYTES=${ISO_BYTES}"
  echo "TIMEOUT_S=${BOOT_TIMEOUT}"
  echo "KVM=$([ "$REQUIRE_KVM" = "1" ] && echo strict || echo allow-tcg)"
  for line in "${RESULTS[@]}"; do echo "RESULTADO ${line}"; done
  if [ "$rc_total" -eq 0 ]; then echo "ISO_BOOT=PASS"; else echo "ISO_BOOT=FAIL"; fi
} | tee "${EVIDENCE_DIR}/summary.txt"

exit "$rc_total"
