#!/usr/bin/env bash
# ORION OS - cadena completa: capa grafica -> imagen -> captura del escritorio.
#
# Por que existe: la imagen del laboratorio se venia reconstruyendo desde un
# rootfs base al que NUNCA se le aplico la capa grafica. Sintoma medido el
# 2026-12-13: el escritorio arrancaba con barra y Dock pero con fondo plano,
# porque `/usr/share/orion/assets/` estaba vacio y `/usr/share/kwin/scripts/`
# solo tenia el plugin de upstream. Sin assets no hay wallpaper que pintar;
# sin kwinrc no hay ventanas que publicar.
#
# Lo que hace, en orden y cortando en el primer fallo:
#   1. tools/graphical/install-graphical.sh con R=<rootfs>  (assets + kwin + kwinrc)
#   2. tools/testing/t6-chain.sh                            (binario + imagen + boot)
#   3. tools/lab/desktop-shot.sh                            (frame del escritorio)
#
# Es idempotente: install-graphical se puede repetir sobre un rootfs preparado.
#
# Uso: bash tools/lab/rebuild-desktop-chain.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
ROOTFS=${ORION_ROOTFS:-$LAB/rootfs}
LOGS=$LAB/logs
mkdir -p "$LOGS"
cd "$REPO" || exit 1

say() { printf '%s CHAIN: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "CHAIN_RESULTADO=FALLA"; exit 1; }

[ -d "$ROOTFS" ] || die "no existe el rootfs $ROOTFS"

say "== 1/3 capa grafica en $ROOTFS =="
if sudo -n env R="$ROOTFS" bash tools/graphical/install-graphical.sh >"$LOGS/chain-graphical.log" 2>&1; then
    say "   install-graphical OK"
else
    tail -8 "$LOGS/chain-graphical.log" | sed 's/^/   /'
    die "install-graphical fallo"
fi

# Verificacion inmediata de lo que causaba el fondo plano: sin esto la imagen
# sale igual de vacia y la corrida siguiente miente.
[ -d "$ROOTFS/usr/share/orion/assets/wallpapers" ] || die "sin /usr/share/orion/assets/wallpapers"
n_wall=$(find "$ROOTFS/usr/share/orion/assets/wallpapers" -maxdepth 1 -type f | wc -l)
say "   wallpapers instalados: $n_wall"
[ "$n_wall" -ge 2 ] || die "wallpapers insuficientes ($n_wall)"
[ -f "$ROOTFS/usr/share/kwin/scripts/orion-windows/metadata.json" ] \
    || die "falta el plugin orion-windows"
grep -qa 'orion-windowsEnabled=true' "$ROOTFS/etc/xdg/kwinrc" 2>/dev/null \
    || say "   AVISO: no encontre el habilitado en /etc/xdg/kwinrc"
say "   capa grafica verificada"

say "== 2/3 imagen nueva + arranque (t6-chain) =="
if bash tools/testing/t6-chain.sh >"$LOGS/chain-t6.log" 2>&1; then
    say "   t6-chain OK"
else
    tail -8 "$LOGS/chain-t6.log" | sed 's/^/   /'
    die "t6-chain fallo"
fi

say "== 3/3 captura del escritorio =="
if bash tools/lab/desktop-shot.sh 2>&1 | tee "$LOGS/chain-shot.log"; then
    say "   desktop-shot OK"
else
    die "desktop-shot fallo"
fi

echo "CHAIN_RESULTADO=OK"
echo "FRAME=$REPO/docs/evidence/desktop-mvp/escritorio/in-guest/escritorio.png"
