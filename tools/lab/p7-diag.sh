#!/usr/bin/env bash
# ORION OS - P7: diagnostico rapido del lab (procesos, frames, veredicto).
# Uso: p7-diag.sh
set -uo pipefail

LAB=${ORION_LAB:-/var/tmp/orion-lab}
SER=$LAB/logs/serial-p7.log
SHOTS=$LAB/shots
EVD="/mnt/c/ORION OS/docs/evidence/desktop-mvp/p7-taskbar"

echo "== procesos"
pgrep -af 'qemu-system-x86_64' | head -2 || echo "  qemu: ninguno"
pgrep -af 'taskbar-pro''ve' | head -2 || echo "  prove: ninguno"

echo "== frames (ultimos 3)"
ls -t "$SHOTS"/p7-scan-*.ppm 2>/dev/null | head -3 || true

ULT=$(ls -t "$SHOTS"/p7-scan-*.ppm 2>/dev/null | head -1 || true)
if [ -n "${ULT:-}" ]; then
    PNG=${ULT%.ppm}.png
    if [ ! -s "$PNG" ]; then
        python3 - "$ULT" "$PNG" <<'PY' 2>/dev/null || echo "  (sin conversor ppm->png)"
import struct, sys, zlib
src, dst = sys.argv[1], sys.argv[2]
data = open(src, 'rb').read()
# P6 cabecera: mnemotecnico, ancho, alto, maxval (con comentarios posibles)
tok = []
i = 0
while len(tok) < 4:
    while data[i:i+1].isspace(): i += 1
    if data[i:i+1] == b'#':
        while data[i:i+1] != b'\n': i += 1
        continue
    j = i
    while not data[j:j+1].isspace(): j += 1
    tok.append(data[i:j]); i = j
i += 1
w, h, mx = int(tok[1]), int(tok[2]), int(tok[3])
px = data[i:i + w*h*3]
assert len(px) == w*h*3
raw = b''.join(b'\x00' + px[y*w*3:(y+1)*w*3] for y in range(h))
def chunk(t, d):
    c = struct.pack('>I', len(d)) + t + d
    return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
png = (b'\x89PNG\r\n\x1a\n'
       + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
       + chunk(b'IDAT', zlib.compress(raw, 6))
       + chunk(b'IEND', b''))
open(dst, 'wb').write(png)
print("  png=%s (%dx%d)" % (dst, w, h))
PY
    fi
fi

echo "== marcas del serial"
tr -d '\000' < "$SER" 2>/dev/null | grep -aE 'P6MARK|P7KWIN|P7DBUS|P7STATE|ORION_TASKBAR|P7TRACK' | tail -20 || true

echo "== veredicto en disco"
cat "$EVD/veredicto.txt" 2>/dev/null || echo "  (sin veredicto)"
