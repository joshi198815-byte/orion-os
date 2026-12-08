#!/usr/bin/env bash
# T6 — corrida in-guest: stagea la sonda de tipografia, arranca QEMU, espera el
# informe del guest y extrae /var/log/orion-t6.txt + las capturas del shell a
# docs/evidence/desktop-mvp/t6-fuente/.
# Uso: t6-probe-verify.sh [--bg]
set -uo pipefail
if [ "${1:-}" = "--bg" ]; then
    LOG=/var/tmp/orion-lab/logs/t6-probe.log
    mkdir -p /var/tmp/orion-lab/logs
    setsid nohup bash "$0" >"$LOG" 2>&1 </dev/null &
    echo "LAUNCHED pid=$! log=$LOG"
    exit 0
fi

REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
MNT=$RT/t6-root
OFF=537919488
SER=$LAB/logs/t6-serial.log
QLOG=$LAB/logs/t6-qemu.log
QMP=$RT/qmp-t6.sock
EV="$REPO/docs/evidence/desktop-mvp/t6-fuente"
mkdir -p "$EV" "$LAB/logs" "$MNT"
say() { printf '%s t6-probe: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

say "== 1. stage =="
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
for _ in $(seq 1 20); do pgrep -f 'qemu-system-x86_64' >/dev/null || break; sleep 1; done
mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null
# El fs queda sucio tras cada corrida: se prefiere rw (memoria del lab) y
# noload como segundo intento.
if ! timeout 90 mount -o rw,loop,offset=$OFF "$IMG" "$MNT" 2>/tmp/t6-mount.err; then
    say "mount rw fallo ($(cat /tmp/t6-mount.err)); se intenta con noload"
    timeout 90 mount -o rw,loop,noload,offset=$OFF "$IMG" "$MNT" || { echo "STAGE=FAIL mount"; exit 2; }
fi

tr -d '\r' < "$REPO/.jarvis/scripts/t6-guest-font.sh" > "$MNT/usr/local/bin/orion-t6.sh"
chmod 0755 "$MNT/usr/local/bin/orion-t6.sh"
cat > "$MNT/etc/systemd/system/orion-t6.service" <<'UNIT'
[Unit]
Description=ORION T6 - sonda de tipografia y estilo
After=orion-session.service
Wants=orion-session.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/orion-t6.sh
TimeoutStartSec=600
RemainAfterExit=yes

[Install]
WantedBy=orion-graphical.target
UNIT
mkdir -p "$MNT/etc/systemd/system/orion-graphical.target.wants"
ln -sf /etc/systemd/system/orion-t6.service \
      "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-t6.service"
rm -f "$MNT/var/log/orion-t6.txt"
rm -rf "$MNT/var/log/orion-t6-shots"

umount "$MNT" 2>/dev/null || umount -l "$MNT" 2>/dev/null
sleep 1

say "== 2. arranque =="
rm -f "$SER" "$QLOG" "$QMP"
# Mismo arranque que T4: el kernel y el initrd salen de boot-prepare; sin
# -kernel/-initrd el guest no bootea (no hay bootloader en el disco virtio) y el
# serial queda en 0 B. accel=tcg porque el lab no tiene KVM.
APPEND="root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 systemd.unit=orion-graphical.target systemd.show_status=1 loglevel=7 panic=10"
setsid nohup qemu-system-x86_64 -name orion-t6 \
  -machine q35,accel=tcg -cpu max -smp 2 -m 3072 \
  -kernel "$RT/vmlinuz" -initrd "$RT/initrd.img" -append "$APPEND" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=none \
  -device virtio-blk-pci,drive=d0 -nic user,model=virtio-net-pci \
  -device virtio-gpu-pci,edid=on,xres=1280,yres=800 -display none \
  -audiodev none,id=snd0 -device intel-hda -device hda-duplex,audiodev=snd0 \
  -serial file:"$SER" \
  -qmp unix:"$QMP",server=on,wait=off -monitor none -no-reboot \
  </dev/null >"$QLOG" 2>&1 &
for _ in $(seq 1 30); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || { echo "BOOT=FAIL sin QMP"; tail -20 "$QLOG"; exit 3; }
say "QEMU_ALIVE pid=$(pgrep -f 'name orion-t6' | head -1)"

say "== 3. esperar la sonda del guest (max 480s) =="
ok=0
for i in $(seq 1 96); do
    sleep 5
    debugfs -R "cat /var/log/orion-t6.txt" "$IMG?offset=$OFF" > /tmp/t6-peek.txt 2>/dev/null
    if grep -qa 'T6=DONE' /tmp/t6-peek.txt; then ok=1; say "informe completo a los $((i*5))s"; break; fi
    [ $((i % 6)) -eq 0 ] && say "  $((i*5))s: $(grep -ac . /tmp/t6-peek.txt 2>/dev/null) lineas"
done
say "informe_done=$ok (serial $(stat -c %s "$SER" 2>/dev/null || echo 0) B)"
[ "$ok" = 1 ] || say "AVISO: la sonda no sello T6=DONE; se extrae igual"

say "== 4. extraer evidencia (debugfs) =="
for i in $(seq 1 6); do
    debugfs -R "cat /var/log/orion-t6.txt" "$IMG?offset=$OFF" > "$EV/guest-t6.txt" 2>/dev/null
    grep -qa 'T6=DONE' "$EV/guest-t6.txt" && break
    sleep 5
done
debugfs -R "cat /var/log/t6-journal.txt" "$IMG?offset=$OFF" > "$EV/guest-t6-journal.txt" 2>/dev/null
cp -f "$SER" "$EV/serial-t6.log" 2>/dev/null
# Capturas del shell (backend software) -> evidencia.
rm -rf "$EV/shots"
mkdir -p "$EV/shots"
for png in desktop.png topbar.png dock.png overlay.png toast.png lock.png \
           Top Bar.png Dock.png Overlay.png Toast.png Lock.png; do
    debugfs -R "dump /var/log/orion-t6-shots/$png $EV/shots/$png" "$IMG?offset=$OFF" 2>/dev/null
done
say "guest-t6 lines=$(wc -l < "$EV/guest-t6.txt") shots=$(ls -1 "$EV/shots" 2>/dev/null | wc -l)"

say "== 5. apagar QEMU =="
python3 - "$QMP" <<'PY' 2>/dev/null || true
import json, socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(10)
s.connect(sys.argv[1]); s.sendall((json.dumps({"execute":"quit"})+"\n").encode())
print("QMP=quit")
PY
for _ in $(seq 1 20); do pgrep -f 'qemu-system-x86_64' >/dev/null || break; sleep 1; done
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
sleep 2

say "== 6. resumen =="
grep -aE 'RULE=|FC_MATCH_INTER|FC_MATCH_SANS|sans-serif ->|SHELL_QQC_STYLE|FONT_MISSING_HITS|FONT_MISSING_ALT_HITS|VERDICT|SHOT_FILES|T6_VERDICT' \
    "$EV/guest-t6.txt" 2>/dev/null | sed 's/^/   /'
echo "T6_PROBE=DONE evidencia=$EV"
