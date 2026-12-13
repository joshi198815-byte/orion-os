#!/usr/bin/env bash
# Captura el escritorio in-guest con grim y trae la evidencia al repo.
#
# Sustituye al capturador por QMP para este caso: con KWin mandando el scanout por
# DRM, `screendump` devuelve negro (medido 2026-12-13). grim corre dentro del
# guest y devuelve lo compuesto de verdad.
#
# Uso: bash tools/lab/shot-grim-in-guest.sh
set -uo pipefail
REPO="/mnt/c/ORION OS"
cd "$REPO" || exit 1
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
M=$RT/grim-inject
SER=$LAB/logs/serial-c.log
EV=$REPO/docs/evidence/desktop-mvp/escritorio/in-guest
fail=0
say() { printf '%s GRIMSHOT: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

[ -f "$IMG" ] || { say "FALLA sin imagen"; exit 2; }

say "== 1/4 inyectando la sonda =="
mountpoint -q "$M" && umount "$M"
mkdir -p "$M"
mount -o loop,rw,offset=537919488 "$IMG" "$M" || { say "FALLA mount"; exit 3; }
tr -d '\r' < tools/lab/guest-shot-grim.sh > "$M/usr/local/bin/orion-grim-shot.sh"
chmod 0755 "$M/usr/local/bin/orion-grim-shot.sh"
cat > "$M/etc/systemd/system/orion-grim.service" <<'UNIT'
[Unit]
Description=ORION lab - captura del escritorio con grim
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 25
TimeoutStartSec=300
ExecStart=/usr/local/bin/orion-grim-shot.sh
SuccessExitStatus=0 1

[Install]
WantedBy=orion-graphical.target
UNIT
mkdir -p "$M/etc/systemd/system/orion-graphical.target.wants"
ln -sf ../orion-grim.service "$M/etc/systemd/system/orion-graphical.target.wants/orion-grim.service"
umount "$M"
sync
sha=$(sha256sum "$IMG" | awk '{print $1}')
printf '%s  %s\n' "$sha" "$(basename "$IMG")" >"$IMG.sha256"
say "   sonda instalada, sidecar ${sha:0:12}"

say "== 2/4 arrancando =="
pkill -9 -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
sleep 2
rm -f "$SER" "$RT/qmp.sock"
ORION_EXPECT="$sha" ORION_GPU=virtio ORION_DISP=none \
    bash tools/testing/lab-boot-c.sh >"$LAB/logs/grim-boot.log" 2>&1 \
    || { tail -4 "$LAB/logs/grim-boot.log" | sed 's/^/   /'; say "FALLA arranque"; exit 4; }
say "   arranque lanzado"

say "== 3/4 esperando la captura (sesión + 25 s + grim) =="
for _ in $(seq 1 70); do
    grep -qa 'SHOT_RESULTADO' "$SER" 2>/dev/null && break
    sleep 5
done
grep -a 'wayland=\|intento \|SHOT_RESULTADO' "$SER" 2>/dev/null | tail -6 | sed 's/^/   /'
grep -qa 'SHOT_RESULTADO=OK' "$SER" 2>/dev/null || { say "   la sonda no dio OK"; fail=1; }

say "== 4/4 leyendo el PNG de la imagen =="
python3 tools/lab/qmp-powerdown.py "$RT/qmp.sock" >/dev/null 2>&1 || true
for _ in $(seq 1 25); do
    pgrep -f 'qemu-system-x86_64 .*orion-os-test' >/dev/null 2>&1 || break
    sleep 3
done
pkill -9 -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
sleep 2
mountpoint -q "$M" && umount "$M"
mount -o loop,ro,offset=537919488 "$IMG" "$M" 2>/dev/null || { say "FALLA mount ro"; exit 5; }
mkdir -p "$EV"
if [ -s "$M/var/log/orion/escritorio.grim.png" ]; then
    cp -f "$M/var/log/orion/escritorio.grim.png" "$EV/escritorio.png"
    cp -f "$M/var/log/orion/escritorio.grim.txt" "$EV/escritorio-grim.txt" 2>/dev/null || true
    say "   captura: $(stat -c %s "$EV/escritorio.png") B"
    python3 tools/lab/measure-frame.py "$EV/escritorio.png" | sed 's/^/   /'
    python3 tools/lab/measure-frame.py "$EV/escritorio.png" | grep -q 'COMPUESTO=SI' \
        || { say "   frame NO compuesto"; fail=1; }
else
    say "   no se escribió el PNG"; fail=1
fi
umount "$M"

echo "GRIMSHOT=$([ "$fail" -eq 0 ] && echo PASS || echo FAIL)"
echo "FRAME=$EV/escritorio.png"
exit "$fail"
