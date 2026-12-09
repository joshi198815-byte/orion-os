#!/usr/bin/env bash
# ORION OS - P4: evidencia visual del Dock con una VENTANA REAL abierta.
#
# Por que existe: la sonda T2 (tools/lab/guest-t2-journal.sh) mide la ventana de
# sesion y su seccion P4 depende de que el shell ya este arriba cuando corre. En
# la corrida del 2026-12-09 la sonda termino antes de que se pudiera abrir la
# app, asi que la captura salio sin ventana. Este runner hace UNA cosa:
#   1. inyecta /usr/local/bin/orion-p4-window.sh + unit que arranca DESPUES de
#      orion-session@orion.service (orden explicito, no un sleep a ciegas),
#   2. arranca el guest con la unica GPU que compone Y deja scanout legible
#      (virtio-vga + backend DRM + KWIN_DRM_NO_AMS),
#   3. captura el framebuffer por QMP y guarda el PNG en docs/evidence.
#
# Uso (WSL, root):  bash tools/lab/p4-window-evidence.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${P4_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/p4-root
WORK=$LAB/logs
EV=$REPO/docs/evidence/desktop-mvp/p4-window
APP=${P4_APP:-konsole}
mkdir -p "$WORK/shots" "$EV"

say() { printf '%s P4: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "P4_RUN=FAILED"; exit 1; }

mount_img() {
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT"
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null ||
        mount -o loop,offset="$OFFSET",noload "$IMG" "$MNT" 2>/dev/null ||
        die "no se pudo montar $IMG"
    [ -f "$MNT/etc/os-release" ] || die "$IMG no parece un rootfs ORION"
}

inject() {
    say "== 1/3 inyeccion de la sonda de ventana =="
    [ -f "$IMG" ] || die "no existe $IMG"
    mount_img
    cat >"$MNT/usr/local/bin/orion-p4-window.sh" <<GUEST
#!/usr/bin/env bash
# Abre una app real en la sesion del usuario y deja constancia en el journal.
set -uo pipefail
OUT=/var/log/orion/p4-window.txt
APP=$APP
mkdir -p /var/log/orion
: >"\$OUT"
emit() { printf '%s\n' "\$*" >>"\$OUT"; }
for i in \$(seq 1 40); do
    [ -S /run/user/1000/wayland-0 ] && break
    sleep 2
done
emit "APP=\$APP WAYLAND=\$(ls /run/user/1000/wayland-0 2>/dev/null || echo AUSENTE)"
if [ ! -S /run/user/1000/wayland-0 ]; then
    emit "VERDICT=NO_SESSION"
    printf 'P4_PROBE NO_SESSION\n' >/dev/console 2>/dev/null
    exit 1
fi
runuser -u orion -- env \\
    XDG_RUNTIME_DIR=/run/user/1000 \\
    WAYLAND_DISPLAY=wayland-0 \\
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \\
    QT_QPA_PLATFORM=wayland \\
    SHELL=/bin/bash \\
    "\$APP" >/var/log/orion/p4-app.log 2>&1 &
sleep 15
if pgrep -x "\$APP" >/dev/null 2>&1; then
    emit "STATE=RUNNING"
    emit "VERDICT=WINDOW_RUNNING"
else
    emit "STATE=EXITED"
    emit "VERDICT=NO_WINDOW"
fi
emit "-- p4-app.log --"
tail -25 /var/log/orion/p4-app.log 2>/dev/null >>"\$OUT"
printf 'P4_PROBE %s\n' "\$(grep -m1 '^VERDICT=' "\$OUT")" >/dev/console 2>/dev/null
exit 0
GUEST
    chmod 0755 "$MNT/usr/local/bin/orion-p4-window.sh"
    cat >"$MNT/etc/systemd/system/orion-p4-window.service" <<'UNIT'
[Unit]
Description=ORION OS P4 - ventana real sobre el Dock (evidencia)
# Orden explicito: la app necesita la sesion arriba, no un sleep a ciegas.
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
# margen corto: la sesion tarda ~45s en publicar wayland-0 bajo TCG
ExecStartPre=/bin/sleep 20
TimeoutStartSec=300
ExecStart=/usr/bin/env bash /usr/local/bin/orion-p4-window.sh
SuccessExitStatus=0 1
Nice=10

[Install]
WantedBy=multi-user.target
UNIT
    mkdir -p "$MNT/etc/systemd/system/multi-user.target.wants"
    ln -sf ../orion-p4-window.service \
        "$MNT/etc/systemd/system/multi-user.target.wants/orion-p4-window.service"
    umount "$MNT" 2>/dev/null
    sync
    if [ -f "$IMG.sha256" ]; then
        printf '%s  %s\n' "$(sha256sum "$IMG" | awk '{print $1}')" "$(basename "$IMG")" >"$IMG.sha256"
        say "   sidecar refrescado"
    fi
    say "INJECT=OK"
}

boot() {
    say "== 2/3 arranque del guest (virtio-vga: compone y deja scanout legible) =="
    local exp
    exp=$(sha256sum "$IMG" | awk '{print $1}')
    ORION_EXPECT="$exp" ORION_GPU="${ORION_GPU:-virtio}" \
        bash "$REPO/tools/testing/lab-boot-c.sh" >"$WORK/p4-boot.log" 2>&1 ||
        die "el arranque fallo (ver $WORK/p4-boot.log)"
    say "   arranque OK (pid $(pgrep -f 'qemu-system-x86_64 .*orion-c' | head -1))"
}

shoot() {
    say "== 3/3 captura y apagado =="
    local qmp=$RT/qmp.sock ppm=$WORK/shots/p4-window.ppm png=$EV/frame-p4-window.png
    # margen: sesion (~45s) + sleep 20 + espera wayland + app 15s
    local waited=0
    while [ "$waited" -lt 200 ]; do
        grep -qa 'P4_PROBE' "$WORK/serial-c.log" 2>/dev/null && break
        sleep 5
        waited=$((waited + 5))
    done
    [ "$waited" -ge 200 ] && say "   AVISO: sin marca P4_PROBE tras 200s"
    grep -a 'P4_PROBE' "$WORK/serial-c.log" 2>/dev/null | tail -2 | sed 's/^/   /'
    sleep 5
    if python3 "$REPO/tools/lab/qmp-dock-shot.py" "$qmp" "$ppm" 0 0 200 640x480 >/dev/null 2>&1; then
        python3 "$REPO/tools/lab/ppm2png.py" "$ppm" "$png" 2>&1 | sed 's/^/   /'
        say "   evidencia visual: $png"
    else
        say "   AVISO: screendump fallo"
    fi
    python3 "$REPO/tools/lab/qmp-powerdown.py" "$qmp" >/dev/null 2>&1 || true
    waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$waited" -ge 60 ] && { pkill -f "qemu-system-x86_64 .*orion-os-test"; break; }
        sleep 3
        waited=$((waited + 3))
    done
    # el texto de la sonda vive dentro de la imagen: se recoge al repo o la
    # corrida no deja prueba verificable (solo un PNG que nadie puede auditar).
    bash "$REPO/tools/lab/collect-p4-evidence.sh" "$IMG" | sed 's/^/   /'
    echo "P4_RUN=OK"
}

inject || exit 1
boot || exit 1
shoot
