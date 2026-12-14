#!/usr/bin/env bash
# Estado del build: RAPIDO. Sin `du` (tardaba >60 s con 13 GB) ni capturas QMP.
set -uo pipefail

LOG=/root/orion-build.log

echo "=== build ==="
if pgrep -f archwsl-build.sh >/dev/null 2>&1; then
  echo "BUILD=corriendo"
else
  echo "BUILD=detenido"
fi

if [ -f "$LOG" ]; then
  grep -aoE 'PREPARAR=OK|SDDM_ENLACE=OK|SDDM_ENLACE=FALTA|BUILD=OK.{0,45}|BUILD=FAIL.{0,45}|MKARCHISO_EXIT=[0-9]+|COPIADA=[A-Z]+' "$LOG" 2>/dev/null | tail -5
fi

echo "=== iso mas nueva ==="
MEJOR=""
FECHA=0
for f in /root/orion-out/*.iso "/mnt/c/ORION OS/out/"*.iso; do
  [ -f "$f" ] || continue
  T=$(stat -c %Y "$f" 2>/dev/null || echo 0)
  if [ "$T" -gt "$FECHA" ]; then FECHA=$T; MEJOR=$f; fi
done
if [ -n "$MEJOR" ]; then
  echo "ISO=$MEJOR"
  echo "BYTES=$(stat -c %s "$MEJOR")"
  echo "FECHA=$(date -d "@$FECHA" '+%H:%M')"
  echo "HACE_MINUTOS=$(( ( $(date +%s) - FECHA ) / 60 ))"
fi

echo "=== vm ==="
pgrep -f qemu-system-x86_64 >/dev/null 2>&1 && echo "QEMU=VIVO" || echo "QEMU=MUERTO"
ss -ltn 2>/dev/null | grep -q ':6080' && echo "PUERTO_6080=ESCUCHA" || echo "PUERTO_6080=NO"
echo "ESTADO=fin"
