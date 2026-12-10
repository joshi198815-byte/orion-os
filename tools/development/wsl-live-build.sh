#!/usr/bin/env bash
# ORION OS — build + corrida "en vivo" del shell dentro de WSL, sin compositor.
#
# El shell es LayerShell (necesita KWin), pero main.cpp acepta
#   --screenshot <dir> [--simulate-windows N]
# justamente para correr sobre xvfb en un host sin compositor y capturar las
# superficies reales (Dock, TopBar, Launcher, paneles). Eso es lo que hace este
# script: build con Ninja + corrida bajo Xvfb, y deja los PNG en OUT.
#
# Uso:  wsl -d Ubuntu-26.04 -- bash "/mnt/c/ORION OS/tools/development/wsl-live-build.sh"
#       LIVE_SKIP_BUILD=1 para recapturar sin recompilar.
set -uo pipefail

SRC_ROOT="/mnt/c/ORION OS"
SHELL_SRC="$SRC_ROOT/desktop/shell/orion-shell"

# main.cpp aborta con "no se ejecuta como root": el shell corre como usuario de
# sesion. En WSL root es el default, asi que se baja a RUNAS y se construye en su
# home (root:/root es 0700 y el binario quedaria inaccesible).
RUNAS="${RUNAS:-orionlive}"
if [[ $EUID -eq 0 ]] && id "$RUNAS" >/dev/null 2>&1; then
    RUN_HOME="$(getent passwd "$RUNAS" | cut -d: -f6)"
    AS_USER=(runuser -u "$RUNAS" -- env HOME="$RUN_HOME" XDG_RUNTIME_DIR=/tmp/orion-xdg)
    mkdir -p "$RUN_HOME" /tmp/orion-xdg
    chown "$RUNAS": "$RUN_HOME" /tmp/orion-xdg
    chmod 700 /tmp/orion-xdg
else
    RUNAS="$(id -un)"
    RUN_HOME="$HOME"
    AS_USER=(env)
fi
BUILD="$RUN_HOME/orion-live-build"
OUT="$SRC_ROOT/docs/evidence/live"
WINDOWS="${WINDOWS:-4}"
W=1280
H=800

step() { printf '\n=== %s ===\n' "$*"; }

step "dependencias"
missing=()
command -v xvfb-run >/dev/null || missing+=(xvfb)
command -v cmake     >/dev/null || missing+=(cmake)
command -v ninja     >/dev/null || missing+=(ninja-build)
if ((${#missing[@]})); then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq "${missing[@]}" || exit 20
fi

step "configure ($BUILD)"
mkdir -p "$BUILD" "$OUT"
cmake -S "$SHELL_SRC" -B "$BUILD" -G Ninja \
      -DCMAKE_BUILD_TYPE=Release 2>&1 | tail -30
[[ ${PIPESTATUS[0]} -eq 0 ]] || { echo "CONFIGURE_FAIL"; exit 21; }

if [[ "${LIVE_SKIP_BUILD:-0}" != "1" ]]; then
    step "build"
    cmake --build "$BUILD" -j"$(nproc)" 2>&1 | tail -40
    [[ ${PIPESTATUS[0]} -eq 0 ]] || { echo "BUILD_FAIL"; exit 22; }
fi

BIN="$(find "$BUILD" -maxdepth 3 -type f -perm -u+x -name 'orion-shell*' | head -1)"
[[ -x "$BIN" ]] || { echo "NO_BINARY"; find "$BUILD" -maxdepth 3 -type f -perm -u+x | head; exit 23; }
echo "BIN=$BIN"

step "corrida en vivo bajo Xvfb (${W}x${H}, $WINDOWS ventanas)"
rm -f "$OUT"/orion-live-*.png
LOG="$BUILD/run.log"
chown -R "$RUNAS": "$BUILD" 2>/dev/null
"${AS_USER[@]}" QML_DISABLE_DISK_CACHE=1 QT_QPA_PLATFORM=xcb \
    xvfb-run -a -s "-screen 0 ${W}x${H}x24" \
    "$BIN" --screenshot "$OUT" --simulate-windows "$WINDOWS" >"$LOG" 2>&1
rc=$?
echo "RC=$rc"
echo "--- stderr/warnings (QML) ---"
grep -E 'Cannot|is not a type|unavailable|Error|error:|QQml|Warning' "$LOG" | head -40
echo "--- capturas ---"
ls -l "$OUT" | head -20
exit $rc
