#!/usr/bin/env bash
# ORION OS — creación del esquema de particiones del instalador (Fase 3).
# Incluido por installer/orion-install.sh. No se invoca solo.
#
# Esquema implementado (ver docs/architecture/INSTALLER-ARCHITECTURE.md):
#   p1  EFI System Partition  FAT32  etiqueta ORIONESP    (1 MiB → 1+ESP MiB)
#   p2  raíz                 ext4   etiqueta ORIONROOT   (resto, menos swap)
#   p3  swap (opcional)      swap   etiqueta ORIONSWAP   (sólo si ORION_SWAP_MIB > 0)
#
# Se reutilizan parted/sgdisk (no se escribe un particionador propio) y se monta
# cada partición con un loop device de offset/sizelimit: es el mismo mecanismo
# que usa build-disk-image.sh y funciona sin udev/partscan (WSL2, contenedores).

MNT_TARGET="${MNT_TARGET:-/mnt/orion-install}"

plan_partitions() {
  local target=$1 esp_mb=$2 swap_mib=$3
  local img_bytes total_mib
  if [ -f "$target" ]; then
    img_bytes=$(stat -c %s "$target")
  else
    img_bytes=$(blockdev --getsize64 "$target")
  fi
  total_mib=$(( img_bytes / 1048576 ))
  [ "$total_mib" -ge "${PRE_MIN_DISK_MIB:-4096}" ] \
    || die "disco demasiado pequeño: ${total_mib} MiB (mínimo del perfil: ${PRE_MIN_DISK_MIB} MiB)"
  PART_ESP_START=1
  PART_ESP_END=$(( 1 + esp_mb ))
  if [ "$swap_mib" -gt 0 ]; then
    PART_SWAP_START=$(( total_mib - swap_mib ))
    PART_ROOT_END=$(( PART_SWAP_START - 1 ))
  else
    PART_SWAP_START=0
    PART_ROOT_END=0   # 0 = hasta el final del disco (100%)
  fi
  part_esp_mb=$esp_mb
  part_swap_mib=$swap_mib
  part_total_mib=$total_mib
  log "plan: total=${total_mib}MiB esp=${esp_mb}MiB swap=${swap_mib}MiB"
}

create_partitions() {
  local target=$1
  step "creando tabla GPT y particiones en ${target}"
  wipefs -a "$target" >/dev/null 2>&1 || true
  parted -s --align optimal "$target" mklabel gpt
  parted -s --align optimal "$target" mkpart ESP fat32 "${PART_ESP_START}MiB" "${PART_ESP_END}MiB"
  parted -s --align optimal "$target" set 1 esp on
  parted -s "$target" name 1 "${ORION_LABEL_ESP}"
  if [ "$part_swap_mib" -gt 0 ]; then
    parted -s --align optimal "$target" mkpart root ext4 "${PART_ESP_END}MiB" "${PART_ROOT_END}MiB"
    parted -s --align optimal "$target" mkpart swap linux-swap "${PART_SWAP_START}MiB" 100%
    parted -s "$target" name 2 "${ORION_LABEL_ROOT}"
    parted -s "$target" name 3 "${ORION_LABEL_SWAP:-ORIONSWAP}"
  else
    parted -s --align optimal "$target" mkpart root ext4 "${PART_ESP_END}MiB" 100%
    parted -s "$target" name 2 "${ORION_LABEL_ROOT}"
  fi
  # Backup GPT al final del archivo: sin esto sgdisk/parted avisan de tabla corrupta.
  sgdisk --move-second-header "$target" >/dev/null
  PART_COUNT=$([ "$part_swap_mib" -gt 0 ] && echo 3 || echo 2)
  log "GPT creada con ${PART_COUNT} particiones"
}

# ensure_blkdev <dev> — garantiza que el nodo de bloque existe antes de usarlo.
# En WSL el systemd del host recicla /dev/loopN: entre mkfs y mount el nodo puede
# desaparecer y `mount` devuelve ENOENT (que parece un FS corrupto y no lo es).
# Idempotente: si ya es un dispositivo de bloque no toca nada.
ensure_blkdev() {
  local dev=$1 idx
  [ -b "$dev" ] && return 0
  case "$dev" in
    /dev/loop*)
      idx=${dev#/dev/loop}
      case "$idx" in *[!0-9]*|'') return 1 ;; esac
      mknod "$dev" b 7 "$idx" 2>/dev/null || true
      ;;
    *) return 1 ;;
  esac
  [ -b "$dev" ]
}

# ensure_loop_ready — deja el kernel listo para asociar archivos a loop devices.
# En contenedores/chroots mínimos falta el módulo y/o los nodos en /dev, y
# `losetup` falla con "failed to set up loop device: No such file or directory"
# (que parece un problema del archivo .img y en realidad es de /dev).
ensure_loop_ready() {
  modprobe loop >/dev/null 2>&1 || true
  local i
  for i in $(seq 0 15); do
    [ -e "/dev/loop${i}" ] || mknod "/dev/loop${i}" b 7 "$i" 2>/dev/null || true
  done
  losetup -f >/dev/null 2>&1
}

# attach_part_retry <img> <idx> — attach_part con reintento: si la asociación
# falla se recrean los nodos y se vuelve a probar. Evita abortar la instalación
# por una carrera con udev al aparecer el loop recién creado.
attach_part_retry() {
  local target=$1 idx=$2 out attempt
  ensure_loop_ready || die "no hay loop devices disponibles (modprobe loop / mknod /dev/loop*)"
  for attempt in 1 2 3; do
    if out=$(attach_part "$target" "$idx"); then
      printf '%s\n' "$out"
      return 0
    fi
    warn "losetup intento ${attempt}/3 falló (partición ${idx}); recreando nodos"
    ensure_loop_ready || true
    sleep 0.3
  done
  return 1
}

format_partitions() {
  local target=$1
  step "formateando particiones"
  LOOP_ESP=$(attach_part_retry "$target" 1) || die "losetup falló en la ESP"
  LOOP_ROOT=$(attach_part_retry "$target" 2) || die "losetup falló en la raíz"
  mkfs.vfat -F 32 -n "${ORION_LABEL_ESP}" "$LOOP_ESP" >/dev/null || die "mkfs.vfat falló"
  mkfs.ext4 -q -F -L "${ORION_LABEL_ROOT}" -m 1 "$LOOP_ROOT" || die "mkfs.ext4 falló"
  if [ "$part_swap_mib" -gt 0 ]; then
    LOOP_SWAP=$(attach_part_retry "$target" 3) || die "losetup falló en el swap"
    mkswap -L "${ORION_LABEL_SWAP:-ORIONSWAP}" "$LOOP_SWAP" >/dev/null || die "mkswap falló"
    log "swap: $(basename "$LOOP_SWAP") (${part_swap_mib} MiB)"
  fi
  log "esp: $(basename "$LOOP_ESP")  root: $(basename "$LOOP_ROOT")"
}

# force_unmount <dir> — desmonta el árbol completo (hijos primero) y, si algún
# proceso mantiene el punto de montaje (una instalación anterior interrumpida),
# cae a umount -l para no bloquear la instalación nueva.
force_unmount() {
  local dir=$1 m
  mountpoint -q "$dir" || return 0
  while read -r m; do
    [ -n "$m" ] || continue
    umount "$m" 2>/dev/null || umount -l "$m" 2>/dev/null || true
  done < <(findmnt -R -n -o TARGET --target "$dir" 2>/dev/null | tac)
  umount "$dir" 2>/dev/null || umount -l "$dir" 2>/dev/null || true
  mountpoint -q "$dir" && warn "no se pudo liberar ${dir} (sigue montado)"
  return 0
}

# mount_dev <dev> <dir> <descripción> — monta reintentando si el nodo desapareció.
# Sin esto, una carrera con udev aborta la instalación después de haber
# formateado (el disco queda a medias y el mensaje engaña: "No such file or
# directory" sobre un loop device que sí existía al formatear).
mount_dev() {
  local dev=$1 dir=$2 what=$3 out attempt
  for attempt in 1 2 3; do
    ensure_blkdev "$dev" || die "el nodo ${dev} no existe (${what})"
    # El ENOENT de mount(2) también aparece cuando el PUNTO DE MONTAJE
    # desapareció: en WSL2 `/mnt` es donde se cuelgan las unidades de Windows y
    # se desmonta bajo carga, llevándose el directorio. Recrearlo cuesta nada y
    # evita abortar por un árbol que se movió debajo.
    [ -d "$dir" ] || mkdir -p "$dir" 2>/dev/null || true
    if out=$(mount "$dev" "$dir" 2>&1); then
      return 0
    fi
    warn "mount ${what} intento ${attempt}/3 falló: ${out}"
    sleep 0.3
  done
  die "no pude montar ${what} (${dev}): ${out}"
}

mount_target() {
  local target=$1
  step "montando el destino en ${MNT_TARGET}"
  # mkdir sin comprobar el rc produce un error engañoso: si el punto de montaje
  # no se crea, mount(2) devuelve ENOENT y el mensaje habla de "no pude montar
  # la raíz" (medido en el E2E: tres intentos fallidos sobre /mnt/orion-install).
  mkdir -p "$MNT_TARGET" || die "no pude crear el punto de montaje ${MNT_TARGET}"
  [ -d "$MNT_TARGET" ] || die "${MNT_TARGET} existe pero no es un directorio: no se puede montar ahí"
  force_unmount "$MNT_TARGET"
  # Diagnóstico permanente: si mount(2) devuelve ENOENT hay que saber si el que
  # falta es el punto de montaje o el device. Sin esto el mensaje de util-linux
  # ("No such file or directory") no distingue entre los dos.
  log "diag: target=[$(ls -ld "$MNT_TARGET" 2>&1)] dev=[$(ls -l "$LOOP_ROOT" 2>&1)] block=$([ -b "$LOOP_ROOT" ] && echo si || echo no)"
  mount_dev "$LOOP_ROOT" "$MNT_TARGET" "la raíz"
  install -d "${MNT_TARGET}/boot/efi"
  mount_dev "$LOOP_ESP" "${MNT_TARGET}/boot/efi" "la ESP"
  if [ -n "${LOOP_SWAP:-}" ]; then
    mkdir -p "${MNT_TARGET}/swapfile-mnt" 2>/dev/null || true
    # El swap se activa en el sistema instalado vía /etc/fstab por LABEL; no se
    # monta aquí para no dejar el swap activo en el host durante la instalación.
  fi
  log "montado: raíz=$(basename "$LOOP_ROOT") esp=$(basename "$LOOP_ESP")"
}

unmount_target() {
  set +e
  for d in "${MNT_TARGET}/dev/pts" "${MNT_TARGET}/dev" "${MNT_TARGET}/proc" "${MNT_TARGET}/sys" "${MNT_TARGET}/run"; do
    mountpoint -q "$d" && umount "$d"
  done
  mountpoint -q "${MNT_TARGET}/boot/efi" && umount "${MNT_TARGET}/boot/efi"
  force_unmount "$MNT_TARGET"
  [ -n "${LOOP_SWAP:-}" ] && { losetup -d "$LOOP_SWAP"; LOOP_SWAP=""; }
  [ -n "${LOOP_ESP:-}" ]  && { losetup -d "$LOOP_ESP";  LOOP_ESP=""; }
  [ -n "${LOOP_ROOT:-}" ] && { losetup -d "$LOOP_ROOT"; LOOP_ROOT=""; }
  return 0
}
