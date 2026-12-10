#!/usr/bin/env bash
# Lanza ORION Shell en vivo sobre el Wayland de WSLg (ventana real en Windows).
set -uo pipefail
BIN="${BIN:-/var/tmp/orion-shell-build/orion-shell}"
LOG="${LOG:-/var/tmp/orion-shell.log}"
USER_NAME="${USER_NAME:-orion}"
SRC="/mnt/c/ORION OS"
# wayland = WSLg directo; xcb = XWayland, unico backend donde grabWindow(0)
# devuelve la pantalla completa con las ventanas de otras apps.
PLATFORM="${PLATFORM:-wayland}"
SHOT_DIR="${SHOT_DIR:-}"
# DISPLAY destino: por defecto el XWayland de WSLg (:0). Con Xvfb se pasa :99;
# ahi no hay compositor que redirija las ventanas, asi que grabWindow(0) si
# devuelve el contenido real (bajo WSLg el root esta sin pintar = PNG negro).
TARGET_DISPLAY="${TARGET_DISPLAY:-:0}"

[ -x "$BIN" ] || { echo "FALTA binario: $BIN" >&2; exit 2; }

# usuario de sesión (el shell rechaza root)
id "$USER_NAME" >/dev/null 2>&1 || useradd -m -s /bin/bash "$USER_NAME"

# acceso al socket Wayland de WSLg (vive en /run/user/0)
chmod 755 /run/user/0 2>/dev/null || true
chmod 666 /run/user/0/wayland-0 2>/dev/null || true
# idem para XWayland cuando se corre por xcb
chmod 755 /tmp/.X11-unix 2>/dev/null || true
chmod 666 /tmp/.X11-unix/X0 2>/dev/null || true
[ "$TARGET_DISPLAY" != ":0" ] && chmod 666 "/tmp/.X11-unix/X${TARGET_DISPLAY#:}" 2>/dev/null
DISPLAY="$TARGET_DISPLAY" xhost +local: >/dev/null 2>&1 || true

pkill -u "$USER_NAME" -f orion-shell >/dev/null 2>&1 || true
sleep 1

: > "$LOG"
sudo -u "$USER_NAME" \
  setsid nohup env HOME="/home/$USER_NAME" \
      XDG_RUNTIME_DIR=/run/user/0 \
      WAYLAND_DISPLAY=wayland-0 \
      DISPLAY="$TARGET_DISPLAY" \
      QT_QPA_PLATFORM="$PLATFORM" \
      QT_LOGGING_RULES="qt.qpa.*=false" \
      ORION_REPO_ROOT="$SRC" \
      "$BIN" ${SHOT_DIR:+--screenshot "$SHOT_DIR"} >"$LOG" 2>&1 &
PID=$!
echo "pid=$PID log=$LOG"
sleep 8
echo "== vivo =="
kill -0 "$PID" 2>/dev/null && echo "RUNNING" || echo "MUERTO"
echo "== log =="
tail -40 "$LOG"
