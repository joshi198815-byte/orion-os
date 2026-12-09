#!/usr/bin/env bash
# ORION OS — orquestador de build (Fase 2).
#   ./tools/build/build.sh                 # rootfs + imagen
#   ./tools/build/build.sh --with-graphical  # idem + shell ORION y lanzadores de sesión
#   ./tools/build/build.sh --rootfs-only
#   ./tools/build/build.sh --image-only
#   ./tools/build/build.sh --clean         # borra build/
# Flags: --with-graphical --with-diagnostics --with-optional --keep-going
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

DO_ROOTFS=1; DO_IMAGE=1; DO_GRAPHICAL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --rootfs-only)      DO_IMAGE=0 ;;
    --image-only)       DO_ROOTFS=0 ;;
    --with-graphical)   DO_GRAPHICAL=1; export ORION_WITH_GRAPHICAL=1 ;;
    --with-diagnostics) export ORION_WITH_DIAGNOSTICS=1 ;;
    --with-optional)    export ORION_WITH_OPTIONAL=1 ;;
    --clean)
      log "borrando ${ORION_ROOT_DIR}/build"
      rm -rf "${ORION_ROOT_DIR}/build"
      exit 0 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) die "flag desconocida: $1" ;;
  esac
  shift
done

start=$(date +%s)
log "ORION OS ${ORION_VERSION} (${ORION_ARCH}) — suite ${ORION_SUITE}"
if [ "$DO_ROOTFS" = 1 ]; then
  bash "${ORION_BUILD_DIR}/build-base-image.sh"
fi
# Fase 4: sin este paso el rootfs queda sin /usr/bin/orion-shell ni los
# lanzadores de sesión (orion-session-shell) y el guest arranca a fbcon con
# exit 127. install-graphical.sh es idempotente y trabaja dentro del chroot.
if [ "$DO_GRAPHICAL" = 1 ]; then
  [ "$DO_ROOTFS" = 1 ] || die "--with-graphical necesita construir el rootfs (quitá --image-only)"
  step "capa gráfica: shell ORION + sesión + KWin"
  R="${ORION_ROOTFS}" bash "${ORION_ROOT_DIR}/tools/graphical/install-graphical.sh"
elif [ "$DO_ROOTFS" = 1 ]; then
  log "AVISO: sin --with-graphical la imagen NO llevará orion-shell ni los lanzadores de sesión"
fi
if [ "$DO_IMAGE" = 1 ]; then
  bash "${ORION_BUILD_DIR}/build-disk-image.sh"
fi

log "build completo en $(( $(date +%s) - start ))s"
log "artefactos en ${ORION_OUT}:"
ls -1 "${ORION_OUT}"
echo "BUILD_DONE_OK"
