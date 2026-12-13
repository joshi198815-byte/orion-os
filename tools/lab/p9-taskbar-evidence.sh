#!/usr/bin/env bash
# ORION OS - p9 / T1.1: 2 ventanas REALES en la taskbar, in-guest.
#
# Por que existe: la prueba de "la taskbar refleja las ventanas abiertas" no se
# puede hacer con una captura suelta. Hace falta (a) dos clientes Wayland reales
# corriendo en la sesion, (b) la certeza de que el tracker de KWin las ve, y
# (c) medir los chips sobre el frame. Este runner encadena las tres cosas usando
# la sonda que ya existe (tools/lab/guest-p6-dock.sh: abre kate + konsole y emite
# `P6MARK windows_tracked` tras contarlas por D-Bus).
#
# Dos fallos medidos que este script evita:
#   1. ORION_GPU=ref + ORION_DISP=gtk: QMP no puede leer ese scanout y el frame
#      sale negro. Se arranca con virtio-vga + display none (unico combo cuyo
#      scanout es legible por screendump).
#   2. El unit de la sonda colgando de multi-user.target: la corrida arranca con
#      systemd.unit=orion-graphical.target y ese target nunca alcanza
#      multi-user, asi que la sonda no entraba en la transaccion (cero P6MARK).
#      Se ancla a orion-graphical.target con la sesion como precondicion.
#
# Anti-vacuidad: el veredicto exige TASKBAR_CHIPS >= 2 sobre un frame tomado
# DESPUES de `P6MARK windows_tracked`. Si la marca no llega o los chips no
# alcanzan, no se promueve nada.
#
# Uso (WSL, root):  bash tools/lab/p9-taskbar-evidence.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${P9_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/p9-root
WORK=$LAB/logs
SER=$WORK/serial-c.log
QMP=$RT/qmp.sock
EV=$REPO/docs/evidence/desktop-mvp/p9-taskbar/in-guest
SRC_PROBE=$REPO/tools/lab/guest-p6-dock.sh
mkdir -p "$WORK/shots" "$EV"

say() { printf '%s P9: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "P9_RESULTADO=FALLA"; exit 1; }

inject() {
    say "== 1/3 inyeccion de la sonda de dos ventanas =="
    [ -f "$IMG" ] || die "no existe $IMG"
    [ -f "$SRC_PROBE" ] || die "no existe $SRC_PROBE"
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT"
    mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null || die "no se pudo montar $IMG"
    [ -f "$MNT/etc/os-release" ] || die "$IMG no parece un rootfs ORION"

    # CRLF fuera: el script corre en el guest con bash y un \r final rompe el
    # shebang y cada sentencia.
    tr -d '\r' <"$SRC_PROBE" >"$MNT/usr/local/bin/orion-p6-dock.sh"
    chmod 0755 "$MNT/usr/local/bin/orion-p6-dock.sh"

    cat >"$MNT/etc/systemd/system/orion-p6-dock.service" <<'UNIT'
[Unit]
Description=ORION T1.1 - dos ventanas reales y taskbar
# Anclado al target que la corrida SI activa (systemd.unit=orion-graphical.target):
# colgarlo de multi-user.target dejaba la sonda fuera de la transaccion.
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 20
TimeoutStartSec=420
ExecStart=/usr/bin/env bash /usr/local/bin/orion-p6-dock.sh
SuccessExitStatus=0 1
Nice=10

[Install]
WantedBy=orion-graphical.target
UNIT
    mkdir -p "$MNT/etc/systemd/system/orion-graphical.target.wants"
    ln -sf ../orion-p6-dock.service \
        "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-p6-dock.service"
    rm -f "$MNT/etc/systemd/system/multi-user.target.wants/orion-p6-dock.service"
    umount "$MNT" 2>/dev/null
    sync
    say "   sonda + unidad instaladas (orion-p6-dock.service -> orion-graphical.target)"
}

boot() {
    say "== 2/3 arranque (virtio-vga, scanout legible por QMP) =="
    pkill -f "qemu-system-x86_64 .*orion-os-test" 2>/dev/null
    sleep 2
    rm -f "$SER"
    # El sidecar se refresca desde la imagen real: si quedo viejo de otra capa,
    # lab-boot-c aborta con "la copia no coincide con el sha esperado".
    bash "$REPO/tools/lab/lab-refresh-image-sha.sh" >/dev/null 2>&1 || true
    local exp rc
    exp=$(sha256sum "$IMG" | awk '{print $1}')
    ORION_EXPECT="$exp" ORION_GPU=virtio ORION_DISP=none \
        bash "$REPO/tools/testing/lab-boot-c.sh" >"$WORK/p9-boot.log" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] || { tail -5 "$WORK/p9-boot.log" | sed 's/^/   /'; die "arranque rc=$rc"; }
    say "   arranque lanzado"
}

wait_mark() {
    local pat=$1 max=${2:-300} waited=0
    while [ "$waited" -lt "$max" ]; do
        grep -qaF "$pat" "$SER" 2>/dev/null && { say "   marca: $pat"; return 0; }
        sleep 3; waited=$((waited + 3))
    done
    say "   TIMEOUT esperando: $pat"
    return 1
}

# Espera el veredicto de la sonda y devuelve CUAL de las tres marcas salio.
# Esperar solo `windows_tracked` durante 330 s cuando la sonda ya dijo
# `tracker_unavailable` gasta 5 min y esconde la causa (medido 2026-12-12).
# Devuelve: tracked | unavailable | missing | timeout.
wait_veredicto() {
    local max=${1:-330} waited=0
    while [ "$waited" -lt "$max" ]; do
        grep -qaF 'P6MARK windows_tracked' "$SER" 2>/dev/null && { say "   veredicto: tracked"; echo tracked; return 0; }
        grep -qaF 'P6MARK tracker_unavailable' "$SER" 2>/dev/null && { say "   veredicto: tracker_unavailable"; echo unavailable; return 0; }
        grep -qaF 'P6MARK windows_missing' "$SER" 2>/dev/null && { say "   veredicto: windows_missing"; echo missing; return 0; }
        sleep 3; waited=$((waited + 3))
    done
    say "   veredicto: timeout"
    echo timeout
    return 0
}

measure() {
    say "== 3/3 captura y medicion de chips =="
    local fallos=0 ppm png
    # Frame BASE: la sesion ya esta arriba pero la sonda aun no abrio ventanas.
    # Sin esta referencia, los iconos fijos del dock se contarian como "ventanas
    # en la taskbar" y el test pasaria sin que la taskbar refleje nada.
    local base=$WORK/shots/p9-base.ppm base_png=$WORK/shots/p9-base.png chips_base=0
    # El baseline se toma EN tracker_pre, no al arrancar: en cuanto lab-boot-c.sh
    # devuelve, QEMU sigue en la consola de texto y el screendump sale 720x400
    # con el dock ausente (medido 2026-12-12 15:22Z: chips base=0 a 720x400, que
    # no es un baseline de la sesion grafica). tracker_pre = sesion arriba y la
    # sonda todavia no abrio ventanas: ese si es el estado "dock sin ventanas".
    wait_mark 'P6MARK tracker_pre' 330 || fallos=$((fallos + 1))
    # Un solo intento no alcanza: `tracker_pre` puede llegar mientras el
    # compositor todavia no repinto, y el screendump sale 720x400 (consola de
    # texto) con BAR_HEIGHT=0 (medido 2026-12-12 18:54Z). Se reintenta hasta
    # obtener un baseline que SI sea de la sesion grafica: barra > 0.
    baseline_ok=no
    for _try in 1 2 3 4 5; do
        sleep 4
        python3 "$REPO/tools/testing/qemu-lab-qmp.py" --sock "$QMP" screendump "$base_png" >/dev/null 2>&1
        python3 "$REPO/tools/lab/png-to-p6.py" "$base_png" "$base" >/dev/null 2>&1 || continue
        out_base=$(python3 "$REPO/tools/lab/taskbar-activity.py" "$base" 2>/dev/null)
        chips_base=$(printf '%s\n' "$out_base" | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
        alto_base=$(printf '%s\n' "$out_base" | awk -F= '/^BAR_HEIGHT=/{print $2}')
        say "   baseline intento ${_try}: $(stat -c %s "$base_png") B chips=${chips_base:-?} barra=${alto_base:-0}px"
        if [ -n "${chips_base:-}" ] && [ "${alto_base:-0}" -gt 0 ]; then
            baseline_ok=si
            cp -f "$base" "$WORK/shots/p9-base-keep.ppm" 2>/dev/null || true
            break
        fi
    done
    if [ "$baseline_ok" != si ]; then
        say "   SIN baseline de la sesion grafica: no se puede probar que la taskbar cambio"
        fallos=$((fallos + 2))
    fi
    local veredicto
    veredicto=$(wait_veredicto 330)
    echo "P9_VEREDICTO_SONDA=$veredicto"
    if [ "$veredicto" != tracked ]; then
        say "   la sonda no reporto ventanas trackeadas ($veredicto)"
        grep -a 'P7TRACK' "$SER" | tail -4 | sed 's/^/   /'
        fallos=$((fallos + 1))
    fi
    # Margen para que el compositor pinte los chips del dock.
    sleep 6
    png=$WORK/shots/p9-taskbar.png
    ppm=$WORK/shots/p9-taskbar.ppm
    python3 "$REPO/tools/testing/qemu-lab-qmp.py" --sock "$QMP" screendump "$png" >/dev/null 2>&1 \
        || { say "   screendump png fallo"; fallos=$((fallos + 1)); }
    # `screendump` produce SIEMPRE PNG, aunque el destino se llame .ppm
    # (medido: la cabecera es \x89PNG). taskbar-activity.py solo entiende P6
    # binario y rechazaba el insumo con "solo P6 (binario) es soportado", lo que
    # se veia como TASKBAR_CHIPS=0 y parecia "no hay chips". Se convierte aca.
    python3 "$REPO/tools/lab/png-to-p6.py" "$png" "$ppm" \
        || { say "   conversion PNG->P6 fallo"; fallos=$((fallos + 1)); }
    [ -s "$png" ] && say "   frame png $(stat -c %s "$png") B"
    [ -s "$ppm" ] && say "   frame ppm $(stat -c %s "$ppm") B"

    local chips=0 out=""
    if [ -s "$ppm" ]; then
        out=$(python3 "$REPO/tools/lab/taskbar-activity.py" "$ppm" 2>&1)
        chips=$(printf '%s\n' "$out" | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
        printf '%s\n' "$out" | sed 's/^/   /'
    else
        fallos=$((fallos + 1))
    fi
    [ "${chips:-0}" -ge 2 ] || { say "   chips=${chips:-0} < 2"; fallos=$((fallos + 1)); }
    # La taskbar solo prueba algo si los chips AUMENTARON al abrir las ventanas.
    if [ "${chips:-0}" -le "${chips_base:-0}" ]; then
        say "   chips no crecieron (base=${chips_base:-0} tras=${chips:-0}): el dock no refleja ventanas"
        fallos=$((fallos + 1))
    fi
    echo "TASKBAR_CHIPS_BASE=${chips_base:-0}"
    # El baseline YA se valido arriba (bloque `baseline_ok`, con reintentos y
    # BAR_HEIGHT > 0). Revalidarlo aca con un segundo criterio (alto del PPM)
    # sumaba un fallo extra sobre un baseline que si era bueno: el PPM se escribe
    # con cabecera variable y la linea 2 no siempre es "<ancho> <alto>" cuando
    # `png-to-p6.py` la emite con el formato propio (medido 2026-12-12 19:05Z:
    # barra=40px del medidor pero base_h=0 del awk -> FALLA falsa).
    # Un solo juez del baseline: el medidor de taskbar.

    grep -a 'P6MARK' "$SER" | tail -6 | sed 's/^/   /'

    if [ "$fallos" -eq 0 ]; then
        cp -f "$png" "$EV/p9-taskbar.png"
        cp -f "$ppm" "$EV/p9-taskbar.ppm" 2>/dev/null || true
        printf '%s\n' "$out" >"$EV/p9-taskbar-activity.txt"
        grep -a 'P6MARK' "$SER" | tail -6 >"$EV/p9-marcas.txt"
        say "   evidencia promovida a $EV"
        echo "P9_CHIPS=$chips"
        echo "P9_RESULTADO=OK"
    else
        say "   NO se promueve: fallos=$fallos"
        echo "P9_RESULTADO=FALLA fallos=$fallos"
    fi

    python3 "$REPO/tools/lab/qmp-powerdown.py" "$QMP" >/dev/null 2>&1 || true
    local waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$waited" -ge 60 ] && { pkill -f "qemu-system-x86_64 .*orion-os-test"; break; }
        sleep 3; waited=$((waited + 3))
    done
    [ "$fallos" -eq 0 ] && return 0 || return 1
}

inject
boot
measure
