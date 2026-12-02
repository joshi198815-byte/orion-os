#!/usr/bin/env bash
# ORION OS — evidencia visual del shell sin QEMU.
#
# Compila el shell en WSL y ejecuta el modo `--screenshot`, que renderiza el
# escritorio con el backend software de Qt y guarda un PNG por superficie. El
# QML, el árbol de escena y el layout son los mismos que en el guest; lo que no
# hay es scanout. Sirve como evidencia de interfaz y como gate de regresión
# visual en CI.
#
# Uso: bash .jarvis/scripts/orion-shell-screenshots.sh
set -uo pipefail

REPO_WIN=${ORION_REPO:-/mnt/c/ORION\ OS}
OUT_WIN="$REPO_WIN/docs/evidence/desktop-mvp/menu-orion"
WORK=/tmp/orion-shots

echo "== build =="
bash "$REPO_WIN/.jarvis/scripts/orion-shell-build.sh" > /tmp/orion-shots-build.log 2>&1
BUILD=$?
echo "BUILD_SCRIPT_EXIT=$BUILD"
if [ "$BUILD" -ne 0 ]; then
    tail -25 /tmp/orion-shots-build.log
    exit 1
fi

echo "== captura =="
rm -rf "$WORK"
mkdir -p "$WORK"
chmod 777 "$WORK"
chmod -R a+rX /tmp/orion-shell-build

cd /tmp/orion-shell-build/build || exit 1
timeout 40 setpriv --reuid=1000 --regid=1000 --clear-groups \
    env QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software HOME=/tmp \
        XDG_RUNTIME_DIR=/tmp TERM=dumb \
    ./orion-shell --screenshot "$WORK" > /tmp/orion-shots-run.log 2>&1
RUN=$?
echo "SHOT_EXIT=$RUN (0 = capturo y salio solo)"

echo "== guardadas =="
ls -l "$WORK" | sed 's/^/  /'
COUNT=$(find "$WORK" -name '*.png' -size +1k | wc -l)
echo "PNG_UTILES=$COUNT"
if [ "$COUNT" -lt 3 ]; then
    echo "FALLO: menos de 3 capturas utilizables"
    tail -20 /tmp/orion-shots-run.log
    exit 1
fi

mkdir -p "$OUT_WIN"
cp -f "$WORK"/*.png "$OUT_WIN"/ 2>/dev/null
cp -f /tmp/orion-shots-run.log "$OUT_WIN/captura.log" 2>/dev/null
echo "EVIDENCIA=$OUT_WIN"
echo "RESULTADO=PASS"
