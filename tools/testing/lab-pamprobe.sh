#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: sonda de PAM y scripts de sesion (solo lectura).
set -uo pipefail
IMG=${IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
ROOT_OFF=${ROOT_OFF:-537919488}

LOOP=$(losetup -f --show -o "$ROOT_OFF" "$IMG") || { echo "FATAL: losetup"; exit 3; }
echo "loop: $LOOP"

echo "== /etc/pam.d (listado) =="
debugfs -R "ls -l /etc/pam.d" "$LOOP" 2>/dev/null | head -50

for f in /etc/pam.d/orion-session /etc/pam.d/login /usr/bin/orion-session \
         /usr/bin/orion-session-shell /usr/bin/orion-session-fallback \
         /etc/xdg/kwinrc /etc/orion/session.conf /etc/environment; do
  echo "---- $f ----"
  debugfs -R "cat $f" "$LOOP" 2>/dev/null | head -70
  echo
done

echo "== sesion: usuario orion en passwd =="
debugfs -R "cat /etc/passwd" "$LOOP" 2>/dev/null | grep -E '^orion:|^root:'

losetup -d "$LOOP"
echo "== fin sonda pam =="
