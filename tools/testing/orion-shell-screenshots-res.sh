#!/usr/bin/env bash
# ORION OS — capturas del shell a resoluciones reales (sin QEMU).
#
# Con el plugin xcb dentro de Xvfb, Qt recibe un output del tamaño pedido y el
# shell deriva sus tokens de ese tamaño (Theme.applyOutput). Asi la adaptabilidad
# de la barra y el dock se ve en PNG a 1280x800 y 1024x768, no solo en tests.
#
# Uso: bash .jarvis/scripts/orion-shell-screenshots-res.sh
set -uo pipefail

REPO_WIN=${ORION_REPO:-/mnt/c/ORION\ OS}
OUT_WIN="$REPO_WIN/docs/evidence/desktop-mvp/menu-orion"
BIN=/tmp/orion-shell-build/build/orion-shell

echo "== dependencias =="
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq xvfb libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 \
    libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libxcb-randr0 \
    > /tmp/orion-xvfb-apt.log 2>&1
echo "APT_EXIT=$?"

if [ ! -x "$BIN" ]; then
    echo "FALLO: falta $BIN (correr antes orion-shell-screenshots.sh)"
    exit 1
fi

chmod -R a+rX /tmp/orion-shell-build
mkdir -p "$OUT_WIN"

FAIL=0
for RES in 1280x800 1024x768 1920x1080; do
    W=${RES%x*}
    H=${RES#*x}
    WORK=/tmp/orion-shots-$RES
    rm -rf "$WORK"; mkdir -p "$WORK"; chmod 777 "$WORK"
    setpriv --reuid=1000 --regid=1000 --clear-groups \
        env HOME=/tmp XDG_RUNTIME_DIR=/tmp TERM=dumb QT_QUICK_BACKEND=software \
        timeout 40 xvfb-run -a -s "-screen 0 ${W}x${H}x24" \
        "$BIN" --screenshot "$WORK" > /tmp/orion-shots-$RES.log 2>&1
    RC=$?
    COUNT=$(find "$WORK" -name '*.png' -size +1k | wc -l)
    echo "$RES: exit=$RC png=$COUNT"
    if [ "$COUNT" -lt 3 ]; then
        FAIL=1
        tail -12 /tmp/orion-shots-$RES.log
        continue
    fi
    for f in "$WORK"/*.png; do
        cp -f "$f" "$OUT_WIN/$RES-$(basename "$f")"
    done
    grep -h "captura " /tmp/orion-shots-$RES.log | sed 's/^/    /' | head -4
done

echo "== archivos =="
ls -1 "$OUT_WIN" | wc -l
echo "RESULTADO=$([ "$FAIL" -eq 0 ] && echo PASS || echo PARCIAL)"
exit "$FAIL"
