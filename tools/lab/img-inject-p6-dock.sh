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
WantedBy=orion-graphical.target
UNIT
ln -sf ../orion-p6-dock.service \
    "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-p6-dock.service" \
    || fail "enlace del unit"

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
