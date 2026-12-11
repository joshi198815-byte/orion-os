#!/usr/bin/env bash
# ORION OS - Evidencia in-guest de Configuracion (componente #10).
#
# Por que existe: las capturas de docs/evidence/desktop-mvp/settings/ se
# generaron con `orion-shell --screenshot`, que corre sin compositor
# ("Failed to create wl_display" en captura.log). Eso prueba como se dibuja el
# panel, no que el panel funcione en la sesion real. Este runner hace la prueba
# que importa:
#   1. inyecta una sonda que, con la sesion arriba, abre Configuracion por el
#      canal de control real (`orion-shell --toggle-settings`),
#   2. deja en el guest el estado que el panel muestra, leido de sus fuentes
#      reales (hostnamectl / timedatectl / zoneinfo / sysfs),
#   3. captura el framebuffer por QMP (1280x800, virtio-vga) y guarda PNG +
#      texto en docs/evidence/desktop-mvp/settings/in-guest/.
#
# Uso (WSL, root):  bash tools/lab/settings-evidence.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${SET_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/settings-root
WORK=$LAB/logs
EV=$REPO/docs/evidence/desktop-mvp/settings/in-guest
mkdir -p "$WORK/shots" "$EV"

say() { printf '%s SETTINGS: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "SETTINGS_RUN=FAILED"; exit 1; }

mount_img() {
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT"
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null ||
        die "no se pudo montar $IMG"
    [ -f "$MNT/etc/os-release" ] || die "$IMG no parece un rootfs ORION"
}

inject() {
    say "== 1/3 inyeccion de la sonda de configuracion =="
    [ -f "$IMG" ] || die "no existe $IMG"
    mount_img
    cat >"$MNT/usr/local/bin/orion-settings-probe.sh" <<'GUEST'
#!/usr/bin/env bash
# Abre el panel de Configuracion en la sesion viva y registra las fuentes reales.
set -uo pipefail
OUT=/var/log/orion/settings-probe.txt
mkdir -p /var/log/orion
: >"$OUT"
emit() { printf '%s\n' "$*" >>"$OUT"; }
# La marca de veredicto va a la consola Y a ttyS0. El kernel arranca con
# `console=tty0 console=ttyS0`, y /dev/console resuelve solo al PRIMERO, asi
# que la marca nunca llegaba al serial que lee el runner (medido 2026-12-10:
# sonda ejecutada, orion-shell pintando 6 ventanas, y SETTINGS_PROBE ausente de
# serial-c.log -> VERDICT=UNKNOWN).
mark() {
    printf '%s\n' "$*" >>"$OUT"
    for dev in /dev/console /dev/ttyS0; do
        [ -e "$dev" ] && printf 'SETTINGS_PROBE %s\n' "$*" >"$dev" 2>/dev/null
    done
}
emit "PROBE_START=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
for _ in $(seq 1 60); do
    [ -S /run/user/1000/wayland-0 ] && break
    sleep 2
done
if [ ! -S /run/user/1000/wayland-0 ]; then
    mark "VERDICT=NO_SESSION"
    exit 1
fi
emit "SESSION=wayland-0 presente"
# Fuentes que el panel muestra: se registran desde el guest, no se inventan.
emit "HOSTNAME_STATIC=$(hostnamectl --static 2>&1)"
emit "TIMEZONE=$(timedatectl show -p Timezone --value 2>&1)"
emit "NTP=$(timedatectl show -p NTP --value 2>&1)"
emit "LOCALTIME=$(readlink -f /etc/localtime 2>&1)"
emit "ZONETAB=$(grep -vc '^#' /usr/share/zoneinfo/zone.tab 2>/dev/null || echo 0)"
emit "BACKLIGHT=$(ls /sys/class/backlight 2>/dev/null | tr '\n' ' ')"
# Servicios del sistema (PARTE 2): el panel pinta lo que publica SystemServices.
# Se registra la MISMA fuente que lee el backend (nmcli / wpctl / sysfs) para
# poder contrastar la captura contra el host, no contra lo que el QML supone.
emit "NET_TOOL=$(command -v nmcli 2>/dev/null || echo ausente)"
emit "NET_STATE=$(LC_ALL=C nmcli -t -f STATE general 2>&1 | head -1)"
emit "NET_DEV=$(LC_ALL=C nmcli -t -f DEVICE,STATE,CONNECTION device status 2>&1 \
    | awk -F: '$2==\"connected\"{print $1\"/\"$3; exit}')"
emit "NET_IPV4=$(LC_ALL=C nmcli -t -f IP4.ADDRESS device show 2>&1 \
    | awk -F: 'NF>1{print $2; exit}')"
emit "NET_CONNECTIVITY=$(LC_ALL=C nmcli networking connectivity check 2>&1 | head -1)"
emit "AUDIO_TOOL=$(command -v wpctl 2>/dev/null || command -v pactl 2>/dev/null || echo ausente)"
emit "AUDIO_VOL=$(runuser -u orion -- env XDG_RUNTIME_DIR=/run/user/1000 \
    wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>&1 | head -1)"
emit "POWER_SUPPLY=$(ls /sys/class/power_supply 2>/dev/null | tr '\n' ' ')"
emit "DEFAULT_SINK=$(runuser -u orion -- env XDG_RUNTIME_DIR=/run/user/1000 \
    wpctl inspect @DEFAULT_AUDIO_SINK@ 2>&1 | grep -m1 node.description | cut -d'\"' -f2)"
# Apertura por el canal de control real del shell (socket en XDG_RUNTIME_DIR).
# Apertura por el canal de control real del shell. El socket lo publica el
# shell al arrancar: si la sonda lo intenta antes, `sendCommand` falla con
# "el shell no esta en ejecucion" (medido 2026-12-09, TOGGLE_RC=1). Un atajo
# global reintenta; se replica para no medir una carrera como si fuera el
# comportamiento del panel.
toggle_ok=0
for _try in $(seq 1 15); do
    runuser -u orion -- env \
        XDG_RUNTIME_DIR=/run/user/1000 \
        WAYLAND_DISPLAY=wayland-0 \
        DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
        /usr/bin/orion-shell --open-settings >>"$OUT" 2>&1
    rc=$?
    emit "TOGGLE_TRY=$_try RC=$rc"
    [ "$rc" -eq 0 ] && { toggle_ok=1; break; }
    sleep 2
done
emit "TOGGLE_OK=$toggle_ok"
sleep 3
if pgrep -x orion-shell >/dev/null 2>&1; then
    emit "SHELL=RUNNING pid=$(pgrep -x orion-shell | head -1)"
else
    emit "SHELL=AUSENTE"
fi
# Diagnostico: por que el panel no se ve, si no se ve. Se registra el log del
# wrapper/shell y las ventanas que el shell tiene mapeadas.
emit "-- runtime dir --"
ls -la /run/user/1000 2>&1 | head -20 >>"$OUT"
emit "-- sockets candidatos --"
for s in /run/user/1000/orion-shell /tmp/orion-shell /run/orion/shell.sock; do
    [ -e "$s" ] && emit "SOCKET=$s ($(stat -c '%U:%G %a' "$s" 2>/dev/null))" || emit "SOCKET_AUSENTE=$s"
done
emit "-- logs del shell --"
# orion-session-shell redirige el stderr del shell a $HOME/.local/state/orion/
# (ver desktop/session/orion-session-shell:57). Los warnings de QML —los que
# explican por que un panel no se pinta— solo aparecen ahi.
SHELL_LOG=/home/orion/.local/state/orion/shell-stderr.log
if [ -f "$SHELL_LOG" ]; then
    emit "LOG=$SHELL_LOG ($(stat -c %s "$SHELL_LOG")B)"
    SHELL_LOG_TAIL_TMP=/tmp/orion-settings-shelllog.txt
grep -aiE 'qml|warning|error|overlay|layer|settings|configuracion' "$SHELL_LOG" \
    | tail -40 >"$SHELL_LOG_TAIL_TMP" 2>/dev/null
cat "$SHELL_LOG_TAIL_TMP" >>"$OUT" 2>/dev/null
else
    emit "LOG_AUSENTE=$SHELL_LOG"
fi
for f in /run/user/1000/orion-shell-stderr.log /tmp/orion-shell-stderr.log; do
    [ -f "$f" ] && { emit "LOG=$f"; tail -20 "$f" >>"$OUT"; }
done
emit "-- journal de la sesion --"
journalctl -b -u 'orion-session@orion.service' --no-pager 2>&1 | tail -40 >>"$OUT"
# Veredicto MEDIDO, no asumido. Dos correcciones sobre la version anterior:
#  - `grep -ciE 'settings|configuracion'` sobre el log contaba las 6 lineas de
#    ventana del shell (siempre 6) y daba PANEL_ABIERTO sin panel en pantalla.
#  - el panel vive en la superficie Overlay, asi que la prueba real es que el
#    shell haya registrado `syncOverlay ... settings=true` (lo escribe Main.qml
#    en shell-stderr.log) y que esa superficie este `visible=1`.
PANEL_STATE=$(grep -ao 'syncOverlay wanted=[a-z]* visible=[a-z]* settings=[a-z]*' \
    "$SHELL_LOG" 2>/dev/null | tail -1)
emit "PANEL_STATE=${PANEL_STATE:-ausente}"
PANEL_OPEN=0
case "$PANEL_STATE" in
    *settings=true*) PANEL_OPEN=1 ;;
esac
# El ultimo estado del Overlay en el listado de ventanas del shell.
OVERLAY_VIS=$(grep -a 'titulo=ORION Overlay' "$SHELL_LOG" 2>/dev/null | tail -1 \
    | sed -n 's/.* visible=\([0-9]\).*/\1/p')
emit "OVERLAY_VISIBLE=${OVERLAY_VIS:-?}"
[ "${OVERLAY_VIS:-0}" = "1" ] || PANEL_OPEN=0
emit "PANEL_OPEN=$PANEL_OPEN"
if [ "$PANEL_OPEN" -eq 1 ]; then
    mark "VERDICT=PANEL_ABIERTO"
else
    mark "VERDICT=PANEL_NO_VISIBLE"
fi
exit 0
GUEST
    chmod 0755 "$MNT/usr/local/bin/orion-settings-probe.sh"
    cat >"$MNT/etc/systemd/system/orion-settings-probe.service" <<'UNIT'
[Unit]
Description=ORION OS - evidencia in-guest de Configuracion
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 20
TimeoutStartSec=300
ExecStart=/usr/bin/env bash /usr/local/bin/orion-settings-probe.sh
SuccessExitStatus=0 1
Nice=10

[Install]
WantedBy=multi-user.target
UNIT
    mkdir -p "$MNT/etc/systemd/system/multi-user.target.wants"
    ln -sf ../orion-settings-probe.service \
        "$MNT/etc/systemd/system/multi-user.target.wants/orion-settings-probe.service"
    # El binario del shell que corre la sesion tambien se puede stagear: sin esto
    # la corrida mediria el shell que ya traia la imagen, no el del repo (fue el
    # motivo de un falso "el shell no esta en ejecucion" con el comando nuevo).
    if [ -n "${SET_SHELL_BIN:-}" ] && [ -x "${SET_SHELL_BIN}" ]; then
        install -m 0755 "$SET_SHELL_BIN" "$MNT/usr/bin/orion-shell"
        say "   orion-shell stageado desde $SET_SHELL_BIN"
    fi
    # La imagen del lab se armo sin la capa grafica completa: sin
    # /usr/share/orion/{assets,kwin} el shell no puede pintar fondo ni publicar
    # ventanas y la captura sale en negro (medido 2026-12-10: "Cannot open
    # .../ORION_OS_Wallpaper_Base.svg", "no se encontro el script de KWin").
    # Se stagean desde el repo, igual que el binario del shell.
    local staged=0 src dst
    if [ -d "$REPO/desktop/shell/orion-shell/kwin/orion-windows" ]; then
        install -d "$MNT/usr/share/orion/kwin" "$MNT/usr/share/kwin/scripts"
        rm -rf "$MNT/usr/share/orion/kwin/orion-windows" \
               "$MNT/usr/share/kwin/scripts/orion-windows"
        cp -a "$REPO/desktop/shell/orion-shell/kwin/orion-windows" \
              "$MNT/usr/share/orion/kwin/"
        cp -a "$REPO/desktop/shell/orion-shell/kwin/orion-windows" \
              "$MNT/usr/share/kwin/scripts/"
        staged=$((staged + 1))
        say "   publicador de ventanas stageado (orion-windows)"
    fi
    if [ -f "$REPO/tools/graphical/assets.map" ]; then
        while IFS='|' read -r src dst; do
            case "$src" in ''|'#'*) continue ;; esac
            [ -f "$REPO/$src" ] || continue
            install -d "$MNT$(dirname "$dst")"
            install -m 0644 "$REPO/$src" "$MNT$dst"
            staged=$((staged + 1))
        done <"$REPO/tools/graphical/assets.map"
        say "   assets del brand kit stageados (assets.map)"
    fi
    say "   archivos stageados: $staged"
    umount "$MNT" 2>/dev/null
    sync
    [ -f "$IMG.sha256" ] && printf '%s  %s\n' \
        "$(sha256sum "$IMG" | awk '{print $1}')" "$(basename "$IMG")" >"$IMG.sha256"
    say "INJECT=OK"
}

boot() {
    say "== 2/3 arranque del guest (virtio-vga) =="
    local exp
    exp=$(sha256sum "$IMG" | awk '{print $1}')
    ORION_EXPECT="$exp" ORION_GPU="${ORION_GPU:-virtio}" \
        bash "$REPO/tools/testing/lab-boot-c.sh" >"$WORK/settings-boot.log" 2>&1 ||
        die "el arranque fallo (ver $WORK/settings-boot.log)"
    say "   arranque OK (pid $(pgrep -f 'qemu-system-x86_64 .*orion-c' | head -1))"
}

shoot() {
    say "== 3/3 captura, recoleccion y apagado =="
    # El PNG se escribe fuera de $EV: una corrida sin sesion no debe pisar la
    # evidencia versionada (ver la guarda al final de este bloque).
    local qmp=$RT/qmp.sock png=$WORK/shots/frame-settings.png
    local waited=0
    while [ "$waited" -lt 220 ]; do
        grep -qa 'SETTINGS_PROBE' "$WORK/serial-c.log" 2>/dev/null && break
        sleep 5
        waited=$((waited + 5))
    done
    [ "$waited" -ge 220 ] && say "   AVISO: sin marca SETTINGS_PROBE tras 220s"
    grep -a 'SETTINGS_PROBE' "$WORK/serial-c.log" 2>/dev/null | tail -1 | sed 's/^/   /'
    # Varias tomas: la primera puede caer antes de que el compositor termine de
    # pintar el panel (sale negro). Se elige la de mas bytes, no la primera.
    local best="" n
    for n in 1 2 3; do
        local ppm=$WORK/shots/settings-panel-$n.ppm
        sleep 5
        if python3 "$REPO/tools/lab/qmp-dock-shot.py" "$qmp" "$ppm" 640 400 300 1280x800 \
            >>"$WORK/settings-shots.log" 2>&1; then
            say "   toma $n: $(stat -c%s "$ppm" 2>/dev/null || echo 0) bytes"
            if [ -z "$best" ] || [ "$(stat -c%s "$ppm")" -gt "$(stat -c%s "$best")" ]; then
                best=$ppm
            fi
        else
            say "   toma $n: screendump fallo"
        fi
    done
    if [ -n "$best" ]; then
        python3 "$REPO/tools/lab/ppm2png.py" "$best" "$png" 2>&1 | sed 's/^/   /'
        say "   captura de esta corrida: $png ($(stat -c%s "$png" 2>/dev/null || echo 0) bytes)"
        # La marca NO_SESSION tambien contiene la cadena SETTINGS_PROBE (linea 59
        # de este script), asi que `grep SETTINGS_PROBE` promovia la captura de
        # consola 640x480 sobre la evidencia valida. Medido: corrida del
        # 2026-12-10T23:29Z dejo `M docs/evidence/.../frame-settings.png`.
        # Solo se promueve con el veredicto que prueba que el panel se abrio.
        if grep -qa 'SETTINGS_PROBE VERDICT=PANEL_ABIERTO' "$WORK/serial-c.log" 2>/dev/null; then
            mkdir -p "$EV"
            cp -f "$png" "$EV/frame-settings.png"
            say "   evidencia visual promovida: $EV/frame-settings.png"
        else
            say "   NO se promueve a $EV: el guest no emitio SETTINGS_PROBE VERDICT=PANEL_ABIERTO"
        fi
    else
        say "   AVISO: ninguna toma funciono"
    fi
    python3 "$REPO/tools/lab/qmp-powerdown.py" "$qmp" >/dev/null 2>&1 || true
    waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$waited" -ge 60 ] && { pkill -f "qemu-system-x86_64 .*orion-os-test"; break; }
        sleep 3
        waited=$((waited + 3))
    done
    # La recoleccion va DESPUES del apagado: montar en caliente una imagen que
    # QEMU tiene abierta con cache=none devuelve la tabla vieja y falla.
    bash "$REPO/tools/lab/collect-settings-evidence.sh" "$IMG" | sed 's/^/   /'
    echo "SETTINGS_RUN=OK"
}

inject || exit 1
boot || exit 1
shoot
