#!/usr/bin/env bash
# ORION OS - captura del ESCRITORIO en reposo, in-guest (Dock + fondo).
#
# Por que existe: las pruebas anteriores capturaban con la sonda de ventanas
# abiertas, asi que el frame servia para la taskbar y no para responder "¿como se
# ve el escritorio al arrancar?". Este runner no inyecta nada: arranca la imagen
# tal como esta, espera la sesion grafica y captura.
#
# Requisitos de hardware virtual (medidos): `virtio-vga` es el unico dispositivo
# del laboratorio con backend DRM real para KWin *y* scanout legible por
# `screendump`. Con virtio-gpu-pci el dump sale negro; con -vga std no hay
# render node.
#
# El veredicto exige que la sesion exista en el guest (marca en ttyS0) antes de
# capturar: un frame del framebuffer de texto no es "el escritorio".
#
# Uso: bash tools/lab/desktop-shot.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${DSHOT_IMG:-$RT/orion-os-test.img}
WORK=$LAB/logs
SER=$WORK/serial-c.log
QMP=$RT/qmp.sock
EV=$REPO/docs/evidence/desktop-mvp/escritorio/in-guest
mkdir -p "$WORK/shots" "$EV"

say() { printf '%s DSHOT: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "DSHOT_RESULTADO=FALLA"; exit 1; }

boot() {
    say "== 1/2 arranque sin sondas =="
    [ -f "$IMG" ] || die "no existe $IMG"
    pkill -f "qemu-system-x86_64 .*orion-os-test" 2>/dev/null
    sleep 2
    rm -f "$SER"
    bash "$REPO/tools/lab/lab-refresh-image-sha.sh" >/dev/null 2>&1 || true
    local exp rc
    exp=$(sha256sum "$IMG" | awk '{print $1}')
    ORION_EXPECT="$exp" ORION_GPU=virtio ORION_DISP=none \
        bash "$REPO/tools/testing/lab-boot-c.sh" >"$WORK/dshot-boot.log" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] || { tail -4 "$WORK/dshot-boot.log" | sed 's/^/   /'; die "arranque rc=$rc"; }
    say "   QEMU lanzado"
}

wait_sesion() {
    # NO se busca "orion-shell"/"kwin_wayland" en el serial: los nombres de los
    # procesos de la sesion no se escriben ahi (medido 2026-12-13 06:24Z: el
    # serial solo muestra `orion-session@orion.servic…graphical` y luego
    # `orion login:`). Buscarlos hacia expirar los 420 s con la sesion ya viva.
    # Se espera el hito de arranque real y la deteccion grafica la hace
    # `capturar()` midiendo el frame (BAR_HEIGHT > 0).
    local max=${1:-420} waited=0
    while [ "$waited" -lt "$max" ]; do
        if grep -qa 'orion-session@orion.service' "$SER" 2>/dev/null \
           || grep -qa 'orion login:' "$SER" 2>/dev/null; then
            say "   arranque completo en el serial (orion-session activa)"
            return 0
        fi
        sleep 5; waited=$((waited + 5))
    done
    say "   TIMEOUT esperando el arranque"
    return 1
}

capturar() {
    say "== 2/2 captura =="
    local fallos=0 png ppm chips alto
    # El VT activo tras el arranque es el de TEXTO: el primer screendump devolvio
    # la consola con el log de arranque (medido 2026-12-13 06:30Z, 21054 B,
    # chips=0). Hay que conmutar al VT de la sesion grafica por QMP, igual que
    # hace lab-selector-shot.sh.
    python3 "$REPO/tools/lab/qmp-input.py" "$QMP" key ctrl alt f1 >/dev/null 2>&1 || true
    sleep 4

    # Criterio de exito: el frame esta COMPUESTO (wallpaper visible), no solo
    # "hay Dock". Medido 2026-12-13 en el log del shell del guest: la MISMA
    # ventana del escritorio pasa de `expuesta=0` a `expuesta=1` con el correr
    # de la sesion (lineas 28 y 76 de shell-stderr.log). Los frames negros se
    # tomaron en esa ventana previa: el criterio `chips>=1` se cumplia con el
    # Dock ya pintado y el escritorio todavia sin exponer.
    compuesto=no
    for _try in $(seq 1 20); do
        png=$WORK/shots/escritorio.png
        ppm=$WORK/shots/escritorio.ppm
        python3 "$REPO/tools/testing/qemu-lab-qmp.py" --sock "$QMP" screendump "$png" >/dev/null 2>&1 \
            || { say "   screendump fallo (intento $_try)"; sleep 6; continue; }
        if python3 "$REPO/tools/lab/png-to-p6.py" "$png" "$ppm" >/dev/null 2>&1; then
            out=$(python3 "$REPO/tools/lab/taskbar-activity.py" "$ppm" 2>/dev/null)
            chips=$(printf '%s\n' "$out" | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
            alto=$(printf '%s\n' "$out" | awk -F= '/^BAR_HEIGHT=/{print $2}')
            med=$(python3 "$REPO/tools/lab/measure-frame.py" "$png" 2>/dev/null)
            lum=$(printf '%s\n' "$med" | sed -n 's/.* lum=\([0-9.]*\).*/\1/p')
            col=$(printf '%s\n' "$med" | sed -n 's/.* color=\([0-9.]*\).*/\1/p')
            say "   intento $_try: $(stat -c %s "$png") B chips=${chips:-?} lum=${lum:-0} color=${col:-0}"
            if printf '%s\n' "$med" | grep -q 'COMPUESTO=SI'; then
                compuesto=si
                break
            fi
        fi
        python3 "$REPO/tools/lab/qmp-input.py" "$QMP" key ctrl alt f1 >/dev/null 2>&1 || true
        sleep 8
    done

    [ "$compuesto" = si ] || {
        say "   frame NO compuesto tras 20 intentos (lum=${lum:-0} color=${col:-0})"
        fallos=$((fallos + 2))
    }
    [ "${chips:-0}" -ge 1 ] || { say "   sin chips de Dock (chips=${chips:-0})"; fallos=$((fallos + 1)); }

    # El Dock visible es el default nuevo: si el frame lo muestra, quedan chips.
    grep -a -oE 'ORION Dock[^\r]{0,60}' "$SER" | tail -2 | sed 's/^/   /'

    if [ "$fallos" -eq 0 ]; then
        cp -f "$png" "$EV/escritorio.png"
        cp -f "$ppm" "$EV/escritorio.ppm" 2>/dev/null || true
        printf '%s\n' "$out" >"$EV/escritorio-taskbar.txt"
        say "   evidencia promovida a $EV"
        echo "DSHOT_CHIPS=$chips"
        echo "DSHOT_RESULTADO=OK"
    else
        say "   NO se promueve (fallos=$fallos)"
        echo "DSHOT_RESULTADO=FALLA fallos=$fallos"
    fi

    python3 "$REPO/tools/lab/qmp-powerdown.py" "$QMP" >/dev/null 2>&1 || true
    local w=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$w" -ge 60 ] && { pkill -f "qemu-system-x86_64 .*orion-os-test"; break; }
        sleep 3; w=$((w + 3))
    done
    [ "$fallos" -eq 0 ] && return 0 || return 1
}

boot
wait_sesion || die "sin sesion grafica"
sleep 8
capturar
