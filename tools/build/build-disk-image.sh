#!/usr/bin/env bash
# ORION OS — empaqueta el rootfs en una imagen de disco GPT/UEFI arrancable (Etapa 2.3).
# Requiere que build-base-image.sh se haya ejecutado (build/work/rootfs).
# Salida: build/out/orion-os-<ver>-<arch>.img (+ .sha256), particiones:
#   p1: EFI System Partition (FAT32, etiqueta ORIONESP)  1 MiB → 1+ESP
#   p2: raíz ext4 (etiqueta ORIONROOT)                   resto
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

require_root "$@"
require_cmd parted sgdisk losetup mkfs.vfat mkfs.ext4 grub-mkstandalone blkid sha256sum

[ -d "$ORION_ROOTFS" ] || die "falta ${ORION_ROOTFS}: corré primero build-base-image.sh"

IMG="${ORION_OUT}/${ORION_IMAGE_BASENAME}.img"
LOOP_ESP=""
LOOP_ROOT=""
MNT_ROOT="${ORION_WORK}/mnt-root"
MNT_ESP="${ORION_WORK}/mnt-esp"

cleanup() {
  # Propagacion explicita del status: bash ya conserva el status previo a traves
  # de un trap EXIT (un `return 0` NO lo pisa), pero el trap corre comandos
  # (umount/losetup/restore_dirty) y capturar $? en la PRIMERA linea + `exit "$rc"`
  # deja la intencion a la vista y no depende de esa sutileza.
  rc=$?
  set +e
  mountpoint -q "${MNT_ROOT}/boot/efi" && umount "${MNT_ROOT}/boot/efi"
  mountpoint -q "$MNT_ESP" && umount "$MNT_ESP"
  for d in dev/pts dev proc sys; do mountpoint -q "${MNT_ROOT}/$d" && umount "${MNT_ROOT}/$d"; done
  mountpoint -q "$MNT_ROOT" && umount "$MNT_ROOT"
  [ -n "$LOOP_ESP" ] && losetup -d "$LOOP_ESP"
  [ -n "$LOOP_ROOT" ] && losetup -d "$LOOP_ROOT"
  type restore_dirty >/dev/null 2>&1 && restore_dirty
  exit "$rc"
}
trap cleanup EXIT INT TERM

step "dimensionando la imagen"
root_mb=$(( $(mib_ceil "$(du -sb "$ORION_ROOTFS" | cut -f1)") + ORION_ROOT_EXTRA_MB ))
esp_mb=${ORION_ESP_SIZE_MB}
total_mb=$(( 1 + esp_mb + root_mb ))
log "ESP=${esp_mb}MiB raíz=${root_mb}MiB total=${total_mb}MiB → ${IMG}"

mkdir -p "$ORION_OUT" "$MNT_ROOT" "$MNT_ESP"
rm -f "$IMG"
truncate -s "${total_mb}M" "$IMG"

step "tabla GPT"
parted -s --align optimal "$IMG" mklabel gpt
parted -s --align optimal "$IMG" mkpart ESP fat32 1MiB "$(( 1 + esp_mb ))MiB"
parted -s --align optimal "$IMG" set 1 esp on
parted -s --align optimal "$IMG" mkpart root ext4 "$(( 1 + esp_mb ))MiB" 100%
parted -s "$IMG" name 1 "${ORION_LABEL_ESP}"
parted -s "$IMG" name 2 "${ORION_LABEL_ROOT}"
# La GPT de respaldo se escribe al final del archivo; se relocaliza explícitamente
# para que parted/sgdisk no reporten "backup GPT table is corrupt" al reimprimir.
sgdisk --move-second-header "$IMG" >/dev/null

# Se usan dispositivos loop con offset/sizelimit por partición: no depende de que
# el kernel escanee la tabla GPT del archivo (WSL2 no trae udev/partscan fiable).
# La geometría se toma de la GPT recién escrita (sectores, 512 B): parted alinea a
# 1 MiB y redondea, así que calcular el tamaño a mano dejaba el FS ext4 más grande
# que la partición real y GRUB no podía montarlo ("unknown filesystem" → rescue).
part_field() { sgdisk -i "$1" "$IMG" | awk -v k="$2" '$0 ~ k" sector:" {print $3}'; }
esp_start=$(part_field 1 First); esp_end=$(part_field 1 Last)
root_start=$(part_field 2 First); root_end=$(part_field 2 Last)
[ -n "$esp_start" ] && [ -n "$root_start" ] || die "no pude leer la geometría de la GPT"

step "dispositivos de bloqueo (offset por partición)"
esp_off=$(( esp_start * 512 ))
esp_len=$(( (esp_end - esp_start + 1) * 512 ))
root_off=$(( root_start * 512 ))
root_len=$(( (root_end - root_start + 1) * 512 ))
root_mib_real=$(( root_len / 1048576 ))
rootfs_mib=$(mib_ceil "$(du -sb "$ORION_ROOTFS" | cut -f1)")
[ "$rootfs_mib" -le "$root_mib_real" ] \
  || die "el rootfs (${rootfs_mib}MiB) no entra en la partición raíz (${root_mib_real}MiB)"
log "raíz real: offset=${root_off} len=${root_len} (${root_mib_real}MiB) uso=${rootfs_mib}MiB"
LOOP_ESP=$(losetup --find --show --offset "$esp_off" --sizelimit "$esp_len" "$IMG") \
  || die "losetup falló en la ESP (¿módulo loop disponible?)"
LOOP_ROOT=$(losetup --find --show --offset "$root_off" --sizelimit "$root_len" "$IMG") \
  || die "losetup falló en la raíz"
log "esp: ${LOOP_ESP} (off=${esp_off} len=${esp_len})  root: ${LOOP_ROOT} (off=${root_off} len=${root_len})"

step "formateando"
mkfs.vfat -F 32 -n "${ORION_LABEL_ESP}" "$LOOP_ESP" >/dev/null

step "copiando rootfs"
# mke2fs -d escribe el arbol de $ORION_ROOTFS directo al fs de la particion, sin
# montar: un solo pase secuencial por libext2fs. Montar + rsync/tar + sync desde
# el guest de WSL2 reiniciaba la VM a mitad del copiado (5 corridas, siempre en
# usr/); aca no hay page cache intermedio ni doble indireccion loop->ext4->VHD.
mkfs.ext4 -q -F -L "${ORION_LABEL_ROOT}" -m 1 -d "${ORION_ROOTFS}" "$LOOP_ROOT" \
  || die "mke2fs -d fallo escribiendo el rootfs"
log "rootfs escrito: $(du -sh "$ORION_ROOTFS" | cut -f1)"
mount "$LOOP_ROOT" "$MNT_ROOT"
install -d "${MNT_ROOT}/boot/efi"
mount "$LOOP_ESP" "${MNT_ROOT}/boot/efi"
log "rootfs copiado: $(du -sh "$MNT_ROOT" | cut -f1)"

step "config de GRUB (determinística, sin depender de grub-probe)"
# grub-mkconfig dentro del chroot generaba un grub.cfg vacío y grub-install dejaba
# la ESP sin /grub/*.mod ni config → GRUB caía en rescue "no such device". Acá la
# config se escribe a mano (root por LABEL, que es lo que usa /etc/fstab) y se
# embebe en un standalone, así el arranque no depende de módulos externos.
# `|| kver=` es obligatorio: bajo set -e + pipefail el `ls` de un directorio
# inexistente abortaba la asignacion y el script moria ANTES del die de abajo,
# asi que el operador nunca veia el motivo real del fallo.
kver=$(ls "$ORION_ROOTFS/lib/modules" 2>/dev/null | sort -V | tail -n1) || kver=
[ -n "$kver" ] || die "no hay kernel instalado en ${ORION_ROOTFS}/lib/modules (rootfs incompleto: corre build-base-image.sh)"
[ -f "${MNT_ROOT}/boot/vmlinuz-${kver}" ] || die "falta /boot/vmlinuz-${kver} en la imagen"
[ -f "${MNT_ROOT}/boot/initrd.img-${kver}" ] || die "falta /boot/initrd.img-${kver} en la imagen"
KCMDLINE="${ORION_KERNEL_CMDLINE:-ro quiet console=tty0 console=ttyS0,115200n8 loglevel=6}"
CFG="${ORION_WORK}/boot/grub.cfg"
install -d "$(dirname "$CFG")"
cat > "$CFG" <<EOF
# ORION OS ${ORION_VERSION} — generado por tools/build/build-disk-image.sh
set default=0
set timeout=${ORION_BOOT_TIMEOUT:-3}
insmod part_gpt
insmod fat
insmod ext2
insmod search_label
search --no-floppy --label --set=root ${ORION_LABEL_ROOT}

menuentry 'ORION OS ${ORION_VERSION} (${kver})' --class orion {
  linux /boot/vmlinuz-${kver} root=LABEL=${ORION_LABEL_ROOT} ${KCMDLINE}
  initrd /boot/initrd.img-${kver}
}
menuentry 'ORION OS ${ORION_VERSION} (recovery, single user)' --class recovery {
  linux /boot/vmlinuz-${kver} root=LABEL=${ORION_LABEL_ROOT} single console=tty0 console=ttyS0,115200n8
  initrd /boot/initrd.img-${kver}
}
EOF
log "kernel: ${kver} — config escrita en ${CFG}"

step "instalando GRUB (x86_64-efi standalone → /EFI/BOOT/BOOTX64.EFI)"
# La ESP real está montada en ${MNT_ROOT}/boot/efi: apuntar a otro directorio deja
# la imagen sin cargador EFI (y el firmware UEFI no arranca nada).
ESP_MNT="${MNT_ROOT}/boot/efi"
mountpoint -q "$ESP_MNT" || die "la ESP no está montada en ${ESP_MNT}"
install -d "${ESP_MNT}/EFI/BOOT" "${ESP_MNT}/grub" "${MNT_ROOT}/boot/grub"
grub-mkstandalone -O x86_64-efi \
  -o "${ESP_MNT}/EFI/BOOT/BOOTX64.EFI" \
  --locales= --themes= --fonts= \
  "boot/grub/grub.cfg=${CFG}"
[ -f "${ESP_MNT}/EFI/BOOT/BOOTX64.EFI" ] || die "no se generó BOOTX64.EFI"
install -m 0644 "$CFG" "${ESP_MNT}/grub/grub.cfg"
install -m 0644 "$CFG" "${MNT_ROOT}/boot/grub/grub.cfg"
sync

step "cerrando imagen"
sync
umount "${MNT_ROOT}/boot/efi"
umount "$MNT_ROOT"
losetup -d "$LOOP_ESP"; LOOP_ESP=""
losetup -d "$LOOP_ROOT"; LOOP_ROOT=""

write_checksum "$IMG"
parted -s "$IMG" unit MiB print > "${IMG}.layout.txt"
write_manifest "${ORION_OUT}/${ORION_IMAGE_BASENAME}.manifest" \
  "image=$(basename "$IMG")" \
  "image_bytes=$(file_size "$IMG")" \
  "sha256=$(cut -d' ' -f1 "${IMG}.sha256")" \
  "esp_mib=${esp_mb}" \
  "root_mib=${root_mb}" \
  "esp_mounted_once=1"
log "imagen: ${IMG} ($(du -h "$IMG" | cut -f1))"
log "sha256: $(cut -d' ' -f1 "${IMG}.sha256")"
