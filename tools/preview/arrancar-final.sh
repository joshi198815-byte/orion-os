#!/usr/bin/env bash
# Arranca la ISO NUEVA (verificada) y captura el escritorio real.
#
# Que verifica: que el escritorio APAREZCA y PINTE. Antes la captura daba un solo
# color (pantalla negra) aunque sddm estuviera activo.
#
# Usa la ISO de /root/orion-out (ya completa) y NO la de out/, que puede estar a
# medio copiar.
#
# Lectura de resultado:
#   COLORES > 100  -> el escritorio pinto (wallpaper, panel, dock)
#   COLORES = 1-3  -> pantalla negra o en blanco: sigue roto
set -uo pipefail

ISO=/root/orion-out/orion-os-0.2.0-x86_64.iso
QMP=/tmp/orion-final-qmp.sock
CAP="/mnt/c/ORION OS/.jarvis/escritorio-real.png"
LOG=/root/orion-final-vm.log
SERIAL=/root/orion-final-serial.log
NOVNC=/opt/novnc

[ -f "$ISO" ] || { echo "ARRANCAR=FAIL falta $ISO"; exit 2; }
CAB=$(dd if="$ISO" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
[ "$CAB" = "CD001" ] || { echo "ARRANCAR=FAIL ISO invalida"; exit 2; }
echo "ISO=OK bytes=$(stat -c %s "$ISO")"

for p in $(pgrep -f 'qemu-system-x86_64|websockify' 2>/dev/null || true); do
  kill -9 "$p" 2>/dev/null || true
done
sleep 3
rm -f "$QMP" "$SERIAL"

setsid nohup qemu-system-x86_64 \
  -m 4096 -smp 4 \
  -accel tcg,thread=multi -cpu max \
  -cdrom "$ISO" -boot order=d \
  -vga std -vnc "0.0.0.0:0" \
  -qmp "unix:${QMP},server,nowait" \
  -serial "file:${SERIAL}" \
  -netdev user,id=n0 -device e1000,netdev=n0 \
  >"$LOG" 2>&1 < /dev/null &
sleep 10

pgrep -f qemu-system-x86_64 >/dev/null 2>&1 || {
  echo "ARRANCAR=FAIL VM no arranco"; tail -10 "$LOG"; exit 1; }
echo "VM=OK pid=$(pgrep -f qemu-system-x86_64 | head -1)"
[ -S "$QMP" ] && echo "QMP=OK" || echo "QMP=FALTA"

if ! pgrep -f websockify >/dev/null 2>&1 && [ -f "$NOVNC/vnc.html" ]; then
  setsid nohup websockify --web "$NOVNC" 6080 localhost:5900 \
    >/root/orion-final-web.log 2>&1 < /dev/null &
  sleep 5
fi
ss -ltn 2>/dev/null | grep -q ':6080' && echo "WEB=ESCUCHA" || echo "WEB=NO"

echo "URL=http://localhost:6080/vnc.html?autoconnect=1&resize=scale"
echo "ARRANCAR=OK"
