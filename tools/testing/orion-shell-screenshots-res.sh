#!/usr/bin/env bash
# ORION OS — capturas del shell a resoluciones reales (sin QEMU).
#
# Con el plugin xcb dentro de Xvfb, Qt recibe un output del tamaño pedido y el
# shell deriva sus tokens de ese tamaño (Theme.applyOutput). Asi la adaptabilidad
# de la barra y el dock se ve en PNG a 1280x800 y 1024x768, no solo en tests.
#
# Uso: bash tools/testing/orion-shell-screenshots-res.sh [--print-resolutions]
#
# Fuente unica de resoluciones: la variable RESOLUTIONS de abajo, exportable como
# ORION_SHOT_RES. El verificador tools/testing/verify-shot-evidence.py la obtiene
# con --print-resolutions, asi que agregar una resolucion en un solo lado no deja
# evidencia sin medir.
set -uo pipefail

REPO_WIN=${ORION_REPO:-/mnt/c/ORION OS}
OUT_WIN="$REPO_WIN/docs/evidence/desktop-mvp/menu-orion"
BIN=/tmp/orion-shell-build/build/orion-shell

# Contrato: cada resolucion produce exactamente esta cantidad de frames.
EXPECTED_PER_RES=30

RESOLUTIONS=${ORION_SHOT_RES:-"1280x800 1024x768 1920x1080"}

if [ "${1:-}" = "--print-resolutions" ]; then
    echo "$RESOLUTIONS"
    exit 0
fi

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
for RES in $RESOLUTIONS; do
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
    echo "$RES: exit=$RC png=$COUNT esperados=$EXPECTED_PER_RES"

    # El exit del binario/Xvfb si decide: con RC!=0 la tanda no publica nada,
    # aunque haya alcanzado a escribir 30 PNG antes de abortar.
    if [ "$RC" -ne 0 ]; then
        echo "$RES: FAIL por exit=$RC"
        FAIL=1
        tail -12 /tmp/orion-shots-$RES.log
        continue
    fi

    if [ "$COUNT" -ne "$EXPECTED_PER_RES" ]; then
        echo "$RES: FAIL por png=$COUNT (contrato=$EXPECTED_PER_RES)"
        FAIL=1
        tail -12 /tmp/orion-shots-$RES.log
        continue
    fi

    # Se borra el prefijo antes de publicar: sin esto, una tanda corta se
    # completaria con los frames de una corrida anterior y el verificador
    # contaria 30 sin que 30 sean de esta sesion.
    rm -f "$OUT_WIN/$RES-"*.png
    for f in "$WORK"/*.png; do
        cp -f "$f" "$OUT_WIN/$RES-$(basename "$f")"
    done
    grep -h "captura " /tmp/orion-shots-$RES.log | sed 's/^/    /' | head -4
done

echo "== archivos =="
ls -1 "$OUT_WIN" | wc -l
echo "RESULTADO=$([ "$FAIL" -eq 0 ] && echo PASS || echo PARCIAL)"
exit "$FAIL"
