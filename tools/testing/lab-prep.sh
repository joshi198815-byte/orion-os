#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: preparacion del laboratorio QEMU+TCG+WSLg.
# Verifica hash de la imagen original, crea copia de trabajo en ext4 nativo de
# WSL y la inspecciona sin montarla en escritura. No modifica el original.
set -uo pipefail

SRC="/mnt/c/ORION OS/build/out-graphical/orion-os-0.1.0-amd64.img"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
IMG=$RT/orion-os-test.img
# Ancla vigente tras el rebuild con runtime Mesa GL/EGL/GLES (commit 384c75e).
# La imagen de referencia anterior (b3f85e48...) queda respaldada como
# *.img.pristine.b3f85e48... ; no se borra ni se reescribe.
EXPECT=7b4a01d1d998676fa797bcfd5eb88cc63b47ed3ac9d8f9d1155fd9e5dab6d2f3
PLOG=$LOGS/prep.log

mkdir -p "$RT" "$LOGS"
: > "$PLOG"
log() { printf '%s\n' "$*" | tee -a "$PLOG"; }

log "== ORION lab prep $(date -Is) =="
log "host: $(uname -sr)"

[ -f "$SRC" ] || { log "FATAL: no existe la imagen original"; exit 2; }
SRC_SZ=$(stat -c %s "$SRC")
log "origen: $SRC ($SRC_SZ bytes)"
SRC_HASH=$(sha256sum "$SRC" | awk '{print $1}')
log "sha256 origen: $SRC_HASH"
if [ "$SRC_HASH" != "$EXPECT" ]; then
  log "FATAL: hash del origen distinto del esperado ($EXPECT)"
  exit 3
fi
log "OK: hash del origen coincide con el esperado"

AVAIL=$(df -B1 --output=avail /var/tmp | tail -1)
log "espacio disponible en /var/tmp: $AVAIL bytes (requerido > $SRC_SZ + 2GiB)"
if [ "$AVAIL" -lt $((SRC_SZ + 2147483648)) ]; then
  log "FATAL: espacio insuficiente; no se borra nada"
  exit 4
fi

if [ -f "$IMG" ] && [ "$(sha256sum "$IMG" | awk '{print $1}')" = "$EXPECT" ]; then
  log "copia de trabajo ya existente y valida: se reutiliza"
else
  log "copiando imagen a $IMG (ext4 nativo)..."
  rm -f "$IMG"
  cp --sparse=always "$SRC" "$IMG"
  sync
fi

IMG_HASH=$(sha256sum "$IMG" | awk '{print $1}')
IMG_SZ=$(stat -c %s "$IMG")
log "copia: $IMG ($IMG_SZ bytes)"
log "sha256 copia: $IMG_HASH"
if [ "$IMG_HASH" != "$EXPECT" ] || [ "$IMG_SZ" != "$SRC_SZ" ]; then
  log "FATAL: la copia no es identica al original"
  exit 5
fi
log "OK: copia identica y verificada"

ORIG_HASH_AFTER=$(sha256sum "$SRC" | awk '{print $1}')
log "sha256 origen post-copia: $ORIG_HASH_AFTER"
[ "$ORIG_HASH_AFTER" = "$EXPECT" ] && log "OK: original intacto"

log ""
log "== Herramientas =="
for t in qemu-system-x86_64 qemu-img parted sfdisk sgdisk blkid file losetup debugfs mtools; do
  p=$(command -v "$t" 2>/dev/null || true)
  if [ -n "$p" ]; then printf 'tool %-22s %s\n' "$t" "$p" | tee -a "$PLOG"
  else printf 'tool %-22s MISSING\n' "$t" | tee -a "$PLOG"; fi
done
{ ls /usr/share/OVMF 2>/dev/null || echo "OVMF: /usr/share/OVMF ausente"; } | tee -a "$PLOG"
qemu-system-x86_64 -accel help 2>&1 | tee -a "$PLOG"

log ""
log "== GPT de la copia =="
parted -s "$IMG" unit MiB print 2>&1 | tee -a "$PLOG"
log "-- sfdisk dump --"
sfdisk -d "$IMG" 2>&1 | tee -a "$PLOG"
log ""
log "== blkid por particion =="
for off in 1048576 537919488; do
  blkid -p -O "$off" -o full "$IMG" 2>&1 | tee -a "$PLOG"
done

log ""
log "== Contenido EFI (solo lectura) =="
EFI_MNT=$RT/efi
mkdir -p "$EFI_MNT"
if mount -o ro,loop,offset=1048576 "$IMG" "$EFI_MNT" 2>>"$PLOG"; then
  find "$EFI_MNT" -maxdepth 3 | head -60 | tee -a "$PLOG"
  log "-- grub.cfg / boot entries --"
  cat "$EFI_MNT/EFI/BOOT/grub.cfg" 2>/dev/null | tee -a "$PLOG"
  umount "$EFI_MNT"
else
  log "AVISO: mount loop de la ESP no disponible en este kernel; se usa mtools"
  command -v mdir >/dev/null && mdir -i "$IMG@@1048576" :: 2>&1 | tee -a "$PLOG"
fi

log ""
log "== /etc/os-release del rootfs (solo lectura) =="
ROOT_MNT=$RT/root
mkdir -p "$ROOT_MNT"
if mount -o ro,loop,offset=537919488 "$IMG" "$ROOT_MNT" 2>>"$PLOG"; then
  cat "$ROOT_MNT/etc/os-release" 2>/dev/null | tee -a "$PLOG"
  log "-- kernel/initrd --"
  ls -1 "$ROOT_MNT/boot" 2>/dev/null | tee -a "$PLOG"
  log "-- systemd default target --"
  readlink -f "$ROOT_MNT/etc/systemd/system/default.target" 2>/dev/null | tee -a "$PLOG"
  log "-- display manager --"
  ls -1 "$ROOT_MNT/etc/systemd/system/display-manager.service" 2>/dev/null | tee -a "$PLOG"
  readlink -f "$ROOT_MNT/etc/systemd/system/display-manager.service" 2>/dev/null | tee -a "$PLOG"
  umount "$ROOT_MNT"
else
  log "AVISO: mount loop del rootfs no disponible en este kernel"
fi

log ""
log "== fin de preparacion $(date -Is) =="
