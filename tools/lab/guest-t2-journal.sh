#!/usr/bin/env bash
# ORION OS - T2: sonda de la VENTANA de sesion grafica.
#
# Corre DENTRO del guest como oneshot que depende de orion-graphical.target.
# Objetivo: responder una sola pregunta con datos, no con impresiones:
#   ?la sesion wayland (KWin + orion-shell) sigue viva a los N segundos de
#    arrancar, o el guest vuelve a una consola de texto?
#
# Muestrea cada T2_SAMPLE segundos hasta T2_WINDOW y deja:
#   - la serie temporal (unidad, sesiones logind, procesos kwin/shell, tty activa)
#   - el journal del arranque filtrado a los subsistemas que importan
#   - los logs propios del shell (/var/log/orion/*.log) y last-graphical-failure
#
# READ-ONLY sobre el sistema: no escribe fuera de /var/log/orion y /dev/console.
set -uo pipefail

OUT=/var/log/orion/t2-session-window.txt
WINDOW=${T2_WINDOW:-180}
SAMPLE=${T2_SAMPLE:-10}
UNIT=orion-session@orion.service

mkdir -p /var/log/orion
: >"$OUT"

emit() { printf '%s\n' "$*" >>"$OUT"; }
mark() { printf 'T2_PROBE %s\n' "$*" >/dev/console 2>/dev/null || true; }

emit "ORION-T2 SESSION WINDOW"
emit "START=$(date -u +%Y-%m-%dT%H:%M:%SZ) WINDOW_S=$WINDOW SAMPLE_S=$SAMPLE"
emit "UNIT=$UNIT"
emit ""
emit "== serie temporal =="

t=0
last_down_t=""
while [ "$t" -le "$WINDOW" ]; do
    st=$(systemctl show -p ActiveState --value "$UNIT" 2>/dev/null)
    sub=$(systemctl show -p SubState --value "$UNIT" 2>/dev/null)
    sessions=$(loginctl list-sessions --no-legend 2>/dev/null | wc -l)
    wayland=$(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}' \
        | xargs -r -n1 loginctl show-session -p Type 2>/dev/null | grep -c 'Type=wayland')
    kwin=$(pgrep -c -f kwin_wayland 2>/dev/null); [ -z "$kwin" ] && kwin=0
    shell=$(pgrep -c -f orion-shell 2>/dev/null); [ -z "$shell" ] && shell=0
    tty=$(cat /sys/class/tty/tty0/active 2>/dev/null); [ -z "$tty" ] && tty="?"
    # "UP" exige las tres cosas: unidad activa, kwin vivo y shell vivo.
    if [ "$st" = "active" ] && [ "$kwin" -gt 0 ] && [ "$shell" -gt 0 ]; then
        verdict=UP
    else
        verdict=DOWN
        [ -z "$last_down_t" ] && last_down_t=$t
    fi
    line="t=${t}s verdict=$verdict unit=${st:-?}/${sub:-?} sessions=$sessions wayland=$wayland kwin=$kwin shell=$shell tty=$tty"
    emit "$line"
    mark "$line"
    sleep "$SAMPLE"
    t=$((t + SAMPLE))
done

emit ""
emit "FIRST_DOWN_AT=${last_down_t:-none}"
if [ -z "$last_down_t" ]; then
    emit "T2_SESSION=UP_STABLE"
else
    emit "T2_SESSION=DOWN_AT_${last_down_t}s"
fi

emit ""
emit "== systemctl status $UNIT =="
systemctl status "$UNIT" --no-pager -l 2>&1 | head -40 >>"$OUT"

emit ""
emit "== loginctl sessions =="
loginctl list-sessions --no-pager 2>&1 | head -20 >>"$OUT"
for s in $(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}'); do
    emit "-- session $s --"
    loginctl show-session "$s" -p Id -p Type -p State -p Active -p Remote -p TTY 2>&1 >>"$OUT"
done

emit ""
emit "== journalctl -u orion-session@orion.service (sin filtro) =="
journalctl -b -u orion-session@orion.service --no-pager -o cat 2>/dev/null | tail -150 >>"$OUT"

emit ""
emit "== journalctl -b (subsistemas de la sesion) =="
journalctl -b --no-pager -o short-precise 2>/dev/null \
    | grep -aiE 'orion|kwin|logind|drm|bochs|oom|out of memory|segfault|core-dump|Failed|Stopped|Killed|watchdog' \
    | tail -500 >>"$OUT"

emit ""
emit "== systemd: resultado real de la unidad =="
systemctl show orion-session@orion.service \
    -p ActiveState -p SubState -p Result -p ExecMainStatus -p ExecMainCode \
    -p StatusErrno -p NRestarts 2>&1 >>"$OUT"
emit "-- ExecStart declarado --"
systemctl cat orion-session@orion.service --no-pager 2>&1 | head -30 >>"$OUT"

emit ""
emit "== hardware grafico visible en el guest =="
emit "dri_nodes=$(ls /dev/dri 2>/dev/null | tr '\n' ' ')"
emit "dri_card=$(ls -l /dev/dri/card* 2>/dev/null | tr '\n' '|')"
emit "vga=$(lspci 2>/dev/null | grep -iE 'vga|display' | tr '\n' '|')"
emit "modules=$(lsmod 2>/dev/null | grep -E 'virtio_gpu|bochs|drm' | awk '{print $1}' | tr '\n' ' ')"

# El lanzador escribe en $HOME/.local/state/orion (no en /var/log): se copia
# a /var/log/orion para que el runner lo pueda recuperar montando la imagen.
HOME_ORION=/home/orion
LOG_DIR=$HOME_ORION/.local/state/orion
emit ""
emit "== $LOG_DIR =="
ls -l "$LOG_DIR" 2>&1 >>"$OUT"
mkdir -p /var/log/orion/session
# shell-stderr.log: el wrapper del shell manda ahi el stderr de orion-shell. Sin
# este archivo, un shell vivo pero en bucle de error se ve igual que uno sano
# (medido 2026-12-09: 3265B de stderr con la sesion reportada UP).
for f in session.log kwin.log shell-stderr.log; do
    if [ -f "$LOG_DIR/$f" ]; then
        size=$(stat -c %s "$LOG_DIR/$f" 2>/dev/null)
        cp "$LOG_DIR/$f" "/var/log/orion/session/$f" 2>/dev/null
        emit "-- $f (${size:-?}B) --"
        grep -avE 'kf.config.core' "$LOG_DIR/$f" | tail -80 >>"$OUT"
    else
        emit "-- $f AUSENTE --"
    fi
done

emit ""
emit "== last-graphical-failure =="
cat "$LOG_DIR/last-graphical-failure" 2>/dev/null >>"$OUT"
cat /var/log/orion/last-graphical-failure 2>/dev/null >>"$OUT"

emit ""
emit "== P4: ventana real sobre el Dock =="
# P4 exige una ventana de aplicacion ABIERTA con el escritorio compuesto por el
# backend DRM. Se lanza una app real en la sesion del usuario y se decide con
# datos (proceso vivo + linea del tracker del shell), no con una impresion del
# framebuffer. La captura del host queda como evidencia visual.
P4_APP=${P4_APP:-konsole}
P4_STATE=SKIP
if [ -S /run/user/1000/wayland-0 ]; then
    runuser -u orion -- env \
        XDG_RUNTIME_DIR=/run/user/1000 \
        WAYLAND_DISPLAY=wayland-0 \
        DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus \
        QT_QPA_PLATFORM=wayland \
        SHELL=/bin/bash \
        "$P4_APP" >/var/log/orion/p4-app.log 2>&1 &
    sleep 12
    if pgrep -x "$P4_APP" >/dev/null 2>&1; then
        P4_STATE=RUNNING
    else
        P4_STATE=EXITED
    fi
    P4_TRACK=$(grep -ac "$P4_APP" "$HOME_ORION/.local/state/orion/shell-diag.log" 2>/dev/null)
    emit "P4_APP=$P4_APP STATE=$P4_STATE TRACK_LINES=${P4_TRACK:-0}"
    emit "-- p4-app.log --"
    tail -20 /var/log/orion/p4-app.log 2>/dev/null >>"$OUT"
    if [ "$P4_STATE" = "RUNNING" ]; then
        emit "P4_VERDICT=WINDOW_RUNNING"
    else
        emit "P4_VERDICT=NO_WINDOW"
    fi
else
    emit "P4_VERDICT=SKIP_SIN_SESION (no hay wayland-0)"
fi
mark "P4_PROBE $P4_STATE"

emit ""
emit "END=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
mark "DONE $(grep -c '^t=' "$OUT") muestras"
exit 0
