#!/usr/bin/env bash
# ORION OS — orquestador de build (Fase 2).
#   ./tools/build/build.sh                 # rootfs + imagen
#   ./tools/build/build.sh --rootfs-only
#   ./tools/build/build.sh --image-only
#   ./tools/build/build.sh --clean         # borra build/
# Flags: --with-diagnostics --with-optional --keep-going
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

DO_ROOTFS=1; DO_IMAGE=1
while [ $# -gt 0 ]; do
  case "$1" in
    --rootfs-only)      DO_IMAGE=0 ;;
    --image-only)       DO_ROOTFS=0 ;;
    --with-diagnostics) export ORION_WITH_DIAGNOSTICS=1 ;;
    --with-optional)    export ORION_WITH_OPTIONAL=1 ;;
    --clean)
      log "borrando ${ORION_ROOT_DIR}/build"
      rm -rf "${ORION_ROOT_DIR}/build"
      exit 0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) die "flag desconocida: $1" ;;
  esac
  shift
done

start=$(date +%s)
log "ORION OS ${ORION_VERSION} (${ORION_ARCH}) — suite ${ORION_SUITE}"
[ "$DO_ROOTFS" = 1 ] && bash "${ORION_BUILD_DIR}/build-base-image.sh"
[ "$DO_IMAGE"  = 1 ] && bash "${ORION_BUILD_DIR}/build-disk-image.sh"

log "build completo en $(( $(date +%s) - start ))s"
log "artefactos en ${ORION_OUT}:"
ls -1 "${ORION_OUT}"
echo "BUILD_DONE_OK"
