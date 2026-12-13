#!/usr/bin/env bash
# ORION OS - T1: inyecta en la copia de trabajo del laboratorio la sonda del
# Dock con ventanas reales y siembra los favoritos fijados.
#
# Instala (idempotente, solo en $IMG, nunca en la imagen original):
#   /usr/local/bin/orion-p6-dock.sh
#   /etc/systemd/system/orion-p6-dock.service  (+ enlace en orion-graphical.target.wants)
#   /home/orion/.config/.../dock.json  con kate y konsole fijados
#
# Por que se siembra dock.json: el dock solo pinta favoritos fijados
# (AppLauncher::dockEntries) y fijar exige un clic en el menu. El fichero ES la
# persistencia documentada del propio backend (applauncher.cpp:848/867).
set -uo pipefail
# Raiz derivada de la ubicacion del script (tools/lab/ -> repo): la ruta fija
# solo existe en esta maquina y, ademas, la sonda tiene que salir de una fuente
# VERSIONADA (antes se leia de .jarvis/scripts/, que no esta en git).
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
SRC="$REPO/tools/lab/guest-p6-dock.sh"
LOG=$LAB/logs/img-inject-p6-dock.log
mkdir -p "$(dirname "$LOG")"

say() { printf '%s p6-dock-inject: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
fail() { say "FAIL: $*"; echo "INJECT=FAILED"; exit 1; }

# La imagen suele estar montada por el pipeline en runtime/root: reusar ese
# montaje evita el "already mounted" del mismo dispositivo de loop.
MNT=$RT/root
OWN=0
if [ -f "$MNT/etc/os-release" ]; then
    say "reuso montaje existente $MNT"
else
    MNT=$RT/inject-root
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT" 2>/dev/null
    mount -o loop,offset=537919488 "$IMG" "$MNT" || fail "no se pudo montar $IMG"
    OWN=1
fi
trap '[ "$OWN" -eq 1 ] && umount "$MNT" 2>/dev/null; true' EXIT

[ -f "$SRC" ] || fail "no existe $SRC"
[ -f "$MNT/etc/os-release" ] || fail "el montaje no parece un rootfs"

say "== instalando sonda =="
install -m 0755 "$SRC" "$MNT/usr/local/bin/orion-p6-dock.sh" || fail "copia del script"
install -d "$MNT/etc/systemd/system/orion-graphical.target.wants"

cat >"$MNT/etc/systemd/system/orion-p6-dock.service" <<'UNIT' || fail "unit"
[Unit]
Description=ORION T1 - evidencia visual del Dock con ventanas reales
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
Environment=ORION_P6_HOLD=240
ExecStart=/usr/local/bin/orion-p6-dock.sh
TimeoutStartSec=900
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
UNIT
# El unit se engancha a multi-user.target, no a orion-graphical.target: medido
# 2026-12-11 00:31Z, ese target no se alcanza en el lab (el serial se queda en
# "Reached target multi-user.target" y la sonda nunca arranca: 0 P6MARK).
# La sonda ya espera el bus de sesion y el WAYLAND_DISPLAY del compositor por
# su cuenta, asi que no necesita el target grafico. Mismo enganche que la sonda
# de Configuracion (settings-evidence.sh), que sí arranca.
install -d "$MNT/etc/systemd/system/multi-user.target.wants"
ln -sf ../orion-p6-dock.service \
    "$MNT/etc/systemd/system/multi-user.target.wants/orion-p6-dock.service" \
    || fail "enlace del unit en multi-user"

say "== sembrando favoritos fijados =="
DOCK_JSON='{
    "version": 1,
    "pinned": [
        "org.kde.kate",
        "org.kde.konsole"
    ]
}'
for d in "$MNT/home/orion/.config/ORION OS/orion-shell" \
         "$MNT/home/orion/.config/orion-shell" \
         "$MNT/home/orion/.config/ORION OS/orion-shell/orion-shell"; do
    mkdir -p "$d"
    printf '%s\n' "$DOCK_JSON" >"$d/dock.json"
    chown -R 1000:1000 "$MNT/home/orion/.config" 2>/dev/null || true
    say "   dock.json en ${d#$MNT}"
done

# --- capa grafica: sin ella la sonda abre kate/konsole y la sesion no los
# publica (el shell no encuentra el script de KWin ni los assets). Misma
# secuencia que settings-evidence.sh:inject(), medida el 2026-12-10.
staged=0
if [ -d "$REPO/desktop/shell/orion-shell/kwin/orion-windows" ]; then
    install -d "$MNT/usr/share/orion/kwin" "$MNT/usr/share/kwin/scripts"
    rm -rf "$MNT/usr/share/orion/kwin/orion-windows" \
           "$MNT/usr/share/kwin/scripts/orion-windows"
    cp -a "$REPO/desktop/shell/orion-shell/kwin/orion-windows" \
          "$MNT/usr/share/orion/kwin/"
    cp -a "$REPO/desktop/shell/orion-shell/kwin/orion-windows" \
          "$MNT/usr/share/kwin/scripts/"
    staged=$((staged + 1))
    say "   publicador de ventanas stageado (orion-windows)"
fi
# --- habilitar el publicador en KWin ---------------------------------------
# Copiar el script a /usr/share/kwin/scripts NO alcanza: KWin lo instala pero no
# lo ejecuta hasta que figura habilitado en el kwinrc del usuario. Sintoma
# medido 2026-12-12 (cierre p9): `ORION_TASKBAR ... available=false
# backend=kwin-scripting lastError=` con lastError vacio, o sea el provider
# existia y no tenia ventanas que publicar; el dock pintaba solo los fijos.
# La clave es `<idDelScript>Enabled=true` en [Plugins] y el id es el campo `KPlugin.Id`
# del metadata.json del script (no el nombre del directorio).
if [ -d "$REPO/desktop/shell/orion-shell/kwin/orion-windows" ]; then
    KLUGIN_ID=$(sed -n 's/.*"Id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
        "$REPO/desktop/shell/orion-shell/kwin/orion-windows/metadata.json" 2>/dev/null | head -1)
    [ -n "${KLUGIN_ID:-}" ] || KLUGIN_ID=orion-windows
    KWINRC="$MNT/home/orion/.config/kwinrc"
    install -d "$MNT/home/orion/.config"
    [ -f "$KWINRC" ] || printf '[Plugins]\n' >"$KWINRC"
    if ! grep -qa "^${KLUGIN_ID}Enabled=" "$KWINRC"; then
        # Se inserta dentro de [Plugins]; si la seccion no existe se agrega.
        if grep -qa '^\[Plugins\]' "$KWINRC"; then
            sed -i "/^\[Plugins\]/a ${KLUGIN_ID}Enabled=true" "$KWINRC"
        else
            printf '\n[Plugins]\n%sEnabled=true\n' "$KLUGIN_ID" >>"$KWINRC"
        fi
        say "   kwinrc: ${KLUGIN_ID}Enabled=true (publicador habilitado)"
    else
        sed -i "s/^${KLUGIN_ID}Enabled=.*/${KLUGIN_ID}Enabled=true/" "$KWINRC"
        say "   kwinrc: ${KLUGIN_ID}Enabled ya estaba (forzado a true)"
    fi
    # root tambien tiene su kwinrc en algunas sesiones de prueba.
    install -d "$MNT/root/.config"
    cp -f "$KWINRC" "$MNT/root/.config/kwinrc" 2>/dev/null || true
    grep -a "^${KLUGIN_ID}Enabled=" "$KWINRC" | sed 's/^/   /'
fi
if [ -f "$REPO/tools/graphical/assets.map" ]; then
    while IFS='|' read -r src dst; do
        case "$src" in ''|'#'*) continue ;; esac
        [ -f "$REPO/$src" ] || continue
        install -d "$MNT$(dirname "$dst")"
        install -m 0644 "$REPO/$src" "$MNT$dst"
        staged=$((staged + 1))
    done <"$REPO/tools/graphical/assets.map"
    say "   assets del brand kit stageados (assets.map)"
fi
if [ -n "${SET_SHELL_BIN:-}" ] && [ -x "${SET_SHELL_BIN}" ]; then
    install -m 0755 "$SET_SHELL_BIN" "$MNT/usr/bin/orion-shell"
    say "   orion-shell stageado desde $SET_SHELL_BIN"
fi
# El lanzador de sesion tambien: la imagen de build/out-graphical se armo con la
# version previa al fix de T2 y muere en la linea 122 (`ORION_PIPEWIRE_PID:
# unbound variable`, set -u) antes de arrancar KWin. Medido en la copia del lab
# 2026-12-11T00:41Z: session.log muestra el error y systemd cierra la unidad con
# `Main process exited, code=exited, status=1/FAILURE` -> 0 ventanas, frame en
# negro (MID_peak=0.00%). Sin esto la sonda P4 nunca ve una app real.
for s in orion-session orion-session-shell orion-session-fallback; do
    if [ -f "$REPO/desktop/session/$s" ]; then
        install -m 0755 "$REPO/desktop/session/$s" "$MNT/usr/bin/$s"
        staged=$((staged + 1))
        say "   $s stageado desde desktop/session/"
    fi
done
# El unit que corre ese lanzador tambien vive en el repo.
if [ -f "$REPO/desktop/session/units/orion-session@.service" ]; then
    install -m 0644 "$REPO/desktop/session/units/orion-session@.service" \
        "$MNT/etc/systemd/system/orion-session@.service"
    staged=$((staged + 1))
    say "   orion-session@.service stageado desde desktop/session/units/"
fi

say "   archivos graficos stageados: $staged"

say "sha sonda=$(sha256sum "$MNT/usr/local/bin/orion-p6-dock.sh" | cut -c1-16)"
ls -l "$MNT/etc/systemd/system/orion-graphical.target.wants/" | sed 's/^/   /'

# El sidecar $IMG.sha256 es la puerta de lab-boot-c.sh: si queda con el sha de
# antes de esta inyeccion, el arranque aborta con "la copia no coincide con el
# sha esperado". Se recalcula DESPUES de desmontar.
if [ "$OWN" -eq 1 ]; then umount "$MNT" 2>/dev/null; OWN=0; fi
sync
SHA_AFTER=$(sha256sum "$IMG" | awk '{print $1}')
printf '%s  %s\n' "$SHA_AFTER" "$(basename "$IMG")" >"$IMG.sha256"
say "sha imagen: $SHA_AFTER (sidecar actualizado)"
echo "INJECT_SHA=$SHA_AFTER"
echo "INJECT=OK"
