#!/usr/bin/env bash
# P4 — deja orion-shell VIVO sobre XWayland y abre xterm (app ajena) para que
# la captura del escritorio Windows muestre dock + top bar + una ventana que no
# es del shell. No captura: eso lo hace cap-windows.ps1 del lado Windows,
# porque bajo WSLg el root X no compone los pixeles de las ventanas
# (grabWindow(0) devuelve un PNG casi vacio, medido: 5242B).
set -uo pipefail

BIN="${BIN:-/var/tmp/orion-shell-build/orion-shell}"
LOG="${LOG:-/var/tmp/orion-p4-live.log}"
USER_NAME=orion

[ -x "$BIN" ] || { echo "SESSION=FAIL falta binario $BIN"; exit 1; }

id "$USER_NAME" >/dev/null 2>&1 || useradd -m -s /bin/bash "$USER_NAME"
chmod 755 /run/user/0 2>/dev/null || true
chmod 666 /run/user/0/wayland-0 2>/dev/null || true
chmod 755 /tmp/.X11-unix 2>/dev/null || true
chmod 666 /tmp/.X11-unix/X0 2>/dev/null || true
xhost +local: >/dev/null 2>&1 || true

pkill -u "$USER_NAME" -f orion-shell >/dev/null 2>&1 || true
pkill -u "$USER_NAME" -f xterm >/dev/null 2>&1 || true
sleep 1

run_as() {
  sudo -u "$USER_NAME" setsid nohup env \
    HOME="/home/$USER_NAME" \
    XDG_RUNTIME_DIR=/run/user/0 \
    WAYLAND_DISPLAY=wayland-0 \
    DISPLAY=:0 \
    QT_QPA_PLATFORM="${PLATFORM:-xcb}" \
    QT_LOGGING_RULES="qt.qpa.*=false" \
    ORION_REPO_ROOT="/mnt/c/ORION OS" \
    "$@"
}

: > "$LOG"
run_as "$BIN" >"$LOG" 2>&1 &
echo "shell_pid=$!"
sleep 5

# xterm = ventana ajena, prueba que el dock convive con una app que no controla.
run_as xterm -T "xterm ajena" >/dev/null 2>&1 &
echo "xterm_pid=$!"
sleep 3

echo "== procesos =="
pgrep -u "$USER_NAME" -af orion-shell || echo "SHELL_NO_VIVO"
pgrep -u "$USER_NAME" -af xterm || echo "XTERM_NO_VIVO"
echo "== log shell =="
tail -5 "$LOG" 2>/dev/null || true
echo "SESSION=OK"
exit 0
