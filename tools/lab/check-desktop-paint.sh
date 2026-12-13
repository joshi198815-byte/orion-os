#!/usr/bin/env bash
# Mide si el QML del ESCRITORIO pinta el fondo, en segundos y sin QEMU.
#
# Por que existe: el frame in-guest sale negro con el Image en status=Ready, asi
# que el problema puede estar en el QML (no pinta) o en la composicion (KWin no
# compone la capa). Cada corrida in-guest cuesta ~13 min; esto aísla el QML en
# ~10 s: Xvfb 1280x800, el binario real como usuario sin privilegios (el shell
# rechaza root), captura por X11 GetImage y medicion con visual-diff.
#
# Uso: bash tools/lab/check-desktop-paint.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
BIN=${ORION_SHELL_BIN:-/tmp/orion-shell-build/build/orion-shell}
ROOTFS=${1:-/var/tmp/orion-lab/rootfs}
# Display libre: fijo chocaba con un Xvfb zombie (_XSERVTransMakeAllCOTSServerListeners:
# failed to create listener for unix) y el socket nunca aparecia. Se busca uno
# libre mirando /tmp/.X11-unix.
DISP=""
for n in 97 98 99 101 102 103; do
    [ -e "/tmp/.X11-unix/X$n" ] || { DISP=":$n"; break; }
done
[ -n "$DISP" ] || { echo "FALLA sin display libre"; exit 2; }
OUT=${OUT:-/tmp/desktop-x11.ppm}
LOG=${LOG:-/tmp/desktop-x11.log}
FAIL=0

[ -x "$BIN" ] || { echo "FALLA sin binario $BIN (correr .jarvis/scripts/orion-shell-build.sh)"; exit 2; }
[ -d "$ROOTFS/usr/share/orion/assets/wallpapers" ] || { echo "FALLA sin assets en $ROOTFS"; exit 2; }

# -listen tcp: /tmp es de solo lectura en este host
# (_XSERVTransmkdir: Mode of /tmp/.X11-unix should be set to 1777 + Read-only
# file system), asi que el socket unix es imposible. TCP local cumple la misma
# funcion y no necesita permisos.
PORT=$((6000 + ${DISP#:}))
Xvfb "$DISP" -screen 0 1280x800x24 -nolisten unix -listen tcp >/tmp/xvfb.log 2>&1 &
XPID=$!
for _ in $(seq 1 30); do
    (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null && { exec 3<&- 3>&-; break; }
    sleep 0.5
done
grep -qi 'server is already active\|failed to bind' /tmp/xvfb.log && {
    echo "FALLA no se pudo escuchar en 127.0.0.1:$PORT"; sed 's/^/  xvfb: /' /tmp/xvfb.log
    kill $XPID 2>/dev/null; exit 2;
}

# Sin privilegios: el shell aborta con "no se ejecuta como root".
setpriv --reuid=65534 --regid=65534 --clear-groups \
    env DISPLAY=127.0.0.1:${DISP#:} HOME=/tmp ORION_ASSET_ROOT="$ROOTFS/usr/share/orion/assets" \
    "$BIN" >"$LOG" 2>&1 &
SPID=$!
sleep 6

python3 "$REPO/tools/lab/x11-grab.py" "tcp:127.0.0.1:$PORT" "$OUT" || { echo "FALLA captura X11"; kill $SPID $XPID 2>/dev/null; exit 2; }

echo "=== rastro del shell ==="
grep -aE 'wallpaper source=|desktop background|ReferenceError' "$LOG" | tail -4 | sed 's/^/  /'

echo "=== medicion del frame ==="
python3 - "$OUT" <<'PY'
import sys, importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("vd", "tools/graphical/visual-diff.py")
vd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vd)
m = vd.metrics(Path(sys.argv[1]))
print(f"lum={m['luminancia']} std={m['luminancia_std']} color={m['colorfulness']} bordes={m['bordes']}")
print("PINTADO=SI" if m['luminancia'] > 0.02 or m['colorfulness'] > 5 else "PINTADO=NO")
PY

kill $SPID 2>/dev/null
sleep 1
kill $XPID 2>/dev/null
echo "FRAME=$OUT"
exit "$FAIL"
