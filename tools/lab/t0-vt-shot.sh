#!/usr/bin/env bash
# FASE 0 / T0.1-T0.2: captura fiable del escritorio in-guest.
#
# Por qué existe: `screendump` de QMP devuelve NEGRO cuando la VT activa no es la
# del compositor (medido 2026-12-13: `lum=0.0 color=0.0 bordes=0.0` con el shell
# reportando `expuesta=1` y el wallpaper en `status=1`). Antes de capturar hay que
# saber QUÉ VT está activa, y eso sólo lo puede decir el guest.
#
# Lo que hace, en orden:
#   1. limpia el drop-in `layer.conf` que dejaron las pruebas de capa (vuelve al
#      default compilado: LayerBottom) e inyecta la sonda de VT.
#   2. arranca el guest y espera `VT_PROBE active=ttyN wayland=si|no` por ttyS0.
#   3. conmuta a la VT del compositor con `send-key ctrl alt fN` (N de la sonda).
#   4. intenta capturar y medir hasta que el frame esté compuesto.
#   5. apaga, lee el PNG de la imagen y publica la evidencia con el número.
#
# El veredicto exige `COMPUESTO=SI` sobre los píxeles: nada de "parece que sí".
set -uo pipefail
REPO="/mnt/c/ORION OS"
cd "$REPO" || exit 1
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
M=$RT/vt-inject
SER=$LAB/logs/serial-c.log
SHOTS=$LAB/logs/shots
EV=$REPO/docs/evidence/desktop-mvp/escritorio/in-guest
fail=0
say() { printf '%s VT: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "VT_RESULTADO=FALLA"; exit 1; }

[ -f "$IMG" ] || die "sin imagen $IMG"

say "== 1/5 preparando la copia =="
pkill -9 -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
losetup -D 2>/dev/null
sleep 2
mountpoint -q "$M" && umount "$M"
mkdir -p "$M"
mount -o loop,rw,offset=537919488 "$IMG" "$M" || die "no se pudo montar"

# Capa del escritorio: por defecto se borra el drop-in (queda el default
# compilado, LayerBottom). Con un argumento se prueba esa capa explícitamente,
# que es como se responde "¿KWin ignora Bottom?" sin reconstruir la imagen.
LAYER=${1:-default}
CONF="$M/etc/systemd/system/orion-session@orion.service.d/layer.conf"
install -d "$(dirname "$CONF")"
case "$LAYER" in
    default)
        rm -f "$CONF"
        say "   capa: default compilado (LayerBottom)"
        ;;
    bottom|top|background)
        printf '[Service]\nEnvironment=ORION_DESKTOP_LAYER=%s\n' "$LAYER" >"$CONF"
        say "   capa: ORION_DESKTOP_LAYER=$LAYER"
        ;;
    *)
        say "uso: $0 [default|bottom|top|background]"
        umount "$M" 2>/dev/null
        exit 64
        ;;
esac

cat >"$M/usr/local/bin/orion-vt-probe.sh" <<'GUEST'
#!/usr/bin/env bash
# Reporta la VT activa y si hay sesión Wayland. Sólo lee: no captura.
set -uo pipefail
OUT=/var/log/orion/vt-probe.txt
mkdir -p /var/log/orion
: >"$OUT"
log() { printf '%s\n' "$*" >>"$OUT"; printf '%s\n' "$*" >/dev/ttyS0 2>/dev/null || true; }

# Esperar la sesión (hasta 150 s).
for _ in $(seq 1 50); do
    [ -S /run/user/1000/wayland-0 ] && break
    sleep 3
done

WAY=no
[ -S /run/user/1000/wayland-0 ] && WAY=si

# VT activa: sysfs no necesita paquetes extra.
ACTIVE=$(cat /sys/class/tty/tty0/active 2>/dev/null || echo desconocida)
# Los procesos del compositor: qué tty usan.
KWIN_TTY=$(ps -o tty= -C kwin_wayland 2>/dev/null | tr -d ' ' | head -1)
SHELL_TTY=$(ps -o tty= -C orion-shell 2>/dev/null | tr -d ' ' | head -1)

log "VT_PROBE active=${ACTIVE} wayland=${WAY} kwin=${KWIN_TTY:-none} shell=${SHELL_TTY:-none}"
log "VT_SESIONES=$(loginctl list-sessions --no-legend 2>/dev/null | wc -l)"
exit 0
GUEST
chmod 0755 "$M/usr/local/bin/orion-vt-probe.sh"

cat >"$M/etc/systemd/system/orion-vt.service" <<'UNIT'
[Unit]
Description=ORION lab - reportar la VT activa
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 30
TimeoutStartSec=300
ExecStart=/usr/local/bin/orion-vt-probe.sh
SuccessExitStatus=0 1

[Install]
WantedBy=orion-graphical.target
UNIT
mkdir -p "$M/etc/systemd/system/orion-graphical.target.wants"
ln -sf ../orion-vt.service "$M/etc/systemd/system/orion-graphical.target.wants/orion-vt.service"
umount "$M" || die "umount"
sync
sha=$(sha256sum "$IMG" | awk '{print $1}')
printf '%s  %s\n' "$sha" "$(basename "$IMG")" >"$IMG.sha256"
say "   sonda instalada, sidecar ${sha:0:12}"

say "== 2/5 arrancando =="
rm -f "$SER" "$RT/qmp.sock"
mkdir -p "$SHOTS"
ORION_EXPECT="$sha" ORION_GPU=virtio ORION_DISP=none \
    bash tools/testing/lab-boot-c.sh >"$LAB/logs/vt-boot.log" 2>&1 \
    || { tail -4 "$LAB/logs/vt-boot.log" | sed 's/^/   /'; die "arranque"; }
say "   arranque lanzado"

say "== 3/5 esperando el reporte de VT =="
for _ in $(seq 1 70); do
    grep -qa 'VT_PROBE active=' "$SER" 2>/dev/null && break
    sleep 5
done
VT_LINE=$(grep -a 'VT_PROBE active=' "$SER" 2>/dev/null | tail -1 | tr -d '\000')
say "   ${VT_LINE:-<sin reporte>}"
if [ -z "$VT_LINE" ]; then
    say "   la sonda no reportó: se captura igual para tener el frame"
    VT_NUM=1
else
    VT_NUM=$(printf '%s\n' "$VT_LINE" | sed -n 's/.*active=tty\([0-9]*\).*/\1/p')
    [ -n "$VT_NUM" ] || VT_NUM=1
fi
say "   VT objetivo: tty$VT_NUM"

say "== 4/5 capturando por QMP =="
COMPUESTO=no
for _try in $(seq 1 12); do
    # La conmutación de VT es lo que trae la superficie del compositor al scanout.
    python3 tools/lab/qmp-input.py "$RT/qmp.sock" key ctrl alt "f$VT_NUM" >/dev/null 2>&1 || true
    sleep 6
    png=$SHOTS/vt-$_try.png
    python3 tools/testing/qemu-lab-qmp.py --sock "$RT/qmp.sock" screendump "$png" >/dev/null 2>&1 || continue
    med=$(python3 tools/lab/measure-frame.py "$png" 2>/dev/null)
    say "   intento $_try: $(stat -c %s "$png" 2>/dev/null || echo 0) B $(printf '%s' "$med" | head -1)"
    if printf '%s\n' "$med" | grep -q 'COMPUESTO=SI'; then
        COMPUESTO=si
        cp -f "$png" "$SHOTS/escritorio-final.png"
        break
    fi
done

if [ "$COMPUESTO" != si ]; then
    say "   no se compuso tras 12 intentos con tty$VT_NUM"
    fail=1
fi

say "== 5/5 apagando y publicando =="
python3 tools/lab/qmp-powerdown.py "$RT/qmp.sock" >/dev/null 2>&1 || true
for _ in $(seq 1 25); do
    pgrep -f 'qemu-system-x86_64 .*orion-os-test' >/dev/null 2>&1 || break
    sleep 3
done
pkill -9 -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
sleep 2

# El log del shell es la otra mitad de la evidencia: expuesta=1 o no.
mountpoint -q "$M" && umount "$M"
mount -o loop,ro,offset=537919488 "$IMG" "$M" 2>/dev/null || true
S=$M/home/orion/.local/state/orion
mkdir -p "$EV"
if [ -f "$S/shell-stderr.log" ]; then
    grep -a 'titulo=ORION Desktop' "$S/shell-stderr.log" | tail -2 >"$EV/desktop-expuesta.txt" 2>/dev/null || true
    grep -a 'wallpaper source=' "$S/shell-stderr.log" | tail -1 >>"$EV/desktop-expuesta.txt" 2>/dev/null || true
    sed 's/^/   /' "$EV/desktop-expuesta.txt"
    grep -qa 'titulo=ORION Desktop.*expuesta=1' "$EV/desktop-expuesta.txt" \
        || { say "   el Desktop no figura expuesta=1"; fail=1; }
fi
[ -f "$M/var/log/orion/vt-probe.txt" ] && cp -f "$M/var/log/orion/vt-probe.txt" "$EV/vt-probe.txt"
umount "$M" 2>/dev/null

if [ -f "$SHOTS/escritorio-final.png" ]; then
    cp -f "$SHOTS/escritorio-final.png" "$EV/escritorio.png"
    say "   publicada: $EV/escritorio.png ($(stat -c %s "$EV/escritorio.png") B)"
    python3 tools/lab/measure-frame.py "$EV/escritorio.png" | sed 's/^/   /'
fi

echo "VT_ACTIVA=tty$VT_NUM"
echo "VT_COMPUESTO=$COMPUESTO"
echo "VT_RESULTADO=$([ "$fail" -eq 0 ] && echo OK || echo FALLA)"
exit "$fail"
