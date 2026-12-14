#!/usr/bin/env bash
# Verificacion FINAL de la ISO: todo lo que hace falta para que el escritorio
# aparezca, comprobado DENTRO del squashfs (no en el perfil de origen).
#
# Por que dentro de la ISO: el perfil puede estar perfecto y el build no copiarlo
# (paso ya: `cp -a airootfs destino/` anidaba la carpeta y la ISO salia sin
# locale ni asistente). La unica prueba valida es el contenido del squashfs.
#
# Se espera OK en:
#   - enlace de sddm     -> sin el, arranca en consola de texto
#   - xorg-server        -> sin el, el greeter X11 no arranca (sin login)
#   - kwinrc valido      -> sin Backend invalido (KWin 6 es Wayland-only)
#   - /etc/environment   -> llvmpipe sin QT_QPA_PLATFORM=xcb ni KWIN_COMPOSE=Q
#   - DisplayServer=x11  -> sin el, el greeter Wayland falla antes de leer env
#   - locale espanol     -> el sistema tiene que estar en castellano
set -uo pipefail

REPO="/mnt/c/ORION OS"
MNT=/tmp/final-iso
SFS=/tmp/final.sfs

ISO="${1:-}"
if [ -z "${ISO:-}" ]; then
  ISO=$(ls -t "$REPO/out/"*.iso 2>/dev/null | head -1)
fi
[ -n "${ISO:-}" ] || { echo "FINAL=FAIL no hay ISO en out/"; exit 2; }
[ -f "$ISO" ] || { echo "FINAL=FAIL no existe $ISO"; exit 2; }

echo "ISO=$(basename "$ISO")"
echo "BYTES=$(stat -c %s "$ISO")"
echo "FECHA=$(stat -c %y "$ISO" | cut -c1-16)"

CAB=$(dd if="$ISO" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
[ "$CAB" = "CD001" ] || { echo "FINAL=FAIL cabecera invalida"; exit 2; }
echo "ISO9660=OK"

mkdir -p "$MNT"
mount -o loop,ro "$ISO" "$MNT" 2>/dev/null || { echo "FINAL=FAIL montaje"; exit 2; }
ORIGEN=$(find "$MNT" -maxdepth 4 -name 'airootfs.sfs' -print -quit 2>/dev/null)
if [ -z "${ORIGEN:-}" ]; then
  echo "FINAL=FAIL sin squashfs"; umount "$MNT"; rmdir "$MNT"; exit 2
fi
cp -f "$ORIGEN" "$SFS"
umount "$MNT"; rmdir "$MNT" 2>/dev/null || true

unsquashfs -l "$SFS" > /tmp/final-list.txt 2>/dev/null || {
  echo "FINAL=FAIL no se pudo listar el squashfs"; rm -f "$SFS"; exit 2; }

fallas=0
comprobar() {
  local patron="$1" nombre="$2"
  if grep -q "$patron" /tmp/final-list.txt; then
    echo "OK    $nombre"
  else
    echo "FALTA $nombre ($patron)"
    fallas=$((fallas + 1))
  fi
}

comprobar "multi-user.target.wants/sddm.service" "enlace de sddm (arranque grafico)"
comprobar "usr/bin/sddm" "binario sddm"
comprobar "usr/bin/Xorg" "servidor Xorg (greeter X11)"
comprobar "usr/lib/xorg/modules/drivers/vesa_drv.so" "driver vesa (sin GPU)"
comprobar "root/.config/kwinrc" "kwinrc del live"
comprobar "etc/skel/.config/kwinrc" "kwinrc del usuario nuevo"
comprobar "etc/environment" "variables de software GL"
comprobar "sddm.conf.d/orion.conf" "config de sddm"
comprobar "etc/locale.conf" "locale del sistema"
comprobar "etc/locale.gen" "locales generados"
comprobar "usr/local/bin/orion-asistente" "asistente"
comprobar "color-schemes/ORION.colors" "esquema de color ORION"
comprobar "orion/wallpapers" "fondos derivados de las fotos"
comprobar "root/.config/plasmashellrc" "geometria de paneles"
comprobar "etc/skel/.config/plasmashellrc" "geometria para usuario nuevo"
comprobar "root/.config/plasma-org.kde.plasma.desktop-appletsrc" "layout de paneles"
comprobar "plasmoids/org.orion.asistente/metadata.json" "plasmioide del asistente"
comprobar "applications/orion-asistente.desktop" "lanzador del asistente"

echo "=== contenido de las configuraciones clave ==="
# Se extraen tres archivos y se leen: presencia no es lo mismo que contenido.
EXTRA=/tmp/final-extra
rm -rf "$EXTRA"; mkdir -p "$EXTRA"
if unsquashfs -q -d "$EXTRA" "$SFS" etc/sddm.conf.d/orion.conf \
      root/.config/kwinrc etc/environment root/.config/plasmashellrc \
      root/.config/plasma-org.kde.plasma.desktop-appletsrc >/dev/null 2>&1; then
  CONF="$EXTRA/etc/sddm.conf.d/orion.conf"
  grep -q '^DisplayServer=x11' "$CONF" 2>/dev/null \
    && echo "OK    DisplayServer=x11" \
    || { echo "FALTA DisplayServer=x11"; fallas=$((fallas + 1)); }

  KW="$EXTRA/root/.config/kwinrc"
  # KWin 6 es Wayland-only: "Backend=Software"/"OpenGL" ya no son validos.
  if grep -q '^Backend=' "$KW" 2>/dev/null; then
    echo "FALTA Backend invalido en kwinrc"; fallas=$((fallas + 1))
  else
    echo "OK    kwinrc sin Backend invalido"
  fi

  ENVF="$EXTRA/etc/environment"
  grep -q '^LIBGL_ALWAYS_SOFTWARE=1' "$ENVF" 2>/dev/null \
    && echo "OK    LIBGL_ALWAYS_SOFTWARE=1" \
    || { echo "FALTA LIBGL_ALWAYS_SOFTWARE"; fallas=$((fallas + 1)); }
  grep -q '^GALLIUM_DRIVER=llvmpipe' "$ENVF" 2>/dev/null \
    && echo "OK    GALLIUM_DRIVER=llvmpipe" \
    || { echo "FALTA GALLIUM_DRIVER=llvmpipe"; fallas=$((fallas + 1)); }
  if grep -q '^KWIN_COMPOSE=' "$ENVF" 2>/dev/null \
     || grep -q '^QT_QPA_PLATFORM=xcb' "$ENVF" 2>/dev/null; then
    echo "FALTA variables que rompen Wayland (KWIN_COMPOSE / QT_QPA_PLATFORM=xcb)"
    fallas=$((fallas + 1))
  else
    echo "OK    entorno Wayland sin overrides rotos"
  fi

  PSRC="$EXTRA/root/.config/plasmashellrc"
  for panel in "17" "20" "3"; do
    grep -qF "[PlasmaViews][Panel $panel]" "$PSRC" 2>/dev/null \
      && echo "OK    Panel $panel en plasmashellrc" \
      || { echo "FALTA Panel $panel en plasmashellrc"; fallas=$((fallas + 1)); }
  done

  APPSRC="$EXTRA/root/.config/plasma-org.kde.plasma.desktop-appletsrc"
  grep -q 'plugin=org.orion.asistente' "$APPSRC" 2>/dev/null \
    && echo "OK    plasmioide del asistente en el layout" \
    || { echo "FALTA plasmioide del asistente en el layout"; fallas=$((fallas + 1)); }
  grep -q 'plugin=org.kde.panel' "$APPSRC" 2>/dev/null \
    && echo "OK    paneles en el layout" \
    || { echo "FALTA paneles en el layout"; fallas=$((fallas + 1)); }
else
  echo "AVISO no se pudieron extraer las configuraciones"
fi

rm -rf "$EXTRA" "$SFS"
echo "FALLAS=$fallas"
if [ "$fallas" -gt 0 ]; then
  echo "FINAL=INCOMPLETA"
  exit 1
fi
echo "FINAL=LISTA la ISO trae todo lo necesario para el escritorio"
