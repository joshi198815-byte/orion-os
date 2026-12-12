#!/usr/bin/env bash
# ORION OS - p8 / T1.5: frame in-guest del SELECTOR DE ESCRITORIOS abierto.
#
# Requiere el guest ya arrancado por tools/testing/lab-boot-c.sh (QMP en
# /var/tmp/orion-lab/runtime/qmp.sock) o por lab-graphical-up.sh (qmp-gui.sock).
#
# Por que existe este script y no un screendump suelto:
#   * `screendump` devuelve OK aunque el scanout este en negro o mostrando la
#     consola de texto: hay que MIRAR los pixeles (paleta + cobertura) para
#     distinguir "frame real del compositor" de "framebuffer vacio".
#   * el selector vive dentro de orion-shell, que solo corre en la sesion
#     grafica (tty1). Si el VT activo es el de texto, hay que cambiar de VT
#     por QMP antes de capturar; si no, la captura es la consola del kernel.
#   * la tecla Meta debe ir como chord (down+up en el mismo evento) o el shell
#     nunca ve un tap limpio.
#
# Salidas: $SHOTS/p8-*.png y las lineas SHOT=/SHOT_FALLOS=/RESULTADO=.
set -uo pipefail
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
SER=${ORION_SER:-$LOGS/serial-c.log}
HERE=$(dirname "$(readlink -f "$0")")
PNG=$SHOTS/p8-selector.png
PRE=$SHOTS/p8-consola.png
POST=$SHOTS/p8-tras-meta.png

mkdir -p "$SHOTS"

QMP=""
for c in "$RT/qmp.sock" "$RT/qmp-gui.sock"; do
  [ -S "$c" ] && { QMP=$c; break; }
done
[ -n "$QMP" ] || { echo "FALLA sin QMP en $RT (falta lab-boot-c.sh)"; exit 3; }
echo "QMP=$QMP SER=$SER"

shot() { python3 "$HERE/qemu-lab-qmp.py" --sock "$QMP" screendump "$1" >/dev/null 2>&1; }

# Devuelve "colores cobertura%" del PNG: cuantos colores distintos tiene y que
# fraccion del frame no es del color dominante.
frame_stats() {
  python3 - "$1" <<'PY'
import sys, zlib, struct
p = sys.argv[1]
d = open(p, 'rb').read()
if d[:8] != b'\x89PNG\r\n\x1a\n':
    print("0 0"); raise SystemExit(0)
pos, w, h, idat = 8, 0, 0, b''
while pos < len(d):
    ln = struct.unpack('>I', d[pos:pos+4])[0]; typ = d[pos+4:pos+8]
    body = d[pos+8:pos+8+ln]
    if typ == b'IHDR':
        w, h, bd, ct = struct.unpack('>IIBB', body[:10])
    elif typ == b'IDAT':
        idat += body
    elif typ == b'IEND':
        break
    pos += 12 + ln
raw = zlib.decompress(idat)
bpp = {0:1, 2:3, 3:1, 4:2, 6:4}.get(ct, 3)
stride = w * bpp
prev = bytearray(stride)
from collections import Counter
cnt = Counter()
off = 0
for _ in range(h):
    ft = raw[off]; off += 1
    line = bytearray(raw[off:off+stride]); off += stride
    if ft == 1:
        for i in range(bpp, stride): line[i] = (line[i] + line[i-bpp]) & 0xFF
    elif ft == 2:
        for i in range(stride): line[i] = (line[i] + prev[i]) & 0xFF
    elif ft == 3:
        for i in range(stride):
            a = line[i-bpp] if i >= bpp else 0
            line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
    elif ft == 4:
        for i in range(stride):
            a = line[i-bpp] if i >= bpp else 0
            b = prev[i]; c = prev[i-bpp] if i >= bpp else 0
            pa, pb, pc = abs(b-c), abs(a-c), abs(a+b-2*c)
            pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            line[i] = (line[i] + pr) & 0xFF
    for i in range(0, stride, bpp):
        cnt[bytes(line[i:i+3])] += 1
    prev = line
total = w * h
top = cnt.most_common(1)[0][1]
print(f"{len(cnt)} {100.0*(total-top)/total:.1f}")
PY
}

echo "== VT a la sesion grafica (Ctrl+Alt+F1) =="
python3 "$HERE/../lab/qmp-input.py" "$QMP" key ctrl alt f1 2>&1 | sed 's/^/  /'
sleep 3
shot "$PRE"
read -r c0 p0 < <(frame_stats "$PRE")
echo "  consola: colores=$c0 no_dominante=$p0%"

echo "== abrir el selector con Meta (chord real) =="
python3 "$HERE/../lab/qmp-input.py" "$QMP" key meta_l 2>&1 | sed 's/^/  /'
sleep 4
shot "$PNG"
shot "$POST"
read -r c1 p1 < <(frame_stats "$PNG")
echo "  selector: colores=$c1 no_dominante=$p1%"

echo "== estado del guest =="
for pat in 'orion-graphical.target' 'kwin_wayland' 'orion-shell' 'T2_PROBE'; do
  n=$(grep -c -aF -- "$pat" "$SER" 2>/dev/null || true)
  echo "  $pat: ${n:-0}"
done
sz=$(stat -c %s "$PNG" 2>/dev/null || echo 0)
echo "  $PNG ${sz} B"

fallos=0
[ "${sz:-0}" -gt 1000 ] || { echo "FALLA captura vacia"; fallos=$((fallos+1)); }
[ "${c1:-0}" -ge 8 ] || { echo "FALLA frame sin contenido (colores=$c1)"; fallos=$((fallos+1)); }
awk -v p="${p1:-0}" 'BEGIN{exit !(p+0 >= 1.0)}' \
  || { echo "FALLA frame casi uniforme (no_dominante=$p1%)"; fallos=$((fallos+1)); }
# La prueba de que la sesion grafica existe NO es un grep de texto: el serial
# intercala secuencias de control y el nombre puede quedar partido. Se usa la
# ultima linea del probe in-guest (orion-t2-probe.service), que reporta
# kwin/shell/wayland medidos con pgrep dentro del guest.
LAST_PROBE=$(grep -a 'T2_PROBE' "$SER" 2>/dev/null | tail -1)
echo "  ultimo probe: ${LAST_PROBE:-<sin probe>}"
for kv in 'kwin=1' 'shell=1' 'wayland=1'; do
  case "$LAST_PROBE" in
    *"$kv"*) : ;;
    *) echo "FALLA probe sin $kv"; fallos=$((fallos+1)) ;;
  esac
done
echo "  colores_consola=$c0 colores_selector=$c1"

python3 "$HERE/png-ascii.py" "$PNG" 2>/dev/null | tail -14 || true

echo "SHOT=$PNG"
echo "SHOT_FALLOS=$fallos"
[ "$fallos" -eq 0 ] && echo "RESULTADO=OK"
exit $(( fallos > 0 ))
