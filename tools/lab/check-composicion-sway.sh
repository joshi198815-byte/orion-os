#!/usr/bin/env bash
# ORION OS — mide la COMPOSICIÓN del escritorio en segundos, sin QEMU.
#
# Por qué existe: el frame in-guest salía negro con el wallpaper en `Ready`, y no
# se podía distinguir "el QML no pinta" de "el compositor no compone la capa
# Background". Cada corrida con QEMU cuesta ~13 min; esto lo resuelve en ~15 s con
# un compositor wlroots real (sway headless), que implementa wlr-layer-shell
# igual que KWin.
#
# Qué prueba: arranca sway sin pantalla física, lanza orion-shell como usuario sin
# privilegios (el shell rechaza root), captura el output con `grim` y mide los
# píxeles. Si el frame de sway sale con el wallpaper y el del guest sale negro,
# el problema es KWin y no el shell.
#
# Uso: bash tools/lab/check-composicion-sway.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
BIN=${ORION_SHELL_BIN:-/tmp/orion-shell-build/build/orion-shell}
ROOTFS=${1:-/var/tmp/orion-lab/rootfs}
ASSETS="$ROOTFS/usr/share/orion/assets"
OUT=${OUT:-$REPO/.jarvis/render/sway-desktop.png}
LOG=${LOG:-/tmp/sway-orion.log}
CFG=/tmp/sway-orion.conf
FAIL=0

[ -x "$BIN" ] || { echo "FALLA sin binario $BIN"; exit 2; }
[ -d "$ASSETS/wallpapers" ] || { echo "FALLA sin assets en $ASSETS"; exit 2; }
command -v sway >/dev/null || { echo "FALLA sin sway (apt-get install sway)"; exit 2; }
command -v grim >/dev/null || { echo "FALLA sin grim"; exit 2; }

mkdir -p "$(dirname "$OUT")"
mkdir -p /var/tmp/orion-sway-cache
cat >"$CFG" <<'CONF'
# Compositor mínimo: sin barra ni atajos. Con backend headless el output se
# llama HEADLESS-1; se fija el tamaño en vez de confiar en el default.
output HEADLESS-1 resolution 1280x800
CONF

pkill -f 'sway -c /tmp/sway-orion.conf' 2>/dev/null
sleep 1

# XDG_RUNTIME_DIR propio y accesible: si sway corre como root, publica el socket
# en /run/user/0 y el shell sin privilegios no puede abrirlo ("Failed to create
# wl_display (Permission denied)"). Medido 2026-12-13.
UID_RUN=${UID_RUN:-65534}
RTDIR=/var/tmp/orion-sway-rt
rm -rf "$RTDIR"
mkdir -p "$RTDIR"
chown "$UID_RUN:$UID_RUN" "$RTDIR" 2>/dev/null || chmod 1777 "$RTDIR"

# sway, el shell y grim bajo el mismo UID sin privilegios: mezclar root con
# 65534 deja el socket wayland inaccesible (medido 2026-12-13).
RUNAS=(setpriv --reuid="$UID_RUN" --regid="$UID_RUN" --clear-groups)

# Headless: sin DRM ni pantalla física.
"${RUNAS[@]}" env XDG_RUNTIME_DIR="$RTDIR" HOME=/tmp \
    WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman \
    sway -c "$CFG" >"$LOG" 2>&1 &
SWAY_PID=$!
sleep 4

SOCK=$(ls "$RTDIR"/wayland-* 2>/dev/null | head -1)
if [ -z "$SOCK" ]; then
    echo "FALLA sway no creó socket wayland"
    sed 's/^/  sway: /' "$LOG" | head -8
    kill $SWAY_PID 2>/dev/null; exit 2
fi
echo "WAYLAND=$SOCK"

# Sin privilegios: el shell aborta con "no se ejecuta como root".
"${RUNAS[@]}" \
    env WAYLAND_DISPLAY="$(basename "$SOCK")" XDG_RUNTIME_DIR="$RTDIR" \
    HOME=/tmp ORION_ASSET_ROOT="$ASSETS" QT_QPA_PLATFORM=wayland \
    XDG_CACHE_HOME=/var/tmp/orion-sway-cache QT_QPA_PLATFORMTHEME= \
    "$BIN" >"$LOG.shell" 2>&1 &
SHELL_PID=$!
sleep 8

echo "=== el compositor ve al shell ==="
grep -aE 'ORION (Desktop|Top Bar|Dock)|wallpaper source|ReferenceError' "$LOG.shell" | tail -6 | sed 's/^/  /'

echo "=== captura del output compuesto ==="
# grim necesita AMBOS: el runtime dir y el nombre del display wayland.
if "${RUNAS[@]}" env XDG_RUNTIME_DIR="$RTDIR" WAYLAND_DISPLAY="$(basename "$SOCK")" grim "$OUT" 2>/tmp/grim.err; then
    echo "  GRIM=OK $(stat -c %s "$OUT") B"
else
    echo "  GRIM=FALLA $(head -1 /tmp/grim.err)"
    FAIL=1
fi

echo "=== medición ==="
if [ -f "$OUT" ]; then
    # measure-frame.py: sin dependencias. visual-diff.py necesita Pillow, que en
    # WSL no esta, y por eso el veredicto no llegaba a imprimirse.
    if ! python3 "$REPO/tools/lab/measure-frame.py" "$OUT"; then
        FAIL=1
    fi
fi

kill $SHELL_PID 2>/dev/null
sleep 1
kill $SWAY_PID 2>/dev/null
echo "FRAME=$OUT"
exit "$FAIL"
