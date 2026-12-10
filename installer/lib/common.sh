#!/usr/bin/env bash
# ORION OS — utilidades comunes del instalador (Fase 3).
# Se incluye con: . "$(dirname "$0")/lib/common.sh"
#
# Reglas duras de esta librería:
#   - Nunca escribe una contraseña en disco ni en el log.
#   - Rechaza discos físicos: sólo archivos de disco virtual o dispositivos loop.
#   - Toda función que falla llama a die() con código de salida distinto de 0.
set -euo pipefail

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "${INSTALLER_DIR}/.." && pwd)"
ORION_VERSION="$(cat "${REPO_ROOT}/VERSION" 2>/dev/null || echo 0.0.0)"
ORION_ARCH="${ORION_ARCH:-amd64}"
ORION_LABEL_ESP="${ORION_LABEL_ESP:-ORIONESP}"
ORION_LABEL_ROOT="${ORION_LABEL_ROOT:-ORIONROOT}"

log()  { printf '[orion-install] %s\n' "$*"; }
step() { printf '\n==> %s\n' "$*"; }
warn() { printf '[orion-install] AVISO: %s\n' "$*" >&2; }
die()  { printf '[orion-install] ERROR: %s\n' "$*" >&2; exit 1; }

require_root() {
  [ "$(id -u)" -eq 0 ] || die "requiere root (montajes, chroot y formateo). Usá sudo."
}

require_cmd() {
  local missing=()
  for c in "$@"; do command -v "$c" >/dev/null 2>&1 || missing+=("$c"); done
  if [ "${#missing[@]}" -gt 0 ]; then
    die "faltan dependencias: ${missing[*]} — ver docs/development/INSTALLATION-GUIDE.md"
  fi
}

# --- perfiles ---------------------------------------------------------------

# load_profile <desktop|server> → exporta PRE_<CLAVE> por cada clave del .conf
load_profile() {
  local name=$1
  local file="${INSTALLER_DIR}/profiles/${name}.conf"
  [ -f "$file" ] || die "perfil inexistente: ${file}"
  local line key value
  while IFS= read -r line; do
    case "$line" in ''|'#'*) continue ;; esac
    key="${line%%=*}"
    value="${line#*=}"
    [ -n "$key" ] || continue
    # Sólo claves en mayúsculas: evita inyectar variables arbitrarias al entorno.
    case "$key" in *[!A-Z0-9_]*) die "clave inválida en ${file}: ${key}" ;; esac
    export "PRE_${key}=${value}"
  done < "$file"
  [ -n "${PRE_PROFILE_NAME:-}" ] || die "${file} sin PROFILE_NAME"
  log "perfil: ${PRE_PROFILE_NAME} (${PRE_DESCRIPTION:-sin descripción})"
}

profile_list() {
  local f
  for f in "${INSTALLER_DIR}"/profiles/*.conf; do
    [ -f "$f" ] || continue
    basename "$f" .conf
  done
}

# --- protección contra operaciones destructivas -----------------------------

# disk_info <destino> → imprime modelo/tamaño/particiones. Sólo lee.
disk_info() {
  local target=$1
  if [ -b "$target" ]; then
    lsblk -dno NAME,MODEL,SIZE,TYPE "$target" 2>/dev/null || true
    lsblk -no NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT "$target" 2>/dev/null || true
  else
    printf 'archivo de disco virtual: %s (%s)\n' "$target" "$(du -h --apparent-size "$target" | cut -f1)"
    sgdisk -p "$target" 2>/dev/null | sed -n '1,12p' || printf '(sin tabla GPT: se creará una)\n'
  fi
}

# guard_target <destino> — aborta si el destino no es un disco virtual desechable.
# Acepta: archivo regular bajo una ruta explícita, o un /dev/loopN.
# Rechaza: cualquier disco físico (/dev/sd*, /dev/nvme*, /dev/vd* real, /dev/mmcblk*).
guard_target() {
  local target=$1
  [ -n "$target" ] || die "no se indicó disco destino (--disk RUTA)"
  case "$target" in *'*'*|*'?'*|*'['*) die "selección ambigua: '${target}' contiene comodines" ;; esac
  [ -e "$target" ] || die "el destino no existe: ${target}"

  if [ -b "$target" ]; then
    case "$target" in
      /dev/loop*) : ;;
      *)
        # Un dispositivo de bloque real sólo se acepta con doble opt-in explícito:
        # --allow-physical-disk Y la variable ORION_I_KNOW_THIS_ERASES_DATA=1.
        if [ "${ORION_ALLOW_PHYSICAL_DISK:-0}" = "1" ] && [ "${ORION_I_KNOW_THIS_ERASES_DATA:-0}" = "1" ]; then
          warn "se permitió un disco físico por doble opt-in: ${target}"
        else
          die "destino es un disco físico (${target}): el instalador sólo escribe discos virtuales. Ver docs/development/INSTALLATION-GUIDE.md"
        fi
        ;;
    esac
    # Un disco con el sistema en uso nunca es un destino válido.
    # El chequeo anterior era `findmnt ... ; then : ; fi`: no hacía nada, así que
    # un disco del que cuelga / pasaba la guarda. Ahora se compara el origen real
    # del rootfs contra el destino y sus particiones.
    _root_src=$(findmnt -no SOURCE -T / 2>/dev/null || true)
    if [ -n "$_root_src" ]; then
      case "$_root_src" in
        "$target"|"$target"[0-9]*|"$target"p[0-9]*)
          die "el destino contiene el sistema en uso (${_root_src}): elegí otro disco" ;;
      esac
    fi
    if lsblk -no MOUNTPOINT "$target" 2>/dev/null | grep -qv '^$'; then
      die "el destino tiene particiones montadas: ${target}"
    fi
  elif [ -f "$target" ]; then
    : # archivo de disco virtual: camino esperado de las pruebas automatizadas
  else
    die "destino no soportado (ni bloque ni archivo regular): ${target}"
  fi
}

# confirm_destructive <destino> <si|no> — imprime el resumen y exige consentimiento.
# En modo no interactivo exige --yes; en interactivo exige escribir la ruta exacta.
confirm_destructive() {
  local target=$1 confirmed=$2
  step "RESUMEN DE LA OPERACIÓN (DESTRUCTIVA)"
  echo "  Destino   : ${target}"
  disk_info "$target"
  echo "  Acción    : se creará una tabla GPT nueva y se borrará TODO el contenido"
  echo "              del destino (particiones, sistemas de archivos y datos)."
  echo "  Resultado : partición EFI (FAT32, ${ORION_LABEL_ESP}) + raíz ext4 (${ORION_LABEL_ROOT})"
  [ "${ORION_SWAP_MIB:-0}" != "0" ] && echo "              + swap ${ORION_SWAP_MIB} MiB"
  echo
  if [ "$confirmed" != "yes" ]; then
    die "operación no confirmada: pasá --yes junto con --disk (no hay confirmación implícita)"
  fi
  if [ -t 0 ]; then
    printf 'Para continuar escribí la ruta exacta del destino (%s): ' "$target"
    local typed; IFS= read -r typed
    [ "$typed" = "$target" ] || die "confirmación no coincide: se aborta sin tocar el disco"
  fi
  log "confirmación aceptada para ${target}"
}

# --- geometría --------------------------------------------------------------

part_start() { sgdisk -i "$1" "$2" | awk '$0 ~ "First sector:" {print $3}'; }
part_last()  { sgdisk -i "$1" "$2" | awk '$0 ~ "Last sector:"  {print $3}'; }

# attach_part <imagen> <n> → imprime el /dev/loopN de esa partición
attach_part() {
  local img=$1 idx=$2
  local first last off len
  # `losetup` devuelve "failed to set up loop device: No such file or directory"
  # (ENOENT) cuando el ARCHIVO de respaldo no se puede abrir, no cuando falta
  # /dev/loopN. Sobre drvfs/WSL el cwd puede quedar inválido
  # (`getcwd() failed`), así que una ruta relativa deja de resolver a mitad de
  # la instalación. Resolvemos a absoluta acá y fallamos con un mensaje útil.
  img=$(realpath -e -- "$img" 2>/dev/null) || img=
  [ -n "$img" ] || die "no pude resolver la imagen de disco (ruta relativa con cwd inválido): $1"
  # El destino puede ser un archivo de imagen (--disk foo.img) o un dispositivo
  # de bloque ya asociado (E2E con --disk-kind loop → /dev/loopN). Con `[ -f ]`
  # el caso bloque moría con "la imagen de disco desapareció antes del losetup",
  # que era falso: el loop existía y `[ -f ]` da NO sobre un nodo de bloque.
  # Medido en la corrida E2E del 2026-12-10 (losetup 1/3, 2/3 y 3/3 fallidos).
  [ -f "$img" ] || [ -b "$img" ] \
    || die "el destino no es ni una imagen de disco ni un dispositivo de bloque: ${img}"
  first=$(part_start "$idx" "$img"); last=$(part_last "$idx" "$img")
  [ -n "$first" ] && [ -n "$last" ] || die "no pude leer la geometría de la partición ${idx} en ${img}"
  off=$(( first * 512 )); len=$(( (last - first + 1) * 512 ))
  losetup --find --show --offset "$off" --sizelimit "$len" "$img"
}

mib_ceil() { echo $(( ($1 + 1048575) / 1048576 )); }
