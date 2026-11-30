#!/usr/bin/env bash
# ORION OS - Fase 4: unidades de arranque grafico (solo lectura).
set -uo pipefail
IMG=/var/tmp/orion-lab/runtime/orion-os-test.img
ROOT=/var/tmp/orion-lab/runtime/root3
mkdir -p "$ROOT"
mount -o ro,loop,offset=537919488 "$IMG" "$ROOT" || { echo "AVISO: mount ro fallo"; exit 0; }
echo "== orion-graphical.target.wants =="
ls -l "$ROOT/etc/systemd/system/orion-graphical.target.wants/" 2>/dev/null
echo
echo "== unidades orion-* en /etc =="
ls -1 "$ROOT/etc/systemd/system/" | grep -Ei 'orion' || true
echo
for f in "$ROOT"/etc/systemd/system/orion*.service "$ROOT"/etc/systemd/system/orion*.target; do
  [ -f "$f" ] && { echo "---- $f ----"; cat "$f"; echo; }
done
echo "== unidades orion en /usr/lib =="
ls -1 "$ROOT/usr/lib/systemd/system/" | grep -Ei 'orion|display-manager' || true
for f in "$ROOT"/usr/lib/systemd/system/orion*.service; do
  [ -f "$f" ] && { echo "---- $f ----"; cat "$f"; echo; }
done
echo "== getty autologin / profile =="
ls -1 "$ROOT/etc/systemd/system/getty@tty1.service.d/" 2>/dev/null || true
cat "$ROOT/etc/systemd/system/getty@tty1.service.d/"*.conf 2>/dev/null || true
ls -1 "$ROOT/etc/profile.d/" 2>/dev/null | head
echo "== sesion orion.desktop =="
cat "$ROOT/usr/share/wayland-sessions/orion.desktop" 2>/dev/null
umount "$ROOT"
echo "== fin unidades =="
