#!/usr/bin/env bash
# Prueba UNA capa del escritorio y reporta si el compositor la expone.
#
# Por qué existe (FASE 0 del plan v2): en el guest, `ORION Desktop` queda
# `expuesta=0` con el wallpaper en `status=1 size=1920x1080` y la ventana en el
# output correcto. Un QQuickWindow no expuesta no renderiza, y eso explica un
# frame negro puro. Para separar "capa equivocada" de "el compositor no expone",
# el shell acepta `ORION_DESKTOP_LAYER`; este runner inyecta esa variable en la
# sesión y mide el resultado con el log del propio shell.
#
# Una sola imagen sirve para las tres capas: cada corrida cambia sólo el drop-in.
#
# Uso: bash tools/lab/try-desktop-layer.sh bottom|top|background
set -uo pipefail
REPO="/mnt/c/ORION OS"
cd "$REPO" || exit 1
LAYER=${1:-bottom}
case "$LAYER" in
    bottom|top|background) ;;
    *) echo "uso: $0 bottom|top|background"; exit 64 ;;
esac

LAB=/var/tmp/orion-lab
RT=$LAB/runtime
IMG=$RT/orion-os-test.img
M=$RT/layer-inject
SER=$LAB/logs/serial-c.log
OUT=$LAB/logs/layer-$LAYER.log
fail=0

say() { printf '%s LAYER:%s: %s\n' "$(date -u '+%H:%M:%SZ')" "$LAYER" "$*"; }
die() { say "FAIL: $*"; echo "LAYER_RESULTADO=FALLA"; exit 1; }

[ -f "$IMG" ] || die "sin imagen $IMG (correr rebuild-desktop-chain.sh)"
[ -d "$REPO/.jarvis/share" ] || bash tools/lab/stage-share.sh >/dev/null 2>&1

say "== 1/3 inyectando ORION_DESKTOP_LAYER=$LAYER =="
mountpoint -q "$M" && umount "$M"
mkdir -p "$M"
mount -o loop,rw,offset=537919488 "$IMG" "$M" 2>/dev/null || die "no se pudo montar"

# El binario: el de la imagen, salvo que se pida el recién compilado del share.
if [ -x "$REPO/.jarvis/share/bin/orion-shell" ]; then
    install -m 0755 "$REPO/.jarvis/share/bin/orion-shell" "$M/usr/bin/orion-shell"
    say "   binario: .jarvis/share/bin/orion-shell"
fi

install -d "$M/etc/systemd/system/orion-session@orion.service.d"
cat >"$M/etc/systemd/system/orion-session@orion.service.d/layer.conf" <<EOF
[Service]
Environment=ORION_DESKTOP_LAYER=$LAYER
Environment=ORION_ASSET_ROOT=/usr/share/orion/assets
EOF
say "   drop-in: ORION_DESKTOP_LAYER=$LAYER"
umount "$M" || die "umount"
sync
sha=$(sha256sum "$IMG" | awk '{print $1}')
printf '%s  %s\n' "$sha" "$(basename "$IMG")" >"$IMG.sha256"

say "== 2/3 arrancando el guest =="
pkill -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
sleep 2
rm -f "$SER"
ORION_SHARE=1 ORION_EXPECT="$sha" ORION_GPU=virtio ORION_DISP=none \
    bash tools/testing/lab-boot-c.sh >"$LAB/logs/layer-boot.log" 2>&1 \
    || { tail -4 "$LAB/logs/layer-boot.log" | sed 's/^/   /'; die "arranque"; }
say "   arranque lanzado"

say "== 3/3 esperando la sesión y capturando =="
for _ in $(seq 1 60); do
    grep -qa 'orion login:\|orion-graphical.target' "$SER" 2>/dev/null && break
    sleep 5
done
sleep 45
python3 tools/testing/qemu-lab-qmp.py --sock "$RT/qmp.sock" key ctrl alt f1 >/dev/null 2>&1 || true
sleep 3
PNG=$LAB/logs/shots/layer-$LAYER.png
mkdir -p "$LAB/logs/shots"
python3 tools/testing/qemu-lab-qmp.py --sock "$RT/qmp.sock" screendump "$PNG" >/dev/null 2>&1

say "== medición =="
if [ -s "$PNG" ]; then
    python3 tools/lab/measure-frame.py "$PNG" | tee -a "$OUT" | sed 's/^/   /'
else
    say "   sin captura"; fail=1
fi

# El veredicto del escritorio sale del log del shell dentro de la imagen.
python3 tools/lab/qmp-powerdown.py "$RT/qmp.sock" >/dev/null 2>&1 || \
    pkill -f 'qemu-system-x86_64 .*orion-os-test'
for _ in $(seq 1 20); do
    pgrep -f 'qemu-system-x86_64 .*orion-os-test' >/dev/null 2>&1 || break
    sleep 3
done
pkill -f 'qemu-system-x86_64 .*orion-os-test' 2>/dev/null
sleep 2

mountpoint -q "$M" && umount "$M"
mount -o loop,ro,offset=537919488 "$IMG" "$M" 2>/dev/null || die "mount ro"
S=$M/home/orion/.local/state/orion
if [ -f "$S/shell-diag.log" ] || [ -f "$S/shell-stderr.log" ]; then
    {
        echo "=== capa=$LAYER ==="
        grep -a 'ORION Desktop\|ORION Top Bar\|ORION Dock' "$S"/shell-*.log 2>/dev/null | tail -4
        grep -a 'wallpaper source=' "$S"/shell-*.log 2>/dev/null | tail -1
    } | tee "$OUT" | sed 's/^/   /'
    # Se exige FONDO=SI (banda central con imagen), no `expuesta=1`: la ventana
    # puede figurar expuesta y el wallpaper no llegar al scanout (medido).
    grep -qa 'FONDO=SI' "$OUT" \
        || { say "   capa=$LAYER: el wallpaper NO se compone (FONDO=NO)"; fail=1; }
    grep -qa 'titulo=ORION Desktop' "$OUT" \
        || say "   AVISO: no se pudo leer la línea del Desktop en el log"
else
    say "   sin logs del shell en la imagen"; fail=1
fi
umount "$M"

if [ -f "$PNG" ]; then
    mkdir -p docs/evidence/desktop-mvp/layers
    cp -f "$PNG" "docs/evidence/desktop-mvp/layers/escritorio-$LAYER.png"
fi

echo "LAYER=$LAYER"
echo "LAYER_RESULTADO=$([ "$fail" -eq 0 ] && echo OK || echo FALLA)"
echo "EVIDENCIA=$OUT"
exit "$fail"
