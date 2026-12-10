#!/usr/bin/env bash
# ORION OS - P7: prueba reproducible de la taskbar SIN compositor.
#
# Por que existe: la taskbar (Taskbar.qml en la Top Bar) solo se puede ver con
# ventanas abiertas, y en el lab eso exige una corrida QEMU completa (~6 min,
# TCG) que ademas puede no pintar la Top Bar a tiempo. Este script prueba el
# mismo camino de datos de forma determinista:
#
#   backend simulado -> WindowTracker -> Taskbar.qml -> grabWindow()
#
# `orion-shell --simulate-windows N` instala un backEnd que emite exactamente
# los eventos del compositor (availabilityChanged + windowOpened por ventana).
# No es una lista hardcodeada en QML: el modelo C++ real, sus roles y el
# delegate de Taskbar.qml son los mismos que en el guest.
#
# Uso (dentro de WSL/Ubuntu, como root o usuario normal):
#   bash tools/testing/t7-taskbar-sim.sh            # 3 ventanas
#   bash tools/testing/t7-taskbar-sim.sh 5 /ruta/salida
#
# Requiere: build del shell (`cmake --build <build> --target orion-shell`),
# xvfb-run y una sesion grafica virtual. Sale con 0 solo si la Top Bar grabada
# tiene al menos un chip (se mide con tools/lab/taskbar-activity.py).
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
COUNT=${1:-3}
OUT=${2:-${ORION_SIM_OUT:-/var/tmp/orion-lab/shots/t7-sim}}
BIN=${ORION_SHELL_BIN:-/var/tmp/orion-lab/build-shell-2/orion-shell}
MEASURE=$REPO/tools/lab/taskbar-activity.py
EVD=$REPO/docs/evidence/desktop-mvp/p7-taskbar

say() { printf 't7-taskbar-sim: %s\n' "$*"; }
die() { say "FAIL: $*"; echo "T7_TASKBAR_SIM=ABORT"; exit 1; }

[ -x "$BIN" ] || die "falta $BIN (compilá el target orion-shell)"
[ -f "$MEASURE" ] || die "falta $MEASURE"
command -v xvfb-run >/dev/null || die "falta xvfb-run (paquete xvfb)"
case "$COUNT" in ''|*[!0-9]*) die "COUNT debe ser un entero (recibí '$COUNT')" ;; esac
[ "$COUNT" -ge 1 ] || die "COUNT debe ser >= 1"

rm -rf "$OUT"; mkdir -p "$OUT"; chmod 777 "$OUT" 2>/dev/null || true

say "grabando $COUNT ventana(s) simuladas en $OUT"
# setpriv en vez de su: el shell sale con 4 si corre como root (main.cpp lo
# prohibe a proposito) y la imagen puede no tener el usuario `orion`.
RUNNER=""
if [ "$(id -u)" -eq 0 ] && command -v setpriv >/dev/null; then
    RUNNER="setpriv --reuid=1000 --regid=1000 --clear-groups"
fi
# shellcheck disable=SC2086
$RUNNER env HOME=/tmp QT_QUICK_BACKEND=software \
    xvfb-run -a -s '-screen 0 1280x800x24' \
    "$BIN" --screenshot "$OUT" --simulate-windows "$COUNT" >"$OUT/run.log" 2>&1 \
    || die "el shell no completo el modo captura (ver $OUT/run.log)"

BAR=$OUT/01-escritorio-orion-top-bar.png
[ -s "$BAR" ] || die "no se grabó la Top Bar ($BAR)"

# taskbar-activity.py mide sobre PPM; se convierte el PNG con ImageMagick si
# esta, o con Qt-less python3 puro (PNG -> PPM por zlib).
PPM=$OUT/01-escritorio-orion-top-bar.ppm
if command -v convert >/dev/null; then
    convert "$BAR" "$PPM" || die "convert falló"
else
    python3 - "$BAR" "$PPM" <<'PY' || die "no se pudo convertir el PNG"
import sys, zlib, struct
src, dst = sys.argv[1], sys.argv[2]
data = open(src, 'rb').read()
assert data[:8] == b'\x89PNG\r\n\x1a\n', 'no es PNG'
pos, w, h, bd, ct, idat = 8, 0, 0, 0, 0, b''
while pos < len(data):
    ln = struct.unpack('>I', data[pos:pos+4])[0]
    typ = data[pos+4:pos+8]
    body = data[pos+8:pos+8+ln]
    if typ == b'IHDR':
        w, h, bd, ct = struct.unpack('>IIBB', body[:10])
    elif typ == b'IDAT':
        idat += body
    elif typ == b'IEND':
        break
    pos += 12 + ln
assert bd == 8 and ct in (2, 6), f'PNG no soportado (bitdepth={bd} colortype={ct})'
ch = 3 if ct == 2 else 4
raw = zlib.decompress(idat)
stride = w * ch
out = bytearray()
prev = bytearray(stride)
i = 0
for _ in range(h):
    f = raw[i]; i += 1
    line = bytearray(raw[i:i+stride]); i += stride
    if f == 1:
        for x in range(ch, stride):
            line[x] = (line[x] + line[x-ch]) & 0xFF
    elif f == 2:
        for x in range(stride):
            line[x] = (line[x] + prev[x]) & 0xFF
    elif f == 3:
        for x in range(stride):
            a = line[x-ch] if x >= ch else 0
            line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
    elif f == 4:
        for x in range(stride):
            a = line[x-ch] if x >= ch else 0
            b = prev[x]
            c = prev[x-ch] if x >= ch else 0
            p = a + b - c
            pa, pb, pc = abs(p-a), abs(p-b), abs(p-c)
            pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            line[x] = (line[x] + pr) & 0xFF
    prev = line
    if ch == 4:
        for x in range(0, stride, 4):
            out += line[x:x+3]
    else:
        out += line
with open(dst, 'wb') as fh:
    fh.write(b'P6\n%d %d\n255\n' % (w, h))
    fh.write(bytes(out))
PY
fi

MEAS=$(python3 "$MEASURE" "$PPM" 2>/dev/null)
CHIPS=$(printf '%s\n' "$MEAS" | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
CHIPS=${CHIPS:-0}
mkdir -p "$EVD"
cp -f "$BAR" "$EVD/sim-top-bar.png" 2>/dev/null || true
printf '%s\n' "$MEAS" > "$EVD/sim-measure.txt"
say "chips medidos en la Top Bar: $CHIPS (pedidas $COUNT)"

if [ "$CHIPS" -ge 1 ]; then
    echo "T7_TASKBAR_SIM=PASS chips=$CHIPS ventanas=$COUNT frame=$BAR"
    exit 0
fi
echo "T7_TASKBAR_SIM=FAIL chips=0 (ver $OUT/run.log y $EVD/sim-measure.txt)"
exit 1
