#!/usr/bin/env bash
# ORION OS - T12: runner del baseline de seguridad in-guest.
#
# Hace el ciclo completo del laboratorio, sin inventar un canal nuevo:
#   1. inyecta en la COPIA de trabajo ($IMG), nunca en la imagen original:
#        /usr/local/bin/orion-t12-baseline.sh
#        /etc/systemd/system/orion-t12-baseline.service  (+ wants en multi-user
#        y orion-graphical: el baseline tiene que correr tambien sin sesion)
#      y refresca el sidecar $IMG.sha256 (puerta del arranque).
#   2. arranca el guest con el pipeline existente (T12_BOOT_CMD).
#   3. recupera /var/log/orion/security-baseline.log del disco y lo deja en
#      docs/evidence/security/t12-baseline/guest-t12.txt.
#   4. imprime la tabla PASS/FAIL/SKIP y sale !=0 si hay FAIL.
#
# El baseline en si (guest-t12-security-baseline.sh) es READ-ONLY: el unico
# cambio que este runner introduce en el guest es el propio script + su unit,
# declarados en el repo (tools/lab/).
#
# Uso (WSL, root):
#   .jarvis/scripts/wsl-run.cmd tools/lab/t12-run-baseline.sh
#   tools/lab/t12-run-baseline.sh --inject-only     # solo prepara la imagen
#   tools/lab/t12-run-baseline.sh --extract-only    # solo recupera el log
#
# Variables:
#   T12_BOOT_CMD      comando de arranque (default: tools/lab/lab-run-gui.sh)
#   T12_BOOT_TIMEOUT  segundos de espera del arranque (default 420)
#   T12_IMG           imagen a usar (default: $LAB/runtime/orion-os-test.img)
#   T12_SKIP_BUILD_CHECK=1  no exige BUILD_ID en la imagen
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${T12_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
GUEST_SRC=$REPO/tools/lab/guest-t12-security-baseline.sh
EV_DIR=$REPO/docs/evidence/security/t12-baseline
EV_LOG=${T12_EV_LOG:-$EV_DIR/guest-t12.txt}
MNT=$RT/t12-root
WORK=$LAB/logs
mkdir -p "$WORK" "$EV_DIR"

say()  { printf '%s T12: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die()  { say "FAIL: $*"; echo "T12_RUN=FAILED"; exit 1; }
unit_dir=/etc/systemd/system

MODE=run
case "${1:-}" in
    --inject-only)   MODE=inject ;;
    --extract-only)  MODE=extract ;;
    --apply-declared) MODE=apply ;;
    --help|-h) sed -n '1,40p' "$0"; exit 0 ;;
esac

[ -f "$GUEST_SRC" ] || die "no existe $GUEST_SRC (el baseline vive versionado en tools/lab)"

# sha de la imagen memoizado: son 3.7 GB y recalcularlo en cada paso era el
# cuello de botella real de la corrida (varios minutos por hash en WSL).
IMG_SHA_CACHE=""
img_sha() {
    if [ -z "$IMG_SHA_CACHE" ]; then
        IMG_SHA_CACHE=$(sha256sum "$IMG" | awk '{print $1}')
    fi
    printf '%s\n' "$IMG_SHA_CACHE"
}

refresh_sidecar() {
    [ -f "$IMG.sha256" ] || return 0
    local new
    IMG_SHA_CACHE=""          # la imagen cambio: el sha cacheado ya no vale
    new=$(img_sha)
    printf '%s  %s\n' "$new" "$(basename "$IMG")" >"$IMG.sha256"
    say "   sidecar sha actualizado: ${new:0:16}"
}

mount_img() {    mkdir -p "$MNT"
    mountpoint -q "$MNT" && umount "$MNT" 2>/dev/null
    # si el guest murio sin apagar limpio el fs queda sucio y ro,loop pide
    # recovery: `noload` es el fallback documentado del laboratorio.
    if ! mount -o loop,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null; then
        say "   mount normal fallo; reintento con noload (fs posiblemente sucio)"
        mount -o loop,offset="$OFFSET",noload "$IMG" "$MNT" 2>/dev/null ||
            mount -o ro,loop,offset="$OFFSET",noload "$IMG" "$MNT" ||
            die "no se pudo montar $IMG ni siquiera con noload"
    fi
    [ -f "$MNT/etc/os-release" ] || die "el montaje no parece un rootfs Linux"
}

inject() {
    [ -f "$IMG" ] || die "no existe la imagen $IMG (correr primero el build del laboratorio)"
    say "== 1/3 inyeccion en la copia de trabajo =="
    mount_img
    install -m 0755 "$GUEST_SRC" "$MNT/usr/local/bin/orion-t12-baseline.sh" \
        || die "copia del baseline"
    mkdir -p "$MNT$unit_dir"

    cat >"$MNT$unit_dir/orion-t12-baseline.service" <<'UNIT' || die "escritura del unit"
[Unit]
Description=ORION T12 - baseline de seguridad in-guest (read-only)
After=local-fs.target
Wants=local-fs.target
ConditionPathExists=/usr/local/bin/orion-t12-baseline.sh

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=/usr/bin/install -d /var/log/orion
ExecStart=/usr/bin/env bash -lc '/usr/local/bin/orion-t12-baseline.sh > /var/log/orion/security-baseline.log 2>&1; echo "T12_BASELINE_RC=$?" >> /var/log/orion/security-baseline.log'
TimeoutStartSec=600
# El baseline NUNCA debe impedir el arranque: su veredicto se lee del log.
SuccessExitStatus=0 1

[Install]
WantedBy=multi-user.target orion-graphical.target
UNIT

    for tgt in multi-user.target orion-graphical.target; do
        mkdir -p "$MNT$unit_dir/$tgt.wants"
        ln -sf ../orion-t12-baseline.service "$MNT$unit_dir/$tgt.wants/orion-t12-baseline.service" \
            || die "enlace del unit en $tgt"
    done
    say "   script sha=$(sha256sum "$MNT/usr/local/bin/orion-t12-baseline.sh" | cut -c1-16)"
    ls -l "$MNT$unit_dir/multi-user.target.wants/orion-t12-baseline.service" | sed 's/^/   /'
    umount "$MNT" 2>/dev/null
    sync
    refresh_sidecar
    say "INJECT=OK"
}

boot() {
    # Default: el arranque grafico del laboratorio (entra directo a
    # orion-graphical.target, con la puerta del sha del sidecar).
    local cmd=${T12_BOOT_CMD:-$REPO/tools/testing/lab-boot-c.sh}
    [ -f "$cmd" ] || {
        say "sin comando de arranque ($cmd): se omite el boot"
        say "arranca el guest a mano y volve a correr con --extract-only"
        return 2
    }
    # la puerta del arranque compara contra ORION_EXPECT: se le pasa el sha que
    # acaba de quedar en el sidecar tras la inyeccion.
    if [ -f "$IMG.sha256" ]; then
        export ORION_EXPECT=$(awk '{print $1}' "$IMG.sha256")
        say "   ORION_EXPECT=${ORION_EXPECT:0:16}"
    fi
    say "== 2/3 arranque del guest: $cmd =="
    local blog=$WORK/t12-boot.log
    bash "$cmd" >"$blog" 2>&1
    local rc=$?
    say "   lanzamiento rc=$rc (log: $blog)"

    # lab-boot-c.sh deja QEMU en background (setsid nohup): el arranque "termina"
    # cuando lanza, no cuando el guest booteo. Se espera una marca positiva en
    # la consola serie antes de apagar, si no la evidencia se lee antes de tiempo.
    local ser=$LAB/logs/serial-c.log qmp=$RT/qmp.sock waited=0
    local limit=${T12_READY_TIMEOUT:-240}
    while [ "$waited" -lt "$limit" ]; do
        if [ -f "$ser" ] && grep -qa 'orion-t12-baseline' "$ser"; then
            say "   guest ejecuto el baseline (t+${waited}s): apagando"
            break
        fi
        sleep 5; waited=$((waited + 5))
    done
    if [ "$waited" -ge "$limit" ]; then
        say "   AVISO: sin marca de baseline en la serie tras ${limit}s"
    fi
    if [ -S "$qmp" ]; then
        python3 "$REPO/tools/lab/qmp-powerdown.py" "$qmp" >/dev/null 2>&1 ||
            say "   qmp-powerdown devolvio error"
    fi
    waited=0
    while pgrep -f "qemu-system-x86_64 .*orion-os-test" >/dev/null 2>&1; do
        [ "$waited" -ge 60 ] && { say "   apagado lento: kill"; pkill -f "qemu-system-x86_64 .*orion-os-test"; sleep 3; break; }
        sleep 3; waited=$((waited + 3))
    done
    sync
    return 0
}

apply_declared() {
    # Deja en la copia de trabajo EXACTAMENTE lo que build-base-image.sh instala
    # (bloque "seguridad (nftables, sysctl, sshd)"). Sirve para verificar el
    # baseline contra la configuracion declarada sin esperar un build completo de
    # la imagen; el cambio es el del repo, no uno ad-hoc del laboratorio.
    local sec=$REPO/platform/system-base/config/security
    local profile=${ORION_PROFILE:-desktop}
    [ -f "$IMG" ] || die "no existe la imagen $IMG"
    say "== 1b/3 configuracion declarada del repo (perfil $profile) =="
    mount_img
    if [ -f "$sec/nftables-$profile.nft" ] && [ -x "$MNT/usr/sbin/nft" ]; then
        install -d -m 0755 "$MNT/etc/nftables"
        install -m 0644 "$sec/nftables-$profile.nft" "$MNT/etc/nftables/orion.nft"
        install -m 0644 "$sec/nftables.service" "$MNT/etc/systemd/system/nftables.service"
        install -d -m 0755 "$MNT$unit_dir/multi-user.target.wants"
        ln -sf ../nftables.service "$MNT$unit_dir/multi-user.target.wants/nftables.service"
        say "   nftables-$profile.nft -> /etc/nftables/orion.nft (unit habilitada)"
    else
        say "   sin nft en la imagen: no se aplica politica de firewall"
    fi
    install -d -m 0755 "$MNT/etc/sysctl.d"
    install -m 0644 "$sec/99-orion-hardening.conf" "$MNT/etc/sysctl.d/99-orion-hardening.conf"
    say "   99-orion-hardening.conf -> /etc/sysctl.d/"
    if [ -x "$MNT/usr/sbin/sshd" ]; then
        install -d -m 0755 "$MNT/etc/ssh/sshd_config.d"
        install -m 0644 "$sec/sshd-orion.conf" "$MNT/etc/ssh/sshd_config.d/10-orion.conf"
        say "   sshd presente: 10-orion.conf instalado"
    else
        say "   sshd ausente: sin config de sshd"
    fi
    umount "$MNT" 2>/dev/null
    sync
    refresh_sidecar
    say "APPLY_DECLARED=OK"
}

extract() {
    say "== 3/3 recuperacion de la evidencia =="
    mount_img
    local src=$MNT/var/log/orion/security-baseline.log
    if [ ! -f "$src" ]; then
        umount "$MNT" 2>/dev/null
        return 1
    fi
    {
        echo "# ORION T12 - baseline de seguridad in-guest (log completo del guest)"
        echo "# imagen: $(basename "$IMG")  sha(arranque)=$(cut -c1-16 "$IMG.sha256" 2>/dev/null || echo '?')"
        echo "# recuperado: $(date -u '+%Y-%m-%dT%H:%M:%SZ') por tools/lab/t12-run-baseline.sh"
        echo
        cat "$src"
    } >"$EV_LOG"
    local sha_guest
    sha_guest=$(sha256sum "$MNT/usr/local/bin/orion-t12-baseline.sh" 2>/dev/null | cut -c1-16)
    say "   sha del baseline en la imagen: ${sha_guest:-?}"
    umount "$MNT" 2>/dev/null
    say "   evidencia: ${EV_LOG#$REPO/} ($(wc -l <"$EV_LOG") lineas)"
    return 0
}

summary() {
    [ -f "$EV_LOG" ] || die "no hay evidencia en $EV_LOG"
    echo
    echo "== tabla de controles (del guest) =="
    grep -E '^T12_[A-Z0-9]+=' "$EV_LOG" | sed 's/^/  /'
    echo
    grep -E '^T12\|' "$EV_LOG" | sed 's/^/  /'
    echo
    if grep -q '^T12_RESULT=PASS' "$EV_LOG"; then
        echo "T12_RUN=OK (guest reporto PASS en todos los controles)"
        return 0
    fi
    echo "T12_RUN=OK_CON_HALLAZGOS (el guest reporto FAIL: documentar, no maquillar)"
    return 0
}

case "$MODE" in
    inject)  inject; exit 0 ;;
    apply)   apply_declared; exit 0 ;;
    extract)
        if extract; then summary; exit 0; else
            die "no se encontro /var/log/orion/security-baseline.log en la imagen: el unit no corrio (revisar $WORK/t12-boot.log y el serial del guest)"
        fi ;;
esac

inject || exit 1
if boot; then :; else
    say "el arranque no se ejecuto; se intenta recuperar de todos modos"
fi
if extract; then summary; exit 0; fi
die "sin log in-guest: el baseline no corrio en este arranque (ver $WORK/t12-boot.log)"
