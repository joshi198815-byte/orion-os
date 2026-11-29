#!/usr/bin/env bash
# ORION OS — verifica la coherencia interna de la imagen de disco construida,
# sin arrancar QEMU: GPT, FS raíz montable, cargador EFI presente y que
# fstab/GRUB apunten a la raíz real de esta imagen.
#   ./tools/build/verify-image.sh [--image <ruta>]
# Sale 0 si todo cuadra; 1 si hay discrepancia (imagen no arrancable).
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

require_root "$@"
require_cmd parted losetup blkid mount mountpoint

IMG="${ORION_OUT}/${ORION_IMAGE_BASENAME}.img"
while [ $# -gt 0 ]; do
  case "$1" in
    --image) IMG=$2; shift ;;
    *) die "flag desconocida: $1" ;;
  esac
  shift
done
[ -f "$IMG" ] || die "no existe la imagen ${IMG}: corré build.sh"

LOOP=""
MNT="${ORION_WORK}/mnt-verify-root"
MNT_ESP="${ORION_WORK}/mnt-verify-esp"
fail=0
warn() { log "WARN: $*"; }
ok()   { log "OK: $*"; }

cleanup() {
  set +e
  mountpoint -q "$MNT_ESP" && umount "$MNT_ESP"
  mountpoint -q "$MNT" && umount "$MNT"
  [ -n "$LOOP" ] && losetup -d "$LOOP"
  return 0
}
trap cleanup EXIT INT TERM

step "tabla de particiones"
parted -s "$IMG" unit MiB print | sed -n '1,12p'

LOOP=$(losetup -Pf --show "$IMG") || die "losetup falló sobre ${IMG}"
sleep 1
ESP_DEV="${LOOP}p1"
ROOT_DEV="${LOOP}p2"
[ -b "$ROOT_DEV" ] || die "no apareció la partición raíz (${ROOT_DEV})"

step "identificadores"
blkid "$ESP_DEV" || true
blkid "$ROOT_DEV" || die "la partición raíz no tiene FS legible"
root_uuid=$(blkid -s UUID -o value "$ROOT_DEV")
root_label=$(blkid -s LABEL -o value "$ROOT_DEV")
esp_uuid=$(blkid -s UUID -o value "$ESP_DEV")

step "montaje de la raíz"
mkdir -p "$MNT" "$MNT_ESP"
mount -o ro "$ROOT_DEV" "$MNT" || die "la raíz no monta: el FS no coincide con la partición (bug de geometría)"

fstab_root=$(awk '$2 == "/" {print $1}' "$MNT/etc/fstab" | head -n1)
grub_line=$(grep -oE 'root=(UUID|LABEL)=[^ ]+' "$MNT/boot/grub/grub.cfg" | head -n1 || true)
kver=$(ls "$MNT/lib/modules" 2>/dev/null | sort -V | tail -n1)

log "raíz real : ${root_uuid} (label ${root_label})"
log "fstab /   : ${fstab_root}"
log "grub root=: ${grub_line:-<sin root=>}"
log "ESP       : ${esp_uuid}"
log "kernel    : ${kver:-<ninguno>}"

[ -n "$kver" ] || { warn "no hay kernel en /lib/modules"; fail=1; }
[ -f "$MNT/boot/vmlinuz-${kver:-x}" ] || { warn "falta /boot/vmlinuz-${kver}"; fail=1; }
[ -f "$MNT/boot/initrd.img-${kver:-x}" ] || { warn "falta /boot/initrd.img-${kver}"; fail=1; }

step "cargador EFI"
mount -o ro "$ESP_DEV" "$MNT_ESP" || { warn "la ESP no monta"; fail=1; }
if [ -f "$MNT_ESP/EFI/BOOT/BOOTX64.EFI" ]; then
  ok "EFI/BOOT/BOOTX64.EFI presente ($(stat -c %s "$MNT_ESP/EFI/BOOT/BOOTX64.EFI") bytes)"
else
  warn "falta el cargador EFI /EFI/BOOT/BOOTX64.EFI en la ESP"
  fail=1
fi

case "$fstab_root" in
  "UUID=${root_uuid}"|"LABEL=${root_label}") ;;
  *) warn "fstab apunta a '${fstab_root}' y la raíz real es UUID=${root_uuid}/LABEL=${root_label}"; fail=1 ;;
esac

case "$grub_line" in
  "") warn "grub.cfg no fija root= (depende de la autodetección de GRUB)" ;;
  "root=UUID=${root_uuid}"|"root=LABEL=${root_label}") ;;
  *) warn "GRUB arranca con '${grub_line}', que no corresponde a esta imagen"; fail=1 ;;
esac

if [ "$fail" -eq 0 ]; then
  ok "imagen coherente: GPT válida, raíz montable, cargador EFI y root= correctos"
else
  warn "imagen inconsistente — revisá el empaquetado antes de arrancar"
fi
exit "$fail"
