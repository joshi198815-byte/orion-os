#!/usr/bin/env bash
# ORION OS - T2: runner de la ventana de sesion (causa raiz de session=DOWN).
#
# Mismo ciclo que tools/lab/t12-run-baseline.sh (no inventa canal nuevo):
#   1. inyecta en la COPIA de trabajo ($IMG), nunca en la imagen original:
#        /usr/local/bin/orion-t2-journal.sh
#        /etc/systemd/system/orion-t2-probe.service (+ wants en orion-graphical)
#      y refresca el sidecar $IMG.sha256 (puerta del arranque).
#   2. arranca el guest con el pipeline existente (T2_BOOT_CMD).
#   3. espera la marca T2_PROBE en la consola serie, apaga por QMP y recupera
#      /var/log/orion/t2-session-window.txt a docs/evidence/desktop-mvp/t2-sesion/.
#   4. imprime el resumen (UP/DOWN, primer instante caido) y sale !=0 si la
#      sesion no quedo UP durante toda la ventana.
#
# Uso (WSL, root):
#   bash tools/lab/t2-run-journal.sh
#   bash tools/lab/t2-run-journal.sh --inject-only
#   bash tools/lab/t2-run-journal.sh --extract-only
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${T2_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
GUEST_SRC=$REPO/tools/lab/guest-t2-journal.sh
EV_DIR=$REPO/docs/evidence/desktop-mvp/t2-sesion
EV_LOG=${T2_EV_LOG:-$EV_DIR/guest-t2.txt}
MNT=$RT/t2-root
WORK=$LAB/logs
mkdir -p "$WORK" "$EV_DIR"

say() { printf '%s T2: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "T2_RUN=FAILED"; exit 1; }

MODE=run
case "${1:-}" in
    --inject-only)  MODE=inject ;;
    --extract-only) MODE=extract ;;
    --help|-h) sed -n '1,25p' "$0"; exit 0 ;;
esac

[ -f "$GUEST_SRC" ] || die "no existe $GUEST_SRC"

IMG_SHA_CACHE=""
img_sha() {
    if [ -z "$IMG_SHA_CACHE" ]; then IMG_SHA_CACHE=$(sha256sum "$IMG" | awk '{print $1}'); fi
    printf '%s\n' "$IMG_SHA_CACHE"
}
refresh_sidecar() {
    [ -f "$IMG.sha256" ] || return 0
    IMG_SHA_CACHE=""
    printf '%s  %s\n' "$(img_sha)" "$(basename "$IMG")" >"$IMG.sha256"
    say "   sidecar sha actualizado: $(cut -c1-16 "$IMG.sha256")"
}

mount_img() {
    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT" 2>/dev/null
    if ! mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null; then
        say "   mount normal fallo; reintento con noload"
        mount -o loop,offset="$OFFSET",noload "$IMG" "$MNT" 2>/dev/null ||
            mount -o ro,loop,offset="$OFFSET",noload "$IMG" "$MNT" ||
            die "no se pudo montar $IMG"
    fi
    [ -f "$MNT/etc/os-release" ] || die "$IMG no parece un rootfs ORION"
}

inject() {
    say "== 1/3 inyeccion de la sonda en la copia de trabajo =="
    [ -f "$IMG" ] || die "no existe la imagen $IMG"
    mount_img
    install -m 0755 "$GUEST_SRC" "$MNT/usr/local/bin/orion-t2-journal.sh"
    # El fix de T2 vive en el lanzador de sesion del repo: se stagea el binario
    # corregido para que la corrida pruebe el codigo del repo, no el de la imagen.
    # Se stagean TODOS los lanzadores de desktop/session, no solo orion-session:
    # la corrida del 2026-12-09 murio con `orion-session-shell: command not
    # found` (127) porque la imagen traia el lanzador pero no el wrapper del
    # shell, y la sesion quedaba sin superficie. Stagear el set completo hace
    # que la corrida pruebe el codigo del repo, no un subconjunto de la imagen.
    local staged=0 s
    for s in "$REPO"/desktop/session/*; do
        [ -f "$s" ] || continue
        case "$(basename "$s")" in units|wayland-sessions) continue ;; esac
        install -m 0755 "$s" "$MNT/usr/bin/$(basename "$s")"
        staged=$((staged + 1))
    done
    if [ "$staged" -gt 0 ]; then
        say "   lanzadores stageados: $staged (sha orion-session=$(sha256sum "$MNT/usr/bin/orion-session" | cut -c1-16))"
    else
        say "   AVISO: no hay lanzadores en $REPO/desktop/session"
    fi
    for s in orion-session-shell orion-session-fallback; do
        [ -x "$MNT/usr/bin/$s" ] || say "   AVISO: /usr/bin/$s no quedo instalado"
    done
    cat >"$MNT/etc/systemd/system/orion-t2-probe.service" <<'UNIT'
[Unit]
Description=ORION OS T2 - ventana de sesion grafica (sonda de diagnostico)
# Anclaje: la corrida arranca con systemd.unit=orion-graphical.target y ese
# target NO alcanza multi-user.target, asi que un unit WantedBy=multi-user
# nunca entra en la transaccion (medido 2026-12-11 04:49Z: cero lineas de
# orion-t2-probe en el serial y "orion login:" sin sonda). Se cuelga del target
# que si se activa, con la sesion como precondicion ordenada.
After=orion-session@orion.service
Wants=orion-session@orion.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 25
TimeoutStartSec=420
ExecStart=/usr/bin/env bash -lc '/usr/local/bin/orion-t2-journal.sh'
# la sonda nunca debe impedir el arranque
SuccessExitStatus=0 1
Nice=10

[Install]
WantedBy=orion-graphical.target
UNIT
    mkdir -p "$MNT/etc/systemd/system/orion-graphical.target.wants"
    ln -sf ../orion-t2-probe.service \
        "$MNT/etc/systemd/system/orion-graphical.target.wants/orion-t2-probe.service" \
        || die "enlace del unit"
    rm -f "$MNT/etc/systemd/system/multi-user.target.wants/orion-t2-probe.service"
    say "   sonda sha=$(sha256sum "$MNT/usr/local/bin/orion-t2-journal.sh" | cut -c1-16)"
    ls -l "$MNT/etc/systemd/system/orion-graphical.target.wants/" | sed 's/^/   /'
    umount "$MNT" 2>/dev/null
    sync
    refresh_sidecar
    say "INJECT=OK"
}

boot() {
    local cmd=${T2_BOOT_CMD:-$REPO/tools/testing/lab-boot-c.sh}
    [ -f "$cmd" ] || { say "sin comando de arranque ($cmd)"; return 2; }
    if [ -f "$IMG.sha256" ]; then
        export ORION_EXPECT=$(awk '{print $1}' "$IMG.sha256")
        say "   ORION_EXPECT=${ORION_EXPECT:0:16}"
    fi
    say "== 2/3 arranque del guest: $cmd =="
    local blog=$WORK/t2-boot.log
    bash "$cmd" >"$blog" 2>&1
    say "   lanzamiento rc=$? (log: $blog)"

    local ser=$LAB/logs/serial-c.log qmp=$RT/qmp.sock waited=0
    local limit=${T2_READY_TIMEOUT:-420}
    while [ "$waited" -lt "$limit" ]; do
        if [ -f "$ser" ] && grep -qa 'T2_PROBE DONE' "$ser"; then
            say "   sonda termino (t+${waited}s): apagando"
            break
        fi
        sleep 5
        waited=$((waited + 5))
    done
    [ "$waited" -ge "$limit" ] && say "   AVISO: sin marca DONE tras ${limit}s"
    # Captura del framebuffer con la ventana P4 ya abierta (evidencia visual del
    # escritorio compuesto: el guest con backend virtual sale negro).
    local shot=$EV_DIR/frame-p4-window.png ppm=$WORK/p4-window.ppm
    if [ -S "$qmp" ] && command -v python3 >/dev/null 2>&1; then
        mkdir -p "$WORK/shots"
        if python3 "$REPO/tools/lab/qmp-dock-shot.py" "$qmp" "$ppm" 0 0 200 640x480 >/dev/null 2>&1; then
            python3 "$REPO/tools/lab/ppm2png.py" "$ppm" "$shot" >/dev/null 2>&1 &&
                say "   captura P4: $shot ($(stat -c %s "$shot" 2>/dev/null)B)" ||
                say "   AVISO: no se pudo convertir la captura P4"
        else
            say "   AVISO: screendump fallo (GPU sin scanout legible)"
        fi
    fi
    if [ -S "$qmp" ]; then
        python3 "$REPO/tools/lab/qmp-powerdown.py" "$qmp" >/dev/null 2>&1 ||
            say "   qmp-powerdown devolvio error"
    fi
    waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        if [ "$waited" -ge 60 ]; then
            say "   apagado lento: kill"
            pkill -f "qemu-system-x86_64 .*orion-os-test"
            sleep 3
            break
        fi
        sleep 3
        waited=$((waited + 3))
    done
    sync
    return 0
}

extract() {
    say "== 3/3 recuperacion de la evidencia =="
    mount_img
    local src=$MNT/var/log/orion/t2-session-window.txt
    if [ ! -f "$src" ]; then
        umount "$MNT" 2>/dev/null
        return 1
    fi
    {
        echo "# ORION T2 - ventana de sesion in-guest (sonda real del guest)"
        echo "# imagen: $(basename "$IMG") sha(arranque)=$(cut -c1-16 "$IMG.sha256" 2>/dev/null || echo '?')"
        echo "# recuperado: $(date -u '+%Y-%m-%dT%H:%M:%SZ') por tools/lab/t2-run-journal.sh"
        echo
        cat "$src"
    } >"$EV_LOG"
    local n
    n=$(wc -l <"$EV_LOG")
    umount "$MNT" 2>/dev/null
    say "   evidencia: $EV_LOG ($n lineas)"
    return 0
}

summary() {
    echo
    echo "== RESUMEN T2 =="
    grep -aE '^(START|FIRST_DOWN_AT|T2_SESSION|END)=' "$EV_LOG" | sed 's/^/   /'
    echo "== muestras =="
    grep -aE '^t=[0-9]+s' "$EV_LOG" | sed 's/^/   /'
    if grep -qa '^T2_SESSION=UP_STABLE' "$EV_LOG"; then
        echo "T2_RESULT=UP_STABLE"
        return 0
    fi
    echo "T2_RESULT=SESSION_DOWN"
    return 1
}

case "$MODE" in
    inject)  inject; exit 0 ;;
    extract)
        if extract; then summary; exit 0; else
            die "no se encontro /var/log/orion/t2-session-window.txt en la imagen (ver $WORK/t2-boot.log)"
        fi ;;
esac

inject || exit 1
if boot; then :; else say "el arranque no se ejecuto; se intenta recuperar igual"; fi
if extract; then summary; exit $?; fi
die "sin evidencia in-guest: la sonda no corrio (ver $WORK/t2-boot.log)"
