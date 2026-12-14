#!/usr/bin/env bash
# VER ORION EN VIVO — usa la ISO RECIEN COMPILADA (/root/orion-out) que ya trae
# sddm habilitado y el renderizado por software. Sin esperar la copia a out/.
set -uo pipefail

REPO="/mnt/c/ORION OS"
QMP=/tmp/orion-web-qmp.sock
NOVNC=/opt/novnc
VNC_PORT=5900
WEB_PORT=6080

# Elegir la ISO valida mas nueva (incluye /root/orion-out, la recien hecha).
mejor=""; fecha=0
for f in /root/orion-out/*.iso /root/orion-live-debug.iso "$REPO/out/"*.iso; do
  [ -f "$f" ] || continue
  [ "$(stat -c %s "$f" 2>/dev/null || echo 0)" -gt 100000000 ] || continue
  cab=$(dd if="$f" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
  [ "$cab" = "CD001" ] || continue
  t=$(stat -c %Y "$f" 2>/dev/null || echo 0)
  [ "$t" -gt "$fecha" ] && { fecha=$t; mejor=$f; }
done

[ -n "$mejor" ] || { echo "VIVO=FAIL ninguna ISO valida"; exit 2; }
echo "ISO=$mejor bytes=$(stat -c %s "$mejor") fecha=$(date -d "@$fecha" '+%H:%M')"

[ -f "$NOVNC/vnc.html" ] || { echo "VIVO=FAIL falta noVNC"; exit 2; }
command -v websockify >/dev/null 2>&1 || { echo "VIVO=FAIL falta websockify"; exit 2; }

for p in $(pgrep -f 'qemu-system-x86_64|websockify' 2>/dev/null || true); do
  kill -9 "$p" 2>/dev/null || true
done
sleep 3
rm -f "$QMP"

setsid nohup qemu-system-x86_64 \
  -m 4096 -smp 4 \
  -accel tcg,thread=multi -cpu max \
  -cdrom "$mejor" -boot order=d \
  -vga std -vnc "0.0.0.0:0" \
  -qmp "unix:${QMP},server,nowait" \
  -serial "file:/root/vivo-final.log" \
  -netdev user,id=n0 -device e1000,netdev=n0 \
  >/root/vivo-final-vm.log 2>&1 < /dev/null &
sleep 10

pgrep -f qemu-system-x86_64 >/dev/null 2>&1 || { echo "VIVO=FAIL VM no arranco"; tail -10 /root/vivo-final-vm.log; exit 1; }
echo "VM=OK pid=$(pgrep -f qemu-system-x86_64 | head -1)"

for i in $(seq 1 20); do ss -ltn 2>/dev/null | grep -q ":$VNC_PORT" && break; sleep 1; done
ss -ltn 2>/dev/null | grep -q ":$VNC_PORT" || { echo "VIVO=FAIL VNC"; exit 1; }

setsid nohup websockify --web "$NOVNC" "$WEB_PORT" "localhost:$VNC_PORT" \
  >/root/vivo-final-web.log 2>&1 < /dev/null &
sleep 6
ss -ltn 2>/dev/null | grep -q ":$WEB_PORT" || { echo "VIVO=FAIL web"; tail -8 /root/vivo-final-web.log; exit 1; }

echo "VNC=OK WEB=OK"
echo "URL=http://localhost:$WEB_PORT/vnc.html?autoconnect=1&resize=scale"
echo "VIVO=LISTO"
