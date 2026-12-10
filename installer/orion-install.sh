#!/usr/bin/env bash
# ORION OS — instalador (Fase 3).
#
# Instala el sistema base ORION en un disco VIRTUAL (archivo de imagen o loop
# device), con esquema GPT/UEFI, GRUB, usuario inicial, hostname, perfil
# Desktop/Server y línea base de seguridad verificada.
#
# Uso:
#   sudo installer/orion-install.sh --disk /ruta/disco.img --hostname orion
#        [--profile desktop|server] [--user orion] [--password-env VAR]
#        [--payload /ruta/rootfs] [--swap-mib N] [--enable-ssh] --yes
#
# Variables relevantes:
#   ORION_INSTALL_PASSWORD   contraseña del usuario inicial (si no se usa
#                            --password-env, se lee de stdin sin eco).
#
# Seguridad (FASE3 §2.2):
#   - Sólo escribe discos virtuales: rechaza /dev/sd*, /dev/nvme*, /dev/vd*.
#   - Nunca selecciona un disco solo: --disk es obligatorio y explícito.
#   - Exige --yes; en terminal interactiva además hay que escribir la ruta exacta.
#   - La contraseña no se escribe en disco ni en el log.
#   - Códigos de salida: 0 instalación completa, 1 error, 2 uso incorrecto.
set -euo pipefail

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "${INSTALLER_DIR}/lib/common.sh"
. "${INSTALLER_DIR}/lib/partition.sh"
. "${INSTALLER_DIR}/lib/system.sh"
. "${INSTALLER_DIR}/lib/hardening.sh"

INSTALLER_VERSION="3.0"

usage() {
  sed -n '2,25p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  exit 2
}

DISK=""
HOSTNAME_ARG="orion"
PROFILE="desktop"
USER_NAME="orion"
PASSWORD_ENV=""
PAYLOAD=""
SWAP_MIB="${ORION_SWAP_MIB:-0}"
ENABLE_SSH=0
CONFIRMED="no"
WORK_DIR="${ORION_INSTALL_WORK:-/var/tmp/orion-install}"

while [ $# -gt 0 ]; do
  case "$1" in
    --disk)         DISK=${2:-}; shift ;;
    --hostname)     HOSTNAME_ARG=${2:-}; shift ;;
    --profile)      PROFILE=${2:-}; shift ;;
    --user)         USER_NAME=${2:-}; shift ;;
    --password-env) PASSWORD_ENV=${2:-}; shift ;;
    --payload)      PAYLOAD=${2:-}; shift ;;
    --swap-mib)     SWAP_MIB=${2:-}; shift ;;
    --enable-ssh)   ENABLE_SSH=1 ;;
    --yes)          CONFIRMED="yes" ;;
    --work-dir)     WORK_DIR=${2:-}; shift ;;
    --allow-physical-disk) export ORION_ALLOW_PHYSICAL_DISK=1 ;;
    -h|--help)      usage ;;
    *) printf 'flag desconocida: %s\n' "$1" >&2; usage ;;
  esac
  shift
done

step "ORION OS ${ORION_VERSION} — instalador ${INSTALLER_VERSION}"
require_root
require_cmd parted sgdisk losetup mkfs.vfat mkfs.ext4 rsync chroot grub-mkstandalone blkid stat findmnt

[ -n "$DISK" ] || die "falta --disk (el instalador nunca elige un disco automáticamente)"

# Absolutizar rutas YA, antes de cualquier cd/montaje/chroot: sobre drvfs (WSL)
# el cwd puede quedar inválido en medio de la instalación (`getcwd() failed`),
# y entonces una ruta relativa deja de existir para parted/losetup/rsync
# (síntoma: `losetup: ...: failed to set up loop device: No such file or directory`).
# Guardas de forma ANTES de resolver la ruta: `realpath -e` falla con un mensaje
# genérico ("no pude resolver --disk") tanto para un comodín como para un destino
# inexistente, y así la guarda de comodines quedaba inalcanzable (medido con
# tools/build/e2e-install-guards.sh). El rechazo ocurre igual; lo que cambia es
# que ahora el motivo es el correcto.
case "$DISK" in
  *'*'*|*'?'*|*'['*) die "selección ambigua: '${DISK}' contiene comodines" ;;
esac
[ -e "$DISK" ] || die "el destino no existe: ${DISK}"
DISK=$(realpath -e -- "$DISK" 2>/dev/null) || die "no pude resolver --disk a ruta absoluta: $DISK"
[ -z "$PAYLOAD" ] || PAYLOAD=$(realpath -e -- "$PAYLOAD" 2>/dev/null) || die "no pude resolver --payload a ruta absoluta"
# WORK_DIR también puede venir relativo por --work-dir: se absolutiza igual.
case "$WORK_DIR" in /*) : ;; *) WORK_DIR="$(pwd)/${WORK_DIR}" ;; esac
# Nada de este script depende del cwd: anclarlo en / evita los getcwd() fallidos.
cd / || die "no pude cambiar a /"
load_profile "$PROFILE"
[ -n "$HOSTNAME_ARG" ] || die "--hostname vacío"

# Payload por defecto: el rootfs construido por la Fase 2, si existe.
if [ -z "$PAYLOAD" ]; then
  if [ -d "$REPO_ROOT/build/work/rootfs" ]; then
    PAYLOAD="$REPO_ROOT/build/work/rootfs"
  else
    die "no hay payload: pasá --payload RUTA o construí el rootfs con tools/build/build.sh"
  fi
fi

# Contraseña: por variable de entorno o por stdin (sin eco, sin log).
PASSWORD=
if [ -n "$PASSWORD_ENV" ]; then
  PASSWORD="${!PASSWORD_ENV:-}"
fi
if [ -z "$PASSWORD" ]; then
  if [ -t 0 ]; then
    printf 'Contraseña para %s: ' "$USER_NAME"
    IFS= read -rs PASSWORD; echo
    printf 'Repetir contraseña: '
    local_confirm=; IFS= read -rs local_confirm; echo
    [ "$PASSWORD" = "$local_confirm" ] || die "las contraseñas no coinciden"
  else
    die "sin contraseña: exportá ORION_INSTALL_PASSWORD y pasá --password-env ORION_INSTALL_PASSWORD"
  fi
fi
[ "${#PASSWORD}" -ge 4 ] || die "contraseña demasiado corta (mínimo 4 caracteres)"
cleanup_secret() { PASSWORD=; }

mkdir -p "$WORK_DIR"

# --- guardas y confirmación -------------------------------------------------
guard_target "$DISK"
confirm_destructive "$DISK" "$CONFIRMED"

# --- particionado -----------------------------------------------------------
plan_partitions "$DISK" "${ORION_ESP_SIZE_MB:-512}" "$SWAP_MIB"
INSTALL_START=$(date +%s)
trap 'cleanup_secret; unmount_target' EXIT INT TERM

create_partitions "$DISK"
format_partitions "$DISK"
mount_target "$DISK"

# --- sistema ---------------------------------------------------------------
copy_payload "$PAYLOAD"
bind_mounts
configure_identity "$HOSTNAME_ARG" "$PROFILE"
configure_user "$USER_NAME" "$PASSWORD"
cleanup_secret
configure_services "${PRE_ENABLE_SERVICES:-}" "${PRE_DISABLE_SERVICES:-}"
apply_security_baseline "$PROFILE" "$ENABLE_SSH" "${PRE_NETWORK_POLICY:-desktop}"
install_bootloader
unmount_target
trap - EXIT INT TERM

INSTALL_SECONDS=$(( $(date +%s) - INSTALL_START ))
step "instalación completa en ${INSTALL_SECONDS}s"
cat <<EOF
INSTALL_OK
disk=${DISK}
profile=${PROFILE}
hostname=${HOSTNAME_ARG}
user=${USER_NAME}
kernel=${KERNEL_VERSION}
esp_mib=${part_esp_mb}
swap_mib=${part_swap_mib}
firewall_applied=${FIREWALL_APPLIED:-0}
apparmor_available=${APPARMOR_AVAILABLE:-0}
ssh_enabled=${SSH_ENABLED:-0}
EOF
