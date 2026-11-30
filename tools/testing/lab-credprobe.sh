#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: sonda de credenciales y configuracion de
# arranque leida de la COPIA DE TRABAJO (nunca del original), en solo lectura.
set -uo pipefail
IMG=${IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
ROOT_OFF=${ROOT_OFF:-537919488}

[ -f "$IMG" ] || { echo "FATAL: falta $IMG"; exit 2; }

LOOP=$(losetup -f --show -o "$ROOT_OFF" "$IMG") || { echo "FATAL: losetup"; exit 3; }
echo "loop: $LOOP (offset $ROOT_OFF)"

for f in /etc/passwd /etc/shadow /etc/os-release \
         /etc/systemd/system/default.target \
         /etc/systemd/system/display-manager.service \
         /etc/fstab /etc/default/grub /etc/orion/graphical-install.conf; do
  echo "== $f =="
  debugfs -R "cat $f" "$LOOP" 2>/dev/null | head -40
done

echo "== unidades ORION/display en /etc/systemd/system =="
debugfs -R "ls -l /etc/systemd/system" "$LOOP" 2>/dev/null | head -60

losetup -d "$LOOP"
echo "== fin sonda =="
