#!/usr/bin/env bash
# ORION OS - recoge la evidencia de la sonda P4 desde la imagen del lab al repo.
#
# Por que existe: la captura de pantalla sola no prueba que la app corrio; el
# texto que deja la sonda (/var/log/orion/p4-window.txt) si. Montar la imagen a
# mano en cada corrida es donde se pierde la evidencia, asi que esto lo hace
# siempre igual: monta rootfs read-only, copia los archivos y valida el veredicto.
#
# Uso (WSL, root): bash tools/lab/collect-p4-evidence.sh [img]
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${1:-${P4_IMG:-$RT/orion-os-test.img}}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/p4-collect
SERIAL=${P4_SERIAL:-$LAB/logs/serial-c.log}
EV=$REPO/docs/evidence/desktop-mvp/p4-window

say() { printf 'P4-COLLECT: %s\n' "$*"; }
die() { say "FAIL: $*"; echo "P4_COLLECT=FAILED"; exit 1; }

[ -f "$IMG" ] || die "no existe $IMG"
mkdir -p "$MNT" "$EV"
mountpoint -q "$MNT" && umount "$MNT"
mount -o loop,offset="$OFFSET",ro "$IMG" "$MNT" 2>/dev/null ||
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null ||
    die "no se pudo montar $IMG"
cleanup() { umount "$MNT" 2>/dev/null; }
trap cleanup EXIT

[ -f "$MNT/var/log/orion/p4-window.txt" ] ||
    die "la sonda no dejo p4-window.txt (¿corriste p4-window-evidence.sh?)"

cp "$MNT/var/log/orion/p4-window.txt" "$EV/guest-p4-window.txt"
cp "$MNT/var/log/orion/p4-app.log" "$EV/guest-p4-app.log" 2>/dev/null ||
    : >"$EV/guest-p4-app.log"
umount "$MNT" 2>/dev/null

grep -a 'P4_PROBE' "$SERIAL" 2>/dev/null | tail -1 >"$EV/serial-p4-probe.txt" || true

verdict=$(grep -m1 '^VERDICT=' "$EV/guest-p4-window.txt" | cut -d= -f2-)
[ -n "$verdict" ] || verdict=UNKNOWN

{
    printf 'source=%s\n' "$(basename "$IMG")"
    printf 'collected_at=%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    printf 'P4_VERDICT=%s\n' "$verdict"
    printf 'frame=%s\n' "$(basename "$EV")/frame-p4-window.png"
    printf 'guest_log=%s\n' "$(basename "$EV")/guest-p4-window.txt"
} >"$EV/verdict.txt"

say "VERDICT=$verdict"
if [ "$verdict" = "WINDOW_RUNNING" ] || [ "$verdict" = "WINDOW_VISIBLE" ]; then
    echo "P4_COLLECT=OK"
else
    echo "P4_COLLECT=FAILED_NO_WINDOW"
    exit 1
fi
