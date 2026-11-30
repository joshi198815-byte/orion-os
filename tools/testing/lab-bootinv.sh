#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: inventario de arranque de la COPIA DE TRABAJO.
# Solo lectura: usa losetup+debugfs, no monta en escritura ni toca el original.
set -uo pipefail
IMG=${IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
ROOT_OFF=${ROOT_OFF:-537919488}
EXPECT=b3f85e480ca54b1a6ed314d1fe7dd95aff5b4e1861655f689752d50d16d02469

[ -f "$IMG" ] || { echo "FATAL: falta $IMG"; exit 2; }
H=$(sha256sum "$IMG" | awk '{print $1}')
echo "copia: $IMG"
echo "sha256: $H"
[ "$H" = "$EXPECT" ] && echo "OK: copia identica al original" || echo "FATAL: copia distinta"

LOOP=$(losetup -f --show -o "$ROOT_OFF" "$IMG") || { echo "FATAL: losetup"; exit 3; }
echo "loop: $LOOP"
dump() { echo "---- $1 ----"; debugfs -R "cat $1" "$LOOP" 2>/dev/null; echo; }

echo "== /boot =="
debugfs -R "ls -l /boot" "$LOOP" 2>/dev/null
echo
echo "== default.target =="
debugfs -R "stat /etc/systemd/system/default.target" "$LOOP" 2>/dev/null | grep -Ei 'Type|Fast link dest|link'
echo "== display-manager.service =="
debugfs -R "stat /etc/systemd/system/display-manager.service" "$LOOP" 2>/dev/null | grep -Ei 'Type|Fast link dest|link'

echo
echo "== orion-graphical.target.wants =="
debugfs -R "ls -l /etc/systemd/system/orion-graphical.target.wants" "$LOOP" 2>/dev/null

for f in /etc/systemd/system/orion-graphical.target \
         /etc/systemd/system/orion-session@.service \
         /etc/systemd/system/orion-shell.service \
         /usr/lib/systemd/system/orion-session@.service \
         /usr/lib/systemd/system/orion-shell.service \
         /usr/lib/systemd/system/orion-graphical.target \
         /usr/share/wayland-sessions/orion.desktop \
         /etc/systemd/system/getty@tty1.service.d/autologin.conf; do
  dump "$f"
done

echo "== binarios clave =="
for b in /usr/bin/kwin_wayland /usr/bin/orion-shell /usr/bin/orion-session \
         /usr/bin/orion-session-shell /usr/bin/orion-session-fallback \
         /usr/bin/konsole /usr/bin/kwrite /usr/lib/x86_64-linux-gnu/libQt6Core.so.6; do
  debugfs -R "stat $b" "$LOOP" 2>/dev/null | head -3 | tr '\n' ' ' | sed "s|^|$b: |"
  echo
done

losetup -d "$LOOP"
echo "== fin inventario =="
