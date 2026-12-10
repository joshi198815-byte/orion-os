#!/usr/bin/env bash
# ORION OS - recoge la evidencia in-guest de Configuracion desde la imagen.
#
# Monta el rootfs del lab read-only y copia lo que dejo la sonda
# (/var/log/orion/settings-probe.txt) al repo, mas el veredicto. Sin esto la
# prueba queda dentro de la imagen y no se puede auditar.
#
# Uso (WSL, root): bash tools/lab/collect-settings-evidence.sh [img]
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${1:-${SET_IMG:-$RT/orion-os-test.img}}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/settings-collect
SERIAL=${SET_SERIAL:-$LAB/logs/serial-c.log}
EV=$REPO/docs/evidence/desktop-mvp/settings/in-guest

say() { printf 'SETTINGS-COLLECT: %s\n' "$*"; }
die() { say "FAIL: $*"; echo "SETTINGS_COLLECT=FAILED"; exit 1; }

[ -f "$IMG" ] || die "no existe $IMG"
mkdir -p "$MNT" "$EV"
mountpoint -q "$MNT" && umount "$MNT"
mount -o loop,offset="$OFFSET",ro "$IMG" "$MNT" 2>/dev/null ||
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null ||
    die "no se pudo montar $IMG"
trap 'umount "$MNT" 2>/dev/null' EXIT

# Stage primero, promover despues: la evidencia versionada solo se pisa si la
# corrida prueba lo que dice probar. Medido 2026-12-10: un arranque sin sesion
# (VERDICT=NO_SESSION) sobreescribio frame-settings.png y guest-settings.txt
# validos del 2026-12-09 con una captura 640x480 de 18 KB.
STAGE=$RT/settings-last-run
rm -rf "$STAGE"; mkdir -p "$STAGE"

[ -f "$MNT/var/log/orion/settings-probe.txt" ] ||
    die "la sonda no dejo settings-probe.txt (¿corriste settings-evidence.sh?)"

cp "$MNT/var/log/orion/settings-probe.txt" "$STAGE/guest-settings.txt"
umount "$MNT" 2>/dev/null

grep -a 'SETTINGS_PROBE' "$SERIAL" 2>/dev/null | tail -1 >"$STAGE/serial-settings.txt" || true

verdict=$(grep -m1 '^VERDICT=' "$STAGE/guest-settings.txt" | cut -d= -f2-)
[ -n "$verdict" ] || verdict=UNKNOWN

say "VERDICT=$verdict"
if [ "$verdict" != "PANEL_ABIERTO" ]; then
    say "NO se toca $EV (artefactos de esta corrida en $STAGE)"
    echo "SETTINGS_COLLECT=FAILED"
    exit 1
fi

cp -f "$STAGE/guest-settings.txt" "$EV/guest-settings.txt"
cp -f "$STAGE/serial-settings.txt" "$EV/serial-settings.txt" 2>/dev/null || true

{
    printf 'source=%s\n' "$(basename "$IMG")"
    printf 'collected_at=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf 'SETTINGS_VERDICT=%s\n' "$verdict"
    printf 'frame=%s/frame-settings.png\n' "$EV"
    printf 'guest_log=%s/guest-settings.txt\n' "$EV"
} >"$EV/verdict.txt"

say "PROMOVIDO a $EV"
echo "SETTINGS_COLLECT=OK"
