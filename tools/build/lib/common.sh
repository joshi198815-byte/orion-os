#!/usr/bin/env bash
# ORION OS — funciones y variables comunes de build (Fase 2).
# Se sourcea desde los scripts de tools/build. Requiere bash >= 5.
set -euo pipefail

# --- ubicación --------------------------------------------------------------
ORION_BUILD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # tools/build
ORION_ROOT_DIR="$(cd "${ORION_BUILD_DIR}/../.." && pwd)"             # raíz del repo
export ORION_BUILD_DIR ORION_ROOT_DIR

# --- parámetros (override por entorno) --------------------------------------
ORION_VERSION="$(tr -d '[:space:]' < "${ORION_ROOT_DIR}/VERSION")"
ORION_ARCH="${ORION_ARCH:-amd64}"
ORION_SUITE="${ORION_SUITE:-resolute}"
ORION_MIRROR="${ORION_MIRROR:-http://archive.ubuntu.com/ubuntu}"
ORION_COMPONENTS="${ORION_COMPONENTS:-main,universe}"
ORION_HOSTNAME="${ORION_HOSTNAME:-orion}"
ORION_USER="${ORION_USER:-orion}"
ORION_WORK="${ORION_WORK:-${ORION_ROOT_DIR}/build/work}"
ORION_OUT="${ORION_OUT:-${ORION_ROOT_DIR}/build/out}"
# Scratch POSIX para árboles que necesitan mknod/owners reales (rootfs live, chroot).
# Vacío = autodetección: si ORION_WORK cae en un fs sin mknod (drvfs/NTFS), usa /var/tmp.
ORION_LIVE_DIR="${ORION_LIVE_DIR:-}"
ORION_ESP_SIZE_MB="${ORION_ESP_SIZE_MB:-512}"
ORION_ROOT_EXTRA_MB="${ORION_ROOT_EXTRA_MB:-1024}"
ORION_LABEL_ESP="${ORION_LABEL_ESP:-ORIONESP}"
ORION_LABEL_ROOT="${ORION_LABEL_ROOT:-ORIONROOT}"
export ORION_VERSION ORION_ARCH ORION_SUITE ORION_MIRROR ORION_COMPONENTS \
       ORION_HOSTNAME ORION_USER ORION_WORK ORION_OUT ORION_ESP_SIZE_MB \
       ORION_ROOT_EXTRA_MB ORION_LABEL_ESP ORION_LABEL_ROOT ORION_LIVE_DIR

ORION_ROOTFS="${ORION_WORK}/rootfs"
ORION_IMAGE_BASENAME="orion-os-${ORION_VERSION}-${ORION_ARCH}"
export ORION_ROOTFS ORION_IMAGE_BASENAME

# --- utilidades -------------------------------------------------------------
log()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die()  { log "ERROR: $*" >&2; exit 1; }
step() { printf '\n=== %s ===\n' "$*"; }

require_root() {
  [ "$(id -u)" -eq 0 ] || die "requiere root (usá: sudo $0 $*)"
}

require_cmd() {
  local missing=0 c
  for c in "$@"; do
    command -v "$c" >/dev/null 2>&1 || { log "falta: $c"; missing=1; }
  done
  [ "$missing" -eq 0 ] || die "toolchain incompleta: corré .jarvis/scripts/wsl-provision.sh"
}

# Ejecuta un programa con la arquitectura objetivo en chroot (qemu-user no es
# necesario en amd64 nativo). Uso: in_chroot <rootdir> <comando...>
in_chroot() {
  local root=$1; shift
  chroot "$root" env DEBIAN_FRONTEND=noninteractive LC_ALL=C PATH=/usr/sbin:/usr/bin:/sbin:/bin "$@"
}

# Tamaño en bytes de un archivo, portable.
file_size() { wc -c < "$1" | tr -d ' '; }

# Redondea un tamaño en MiB hacia arriba.
mib_ceil() { echo $(( ( $1 + 1048575 ) / 1048576 )); }

# Manifest de build: pares clave=valor, orden estable.
write_manifest() {
  local out=$1; shift
  {
    echo "# ORION OS build manifest"
    echo "version=${ORION_VERSION}"
    echo "arch=${ORION_ARCH}"
    echo "suite=${ORION_SUITE}"
    echo "mirror=${ORION_MIRROR}"
    echo "components=${ORION_COMPONENTS}"
    echo "built_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    while [ $# -gt 0 ]; do echo "$1"; shift; done
  } > "$out"
}

# sha256 + nombre, formato sha256sum.
write_checksum() {
  local f=$1
  ( cd "$(dirname "$f")" && sha256sum "$(basename "$f")" ) > "${f}.sha256"
}
