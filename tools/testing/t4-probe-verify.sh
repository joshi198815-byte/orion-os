#!/usr/bin/env bash
# T4 — corrida in-guest: stagea la sonda de audio/brillo, arranca QEMU con tarjeta
# de sonido emulada (HDA sobre audiodev none), espera el informe del guest y lo
# extrae con debugfs a docs/evidence/desktop-mvp/t4-audio-brightness/.
# Uso: t4-probe-verify.sh [--bg]
set -uo pipefail
if [ "${1:-}" = "--bg" ]; then
    LOG=/var/tmp/orion-lab/logs/t4-probe.log
    mkdir -p /var/tmp/orion-lab/logs
    setsid nohup bash "$0" >"$LOG" 2>&1 &
    echo "LAUNCHED pid=$! log=$LOG"
    exit 0
fi

# Copia versionada de la sonda usada en la corrida 2026-12-07.
REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
MNT=$RT/t4-root
OFF=537919488
SER=$LAB/logs/t4-serial.log
QLOG=$LAB/logs/t4-qemu.log
QMP=$RT/qmp-t4.sock
EV="$REPO/docs/evidence/desktop-mvp/t4-audio-brightness"
mkdir -p "$EV" "$LAB/logs" "$MNT"
say() { printf '%s t4-probe: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

say "== 1. stage =="
# `pkill -x`/`pgrep -x` no sirven con este nombre: comm se corta en 15 chars
# (qemu-system-x86_6). Se usa el patron sobre la linea de comandos.
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
for _ in $(seq 1 20); do pgrep -f 'qemu-system-x86_64' >/dev/null || break; sleep 1; done
say "qemu_restante=[$(pgrep -f 'qemu-system-x86_64' | tr '\n' ' ')]"
mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null
if ! timeout 90 mount -o rw,loop,offset=$OFF "$IMG" "$MNT" 2>/tmp/t4-mount.err; then
    say "mount rw fallo ($(cat /tmp/t4-mount.err)); se intenta con noload"
    timeout 90 mount -o rw,loop,noload,offset=$OFF "$IMG" "$MNT" || { echo "STAGE=FAIL mount"; exit 2; }
fi

# La sonda es codigo del repo (tools/testing): .jarvis/ es estado local y no
# viaja en un clon, asi que se prefiere la copia versionada.
PROBE="$REPO/tools/testing/t4-guest-audio.sh"
[ -f "$PROBE" ] || PROBE="$REPO/.jarvis/scripts/t4-guest-audio.sh"
tr -d '\r' < "$PROBE" > "$MNT/usr/local/bin/orion-t4.sh"
chmod 0755 "$MNT/usr/local/bin/orion-t4.sh"
cat > "$MNT/etc/systemd/system/orion-t4.service" <<'UNIT'
[Unit]
Description=ORION T4 - sonda de audio y brillo reales
After=orion-session.service
Wants=orion-session.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/orion-t4.sh
TimeoutStartSec=600
RemainAfterExit=yes

[Install]
WantedBy=orion-graphical.target
UNIT
mkdir -p "$MNT/etc/systemd/system/orion-graphical.target.wants"
ln -sf /etc/systemd/system/orion-t4.service \
      "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-t4.service"
rm -f "$MNT/var/log/orion-t4.txt"

# La sesion y el lanzador del shell se toman del repo: el rootfs se construyo
# antes del cambio de audio de esta tarea.
for f in orion-session orion-session-shell; do
    if [ -f "$REPO/desktop/session/$f" ]; then
        install -m 0755 "$REPO/desktop/session/$f" "$MNT/usr/bin/$f"
        say "stage /usr/bin/$f sha=$(sha256sum "$MNT/usr/bin/$f" | cut -c1-16)"
    fi
done
# La unidad de sesion tambien del repo, si existe en el arbol.
for u in "$REPO"/desktop/session/*.service; do
    [ -f "$u" ] || continue
    n=$(basename "$u")
    install -m 0644 "$u" "$MNT/etc/systemd/system/$n"
    say "stage unit $n"
done
say "stage sonda sha=$(sha256sum "$MNT/usr/local/bin/orion-t4.sh" | cut -c1-16)"
sync
umount "$MNT" 2>/dev/null || { sync; sleep 1; umount -l "$MNT" 2>/dev/null; }
mountpoint -q "$MNT" && { echo "STAGE=FAIL umount"; exit 2; }
say "STAGE=OK"

say "== 2. arranque QEMU (HDA + audiodev none, virtio-gpu 1280x800) =="
rm -f "$SER" "$QMP"
APPEND="root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 systemd.unit=orion-graphical.target systemd.show_status=1 loglevel=7 panic=10"
setsid nohup qemu-system-x86_64 -name orion-t4 \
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
say "QEMU_ALIVE pid=$(pgrep -f 'name orion-t4' | head -1)"

say "== 3. esperar la sonda del guest (max 480s) =="
ok=0
for i in $(seq 1 96); do
    sleep 5
    debugfs -R "cat /var/log/orion-t4.txt" "$IMG?offset=$OFF" > /tmp/t4-peek.txt 2>/dev/null
    if grep -qa 'T4=DONE' /tmp/t4-peek.txt; then ok=1; say "informe completo a los $((i*5))s"; break; fi
    [ $((i % 6)) -eq 0 ] && say "  ${i}0s: $(grep -ac . /tmp/t4-peek.txt 2>/dev/null) lineas en el informe"
done
say "informe_done=$ok (serial $(stat -c %s "$SER" 2>/dev/null || echo 0) B)"
[ "$ok" = 1 ] || say "AVISO: la sonda no sello T4=DONE; se extrae igual"

say "== 4. extraer evidencia (debugfs) =="
for i in $(seq 1 6); do
    debugfs -R "cat /var/log/orion-t4.txt" "$IMG?offset=$OFF" > "$EV/guest-t4.txt" 2>/dev/null
    grep -qa 'T4=DONE' "$EV/guest-t4.txt" && break
    sleep 5
done
cp -f "$SER" "$EV/serial-t4.log" 2>/dev/null
say "guest-t4 lines=$(wc -l < "$EV/guest-t4.txt")"

say "== 5. apagar QEMU =="
python3 - "$QMP" <<'PY' 2>/dev/null || true
import json, socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(10)
s.connect(sys.argv[1]); s.sendall((json.dumps({"execute":"quit"})+"\n").encode())
print("QMP=quit")
PY
for _ in $(seq 1 20); do pgrep -f 'name orion-t4' >/dev/null || break; sleep 1; done
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
sleep 2

say "== 6. resumen =="
grep -aE 'antes_raw|despues_42_raw|despues_73_raw|muteado_raw|desmuteado_raw|VOLUME_CHANGED|VOLUME_42_TO_73_CHANGED|MUTE_TOGGLED|BRIGHTNESSCTL_PRESENT|BRIGHTNESS_BACKLIGHT_DEVICES|T4_VERDICT' \
    "$EV/guest-t4.txt" 2>/dev/null | sed 's/^/   /'
echo "T4_PROBE=DONE evidencia=$EV"
