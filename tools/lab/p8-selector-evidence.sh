#!/usr/bin/env bash
# ORION OS - p8: evidencia visual in-guest del SELECTOR DE ESCRITORIOS abierto.
#
# Por que existe: un `screendump` suelto (tools/testing/lab-selector-shot.sh)
# prueba que hay pixeles, no que el selector se ABRA. Teclas globales por QMP
# no son deterministas: Meta sola no toca el selector del shell (sus atajos son
# Meta+K / Meta+N / Meta+L, y el selector se abre por ShellBridge). Este runner
# usa el camino de control real del shell -`orion-shell --toggle-desktops`- y
# produce un PAR de frames del mismo guest: cerrado y abierto. Sin el par no se
# puede distinguir "el selector esta abierto" de "el dock siempre estuvo ahi".
#
# El veredicto no lo decide el script: la sonda del guest escribe
# `P8_PROBE VERDICT=...` en ttyS0 y el host solo promueve la captura si el
# marcador aparece ANTES de la toma. Igual que settings-evidence.sh.
#
# Uso (WSL, root):  bash tools/lab/p8-selector-evidence.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${P8_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/p8-root
WORK=$LAB/logs
SER=$WORK/serial-c.log
QMP=$RT/qmp.sock
EV=$REPO/docs/evidence/desktop-mvp/p8-selector/in-guest
mkdir -p "$WORK/shots" "$EV"

say() { printf '%s P8: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "P8_RUN=FAILED"; exit 1; }

mount_img() {
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT"
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null || die "no se pudo montar $IMG"
    [ -f "$MNT/etc/os-release" ] || die "$IMG no parece un rootfs ORION"
}

inject() {
    say "== 1/3 inyeccion de la sonda del selector =="
    [ -f "$IMG" ] || die "no existe $IMG"
    mount_img
    cat >"$MNT/usr/local/bin/orion-p8-selector.sh" <<'GUEST'
#!/usr/bin/env bash
# Abre y cierra el selector de escritorios en la sesion viva, marcando cada
# etapa en ttyS0 para que el host sepa que frame corresponde a que estado.
set -uo pipefail
OUT=/var/log/orion/p8-selector.txt
mkdir -p /var/log/orion
: >"$OUT"
emit() { printf '%s\n' "$*" | tee -a "$OUT"; }
mark() { printf 'P8_PROBE %s\n' "$*" | tee -a "$OUT" >/dev/ttyS0 2>/dev/null; }

for _ in $(seq 1 90); do
    [ -S /run/user/1000/wayland-0 ] && [ -S /run/user/1000/orion-shell ] && break
    sleep 2
done
emit "wayland=$(ls /run/user/1000/wayland-0 2>&1)"
# El socket de control NO lleva extension: ShellBridge::listen() publica
# $XDG_RUNTIME_DIR/orion-shell (src/shellbridge.cpp:10,24-32).
emit "shell_socket=$(ls /run/user/1000/orion-shell 2>&1)"
if [ ! -S /run/user/1000/wayland-0 ]; then
    mark "VERDICT=NO_SESSION"
    exit 1
fi

shell_ctl() {
    runuser -u orion -- env \
        XDG_RUNTIME_DIR=/run/user/1000 \
        WAYLAND_DISPLAY=wayland-0 \
        DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
        /usr/bin/orion-shell "$@" >>"$OUT" 2>&1
}

# Estado CERRADO: el selector nace cerrado con la sesion, asi que esta marca se
# emite ANTES de tocarlo. El par cerrado/abierto no depende de clics previos.
sleep 3
mark "VERDICT=CERRADO"

# Estado ABIERTO por el canal de control real (con reintento: el socket del
# shell aparece un instante despues de la sesion y la primera entrega falla).
ok=0
for _try in $(seq 1 15); do
    if shell_ctl --toggle-desktops; then ok=1; break; fi
    emit "TOGGLE_TRY=$_try rc=$?"
    sleep 2
done
if [ "$ok" -ne 1 ]; then
    mark "VERDICT=TOGGLE_FALLO"
    exit 1
fi
sleep 4
emit "SHOT=$(ls -l /run/user/1000/orion-shell 2>&1)"
mark "VERDICT=SELECTOR_ABIERTO"
# Se mantiene abierto mientras el host toma el frame.
sleep 25
exit 0
GUEST
    chmod 0755 "$MNT/usr/local/bin/orion-p8-selector.sh"

    cat >"$MNT/etc/systemd/system/orion-p8.service" <<'UNIT'
[Unit]
Description=ORION p8 - sonda del selector de escritorios
After=orion-session@orion.service graphical.target
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/orion-p8-selector.sh
SuccessExitStatus=0 1
Nice=10

[Install]
WantedBy=multi-user.target
UNIT
    mkdir -p "$MNT/etc/systemd/system/multi-user.target.wants"
    ln -sf ../orion-p8.service \
        "$MNT/etc/systemd/system/multi-user.target.wants/orion-p8.service"
    say "   sonda + unidad instaladas (orion-p8.service)"
    umount "$MNT" 2>/dev/null
    sync
    [ -f "$IMG.sha256" ] && printf '%s  %s\n' \
        "$(sha256sum "$IMG" | awk '{print $1}')" "$(basename "$IMG")" >"$IMG.sha256"
    say "INJECT=OK"
}

boot() {
    say "== 2/3 arranque del guest (virtio-vga, el unico scanout legible por QMP) =="
    pkill -f "qemu-system-x86_64 .*orion-os-test" 2>/dev/null
    sleep 2
    rm -f "$SER"
    local exp
    exp=$(sha256sum "$IMG" | awk '{print $1}')
    ORION_EXPECT="$exp" ORION_GPU="${ORION_GPU:-virtio}" ORION_DISP="${ORION_DISP:-none}" \
        bash "$REPO/tools/testing/lab-boot-c.sh" >"$WORK/p8-boot.log" 2>&1
    local rc=$?
    [ "$rc" -eq 0 ] || { tail -5 "$WORK/p8-boot.log" | sed 's/^/   /'; die "arranque rc=$rc"; }
    say "   arranque lanzado"
}

wait_mark() {
    local pat=$1 max=${2:-240} waited=0
    while [ "$waited" -lt "$max" ]; do
        grep -qaF "P8_PROBE $pat" "$SER" 2>/dev/null && { say "   marcador: $pat"; return 0; }
        sleep 3; waited=$((waited + 3))
    done
    say "   TIMEOUT esperando marcador: $pat"
    return 1
}

shot_ev() {
    local name=$1 out=$WORK/shots/$1.png
    python3 "$REPO/tools/testing/qemu-lab-qmp.py" --sock "$QMP" screendump "$out" >/dev/null 2>&1 \
        || { say "   screendump fallo ($name)"; return 1; }
    local sz; sz=$(stat -c %s "$out" 2>/dev/null || echo 0)
    say "   frame $name ${sz} B"
    [ "$sz" -gt 2000 ] || { say "   frame vacio ($name)"; return 1; }
    return 0
}

shoot() {
    say "== 3/3 capturas por QMP =="
    local fallos=0
    wait_mark 'VERDICT=CERRADO' 300 || fallos=$((fallos+1))
    shot_ev p8-cerrado || fallos=$((fallos+1))
    wait_mark 'VERDICT=SELECTOR_ABIERTO' 300 || fallos=$((fallos+1))
    sleep 2
    shot_ev p8-selector || fallos=$((fallos+1))
    shot_ev p8-selector-a || fallos=$((fallos+1))

    local a=$WORK/shots/p8-cerrado.png b=$WORK/shots/p8-selector.png
    if [ -f "$a" ] && [ -f "$b" ]; then
        local ha hb
        ha=$(sha256sum "$a" | cut -d' ' -f1)
        hb=$(sha256sum "$b" | cut -d' ' -f1)
        say "   sha cerrado=${ha:0:16} abierto=${hb:0:16}"
        if [ "$ha" = "$hb" ]; then
            say "   FALLA anti-vacuidad: abrir el selector no cambio el frame"
            fallos=$((fallos+1))
        else
            say "   ANTI_VACUIDAD=OK (el frame cambio al abrir el selector)"
        fi
    fi

    if [ "$fallos" -eq 0 ]; then
        cp -f "$b" "$EV/p8-selector.png"
        cp -f "$a" "$EV/p8-cerrado.png"
        grep -a 'P8_PROBE' "$SER" | tail -5 >"$EV/p8-probe.txt"
        say "   evidencia promovida a $EV"
        echo "P8_RESULTADO=OK"
    else
        say "   NO se promueve: fallos=$fallos"
        echo "P8_RESULTADO=FALLA fallos=$fallos"
    fi
    python3 "$REPO/tools/lab/qmp-powerdown.py" "$QMP" >/dev/null 2>&1 || true
    local waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$waited" -ge 60 ] && { pkill -f "qemu-system-x86_64 .*orion-os-test"; break; }
        sleep 3; waited=$((waited + 3))
    done
    [ "$fallos" -eq 0 ] && return 0 || return 1
}

inject
boot
shoot
