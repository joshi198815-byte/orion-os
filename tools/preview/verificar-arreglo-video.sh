#!/usr/bin/env bash
# Verifica que el arreglo de pantalla negra sea COHERENTE antes de compilar.
#
# El arreglo es: sddm con greeter X11 (DisplayServer=x11) porque kwin_wayland no
# puede pintar sin GPU. Eso exige dos cosas que hay que comprobar, o el resultado
# seria peor que el bug (sin login directamente):
#   1. La version de sddm soporta DisplayServer (>= 0.21).
#   2. El servidor Xorg y el driver por software estan instalados/en la lista.
set -uo pipefail

REPO="/mnt/c/ORION OS"
PAQUETES="$REPO/orion-profile/packages.x86_64"

echo "=== version de sddm ==="
if pacman -Si sddm >/dev/null 2>&1; then
  VER=$(pacman -Si sddm 2>/dev/null | awk -F': ' '/^Version/{print $2; exit}')
  echo "SDDM_VERSION=$VER"
  MAYOR=$(echo "$VER" | cut -d. -f1)
  MENOR=$(echo "$VER" | cut -d. -f2)
  if [ "${MAYOR:-0}" -gt 0 ] || [ "${MENOR:-0}" -ge 21 ]; then
    echo "DISPLAYSERVER=SOPORTADO"
  else
    echo "DISPLAYSERVER=NO_SOPORTADO (necesita >= 0.21)"
  fi
else
  echo "SDDM=no_en_repos"
fi

echo "=== paquetes del perfil: X11 y software ==="
for p in xorg-server xorg-xrandr mesa xf86-video-vesa; do
  if grep -qx "$p" "$PAQUETES"; then
    echo "PERFIL_TIENE=$p"
  elif pacman -Si "$p" >/dev/null 2>&1; then
    echo "PERFIL_FALTA=$p (existe en repos)"
  else
    echo "NO_EXISTE=$p"
  fi
done

echo "=== el conf de sddm tiene DisplayServer ==="
CONF="$REPO/orion-profile/airootfs/etc/sddm.conf.d/orion.conf"
if grep -q '^DisplayServer=x11' "$CONF"; then
  echo "CONF_DISPLAYSERVER=OK"
else
  echo "CONF_DISPLAYSERVER=FALTA"
fi
if grep -q '^Backend=' "$REPO/orion-profile/airootfs/root/.config/kwinrc" 2>/dev/null \
   || grep -q '^KWIN_COMPOSE=' "$REPO/orion-profile/airootfs/etc/environment" 2>/dev/null \
   || grep -q '^QT_QPA_PLATFORM=xcb' "$REPO/orion-profile/airootfs/etc/environment" 2>/dev/null; then
  echo "CONF_KWINRC=FALTA (backend/vars invalidas para KWin 6 Wayland)"
else
  echo "CONF_KWINRC=OK"
fi
echo "FIN=ok"
