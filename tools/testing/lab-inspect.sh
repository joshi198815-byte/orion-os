#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: inspeccion de arranque (solo lectura).
set -uo pipefail
IMG=/var/tmp/orion-lab/runtime/orion-os-test.img
EFI=/var/tmp/orion-lab/runtime/efi2
ROOT=/var/tmp/orion-lab/runtime/root2
mkdir -p "$EFI" "$ROOT"

echo "== grub.cfg de la ESP =="
if mount -o ro,loop,offset=1048576 "$IMG" "$EFI"; then
  find "$EFI" -type f | sed 's|^|  |'
  echo "-- /EFI/grub/grub.cfg --"
  cat "$EFI/EFI/grub/grub.cfg" 2>/dev/null
  for f in "$EFI"/grub/grub.cfg "$EFI"/EFI/BOOT/grub.cfg; do
    [ -f "$f" ] && { echo "-- $f --"; cat "$f"; }
  done
  umount "$EFI"
else
  echo "AVISO: no se pudo montar la ESP en solo lectura"
fi

echo
echo "== rootfs =="
if mount -o ro,loop,offset=537919488 "$IMG" "$ROOT"; then
  echo "-- default.target --"
  ls -l "$ROOT/etc/systemd/system/default.target" 2>/dev/null
  readlink "$ROOT/etc/systemd/system/default.target" 2>/dev/null
  echo "-- display-manager.service --"
  ls -l "$ROOT/etc/systemd/system/display-manager.service" 2>/dev/null
  readlink "$ROOT/etc/systemd/system/display-manager.service" 2>/dev/null
  echo "-- units propias de ORION --"
  ls -1 "$ROOT/etc/systemd/system/" 2>/dev/null | grep -Ei 'orion|display|sddm|gdm|plas' || echo "  (ninguna)"
  echo "-- sesiones Wayland/Plasma --"
  ls -1 "$ROOT/usr/share/wayland-sessions" 2>/dev/null || echo "  (sin wayland-sessions)"
  ls -1 "$ROOT/usr/share/xsessions" 2>/dev/null || echo "  (sin xsessions)"
  echo "-- binarios clave --"
  for b in kwin_wayland kwin_x11 plasmashell sddm gdm3 weston orion-shell orion-session cage greetd; do
    [ -e "$ROOT/usr/bin/$b" ] && echo "  OK  /usr/bin/$b" || echo "  --  /usr/bin/$b ausente"
  done
  echo "-- fstab --"
  cat "$ROOT/etc/fstab" 2>/dev/null
  echo "-- cmdline por defecto --"
  cat "$ROOT/etc/default/grub" 2>/dev/null | grep -v '^#' | grep -E 'CMDLINE|TIMEOUT' 
  umount "$ROOT"
else
  echo "AVISO: no se pudo montar el rootfs en solo lectura"
fi
echo "== fin inspeccion =="
