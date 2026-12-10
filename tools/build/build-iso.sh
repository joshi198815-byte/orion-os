#!/usr/bin/env bash
# ORION OS — construye una ISO live híbrida (BIOS + UEFI) a partir de un rootfs.
#
# H1 de docs/roadmap/PLAN-PRODUCTO-2026-12-10.md: hoy solo existen .img de disco.
# Esta ISO arranca en QEMU/USB y es la base de la instalación desde USB.
#
# Fuente del rootfs, en orden de preferencia:
#   1. --from-rootfs DIR   (rootfs ya preparado)
#   2. --from-image IMG    (extrae la partición ORIONROOT del .img de build-disk-image.sh)
#   3. build-base-image.sh (lo construye; lento)
#
# Uso:
#   sudo tools/build/build-iso.sh                       # autodetecta la imagen más reciente
#   sudo tools/build/build-iso.sh --from-image build/out-graphical/orion-os-0.1.0-amd64.img
#
# Salida: ${ORION_OUT}/${ORION_IMAGE_BASENAME}.iso (+ .sha256, .manifest, .iso.layout.txt)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

SRC_ROOTFS=""
SRC_IMAGE=""

# --- 0. scratch POSIX -------------------------------------------------------
# Medido en WSL2: si el rootfs live se arma sobre /mnt/c (drvfs) el `tar -xpf`
# muere con "Cannot mknod" y el chroot hereda owners falsos. El árbol de trabajo
# debe estar en un fs con mknod real; la ISO final sí puede quedar en ORION_OUT.
fs_type_of() { findmnt -no FSTYPE -T "$1" 2>/dev/null || echo unknown; }

SCRATCH="${ORION_LIVE_DIR:-}"
if [ -z "$SCRATCH" ]; then
  case "$(fs_type_of "$ORION_WORK")" in
    drvfs|9p|vfat|exfat|msdos|ntfs|fuseblk|cifs|smb3)
      SCRATCH="/var/tmp/orion-live-iso" ;;
    *)
      SCRATCH="$ORION_WORK" ;;
  esac
fi
mkdir -p "$SCRATCH" || die "no pude crear el scratch $SCRATCH"
case "$(fs_type_of "$SCRATCH")" in
  drvfs|9p|vfat|exfat|msdos|ntfs|fuseblk|cifs|smb3)
    die "el scratch $SCRATCH está en $(fs_type_of "$SCRATCH"), sin mknod real; exportá ORION_LIVE_DIR a un fs POSIX (ej. /var/tmp)" ;;
esac

LIVE_ROOT="${SCRATCH}/live-rootfs"
ISO_STAGE="${SCRATCH}/iso-stage"
ISO_NAME="${ORION_IMAGE_BASENAME}.iso"
ISO_PATH="${ORION_OUT}/${ISO_NAME}"
LOOP_DEV=""

usage() { sed -n '2,20p' "${BASH_SOURCE[0]}"; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --from-rootfs) SRC_ROOTFS="${2:?}"; shift 2 ;;
    --from-image)  SRC_IMAGE="${2:?}";  shift 2 ;;
    -h|--help)     usage 0 ;;
    *) die "flag desconocida: $1 (ver --help)" ;;
  esac
done

require_root "$*"
require_cmd mmdebstrap mksquashfs xorriso cpio gzip grub-mkrescue mtools file

mkdir -p "$ORION_OUT" "$ORION_WORK"

# --- 1. resolver la fuente del rootfs ---------------------------------------
step "origen del rootfs"
if [ -z "$SRC_ROOTFS" ] && [ -z "$SRC_IMAGE" ]; then
  # Preferencia: la imagen MÁS RECIENTE (out-graphical suele ser la del escritorio).
  # Ojo: la raíz del repo tiene espacios ("ORION OS"), así que nada de `for x in $(ls)`.
  imgs=()
  while IFS= read -r line; do imgs+=("$line"); done \
    < <(ls -1t "${ORION_ROOT_DIR}"/build/out*/orion-os-*-"${ORION_ARCH}".img 2>/dev/null)
  [ "${#imgs[@]}" -gt 0 ] || die "no hay .img en build/out*; construí uno con build-disk-image.sh o pasá --from-rootfs"
  SRC_IMAGE="${imgs[0]}"
  log "imagen autodetectada: $SRC_IMAGE"
fi

if [ -n "$SRC_ROOTFS" ]; then
  [ -d "$SRC_ROOTFS" ] || die "--from-rootfs no existe: $SRC_ROOTFS"
  [ -x "${SRC_ROOTFS}/usr/bin/apt-get" ] || die "no parece un rootfs Debian/Ubuntu: falta usr/bin/apt-get"
  log "rootfs fuente: $SRC_ROOTFS"
else
  [ -f "$SRC_IMAGE" ] || die "--from-image no existe: $SRC_IMAGE"
  log "extrayendo partición raíz de $SRC_IMAGE"
  # La partición 2 (ORIONROOT) arranca en 513MiB según el layout de build-disk-image.sh.
  layout="${SRC_IMAGE}.layout.txt"
  [ -f "$layout" ] || die "falta $layout; no puedo deducir el offset de la raíz"
  # Start de la partición 2 en MiB, medido con parted del propio build.
  start_mib=$(awk '$1=="2"{gsub(/[^0-9.]/,"",$2); print int($2)}' "$layout")
  size_mib=$(awk  '$1=="2"{gsub(/[^0-9.]/,"",$4); print int($4)}' "$layout")
  [ -n "${start_mib:-}" ] && [ -n "${size_mib:-}" ] || die "layout sin partición 2 legible: $layout"
  offset=$(( start_mib * 1048576 ))
  length=$(( size_mib  * 1048576 ))
  log "partición 2: offset=${offset} length=${length}"
  # losetup sobre drvfs (/mnt/c) no es fiable: se trabaja sobre una copia ext4.
  img_local="$SRC_IMAGE"
  case "$SRC_IMAGE" in
    /mnt/*)
      img_local="${ORION_WORK}/src-$(basename "$SRC_IMAGE")"
      if [ -f "$img_local" ] && [ "$(file_size "$img_local")" = "$(file_size "$SRC_IMAGE")" ]; then
        log "reuso la copia local completa: $img_local"
      else
        log "copiando la imagen a ${img_local}"
        cp --no-preserve=mode -f "$SRC_IMAGE" "$img_local" || die "copia del .img a ext4 falló"
        [ "$(file_size "$img_local")" = "$(file_size "$SRC_IMAGE")" ] \
          || die "copia incompleta: $(file_size "$img_local") != $(file_size "$SRC_IMAGE")"
      fi
      ;;
  esac
  LOOP_DEV=$(losetup --find --show --offset "$offset" --sizelimit "$length" "$img_local") \
    || die "losetup falló (¿módulo loop?). En WSL probá: sudo modprobe loop"
  mkdir -p "${LIVE_ROOT}.mnt"
  mount -t ext4 "$LOOP_DEV" "${LIVE_ROOT}.mnt" || die "no pude montar $LOOP_DEV"
  # Copia preservando permisos/xattrs dentro de un filesystem POSIX (nunca drvfs).
  rm -rf "$LIVE_ROOT"
  mkdir -p "$LIVE_ROOT"
  ( cd "${LIVE_ROOT}.mnt" && tar -cf - . ) | ( cd "$LIVE_ROOT" && tar -xpf - ) \
    || die "copia del rootfs falló"
  umount "${LIVE_ROOT}.mnt" || die "umount falló"
  losetup -d "$LOOP_DEV" || true
  LOOP_DEV=""
  rmdir "${LIVE_ROOT}.mnt" 2>/dev/null || true
fi

# --- 2. preparar el rootfs live ---------------------------------------------
step "adaptando el rootfs para casper (live)"
if [ -n "$SRC_ROOTFS" ]; then
  rm -rf "$LIVE_ROOT"
  mkdir -p "$LIVE_ROOT"
  cp -a "$SRC_ROOTFS"/. "$LIVE_ROOT"/ || die "copia de --from-rootfs falló"
fi
# El rootfs de disco no trae casper: sin él el initramfs no sabe montar el squashfs.
# apt dentro del chroot: montajes mínimos y sin daemon de red.
for d in dev dev/pts proc sys run; do mkdir -p "${LIVE_ROOT}/$d"; done
mount --bind /dev     "${LIVE_ROOT}/dev"
mount --bind /dev/pts "${LIVE_ROOT}/dev/pts"
mount -t proc proc    "${LIVE_ROOT}/proc"
mount -t sysfs sysfs  "${LIVE_ROOT}/sys"
# /run real: sin él, los postinst que llaman a systemd-tmpfiles/udev se cuelgan.
mount --bind /run "${LIVE_ROOT}/run" 2>/dev/null || mount -t tmpfs tmpfs "${LIVE_ROOT}/run"
# En un chroot no hay PID 1 real: policy-rc.d evita que los postinst arranquen
# servicios y queden esperando (causa real de un cuelgue de >5 min en este hito).
printf '#!/bin/sh\nexit 101\n' > "${LIVE_ROOT}/usr/sbin/policy-rc.d"
chmod +x "${LIVE_ROOT}/usr/sbin/policy-rc.d"
chroot_ready=1

cleanup_chroot() {
  for d in run dev/pts dev proc sys; do umount -R "${LIVE_ROOT}/$d" 2>/dev/null || true; done
}

on_exit() {
  local rc=$?
  if [ "${chroot_ready:-0}" = "1" ]; then cleanup_chroot; fi
  if [ -n "$LOOP_DEV" ]; then losetup -d "$LOOP_DEV" 2>/dev/null || true; fi
  exit "$rc"
}
trap on_exit EXIT

cp /etc/resolv.conf "${LIVE_ROOT}/etc/resolv.conf" 2>/dev/null || true

chroot "$LIVE_ROOT" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
  apt-get update -qq \
  -o Acquire::http::Timeout=30 -o Acquire::Retries=3 >/dev/null \
  || die "apt-get update dentro del chroot falló"
chroot "$LIVE_ROOT" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
  apt-get install -y --no-install-recommends casper \
  -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
  -o Acquire::http::Timeout=30 -o Acquire::Retries=3 \
  >/dev/null || die "no pude instalar casper en el rootfs live"
chroot "$LIVE_ROOT" ls /usr/share/initramfs-tools/scripts/casper >/dev/null 2>&1 \
  || die "casper instalado pero sin hook de initramfs (/usr/share/initramfs-tools/scripts/casper)"

# El initramfs de la imagen de disco no incluye los hooks de casper: se regenera.
kver=$(ls "${LIVE_ROOT}/lib/modules" 2>/dev/null | sort -V | tail -n1) || kver=""
[ -n "$kver" ] || die "el rootfs no tiene /lib/modules (¿imagen sin kernel? la construye build-base-image.sh)"
log "regenerando initramfs para kernel $kver"
chroot "$LIVE_ROOT" update-initramfs -u -k "$kver" >/dev/null 2>&1 \
  || die "update-initramfs falló"
[ -f "${LIVE_ROOT}/boot/initrd.img-${kver}" ] || die "no se generó boot/initrd.img-${kver}"
[ -f "${LIVE_ROOT}/boot/vmlinuz-${kver}" ]    || die "no existe boot/vmlinuz-${kver}"

cleanup_chroot
chroot_ready=0

# casper busca un usuario live; la imagen ya define ORION_USER con autologin de consola.
log "rootfs live listo ($(du -sh "$LIVE_ROOT" | cut -f1))"

# --- 3. squashfs ------------------------------------------------------------
step "comprimiendo rootfs (squashfs xz)"
rm -rf "$ISO_STAGE"
mkdir -p "${ISO_STAGE}/live" "${ISO_STAGE}/boot/grub" "${ISO_STAGE}/EFI/BOOT"
rm -f "${LIVE_ROOT}/etc/resolv.conf"
mksquashfs "$LIVE_ROOT" "${ISO_STAGE}/live/filesystem.squashfs" \
  -comp xz -noappend -no-progress -wildcards -processors "${ORION_SQUASHFS_PROCS:-4}" \
  -e 'proc/*' -e 'sys/*' -e 'dev/*' -e 'tmp/*' -e 'var/cache/apt/*' -e 'var/lib/apt/lists/*' \
  >/dev/null || die "mksquashfs falló"
[ -s "${ISO_STAGE}/live/filesystem.squashfs" ] || die "squashfs vacío"

cp -a "${LIVE_ROOT}/boot/vmlinuz-${kver}" "${ISO_STAGE}/live/vmlinuz"
cp -a "${LIVE_ROOT}/boot/initrd.img-${kver}" "${ISO_STAGE}/live/initrd.img"

# casper identifica un "live medium" por /.disk/info en la raíz del medio.
# Sin este fichero el kernel arranca, llega a casper y aborta con
# "Unable to find a medium containing a live file system" (medido en H1).
mkdir -p "${ISO_STAGE}/.disk"
printf 'ORION OS %s %s - Release %s (%s)\n' \
  "$ORION_VERSION" "$ORION_ARCH" "$ORION_ARCH" "$(date -u +%Y%m%d)" \
  > "${ISO_STAGE}/.disk/info"
printf '%s\n' "orion-live-${ORION_VERSION}-${ORION_ARCH}-$(date -u +%Y%m%d%H%M)" \
  > "${ISO_STAGE}/.disk/casper-uuid-generic"
log "marcador live: $(cat "${ISO_STAGE}/.disk/info")"

# --- 4. GRUB + armado de la ISO --------------------------------------------
step "armando la ISO (grub-mkrescue: BIOS + UEFI)"
cat > "${ISO_STAGE}/boot/grub/grub.cfg" <<'EOF'
# Consola serie habilitada: sin esto el e2e automatizado no puede leer el arranque
# (en hardware real se ve por VGA igual, porque console se mantiene en la lista).
serial --unit=0 --speed=115200
terminal_input  console serial
terminal_output console serial

set default=0
set timeout=5
menuentry "ORION OS (live)" {
    linux /live/vmlinuz boot=casper live-media-path=/live console=ttyS0,115200 ---
    initrd /live/initrd.img
}
menuentry "ORION OS (live, sin gráficos)" {
    linux /live/vmlinuz boot=casper live-media-path=/live nomodeset console=ttyS0,115200 ---
    initrd /live/initrd.img
}
EOF

rm -f "$ISO_PATH"
grub-mkrescue -o "$ISO_PATH" "$ISO_STAGE" \
  -- -volid ORIONOS >/dev/null 2>&1 || die "grub-mkrescue falló (¿grub-pc-bin / grub-efi-amd64-bin?)"

# --- 5. validación del artefacto (falla el build, no lo reporta como OK) ----
step "validando la ISO"
[ -s "$ISO_PATH" ] || die "ISO no generada"
size_bytes=$(file_size "$ISO_PATH")
[ "$size_bytes" -gt 335544320 ] || die "ISO sospechosamente chica: ${size_bytes} bytes"
file_out=$(file -b "$ISO_PATH")
case "$file_out" in
  *"ISO 9660"*) log "file: $file_out" ;;
  *) die "file no reconoce ISO 9660: $file_out" ;;
esac
if command -v xorriso >/dev/null 2>&1; then
  listing=$(xorriso -indev "$ISO_PATH" -find / -name 'filesystem.squashfs' 2>/dev/null || true)
  case "$listing" in
    *filesystem.squashfs*) log "contenido: live/filesystem.squashfs presente" ;;
    *) die "la ISO no contiene live/filesystem.squashfs" ;;
  esac
  # xorriso -find no combina -name con -path (probado: devuelve vacío aunque el
  # archivo exista, y así el build se auto-rechazaba). Se busca por nombre y se
  # filtra el prefijo /.disk/ en la salida.
  disk_info=$(xorriso -indev "$ISO_PATH" -find / -name 'info' 2>/dev/null | grep -F "'/.disk/info'" || true)
  case "$disk_info" in
    *disk/info*) log "contenido: .disk/info presente (casper reconoce el medio)" ;;
    *) die "la ISO no contiene .disk/info: casper no hallará el live medium" ;;
  esac
  disk_uuid=$(xorriso -indev "$ISO_PATH" -find / -name 'casper-uuid-generic' 2>/dev/null || true)
  case "$disk_uuid" in
    *casper-uuid-generic*) log "contenido: .disk/casper-uuid-generic presente" ;;
    *) log "AVISO: sin .disk/casper-uuid-generic; casper lo genera igual" ;;
  esac
  efi=$(xorriso -indev "$ISO_PATH" -find / -name 'bootx64.efi' 2>/dev/null || true)
  case "$efi" in
    *bootx64.efi*) log "contenido: EFI/boot/bootx64.efi presente" ;;
    *) log "AVISO: sin bootx64.efi; la ISO solo arrancaría por BIOS" ;;
  esac
fi

write_checksum "$ISO_PATH"
write_manifest "${ISO_PATH}.manifest" \
  "iso=${ISO_NAME}" \
  "iso_bytes=${size_bytes}" \
  "source_image=${SRC_IMAGE:-none}" \
  "source_rootfs=${SRC_ROOTFS:-none}" \
  "kernel=${kver}"

{
  echo "iso=${ISO_NAME}"
  echo "bytes=${size_bytes}"
  echo "squashfs_bytes=$(file_size "${ISO_STAGE}/live/filesystem.squashfs")"
  echo "kernel=${kver}"
} > "${ISO_PATH}.layout.txt"

log "ISO: ${ISO_PATH} ($(mib_ceil "$size_bytes") MiB)"
log "sha256: $(cut -d' ' -f1 "${ISO_PATH}.sha256")"
printf '\nRESULTADO: PASS iso=%s bytes=%s kernel=%s\n' "$ISO_NAME" "$size_bytes" "$kver"
