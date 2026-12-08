#!/usr/bin/env bash
# T5 — corrida in-guest: instala polkitd + la regla 50-orion-settings.rules en la
# copia de trabajo del laboratorio, arranca QEMU y extrae del serial las marcas
# T5MARK de la sonda tools/testing/t5-guest-polkit.sh.
#
# Uso: t5-probe-verify.sh [--bg]
# Evidencia: docs/evidence/desktop-mvp/t2-t5/
set -uo pipefail
if [ "${1:-}" = "--bg" ]; then
    LOG=/var/tmp/orion-lab/logs/t5-probe.log
    mkdir -p /var/tmp/orion-lab/logs
    setsid nohup bash "$0" >"$LOG" 2>&1 &
    echo "LAUNCHED pid=$! log=$LOG"
    exit 0
fi

REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
MNT=$RT/t5-root
OFF=537919488
SER=$LAB/logs/t5-serial.log
QLOG=$LAB/logs/t5-qemu.log
QMP=$RT/qmp-t5.sock
EV="$REPO/docs/evidence/desktop-mvp/t2-t5"
mkdir -p "$EV" "$LAB/logs" "$MNT"
say() { printf '%s t5-probe: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

[ -f "$IMG" ] || { echo "STAGE=FAIL sin imagen $IMG"; exit 2; }

say "== 1. stage (sonda + regla + polkitd) =="
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
for _ in $(seq 1 20); do pgrep -f 'qemu-system-x86_64' >/dev/null || break; sleep 1; done
mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null
if ! timeout 120 mount -o rw,loop,offset=$OFF "$IMG" "$MNT" 2>/tmp/t5-mount.err; then
    say "mount rw fallo ($(cat /tmp/t5-mount.err)); se intenta con noload"
    timeout 120 mount -o rw,loop,noload,offset=$OFF "$IMG" "$MNT" || { echo "STAGE=FAIL mount"; exit 2; }
fi

# La regla versionada del repo (misma que instala build-base-image.sh).
install -d -m 0755 "$MNT/etc/polkit-1/rules.d"
install -m 0644 "$REPO/platform/system-base/config/polkit/50-orion-settings.rules" \
    "$MNT/etc/polkit-1/rules.d/50-orion-settings.rules"
say "regla: $(wc -l < "$MNT/etc/polkit-1/rules.d/50-orion-settings.rules") lineas"
# Regla de diagnóstico (solo laboratorio): expone local/active/grupo/asiento/
# sesión del sujeto real a través de `pkcheck` sobre acciones propias.
install -m 0644 "$REPO/tools/testing/t5-polkit-diag.rules" \
    "$MNT/etc/polkit-1/rules.d/49-orion-t5-diag.rules"
install -m 0644 "$REPO/tools/testing/t5-polkit-diag.policy" \
    "$MNT/usr/share/polkit-1/actions/org.orion.t5.diag.policy"
say "regla diag: $(wc -l < "$MNT/etc/polkit-1/rules.d/49-orion-t5-diag.rules") lineas + policy"

# La sonda de T4 (audio/brillo) arranca en el mismo target y compite por el
# guest: se deshabilita para que la medición de T5 no dependa de ella.
rm -f "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-t4.service"
say "orion-t4 deshabilitado en la copia de trabajo"

# Sonda y unidad.
tr -d '\r' < "$REPO/tools/testing/t5-guest-polkit.sh" > "$MNT/usr/local/bin/orion-t5.sh"
chmod 0755 "$MNT/usr/local/bin/orion-t5.sh"
cat > "$MNT/etc/systemd/system/orion-t5.service" <<'UNIT'
[Unit]
Description=ORION T5 - sonda de polkit para el panel de Configuracion
After=orion-session@orion.service polkit.service systemd-timedated.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/orion-t5.sh
TimeoutStartSec=600
RemainAfterExit=yes

[Install]
WantedBy=orion-graphical.target
UNIT
mkdir -p "$MNT/etc/systemd/system/orion-graphical.target.wants"
ln -sf /etc/systemd/system/orion-t5.service \
    "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-t5.service"

# polkitd no está en la imagen de hoy (packages-graphical.txt lo declara recién
# ahora): se instala en la copia de trabajo para poder medir la regla. Es el
# único paso de esta cadena que necesita red.
if [ -x "$MNT/usr/lib/polkit-1/polkitd" ]; then
    say "polkitd=ya instalado"
else
    say "polkitd ausente: instalando en la copia de trabajo (chroot apt)"
    cp -f /etc/resolv.conf "$MNT/etc/resolv.conf.orion-t5" 2>/dev/null || true
    chroot "$MNT" /bin/sh -c 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends polkitd' \
        > "$LAB/logs/t5-apt.log" 2>&1
    rc=$?
    say "apt rc=$rc (log $LAB/logs/t5-apt.log)"
    [ -x "$MNT/usr/lib/polkit-1/polkitd" ] && say "polkitd=INSTALADO" || say "polkitd=SIGUE_AUSENTE"
fi
say "stage sonda sha=$(sha256sum "$MNT/usr/local/bin/orion-t5.sh" | cut -c1-16)"
sync
umount "$MNT" 2>/dev/null || { sync; sleep 1; umount -l "$MNT" 2>/dev/null; }
mountpoint -q "$MNT" && { echo "STAGE=FAIL umount"; exit 2; }
say "STAGE=OK"

say "== 2. arranque QEMU (sin GPU: la sonda sólo necesita la sesión y D-Bus) =="
rm -f "$SER" "$QMP"
APPEND="root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 systemd.unit=orion-graphical.target systemd.show_status=1 loglevel=7 panic=10"
setsid nohup qemu-system-x86_64 -name orion-t5 \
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
say "QEMU_ALIVE pid=$(pgrep -f 'name orion-t5' | head -1)"

say "== 3. esperar la sonda del guest (max 600s) =="
ok=0
for i in $(seq 1 120); do
    sleep 5
    if grep -aq 'T5MARK done' "$SER" 2>/dev/null; then ok=1; say "sonda completa a los $((i*5))s"; break; fi
    [ $((i % 12)) -eq 0 ] && say "  $((i*5))s: $(grep -ac 'T5MARK' "$SER" 2>/dev/null || echo 0) marcas T5MARK"
done
say "sonda_done=$ok (serial $(stat -c %s "$SER" 2>/dev/null || echo 0) B)"

say "== 4. extraer evidencia =="
cp -f "$SER" "$EV/serial-t5.log" 2>/dev/null
grep -a 'T5MARK' "$EV/serial-t5.log" | sed 's/^T5MARK //' > "$EV/guest-t5.txt" 2>/dev/null
say "guest-t5 lines=$(wc -l < "$EV/guest-t5.txt" 2>/dev/null || echo 0)"

say "== 5. apagar QEMU =="
python3 - "$QMP" <<'PY' 2>/dev/null || true
import json, socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(10)
s.connect(sys.argv[1]); s.sendall((json.dumps({"execute":"quit"})+"\n").encode())
print("QMP=quit")
PY
for _ in $(seq 1 20); do pgrep -f 'name orion-t5' >/dev/null || break; sleep 1; done
pkill -9 -f 'qemu-system-x86_64' 2>/dev/null
sleep 2

say "== 6. resumen =="
grep -aE 'rule=|polkitd=|admin_user=|SET_TIMEZONE|SET_HOSTNAME|SET_NTP|SIN_SESION|FUERA_GRUPO|timezone_after|hostname_after|restore' \
    "$EV/guest-t5.txt" 2>/dev/null | sed 's/^/   /'
echo "T5_PROBE=DONE evidencia=$EV"
