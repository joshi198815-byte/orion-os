#!/usr/bin/env bash
# ORION OS — sonda READ-ONLY del entorno WSL2/WSLg/QEMU para el laboratorio grafico.
#
# No instala, no modifica, no arranca nada: solo reporta el estado real del host
# para que el informe de laboratorio cite evidencia y no supuestos.
#
# Uso:
#   .jarvis/scripts/wsl-run.cmd tools/lab/lab-env.sh
#
# Salida: bloques etiquetados. Cada bloque que deba existir se marca OK/MISS;
# el script sale 1 si falta algo imprescindible (QEMU, OVMF, TCG, WSLg).
set -uo pipefail

rc=0

sec() { printf '\n### %s\n' "$*"; }
ok()  { printf 'OK   %s\n' "$*"; }
miss(){ printf 'MISS %s\n' "$*"; rc=1; }
info(){ printf '     %s\n' "$*"; }

sec "sistema"
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    info "PRETTY_NAME=${PRETTY_NAME:-desconocido}"
    info "VERSION_ID=${VERSION_ID:-desconocido}"
    info "VERSION_CODENAME=${VERSION_CODENAME:-desconocido}"
    case "${VERSION_ID:-}" in
        26.04) ok "Ubuntu 26.04 detectado" ;;
        *)     miss "se esperaba Ubuntu 26.04; encontrado ${VERSION_ID:-?}" ;;
    esac
else
    miss "/etc/os-release ausente: no es una distro Linux estandar"
fi
info "arch=$(dpkg --print-architecture 2>/dev/null || uname -m)"
info "kernel=$(uname -r)"
case "$(uname -r)" in
    *microsoft-standard-WSL2*) ok "kernel WSL2" ;;
    *microsoft*)               ok "kernel WSL (variante microsoft, no WSL2 estandar)" ;;
    *)                         miss "kernel no parece WSL2" ;;
esac
info "nproc=$(nproc)  mem_total_mib=$(awk '/MemTotal/{printf "%d", $2/1024}' /proc/meminfo)"

sec "wsl / wslg"
if command -v wsl.exe >/dev/null 2>&1; then
    info "--- wsl.exe --version"
    wsl.exe --version 2>&1 | tr -d '\r' | sed 's/^/     /'
else
    info "wsl.exe no esta en PATH de esta shell (no es bloqueante dentro de la distro)"
fi
WSLG_DIR=/mnt/wslg
if [ -d "$WSLG_DIR" ]; then
    ok "/mnt/wslg presente (WSLg montado)"
    info "--- /mnt/wslg (entradas)"
    ls -1 "$WSLG_DIR" 2>&1 | sed 's/^/     /'
    for s in "$WSLG_DIR/.X11-unix/X0" "$WSLG_DIR/runtime-dir/wayland-0"; do
        [ -e "$s" ] && ok "socket presente: $s" || info "socket no listado: $s"
    done
else
    miss "/mnt/wslg ausente: WSLg no esta disponible (no habra ventana grafica)"
fi
info "DISPLAY=${DISPLAY:-<vacio>}"
info "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-<vacio>}"
info "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-<vacio>}"
if [ -n "${DISPLAY:-}" ]; then ok "DISPLAY poblado"; else miss "DISPLAY vacio: sin X11/WSLg"; fi
if [ -n "${WAYLAND_DISPLAY:-}" ]; then ok "WAYLAND_DISPLAY poblado"; else miss "WAYLAND_DISPLAY vacio: sin Wayland/WSLg"; fi

sec "GPU / DXG"
for d in /dev/dxg /dev/dri /dev/dri/renderD128; do
    if [ -e "$d" ]; then ok "existe $d"; else info "no existe $d"; fi
done
if [ -e /dev/dxg ]; then
    info "/dev/dxg presente => WSLg puede acelerar; AUN ASI el laboratorio usa TCG (KVM ya fallo su init)"
else
    info "/dev/dxg ausente => solo render por software (indiferente: el guest es TCG)"
fi

sec "qemu"
if command -v qemu-system-x86_64 >/dev/null 2>&1; then
    ok "$(qemu-system-x86_64 --version | head -n 1)"
    info "--- aceleradores disponibles (-accel help)"
    qemu-system-x86_64 -accel help 2>&1 | sed 's/^/     /'
    if qemu-system-x86_64 -accel help 2>&1 | grep -qx 'tcg'; then
        ok "TCG disponible"
    else
        miss "TCG no listado por QEMU"
    fi
    info "--- backends de display (-display help)"
    qemu-system-x86_64 -display help 2>&1 | sed 's/^/     /'
    for b in gtk sdl; do
        if qemu-system-x86_64 -display help 2>&1 | grep -qw "$b"; then
            ok "backend de display disponible: $b"
        else
            info "backend de display NO disponible: $b"
        fi
    done
else
    miss "qemu-system-x86_64 no instalado"
fi
if command -v qemu-img >/dev/null 2>&1; then
    ok "$(qemu-img --version | head -n 1)"
else
    miss "qemu-img no instalado (necesario para el disco dinamico qcow2)"
fi
if qemu-system-x86_64 -accel help 2>/dev/null | grep -qx 'kvm'; then
    info "KVM aparece compilado en QEMU, pero el laboratorio NO lo usa (su init ya fallo)"
fi

sec "firmware OVMF"
OVMF=""
for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd; do
    if [ -f "$c" ]; then ok "OVMF_CODE: $c"; OVMF=$c; break; fi
done
[ -n "$OVMF" ] || miss "no se encontro OVMF_CODE (paquete ovmf)"
VARS=""
for c in /usr/share/OVMF/OVMF_VARS_4M.fd /usr/share/OVMF/OVMF_VARS.fd; do
    if [ -f "$c" ]; then ok "OVMF_VARS: $c"; VARS=$c; break; fi
done
[ -n "$VARS" ] || info "OVMF_VARS no encontrado (se puede arrancar sin NVRAM persistente)"

sec "toolchain de construccion"
for t in mmdebstrap debootstrap sgdisk mkfs.vfat mkfs.ext4 grub-mkstandalone parted losetup rsync; do
    if command -v "$t" >/dev/null 2>&1; then ok "$t"; else miss "$t"; fi
done

sec "espacio en disco"
info "--- filesystem nativo (aqui van rootfs/temporales del laboratorio)"
df -h /var/tmp /tmp / 2>&1 | sed 's/^/     /'
info "--- /mnt/c (drvfs, NO es espacio fisico real de Windows)"
df -h /mnt/c 2>/dev/null | sed 's/^/     /' || info "/mnt/c no montado"
info "NOTA: df sobre drvfs reporta el tamano VHDX de la distro, no el libre de C:."
info "      El espacio real de C: se comprueba aparte con fsutil (script de Windows)."

sec "repo"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
info "repo=${REPO}"
if command -v git >/dev/null 2>&1 && git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1; then
    ok "git HEAD=$(git -C "$REPO" rev-parse --short HEAD)"
else
    info "git no disponible o $REPO no es un repo (no bloqueante para el guest)"
fi

sec "resumen"
if [ "$rc" -eq 0 ]; then
    echo "ENTORNO_OK"
else
    echo "ENTORNO_INCOMPLETO"
fi
exit "$rc"
