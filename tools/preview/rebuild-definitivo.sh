#!/usr/bin/env bash
# Lanza el rebuild definitivo de ORION con las tres correcciones de video.
#
# Correcciones acumuladas que entran en esta ISO:
#   1. Enlace de sddm (via preparar.sh, que ahora SI llama archwsl-build.sh).
#   2. /etc/environment con render por SOFTWARE (llvmpipe) y SIN overrides que
#      rompen Wayland (QT_QPA_PLATFORM=xcb, KWIN_COMPOSE=Q: este ultimo hacia
#      segfault a kwin_wayland 6.8).
#   3. sddm con `DisplayServer=x11` + xorg-server/xf86-video-vesa en el perfil,
#      porque el greeter de sddm necesita X11 y kwin_wayland no inicializa sin GPU.
#
# Sin (3) el greeter X11 no arrancaria y el sistema quedaria SIN login. Por eso
# se verifica que los paquetes existan antes de gastar 40 minutos.
set -uo pipefail

REPO="/mnt/c/ORION OS"
BUILD="$REPO/.jarvis/scripts/archwsl-build.sh"
LOG=/root/orion-build.log

[ -f "$BUILD" ] || { echo "REBUILD=FAIL falta $BUILD"; exit 2; }

# --- Guards que evitan un build inutil -----------------------------------
echo "=== guards ==="
fallas=0

# 1. Los paquetes de X11 tienen que existir en los repos.
for p in xorg-server xf86-video-vesa xorg-xrandr plasma-desktop sddm; do
  if pacman -Si "$p" >/dev/null 2>&1; then
    echo "PKG_OK=$p"
  else
    echo "PKG_FALTA=$p"
    fallas=$((fallas + 1))
  fi
done

# 2. El conf de sddm debe pedir X11.
CONF="$REPO/orion-profile/airootfs/etc/sddm.conf.d/orion.conf"
grep -q '^DisplayServer=x11' "$CONF" 2>/dev/null && echo "SDDM_X11=OK" \
  || { echo "SDDM_X11=FALTA"; fallas=$((fallas + 1)); }

# 3. kwinrc SIN backend invalido (KWin 6 es Wayland-only) en ambas ubicaciones.
for f in root/.config/kwinrc etc/skel/.config/kwinrc; do
  if grep -q '^Backend=' "$REPO/orion-profile/airootfs/$f" 2>/dev/null; then
    echo "KWINRC=FALTA $f (Backend invalido)"; fallas=$((fallas + 1))
  else
    echo "KWINRC=OK $f"
  fi
done

# 4. /etc/environment con las variables de software GL.
grep -q 'LIBGL_ALWAYS_SOFTWARE=1' "$REPO/orion-profile/airootfs/etc/environment" 2>/dev/null \
  && echo "ENV_SOFTWARE=OK" || { echo "ENV_SOFTWARE=FALTA"; fallas=$((fallas + 1)); }

echo "GUARDS_FALLAS=$fallas"
if [ "$fallas" -gt 0 ]; then
  echo "REBUILD=ABORTADO (corregir los FALTA de arriba)"
  exit 3
fi

# --- Limpiar y lanzar ----------------------------------------------------
for p in $(pgrep -f 'archwsl-build.sh|mkarchiso|mksquashfs|xorriso' 2>/dev/null || true); do
  kill -9 "$p" 2>/dev/null || true
done
sleep 3
for m in $(mount 2>/dev/null | awk '/\/root\/orion-build/ {print $3}' | sort -r); do
  umount -lf "$m" 2>/dev/null || true
done

: > "$LOG"
setsid nohup bash "$BUILD" >"$LOG" 2>&1 < /dev/null &
sleep 15

if pgrep -f archwsl-build.sh >/dev/null 2>&1; then
  echo "REBUILD=LANZADO pid=$(pgrep -f archwsl-build.sh | head -1)"
  echo "--- primeras lineas ---"
  tail -4 "$LOG" | tr -d '\0'
else
  echo "REBUILD=FALLA no quedo vivo"
  tail -15 "$LOG"
  exit 1
fi
