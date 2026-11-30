#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: arranque grafico real en QEMU (TCG) + WSLg.
# Usa SOLO la copia de trabajo /var/tmp/orion-lab/runtime/orion-os-test.img.
# Deja evidencia en /var/tmp/orion-lab/logs/ (serie + capturas de pantalla).
set -uo pipefail

LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
IMG=$RT/orion-os-test.img
QMP=$RT/qmp.sock
SER=$LOGS/serial.log
QLOG=$LOGS/qemu.log
SHOTS=$LOGS/shots
GPU=${ORION_GPU:-virtio-vga}

mkdir -p "$LOGS" "$SHOTS"
rm -f "$QMP"

[ -f "$IMG" ] || { echo "FATAL: falta la copia de trabajo"; exit 2; }

pkill -f "qemu-system-x86_64 .*orion-os-test.img" 2>/dev/null
sleep 1

cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$RT/OVMF_VARS.fd"
CODE=/usr/share/OVMF/OVMF_CODE_4M.fd
[ -f "$CODE" ] || CODE=/usr/share/OVMF/OVMF_CODE.fd

DISP=gtk
[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || DISP=none

echo "== arranque $(date -Is) =="
echo "accel=tcg gpu=$GPU display=$DISP firmware=$CODE"
echo "disco=$IMG (copia de trabajo; el original no se toca)"

setsid nohup qemu-system-x86_64 \
  -name orion-lab \
  -machine q35,accel=tcg \
  -cpu max -smp 2 -m 2048 \
  -drive if=pflash,format=raw,readonly=on,file="$CODE" \
  -drive if=pflash,format=raw,file="$RT/OVMF_VARS.fd" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=writeback \
  -device virtio-blk-pci,drive=d0 \
  -device "$GPU",id=gpu0 \
  -display "$DISP" \
  -device qemu-xhci -device usb-tablet -device usb-kbd \
  -serial file:"$SER" \
  -qmp unix:"$QMP",server=on,wait=off \
  -monitor none \
  </dev/null >"$QLOG" 2>&1 &

for _ in $(seq 1 30); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || { echo "FATAL: QMP no aparecio; ver $QLOG"; tail -20 "$QLOG"; exit 3; }
echo "QMP listo: $QMP"
ps -eo pid,etime,cmd | grep "qemu-system-x86_64" | grep -v grep | head -3
echo "== fin arranque =="
