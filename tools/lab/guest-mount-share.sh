#!/usr/bin/env bash
# ORION OS — monta el repo del host DENTRO del guest (9p) y reinicia el shell.
#
# Por qué existe (sugerencia 1 del plan): cada verificación visual cuesta ~13 min
# porque hay que reconstruir la imagen de 3.5 GB. Con el repo compartido por 9p,
# editar QML en C:\ORION OS y verlo en el guest tarda segundos: se copia el
# binario nuevo y se reinicia orion-shell dentro de la sesión. El rebuild de
# imagen queda para los cierres.
#
# Requisitos:
#   * el guest arrancado con ORION_SHARE=1 (tools/testing/lab-boot-c.sh), que
#     agrega `-virtfs local,path=...,mount_tag=orionrepo`;
#   * ejecutarse DENTRO del guest, como root.
#
# Uso (dentro del guest):
#   bash /usr/local/bin/orion-mount-share.sh          # monta y reinicia el shell
#   bash /usr/local/bin/orion-mount-share.sh --no-restart
set -uo pipefail

MNT=${ORION_SHARE_MNT:-/mnt/orion}
TAG=${ORION_SHARE_TAG:-orionrepo}
SESSION_USER=${ORION_USER:-orion}
RESTART=1
[ "${1:-}" = "--no-restart" ] && RESTART=0

say() { printf '%s SHARE: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "SHARE_RESULTADO=FALLA"; exit 1; }

[ "$(id -u)" -eq 0 ] || die "correr como root dentro del guest"

say "== montando $TAG en $MNT =="
mkdir -p "$MNT"
if mountpoint -q "$MNT"; then
    say "   ya estaba montado"
else
    # trans=virtio: el transporte es virtio-9p del host. cache=none evita
    # reusar páginas viejas cuando el host reescribe un archivo.
    if ! mount -t 9p -o trans=virtio,version=9p2000.L,cache=none "$TAG" "$MNT"; then
        say "   reintento con versión 9p2000 (kernel viejo)"
        mount -t 9p -o trans=virtio "$TAG" "$MNT" || die "no se pudo montar $TAG"
    fi
fi

[ -f "$MNT/desktop/shell/orion-shell/src/main.cpp" ] \
    || die "el share no parece el repo ORION (falta src/main.cpp)"
say "   repo visible: $(ls -1 "$MNT" | wc -l) entradas en la raíz"

# Permisos: el shell corre como $SESSION_USER y el share llega con uids del host.
# Sin esto el usuario no puede leer los QML.
chown -R "$SESSION_USER:$SESSION_USER" "$MNT" 2>/dev/null || \
    say "   AVISO: no se pudo ajustar el dueño del share (sigue legible si es 0755)"

SHARE_BIN=$MNT/.jarvis/render/orion-shell-share
say "== binario del host =="
if [ -x "$SHARE_BIN" ]; then
    say "   hay binario compartido: $SHARE_BIN"
else
    say "   no hay binario en el share; se usará el instalado en /usr/bin/orion-shell"
    say "   (compilar con .jarvis/scripts/orion-shell-build.sh y copiarlo a .jarvis/render/)"
    SHARE_BIN=""
fi

if [ "$RESTART" -eq 1 ]; then
    say "== reiniciando la sesión con los assets del share =="
    # AssetPaths acepta ORION_ASSET_ROOT: apuntarlo al share permite cambiar
    # wallpapers e iconos sin tocar la imagen.
    SHARE_ASSETS=$MNT/desktop/ORION_OS_Desktop_Visual_Final/assets
    [ -d "$SHARE_ASSETS" ] || SHARE_ASSETS=$MNT/desktop/ORION_OS_Brand_Kit/03_Sistema
    say "   ORION_ASSET_ROOT=$SHARE_ASSETS"

    systemctl stop 'orion-session@*' 2>/dev/null || true
    sleep 2
    if [ -n "$SHARE_BIN" ]; then
        install -m 0755 "$SHARE_BIN" /usr/bin/orion-shell
        say "   binario del share instalado en /usr/bin/orion-shell"
    fi
    # El override va por drop-in: no se edita la unidad del repo.
    mkdir -p /etc/systemd/system/orion-session@orion.service.d
    cat >/etc/systemd/system/orion-session@orion.service.d/share.conf <<EOF
[Service]
Environment=ORION_ASSET_ROOT=$SHARE_ASSETS
EOF
    systemctl daemon-reload
    systemctl start 'orion-session@orion.service' || die "la sesión no arrancó"
    sleep 3
    systemctl is-active 'orion-session@orion.service' | sed 's/^/   estado: /'
fi

say "montado: $MNT (tag $TAG)"
echo "SHARE_RESULTADO=OK"
echo "SHARE_MNT=$MNT"
