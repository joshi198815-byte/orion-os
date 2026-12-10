#!/usr/bin/env bash
# ORION OS — verificacion de la capa grafica instalada en un rootfs (Fase 4).
#
# Comprueba hechos sobre el rootfs, no sobre el repositorio: binario del shell,
# sesion, unidades systemd, configuracion del compositor y assets de marca.
# Imprime PASS/FAIL por chequeo y devuelve 0 solo si todos pasan.
#
# Uso:
#   tools/graphical/verify-graphical.sh                 # rootfs por defecto
#   R=/ruta/rootfs tools/graphical/verify-graphical.sh
set -uo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
R="${R:-/var/tmp/orion/work/rootfs}"
ASSET_MAP="$REPO_ROOT/tools/graphical/assets.map"

pass=0
fail=0

check() {
    local name="$1"
    shift
    if "$@" >/dev/null 2>&1; then
        printf 'PASS %s\n' "$name"
        pass=$((pass + 1))
    else
        printf 'FAIL %s\n' "$name"
        fail=$((fail + 1))
    fi
}

exists() { [ -e "$1" ]; }
is_exec() { [ -x "$1" ]; }
conf_has() { grep -q "^$2=" "$1" 2>/dev/null; }

[ -d "$R" ] || { printf 'FAIL rootfs ausente: %s\n' "$R"; exit 1; }

echo "# capa grafica ORION en $R"

check "binario orion-shell"            is_exec "$R/usr/bin/orion-shell"
check "sesion orion-session"          is_exec "$R/usr/bin/orion-session"
check "shell-runner orion-session-shell" is_exec "$R/usr/bin/orion-session-shell"
check "fallback de consola"           is_exec "$R/usr/bin/orion-session-fallback"
check "selector de modo grafico"       is_exec "$R/usr/bin/orion-graphical-mode"
check "compositor kwin_wayland"       is_exec "$R/usr/bin/kwin_wayland"
check "XWayland"                      is_exec "$R/usr/bin/Xwayland"
check "unit orion-session@"           exists  "$R/usr/lib/systemd/system/orion-session@.service"
check "target orion-graphical"        exists  "$R/usr/lib/systemd/system/orion-graphical.target"
check "entrada de sesion Wayland"     exists  "$R/usr/share/wayland-sessions/orion.desktop"
check "kwinrc"                        exists  "$R/etc/xdg/kwinrc"
check "kwinrulesrc"                   exists  "$R/etc/xdg/kwinrulesrc"
check "estado de instalacion"         exists  "$R/etc/orion/graphical-install.conf"
check "protocolo wayland declarado"   conf_has "$R/etc/orion/graphical-install.conf" ORION_GRAPHICAL_PROTOCOL
check "shell declarado"               conf_has "$R/etc/orion/graphical-install.conf" ORION_GRAPHICAL_SHELL
check "simbolo de marca instalado"    exists  "$R/usr/share/orion/assets/logos/ORION_Simbolo.svg"
check "fondo de escritorio instalado" exists  "$R/usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_Base.svg"
check "icono de aplicacion orion"     exists  "$R/usr/share/icons/hicolor/64x64/apps/orion.png"
check "icono del shell orion"         exists  "$R/usr/share/icons/hicolor/256x256/apps/orion-shell.png"
check "splash de arranque instalado"  exists  "$R/usr/share/orion/assets/boot/ORION_OS_Boot_Splash_1920x1080.png"
check "fondo 1920x1080 instalado"     exists  "$R/usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_1920x1080.jpg"
check "conteo de assets registrado"   conf_has "$R/etc/orion/graphical-install.conf" ORION_GRAPHICAL_ASSETS
check "publicador de ventanas del Dock" exists "$R/usr/share/orion/kwin/orion-windows/contents/code/main.js"
check "metadata del publicador"        exists "$R/usr/share/orion/kwin/orion-windows/metadata.json"
# La ruta que KWin REALMENTE escanea ($XDG_DATA_DIRS/kwin/scripts) no es la
# misma que la copia propia de arriba: sin esta el shell puede cargar el
# publicador, pero KWin nunca lo ejecuta por [Plugins]. Se verifican las dos
# porque la imagen de runtime del lab se construyo sin ellas y el tracker
# quedo vacio (P7, 2026-12-10: chips pintados, 0 eventos opened).
check "publicador en ruta de KWin"     exists "$R/usr/share/kwin/scripts/orion-windows/contents/code/main.js"
check "metadata en ruta de KWin"       exists "$R/usr/share/kwin/scripts/orion-windows/metadata.json"

# Todo asset declarado en el mapa debe existir en el rootfs (sin excepciones).
if [ -f "$ASSET_MAP" ]; then
    # Ojo: el primer campo NO puede llamarse `_`; bash lo reescribe con el
    # ultimo argumento de cada comando y el `read` acabaria leyendo basura.
    while IFS='|' read -r src dst; do
        case "$src" in ''|\#*) continue ;; esac
        [ -n "$dst" ] || continue
        check "asset ${dst#/usr/share/orion/assets/}" exists "$R$dst"
    done <"$ASSET_MAP"
else
    printf 'FAIL tools/graphical/assets.map ausente\n'
    fail=$((fail + 1))
fi

printf '# resumen: %d PASS / %d FAIL\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
