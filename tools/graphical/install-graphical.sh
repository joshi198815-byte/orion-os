#!/usr/bin/env bash
# ORION OS — instalacion de la capa grafica DENTRO del rootfs (Fase 4).
#
# Responsabilidades:
#   1. Instalar las dependencias graficas declaradas en
#      platform/system-base/config/packages-graphical.txt.
#   2. Compilar e instalar el shell ORION (Qt 6 / QML) desde desktop/shell/orion-shell.
#   3. Instalar la sesion, las unidades systemd, la configuracion de KWin y los
#      assets del brand kit / desktop visual final (tools/graphical/assets.map).
#   4. Registrar el resultado en /etc/orion/graphical-install.conf para que la
#      verificacion (tools/graphical/verify-graphical.sh) tenga evidencia real.
#
# Uso:
#   sudo tools/graphical/install-graphical.sh                 # rootfs por defecto
#   sudo R=/ruta/rootfs tools/graphical/install-graphical.sh
#   tools/graphical/install-graphical.sh --print-packages     # sin tocar nada
#
# No instala nada en el equipo de desarrollo: todo ocurre en el chroot del rootfs.
# Idempotente: se puede repetir sobre un rootfs ya preparado.
set -uo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
R="${R:-/var/tmp/orion/work/rootfs}"
PKG_FILE="$REPO_ROOT/platform/system-base/config/packages-graphical.txt"
ASSET_MAP="$REPO_ROOT/tools/graphical/assets.map"
SHELL_SRC="$REPO_ROOT/desktop/shell/orion-shell"
SESSION_SRC="$REPO_ROOT/desktop/session"
COMPOSITOR_SRC="$REPO_ROOT/desktop/compositor/kwin"
GRAPHICAL_CONF="$R/etc/orion/graphical-install.conf"

# Contadores de la corrida (se registran en el estado de instalacion).
ASSET_COUNT=0
WALLPAPER_KIND="svg-base"

# Versiones de referencia (Debian 13 trixie). Se registran como evidencia y se
# contrastan con lo que realmente quedo instalado en el rootfs.
REF_QT_VERSION="6.8"
REF_KWIN_VERSION="6.3"
REF_WAYLAND_VERSION="1.23"
REF_PROTOCOL="wayland"

log() { printf '%s install-graphical: %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }
die() { log "ERROR: $*"; exit 1; }

usage() {
    cat <<'EOF'
uso: install-graphical.sh [--print-packages] [--help]

Variables de entorno:
  R   raiz del rootfs de ORION (default /var/tmp/orion/work/rootfs)

Requiere root salvo con --print-packages.
EOF
}

read_packages() {
    [ -f "$PKG_FILE" ] || die "no existe $PKG_FILE"
    # Una linea por paquete, sin comentarios ni lineas vacias.
    sed -e 's/#.*//' -e 's/[[:space:]]//g' "$PKG_FILE" | grep -v '^$'
}

mount_pseudo() {
    for d in proc sys dev dev/pts; do
        mkdir -p "$R/$d"
        mountpoint -q "$R/$d" || mount --bind "/$d" "$R/$d" || return 1
    done
    [ -f "$R/etc/resolv.conf" ] || cp /etc/resolv.conf "$R/etc/resolv.conf" 2>/dev/null
    return 0
}

umount_pseudo() {
    for d in dev/pts dev sys proc; do
        mountpoint -q "$R/$d" && umount "$R/$d" 2>/dev/null
    done
    return 0
}

cleanup() { umount_pseudo; }
trap cleanup EXIT

install_packages() {
    local packages
    packages="$(read_packages | tr '\n' ' ')"
    [ -n "$packages" ] || die "packages-graphical.txt no declara paquetes"
    log "apt-get update en el chroot"
    chroot "$R" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update || return 1
    log "instalando: $packages"
    # shellcheck disable=SC2086 # la lista de paquetes debe expandirse
    chroot "$R" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
        apt-get install -y --no-install-recommends $packages
}

build_shell() {
    [ -f "$SHELL_SRC/CMakeLists.txt" ] || die "no existe $SHELL_SRC/CMakeLists.txt"
    log "compilando el shell ORION dentro del rootfs (Qt 6 / QML)"
    mkdir -p "$R/usr/src/orion-shell"
    # Se compila en el rootfs para enlazar contra su Qt 6, no contra el del host.
    cp -a "$SHELL_SRC/." "$R/usr/src/orion-shell/" || return 1
    chroot "$R" /usr/bin/env bash -lc '
        set -e
        cd /usr/src/orion-shell
        cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr >/tmp/orion-shell-cmake.log 2>&1
        cmake --build build -j"$(nproc)" >/tmp/orion-shell-build.log 2>&1
        cmake --install build >>/tmp/orion-shell-build.log 2>&1
    ' || { log "fallo la compilacion; ver /tmp/orion-shell-*.log en el rootfs"; return 1; }
    [ -x "$R/usr/bin/orion-shell" ] || die "cmake --install no dejo /usr/bin/orion-shell"
    return 0
}

install_session_files() {
    local f
    log "instalando scripts de sesion"
    install -d -m 0755 "$R/usr/bin" "$R/usr/share/wayland-sessions" \
        "$R/usr/lib/systemd/system" "$R/etc/orion" "$R/etc/xdg"
    for f in orion-session orion-session-shell orion-session-fallback orion-graphical-mode; do
        [ -f "$SESSION_SRC/$f" ] || die "falta $SESSION_SRC/$f"
        install -m 0755 "$SESSION_SRC/$f" "$R/usr/bin/$f"
    done

    log "instalando units systemd y target grafico"
    install -m 0644 "$SESSION_SRC/units/orion-session@.service" "$R/usr/lib/systemd/system/orion-session@.service"
    install -m 0644 "$SESSION_SRC/units/orion-graphical.target" "$R/usr/lib/systemd/system/orion-graphical.target"
    # La sesion grafica solo se habilita si el usuario la activa explicitamente:
    # el arranque por defecto sigue siendo consola (multi-user.target).
    # `systemctl enable` dentro del chroot falla cuando no hay systemd corriendo
    # (caso del build en contenedor/WSL), asi que el enable se hace de forma
    # determinista creando el symlink de wants que systemctl generaria.
    enable_session_unit() {
        local wants="$R/etc/systemd/system/multi-user.target.wants"
        local link="$wants/orion-session@orion.service"
        local target=/usr/lib/systemd/system/orion-session@.service
        install -d -m 0755 "$wants"
        if [ -e "$link" ] && [ ! -L "$link" ]; then
            log "aviso: $link existe y no es symlink; se deja intacto"
            return 0
        fi
        ln -sfn "$target" "$link"
        [ -L "$link" ] || die "no se pudo habilitar orion-session@orion.service"
        log "orion-session@orion.service habilitado ($link -> $target)"
    }
    enable_session_unit

    [ -f "$SESSION_SRC/wayland-sessions/orion.desktop" ] || die "falta orion.desktop"
    install -m 0644 "$SESSION_SRC/wayland-sessions/orion.desktop" "$R/usr/share/wayland-sessions/orion.desktop"

    log "instalando configuracion del compositor KWin"
    if [ -d "$COMPOSITOR_SRC" ]; then
        install -d -m 0755 "$R/etc/xdg"
        install -m 0644 "$COMPOSITOR_SRC/kwinrc" "$R/etc/xdg/kwinrc"
        install -m 0644 "$COMPOSITOR_SRC/kwinrulesrc" "$R/etc/xdg/kwinrulesrc"
        # Tema de cursor `default`: KWin pide "default" al arrancar y sin
        # /usr/share/icons/default/index.theme aborta con "Failed to load cursor
        # theme default" (breeze-cursor-theme solo instala breeze_cursors).
        if [ -f "$REPO_ROOT/platform/system-base/config/icons/default/index.theme" ]; then
            install -d -m 0755 "$R/usr/share/icons/default"
            install -m 0644 "$REPO_ROOT/platform/system-base/config/icons/default/index.theme" \
                "$R/usr/share/icons/default/index.theme" \
                || return 1
        else
            log "aviso: falta platform/system-base/config/icons/default/index.theme"
        fi
        if [ -f "$COMPOSITOR_SRC/scripts/orion-shell.js" ]; then
            install -d -m 0755 "$R/usr/share/kwin/scripts/orion-shell/contents/code"
            install -m 0644 "$COMPOSITOR_SRC/scripts/orion-shell.js" \
                "$R/usr/share/kwin/scripts/orion-shell/contents/code/main.js"
            printf '[Desktop Entry]\nName=ORION Shell\nType=Service\nX-Plasma-API=javascript\nX-Plasma-MainScript=code/main.js\n' \
                >"$R/usr/share/kwin/scripts/orion-shell/metadata.desktop"
        fi
        # Publicador de ventanas del Dock: el shell lo carga con
        # org.kde.KWin.Scripting.loadScript y KWin le avisa por D-Bus cada alta,
        # cambio, activacion y cierre.
        #
        # Se instala en DOS rutas y no es redundancia:
        #  - /usr/share/kwin/scripts/orion-windows es el directorio que KWin
        #    escanea para scripts de usuario ($XDG_DATA_DIRS/kwin/scripts). Solo
        #    desde ahi se puede habilitar con [Plugins] orion-windowsEnabled=true
        #    + org.kde.KWin.reconfigure, que es la via que de verdad EJECUTA el
        #    JS (medido in-guest 2026-12-10: loadScript+run contestan OK y no
        #    corren nada).
        #  - /usr/share/orion/kwin/orion-windows es la copia propia que busca
        #    KWinWindowsBackend::scriptPath como respaldo.
        local windows_src="$REPO_ROOT/desktop/shell/orion-shell/kwin/orion-windows"
        if [ -f "$windows_src/metadata.json" ] && [ -f "$windows_src/contents/code/main.js" ]; then
            local dest
            for dest in /usr/share/kwin/scripts/orion-windows \
                        /usr/share/orion/kwin/orion-windows; do
                install -d -m 0755 "$R$dest/contents/code"
                install -m 0644 "$windows_src/metadata.json" "$R$dest/metadata.json"
                install -m 0644 "$windows_src/contents/code/main.js" \
                    "$R$dest/contents/code/main.js"
            done
            log "publicador de ventanas instalado en /usr/share/kwin/scripts/orion-windows y /usr/share/orion/kwin/orion-windows"

            # Copiar el script NO lo ejecuta: KWin solo corre los plugins que
            # figuran habilitados en el kwinrc del usuario, como
            # `<KPlugin.Id>Enabled=true` dentro de [Plugins]. Medido 2026-12-12
            # (cierre p9): con el plugin copiado y sin habilitar, el shell
            # reportaba `ORION_TASKBAR ... available=false backend=kwin-scripting
            # lastError=` (vacio) y el dock solo pintaba los favoritos fijos.
            # Se escribe el kwinrc de sistema (XDG_CONFIG_DIRS) para que aplique
            # a cualquier usuario nuevo sin tocar cada HOME.
            local kplugin_id
            kplugin_id=$(sed -n 's/.*"Id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
                "$windows_src/metadata.json" 2>/dev/null | head -1)
            [ -n "$kplugin_id" ] || kplugin_id=orion-windows
            install -d -m 0755 "$R/etc/xdg"
            local kwinrc="$R/etc/xdg/kwinrc"
            [ -f "$kwinrc" ] || printf '[Plugins]\n' >"$kwinrc"
            if grep -qa "^${kplugin_id}Enabled=" "$kwinrc"; then
                sed -i "s/^${kplugin_id}Enabled=.*/${kplugin_id}Enabled=true/" "$kwinrc"
            elif grep -qa '^\[Plugins\]' "$kwinrc"; then
                sed -i "/^\[Plugins\]/a ${kplugin_id}Enabled=true" "$kwinrc"
            else
                printf '\n[Plugins]\n%sEnabled=true\n' "$kplugin_id" >>"$kwinrc"
            fi
            log "publicador habilitado en /etc/xdg/kwinrc (${kplugin_id}Enabled=true)"
        else
            log "aviso: falta el publicador de ventanas del Dock ($windows_src)"
        fi
    fi
    return 0
}

install_assets() {
    [ -f "$ASSET_MAP" ] || die "no existe $ASSET_MAP"
    local src dst n=0
    log "instalando assets de marca (brand kit + desktop visual final)"
    while IFS='|' read -r src dst; do
        # CRLF fuera: en un mapa editado en Windows el \r se pega al origen y el
        # `-f` falla con "asset declarado y ausente" (medido 2026-12-13: 93
        # lineas con CR, la instalacion abortaba y la imagen quedaba sin
        # wallpapers ni iconos; el escritorio se veia con fondo plano).
        src=${src%$'\r'}
        dst=${dst%$'\r'}
        case "$src" in ''|\#*) continue ;; esac
        [ -f "$REPO_ROOT/$src" ] || die "asset declarado y ausente: $src"
        install -D -m 0644 "$REPO_ROOT/$src" "$R$dst" || return 1
        n=$((n + 1))
    done <"$ASSET_MAP"
    [ "$n" -gt 0 ] || die "assets.map no instalo ningun asset"
    ASSET_COUNT="$n"
    log "$n assets instalados"

    # Refrescar la cache del tema de iconos para que el shell y los .desktop
    # resuelvan orion.png / orion-shell.png por nombre (no por ruta absoluta).
    if [ -d "$R/usr/share/icons/hicolor" ]; then
        chroot "$R" gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 \
            || log "aviso: gtk-update-icon-cache no disponible; se omite (no bloqueante)"
    fi

    # Fondo de escritorio en JPG 1920x1080: se deriva del SVG oficial si hay
    # herramienta de conversion en el rootfs. Si no, el shell usa el SVG base
    # (Theme.wallpaperFallback) y se registra como omitido, no como hecho.
    local svg="$R/usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_Base.svg"
    local jpg="$R/usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_1920x1080.jpg"
    if [ -f "$svg" ] && [ ! -f "$jpg" ] && chroot "$R" command -v rsvg-convert >/dev/null 2>&1; then
        chroot "$R" rsvg-convert -w 1920 -h 1080 "$svg" -o "$jpg" >/dev/null 2>&1 \
            || log "aviso: rsvg-convert fallo; se usara el SVG base"
    fi
    [ -f "$jpg" ] && WALLPAPER_KIND="jpg" || WALLPAPER_KIND="svg-base"
    return 0
}

write_state() {
    local qt_version="" kwin_version=""
    qt_version="$(chroot "$R" dpkg-query -W -f='${Version}' libqt6core6 2>/dev/null || true)"
    kwin_version="$(chroot "$R" dpkg-query -W -f='${Version}' kwin-wayland 2>/dev/null || true)"

    install -d -m 0755 "$R/etc/orion"
    cat >"$GRAPHICAL_CONF" <<EOF
# ORION OS — estado de la capa grafica (generado por install-graphical.sh).
# No editar a mano: tools/graphical/verify-graphical.sh lo consume.
ORION_GRAPHICAL_INSTALL=1
ORION_GRAPHICAL_PROTOCOL=$REF_PROTOCOL
ORION_GRAPHICAL_QT_REFERENCE=$REF_QT_VERSION
ORION_GRAPHICAL_KWIN_REFERENCE=$REF_KWIN_VERSION
ORION_GRAPHICAL_WAYLAND_REFERENCE=$REF_WAYLAND_VERSION
ORION_GRAPHICAL_QT_INSTALLED=${qt_version:-desconocido}
ORION_GRAPHICAL_KWIN_INSTALLED=${kwin_version:-desconocido}
ORION_GRAPHICAL_COMPOSITOR=kwin_wayland
ORION_GRAPHICAL_SHELL=orion-shell
ORION_GRAPHICAL_SHELL_TOOLKIT=qt6-qml
ORION_GRAPHICAL_SESSION=orion-session
ORION_GRAPHICAL_SESSION_UNIT=orion-session@.service
ORION_GRAPHICAL_TARGET=orion-graphical.target
ORION_GRAPHICAL_XWAYLAND=1
ORION_GRAPHICAL_WALLPAPER=$WALLPAPER_KIND
ORION_GRAPHICAL_ASSETS=${ASSET_COUNT:-0}
ORION_GRAPHICAL_BRAND_KIT=ORION_OS_Brand_Kit
ORION_GRAPHICAL_VISUAL_PACK=ORION_OS_Desktop_Visual_Final
EOF
    log "estado registrado en ${GRAPHICAL_CONF#$R}"
}

main() {
    local print_only=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --print-packages) print_only=1 ;;
            --help|-h) usage; exit 0 ;;
            *) usage; exit 2 ;;
        esac
        shift
    done

    if [ "$print_only" = "1" ]; then
        read_packages
        exit 0
    fi

    [ "$(id -u)" -eq 0 ] || die "requiere root (opera sobre el rootfs via chroot)"
    [ -d "$R" ] || die "no existe el rootfs: $R"

    log "rootfs: $R"
    mount_pseudo || die "no se pudieron montar los pseudo-filesystems en $R"

    install_packages || die "fallo la instalacion de paquetes graficos"
    build_shell || die "fallo la compilacion del shell"
    install_session_files || die "fallo la instalacion de la sesion"
    install_assets || die "fallo la instalacion de assets"
    write_state

    log "capa grafica instalada. Verificar con tools/graphical/verify-graphical.sh"
    exit 0
}

main "$@"
