#!/usr/bin/env bash
# Construye la ISO de ORION OS con archiso.
#
# Requiere un host Arch Linux (o contenedor archlinux con privilegios) con el
# paquete `archiso`. No hay atajo: `mkarchiso` no corre en Windows ni en WSL sin
# systemd completo.
set -euo pipefail

PROFILE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$PROFILE_DIR/.." && pwd)"
OUT_DIR="${1:-${OUT:-$REPO_DIR/out}}"
# WORK/OUT se pueden redirigir por entorno: en CI el perfil vive en /work y
# mkarchiso necesita ~12 GB de work + la ISO en un volumen con espacio (antes
# se ignoraban y todo caia en / del runner -> ENOSPC en el primer cache MISS).
WORK_DIR="${WORK:-$PROFILE_DIR/work}"
RELENG="/usr/share/archiso/configs/releng"

# --- Guards: fallar temprano y con motivo, no a los 20 minutos -------------
command -v pacman >/dev/null 2>&1 || { echo "BUILD=FAIL este host no es Arch (falta pacman)"; exit 2; }
command -v mkarchiso >/dev/null 2>&1 || { echo "BUILD=FAIL falta archiso: sudo pacman -S archiso"; exit 2; }
[ -d "$RELENG" ] || { echo "BUILD=FAIL falta el perfil releng en $RELENG"; exit 2; }
[ -f "$PROFILE_DIR/profiledef.sh" ] || { echo "BUILD=FAIL falta profiledef.sh"; exit 2; }
[ -d "$PROFILE_DIR/airootfs" ] || { echo "BUILD=FAIL falta orion-profile/airootfs"; exit 2; }

# --- Perfil de trabajo: releng + capa ORION -------------------------------
# No se borra WORK_DIR en si: en CI es un bind-mount (/tmp/orion-build) y
# `rm -rf` del punto de montaje falla con "Device or resource busy" (run
# 49871868691). Se limpia solo su contenido.
mkdir -p "$WORK_DIR" "$OUT_DIR"
find "$WORK_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
mkdir -p "$WORK_DIR/profile"

cp -a "$RELENG/." "$WORK_DIR/profile/"
cp -a "$PROFILE_DIR/profiledef.sh" "$PROFILE_DIR/packages.x86_64" "$PROFILE_DIR/pacman.conf" "$WORK_DIR/profile/"
# Punto final en el origen: sin el, `cp -a airootfs` crea `profile/airootfs/airootfs`
# y los archivos de ORION quedan en una ruta que mkarchiso nunca lee (el build
# sale bien y la ISO arranca sin identidad, sin locale y sin asistente).
cp -a "$PROFILE_DIR/airootfs/." "$WORK_DIR/profile/airootfs/"

chmod +x "$WORK_DIR/profile/profiledef.sh"
if [ -f "$WORK_DIR/profile/airootfs/usr/local/bin/orion-asistente" ]; then
  chmod +x "$WORK_DIR/profile/airootfs/usr/local/bin/orion-asistente"
fi

echo "BUILD_STAGE=perfil_listo perfil=$WORK_DIR/profile"

# --- Preparacion en Linux (enlaces de systemd y verificacion de la capa) ---
# Los symlinks de `multi-user.target.wants/` no se pueden versionar desde
# Windows, asi que el repo trae un preset y los enlaces se crean aca. Sin este
# paso la ISO arranca en consola de texto: nunca levanta sddm.
if [ -f "$PROFILE_DIR/preparar.sh" ]; then
  bash "$PROFILE_DIR/preparar.sh" "$WORK_DIR/profile" || {
    CODIGO=$?
    echo "BUILD=FAIL preparar.sh salio $CODIGO"
    exit "$CODIGO"
  }
else
  echo "BUILD=FAIL falta orion-profile/preparar.sh"
  exit 2
fi

# --- Build ----------------------------------------------------------------
mkarchiso -v -w "$WORK_DIR/mkarchiso" -o "$OUT_DIR" "$WORK_DIR/profile"

ISO_FILE="$(find "$OUT_DIR" -maxdepth 1 -name 'orion-os-*.iso' -print -quit)"
if [ -z "${ISO_FILE:-}" ]; then
  echo "BUILD=FAIL mkarchiso no dejo ninguna ISO en $OUT_DIR"
  exit 1
fi

ISO_BYTES="$(stat -c %s "$ISO_FILE")"
if [ "$ISO_BYTES" -lt 100000000 ]; then
  echo "BUILD=FAIL la ISO pesa $ISO_BYTES bytes, sospechosamente chica"
  exit 1
fi

echo "BUILD=OK iso=$ISO_FILE bytes=$ISO_BYTES"
