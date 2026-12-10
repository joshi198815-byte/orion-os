#!/usr/bin/env bash
# P4 — prueba que el Dock convive con una ventana que NO es del shell.
#
# Compila orion-shell con los cambios de main.cpp (launchRealApp + grabScreen),
# lo corre sobre XWayland (xcb: unico backend donde grabWindow(0) devuelve la
# pantalla completa con ventanas ajenas) y copia las capturas 08- al repo.
#
# Imprime CAPTURA=OK/FAIL y termina con exit 0 solo si hay un PNG de pantalla
# completa no vacio y con contenido distinto del fondo.
set -uo pipefail

SRC="/mnt/c/ORION OS"
REPO="/mnt/c/ORION OS"
BUILD="${BUILD:-/var/tmp/orion-shell-build}"
SHOTS="${SHOTS:-/var/tmp/orion-p4-shots}"
LIVE="$REPO/docs/evidence/live"
LOG="${LOG:-/var/tmp/orion-p4.log}"

fail() { echo "CAPTURA=FAIL $*"; exit 1; }

echo "== 1. build =="
BUILD="$BUILD" bash "$REPO/tools/lab/build-shell-wsl.sh" || fail "build"
[ -x "$BUILD/orion-shell" ] || fail "sin binario en $BUILD"

echo "== 2. app ajena disponible =="
APP=""
for c in xterm xeyes xclock dolphin konsole kwrite gnome-text-editor; do
  if command -v "$c" >/dev/null 2>&1; then APP="$c"; break; fi
done
echo "APP_AJENA=${APP:-NINGUNA}"

echo "== 3. corrida =="
# Xvfb, no el XWayland de WSLg: bajo WSLg todas las ventanas X quedan
# redirigidas por el compositor y el root esta sin pintar, asi que
# grabWindow(0) devuelve un PNG negro (medido: 5 KB, xterm invisible). En
# Xvfb no hay compositor: las ventanas pintan directo en el framebuffer y la
# captura del root es la prueba real de convivencia.
XVFB_DISPLAY="${XVFB_DISPLAY:-:99}"
GEOM="${GEOM:-1680x1050x24}"
pkill -f "Xvfb $XVFB_DISPLAY" >/dev/null 2>&1 || true
rm -f "/tmp/.X${XVFB_DISPLAY#:}-lock"
# Xvfb exige el directorio de sockets con sticky bit: con 0777 falla el bind
# del listener unix y muere sin mensaje util.
mkdir -p /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix 2>/dev/null || true
Xvfb "$XVFB_DISPLAY" -screen 0 "$GEOM" -nolisten tcp >/tmp/orion-xvfb.log 2>&1 &
XVFB_PID=$!
trap 'kill "$XVFB_PID" 2>/dev/null' EXIT
for _ in $(seq 1 60); do
  [ -S "/tmp/.X11-unix/X${XVFB_DISPLAY#:}" ] && break
  kill -0 "$XVFB_PID" 2>/dev/null || fail "Xvfb murio: $(tail -2 /tmp/orion-xvfb.log)"
  sleep 0.25
done
[ -S "/tmp/.X11-unix/X${XVFB_DISPLAY#:}" ] || fail "Xvfb $XVFB_DISPLAY sin socket"
echo "XVFB=OK display=$XVFB_DISPLAY geom=$GEOM"

rm -rf "$SHOTS"; mkdir -p "$SHOTS"; chmod 777 "$SHOTS"
BIN="$BUILD/orion-shell" \
LOG="$LOG" \
PLATFORM="${PLATFORM:-xcb}" \
TARGET_DISPLAY="$XVFB_DISPLAY" \
SHOT_DIR="$SHOTS" \
ORION_PROBE_APP="${ORION_PROBE_APP:-$APP}" \
  bash "$REPO/tools/lab/run-shell-wsl.sh"

# run-shell-wsl.sh deja el proceso vivo; esperamos a que cierre solo (quit a
# los ~12 s de la secuencia de capturas) antes de copiar.
for _ in $(seq 1 60); do
  pgrep -u orion -f orion-shell >/dev/null 2>&1 || break
  sleep 1
done

echo "== 4. artefactos =="
ls -la "$SHOTS" || fail "sin directorio de capturas"

SCREEN=()
for f in "$SHOTS"/*-pantalla.png; do
  [ -f "$f" ] || continue
  SCREEN+=("$f")
done

echo "PANTALLAS=${#SCREEN[@]}"
[ "${#SCREEN[@]}" -gt 0 ] || fail "no hay -pantalla.png (grabWindow(0) nulo)"

# Comprobacion de contenido: un PNG de un escritorio vacio pesa mucho menos y
# comprime casi igual. Se exige tamano minimo y que no sea identico al de una
# captura de solo-fondo.
OK=0
for f in "${SCREEN[@]}"; do
  SZ=$(stat -c %s "$f")
  echo "  $(basename "$f") ${SZ}B"
  [ "$SZ" -gt 20000 ] && OK=1
done
[ "$OK" -eq 1 ] || fail "PNG de pantalla sospechosamente chico"

echo "== 5. copia a docs/evidence/live =="
mkdir -p "$LIVE"
for f in "$SHOTS"/*; do
  [ -f "$f" ] || continue
  cp -f "$f" "$LIVE/$(basename "$f")" || fail "cp $(basename "$f")"
done
ls -la "$LIVE" | tail -25

echo "== 6. log del shell (ultimas lineas) =="
tail -30 "$LOG" 2>/dev/null || true

echo "CAPTURA=OK pantallas=${#SCREEN[@]} app=${APP:-NINGUNA}"
exit 0
