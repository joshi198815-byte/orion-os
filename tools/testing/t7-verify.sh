#!/usr/bin/env bash
# T7 — corrida in-guest del servicio orion-hardware.
#
# 1. Compila el servicio en el host y lo stagea en la imagen del laboratorio
#    (binario + unidad + politica D-Bus), porque el rootfs se construyo antes.
# 2. Arranca QEMU como en T4 (virtio-gpu 1280x800, sin audio necesario).
# 3. Espera /var/log/orion-t7.txt y extrae la evidencia con debugfs a
#    docs/evidence/desktop-mvp/t7-hardware/.
#
# Uso: bash tools/testing/t7-verify.sh [--bg]
set -uo pipefail
if [ "${1:-}" = "--bg" ]; then
    LOG=/var/tmp/orion-lab/logs/t7-probe.log
    mkdir -p /var/tmp/orion-lab/logs
    setsid nohup bash "$0" >"$LOG" 2>&1 &
    echo "LAUNCHED pid=$! log=$LOG"
    exit 0
fi

REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
MNT=$RT/t7-root
OFF=537919488
SER=$LAB/logs/t7-serial.log
QLOG=$LAB/logs/t7-qemu.log
QMP=$RT/qmp-t7.sock
EV="$REPO/docs/evidence/desktop-mvp/t7-hardware"
HW="$REPO/services/hardware/orion-hardware"
mkdir -p "$EV" "$LAB/logs" "$MNT"
say() { printf '%s t7: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

say "== 0. build del servicio en el host =="
BUILD=/tmp/orion-hardware-t7
rm -rf "$BUILD"
cmake -S "$HW" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release >/tmp/t7-build.log 2>&1 ||
    { say "BUILD=FAIL configure"; tail -20 /tmp/t7-build.log; exit 2; }
cmake --build "$BUILD" -j"$(nproc)" >>/tmp/t7-build.log 2>&1 ||
    { say "BUILD=FAIL compile"; tail -30 /tmp/t7-build.log; exit 2; }
say "BUILD=OK sha=$(sha256sum "$BUILD/orion-hardware" | cut -c1-16)"

[ -f "$IMG" ] || { say "IMG=FAIL no existe $IMG"; exit 2; }
say "IMG_SHA=$(sha256sum "$IMG" | cut -c1-16) mtime=$(stat -c %y "$IMG")"

say "== 1. stage en la imagen =="
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
for _ in $(seq 1 20); do pgrep -f 'qemu-system-x86_64' >/dev/null || break; sleep 1; done
mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null
if ! timeout 90 mount -o rw,loop,offset=$OFF "$IMG" "$MNT" 2>/tmp/t7-mount.err; then
    say "mount rw fallo ($(cat /tmp/t7-mount.err)); se intenta con noload"
    timeout 90 mount -o rw,loop,noload,offset=$OFF "$IMG" "$MNT" ||
        { echo "STAGE=FAIL mount"; exit 2; }
fi

install -m 0755 "$BUILD/orion-hardware" "$MNT/usr/bin/orion-hardware"
install -m 0644 "$HW/data/orion-hardware.service" \
    "$MNT/usr/lib/systemd/system/orion-hardware.service"
install -d -m 0755 "$MNT/usr/share/dbus-1/system.d"
install -m 0644 "$HW/data/org.orion.Hardware1.conf" \
    "$MNT/usr/share/dbus-1/system.d/org.orion.Hardware1.conf"
mkdir -p "$MNT/etc/systemd/system/multi-user.target.wants"
ln -sfn /usr/lib/systemd/system/orion-hardware.service \
    "$MNT/etc/systemd/system/multi-user.target.wants/orion-hardware.service"

tr -d '\r' < "$REPO/tools/testing/t7-guest-hardware.sh" > "$MNT/usr/local/bin/orion-t7.sh"
chmod 0755 "$MNT/usr/local/bin/orion-t7.sh"
cat > "$MNT/etc/systemd/system/orion-t7.service" <<'UNIT'
[Unit]
Description=ORION T7 - sonda del servicio orion-hardware
After=multi-user.target orion-hardware.service
Wants=orion-hardware.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/orion-t7.sh
TimeoutStartSec=600
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
UNIT
ln -sf /etc/systemd/system/orion-t7.service \
    "$MNT/etc/systemd/system/multi-user.target.wants/orion-t7.service"
rm -f "$MNT/var/log/orion-t7.txt"
say "stage bin sha=$(sha256sum "$MNT/usr/bin/orion-hardware" | cut -c1-16)"
sync
umount "$MNT" 2>/dev/null || { sync; sleep 1; umount -l "$MNT" 2>/dev/null; }
mountpoint -q "$MNT" && { echo "STAGE=FAIL umount"; exit 2; }
say "STAGE=OK"

say "== 2. arranque QEMU =="
rm -f "$SER" "$QMP"
APPEND="root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 systemd.unit=multi-user.target systemd.show_status=1 loglevel=7 panic=10"
setsid nohup qemu-system-x86_64 -name orion-t7 \
  -machine q35,accel=tcg -cpu max -smp 2 -m 3072 \
  -kernel "$RT/vmlinuz" -initrd "$RT/initrd.img" -append "$APPEND" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=none \
  -device virtio-blk-pci,drive=d0 -nic user,model=virtio-net-pci \
  -device virtio-gpu-pci,edid=on,xres=1280,yres=800 -display none \
  -serial file:"$SER" \
  -qmp unix:"$QMP",server=on,wait=off -monitor none -no-reboot \
  </dev/null >"$QLOG" 2>&1 &
for _ in $(seq 1 30); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || { echo "BOOT=FAIL sin QMP"; tail -20 "$QLOG"; exit 3; }
say "QEMU_ALIVE pid=$(pgrep -f 'name orion-t7' | head -1)"

say "== 3. esperar el informe (max 420s) =="
ok=0
for i in $(seq 1 84); do
    sleep 5
    debugfs -R "cat /var/log/orion-t7.txt" "$IMG?offset=$OFF" > /tmp/t7-peek.txt 2>/dev/null
    if grep -qa 'T7=DONE' /tmp/t7-peek.txt; then ok=1; say "informe completo a los $((i*5))s"; break; fi
    [ $((i % 6)) -eq 0 ] && say "  $((i*5))s: $(grep -ac . /tmp/t7-peek.txt 2>/dev/null) lineas"
done
say "informe_done=$ok (serial $(stat -c %s "$SER" 2>/dev/null || echo 0) B)"

say "== 4. extraer evidencia =="
for i in $(seq 1 6); do
    debugfs -R "cat /var/log/orion-t7.txt" "$IMG?offset=$OFF" > "$EV/guest-t7.txt" 2>/dev/null
    grep -qa 'T7=DONE' "$EV/guest-t7.txt" && break
    sleep 5
done
cp -f "$SER" "$EV/serial-t7.log" 2>/dev/null
say "guest-t7 lines=$(wc -l < "$EV/guest-t7.txt")"

say "== 5. apagar QEMU =="
python3 - "$QMP" <<'PY' 2>/dev/null || true
import json, socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(10)
s.connect(sys.argv[1]); s.sendall((json.dumps({"execute":"quit"})+"\n").encode())
print("QMP=quit")
PY
for _ in $(seq 1 20); do pgrep -f 'name orion-t7' >/dev/null || break; sleep 1; done
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
sleep 2

say "== 6. resumen =="
grep -aE 'SYSTEMCTL_IS_ACTIVE|PROP |SET_AS_|SET_OUT_OF_RANGE|BACKLIGHT=|T7_VERDICT' \
    "$EV/guest-t7.txt" 2>/dev/null | sed 's/^/   /'
echo "T7_PROBE=DONE evidencia=$EV"
