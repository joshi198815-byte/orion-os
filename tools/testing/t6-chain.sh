#!/usr/bin/env bash
# T6 — cadena completa (host): stage del shell + regla fontconfig en el rootfs del
# lab, reempaquetado de la imagen, verificacion de contenido con debugfs, boot y
# sonda in-guest de tipografia/estilo. Evidencia -> docs/evidence/desktop-mvp/t6-fuente/.
#
# Uso:  bash tools/testing/t6-chain.sh [--bg]
set -uo pipefail
if [ "${1:-}" = "--bg" ]; then
    LOG=/var/tmp/orion-lab/logs/t6-chain.log
    mkdir -p /var/tmp/orion-lab/logs
    setsid nohup bash "$0" >"$LOG" 2>&1 </dev/null &
    echo "LAUNCHED pid=$! log=$LOG"
    exit 0
fi

REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
RFS=/var/tmp/orion-lab/rootfs
LOGS=/var/tmp/orion-lab/logs
EV="$REPO/docs/evidence/desktop-mvp/t6-fuente"
OUT="$REPO/build/out-graphical/orion-os-0.1.0-amd64.img"
ILOG="$REPO/build/logs/image-graphical.log"
OFF=537919488
SHELLBUILD=/tmp/orion-shell-build/build
mkdir -p "$EV" "$LOGS"
say() { printf '%s t6-chain: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

say "== 0. build del shell (host) =="
if [ ! -x "$SHELLBUILD/orion-shell" ]; then
    say "SHELL_BUILD=MISSING: correr .jarvis/scripts/orion-shell-build.sh antes"
    echo "T6_CHAIN=NO_BINARY"; exit 2
fi
say "binario $(sha256sum "$SHELLBUILD/orion-shell" | cut -c1-16) mtime=$(stat -c %y "$SHELLBUILD/orion-shell")"

say "== 1. regla fontconfig en el rootfs del lab =="
install -d -m 0755 "$RFS/etc/fonts/conf.d"
install -m 0644 "$REPO/platform/system-base/config/fontconfig/60-orion-inter.conf" \
    "$RFS/etc/fonts/conf.d/60-orion-inter.conf"
say "OK   $(wc -l < "$RFS/etc/fonts/conf.d/60-orion-inter.conf") lineas"
if command -v fc-cache >/dev/null 2>&1; then
    fc-cache -r >/dev/null 2>&1 || true
fi

say "== 2. stage del shell nuevo en el rootfs (binario + QML) =="
if [ -x "$SHELLBUILD/orion-shell" ]; then
    install -m 0755 "$SHELLBUILD/orion-shell" "$RFS/usr/bin/orion-shell"
    say "binario instalado en el rootfs"
    # QML nuevo (OrionButton) y modificados (LockScreen, OrionSliderRow).
    for f in "$REPO"/desktop/shell/orion-shell/*.qml; do
        dst="$RFS/usr/lib/x86_64-linux-gnu/qt6/qml/Orion/Shell/$(basename "$f")"
        [ -f "$dst" ] && install -m 0644 "$f" "$dst"
    done
    say "QML sincronizado ($(ls -1 "$RFS/usr/lib/x86_64-linux-gnu/qt6/qml/Orion/Shell"/*.qml 2>/dev/null | wc -l) archivos)"
else
    say "AVISO: no hay binario nuevo; el guest usara el shell del rootfs"
fi

say "== 3. imagen (log fresco) =="
mv -f "$ILOG" "$ILOG.prev" 2>/dev/null
START=$(date +%s)
nohup bash "$REPO/.jarvis/scripts/build-phase3-image.sh" >"$LOGS/t6-image.out" 2>&1 &
BPID=$!
say "build pid=$BPID"
ok=0
for i in $(seq 1 90); do
    sleep 10
    if grep -qa 'BUILD_DONE_OK' "$ILOG" 2>/dev/null; then ok=1; say "BUILD_DONE_OK a los $((i*10))s"; break; fi
    if ! kill -0 "$BPID" 2>/dev/null && ! pgrep -f 'phase-run.sh image-graphical' >/dev/null; then
        say "build termino sin BUILD_DONE_OK"; break
    fi
done
[ "$ok" = 1 ] || { say "IMAGE=FAIL"; tail -25 "$ILOG" 2>/dev/null; echo "T6_CHAIN=IMAGE_FAIL"; exit 3; }
IMG_MT=$(stat -c %Y "$OUT")
[ "$IMG_MT" -ge "$START" ] || { say "MISS imagen no se refresco"; echo "T6_CHAIN=IMAGE_STALE"; exit 4; }
say "sha=$(sha256sum "$OUT" | cut -c1-16) bytes=$(stat -c %s "$OUT")"

say "== 4. contenido dentro de la imagen =="
fail=0
for p in /etc/fonts/conf.d/60-orion-inter.conf /usr/bin/orion-shell \
         /usr/share/fonts/opentype/inter/Inter-Regular.otf; do
    if debugfs -R "stat $p" "$OUT?offset=$OFF" 2>/dev/null | grep -qa 'Inode:'; then
        say "IMG OK   $p"; else say "IMG MISS $p"; fail=1; fi
done
debugfs -R "cat /etc/fonts/conf.d/60-orion-inter.conf" "$OUT?offset=$OFF" 2>/dev/null \
    | grep -a 'Inter' | head -n 3 | sed 's/^/  rule /'
[ "$fail" = 0 ] || { echo "T6_CHAIN=IMAGE_CONTENT_FAIL"; exit 5; }

say "== 5. boot-prepare =="
bash "$REPO/.jarvis/scripts/boot-prepare.sh" 2>&1 | grep -aE 'BOOT_(SRC_SHA|DEST_SHA|DEST_MATCH|RESULT)' | sed 's/^/  /'

say "== 6. corrida in-guest (sonda T6) =="
bash "$REPO/tools/testing/t6-probe-verify.sh" 2>&1 | sed 's/^/  /'
echo "T6_CHAIN=DONE"
