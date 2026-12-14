#!/bin/bash
# Arranca la ISO en QEMU y mide si el ESCRITORIO REAL se dibuja.
#
# Contrato de salida (se lee, no se asume):
#   ACELERACION=kvm|tcg
#   ESCRITORIO=OK intento=<n> evidencia=<png>
#   ESCRITORIO=FAIL motivo=<...>
# exit 0 solo si imprimio ESCRITORIO=OK.
#
# Por que existe: cada corrida en esta PC costaba ~25 min de build + una VM sin
# KVM. En el runner de GitHub hay /dev/kvm (virtualizacion anidada), que es lo
# que MoonOS usa en su CI con -enable-kvm.
set -u

ISO="${1:?falta la ISO}"
OUTDIR="${2:-./evidencia}"
INTENTOS="${INTENTOS:-40}"
ESPERA="${ESPERA:-15}"

AQUI="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUTDIR/parcial"
QMP="$OUTDIR/qmp.sock"
SERIAL="$OUTDIR/serial.log"
SNAP="$OUTDIR/parcial/frame.ppm"

rm -f "$QMP" "$SERIAL" "$SNAP"
[ -f "$ISO" ] || { echo "ESCRITORIO=FAIL motivo=iso_inexistente"; exit 2; }

if [ -w /dev/kvm ] && [ -e /dev/kvm ]; then
    ACEL="-enable-kvm -cpu host"
    echo "ACELERACION=kvm"
else
    ACEL="-accel tcg,thread=multi -cpu qemu64"
    echo "ACELERACION=tcg (sin /dev/kvm: arranque lento)"
fi

qemu-system-x86_64 -m 4096 -smp 4 $ACEL \
    -cdrom "$ISO" -boot order=d \
    -device virtio-vga \
    -display none \
    -qmp "unix:$QMP,server,nowait" \
    -serial "file:$SERIAL" \
    -netdev user,id=n0 -device virtio-net-pci,netdev=n0 \
    > "$OUTDIR/qemu.log" 2>&1 &
QEMU_PID=$!
trap 'kill -9 $QEMU_PID 2>/dev/null' EXIT
sleep 5
kill -0 "$QEMU_PID" 2>/dev/null || { echo "ESCRITORIO=FAIL motivo=qemu_murio"; tail -5 "$OUTDIR/qemu.log"; exit 3; }

capturar() {
python3 - "$QMP" "$SNAP" <<'PY'
import json, socket, sys
sock, destino = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX)
s.settimeout(20)
s.connect(sock)
f = s.makefile("rw")
f.readline()
def cmd(**kw):
    f.write(json.dumps(kw) + "\n"); f.flush()
    while True:
        line = f.readline()
        if not line:
            return None
        d = json.loads(line)
        if "return" in d or "error" in d:
            return d
cmd(execute="qmp_capabilities")
r = cmd(execute="screendump", arguments={"filename": destino})
print("SCREENDUMP=%s" % ("OK" if r and "return" in r else r))
PY
}

for i in $(seq 1 "$INTENTOS"); do
    sleep "$ESPERA"
    echo "--- intento $i/$INTENTOS $(date -u +%H:%M:%S) ---"
    echo "serial: $(tail -1 "$SERIAL" 2>/dev/null | cut -c1-140)"
    capturar || true
    [ -f "$SNAP" ] || { echo "sin captura aun"; continue; }
    SALIDA="$(python3 "$AQUI/medir-captura.py" "$SNAP" 2>&1)"
    RC=$?
    echo "$SALIDA" | tr '\n' ' '; echo ""
    if [ "$RC" -eq 0 ]; then
        cp "$SNAP" "$OUTDIR/escritorio.png"
        echo "ESCRITORIO=OK intento=$i evidencia=$OUTDIR/escritorio.png"
        exit 0
    fi
done

cp "$SERIAL" "$OUTDIR/serial-final.log" 2>/dev/null
echo "ESCRITORIO=FAIL motivo=sin_imagen_en_${INTENTOS}_intentos"
echo "--- ultimas lineas del serial ---"
tail -12 "$SERIAL" 2>/dev/null | cut -c1-160
exit 1
