#!/usr/bin/env bash
# Corre ORION Shell en PRIMER PLANO (mantiene viva la sesión WSL mientras el PTY exista).
set -uo pipefail
BIN="${BIN:-/var/tmp/orion-shell-build/orion-shell}"
USER_NAME="${USER_NAME:-orion}"
SRC="/mnt/c/ORION OS"

[ -x "$BIN" ] || { echo "FALTA binario: $BIN" >&2; exit 2; }
id "$USER_NAME" >/dev/null 2>&1 || useradd -m -s /bin/bash "$USER_NAME"

chmod 755 /run/user/0 2>/dev/null || true
chmod 666 /run/user/0/wayland-0 2>/dev/null || true
pkill -u "$USER_NAME" -f orion-shell >/dev/null 2>&1 || true
sleep 1

echo "== lanzando orion-shell (foreground) =="
exec sudo -u "$USER_NAME" \
  env HOME="/home/$USER_NAME" \
      XDG_RUNTIME_DIR=/run/user/0 \
      WAYLAND_DISPLAY=wayland-0 \
      QT_QPA_PLATFORM=wayland \
      QT_LOGGING_RULES="qt.qpa.*=false" \
      ORION_REPO_ROOT="$SRC" \
      "$BIN" 2>&1 | tee /var/tmp/orion-shell.log
