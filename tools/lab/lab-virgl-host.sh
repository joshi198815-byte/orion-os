#!/usr/bin/env bash
# ORION OS - Fase 4 / Fase A: inventario READ-ONLY del host para VirGL.
#
# NO instala, NO modifica, NO arranca QEMU. Solo se usan invocaciones que no
# crean ninguna VM: --version, -device help, -display help, -device <x>,help.
#
# Regla del laboratorio: que un device aparezca en `-device help` NO prueba que
# funcione. La prueba es el enlazado dinamico real contra libvirglrenderer /
# libepoxy (bloques 3 y 3b), porque en QEMU 10 el GL se carga por dlopen.
#
# Uso:
#   .jarvis\scripts\wsl-run.cmd tools/lab/lab-virgl-host.sh
#
# Evidencia: docs/evidence/phase4-virgl/host-virgl.txt
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OUTDIR="$REPO/docs/evidence/phase4-virgl"
OUTFILE="$OUTDIR/host-virgl.txt"
mkdir -p "$OUTDIR"
exec > >(tee "$OUTFILE") 2>&1

QEMU="$(command -v qemu-system-x86_64 2>/dev/null || true)"

sec()  { printf '\n### %s\n' "$*"; }
ok()   { printf 'OK   %s\n' "$*"; }
miss() { printf 'MISS %s\n' "$*"; }
info() { printf '     %s\n' "$*"; }

# ------------------------------------------------------------------ 0
sec "0. contexto del host"
info "fecha=$(date -Is)"
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    info "host=${PRETTY_NAME:-?} codename=${VERSION_CODENAME:-?}"
else
    miss "/etc/os-release ausente"
fi
info "kernel=$(uname -r)"
info "nproc=$(nproc) mem_mib=$(awk '/MemTotal/{printf "%d",$2/1024}' /proc/meminfo)"
info "user=$(id -un) uid=$(id -u)"

# ------------------------------------------------------------------ 1
sec "1. QEMU: version exacta"
if [ -n "$QEMU" ]; then
    ok "binario=$QEMU"
    "$QEMU" --version 2>&1 | sed 's/^/     /'
else
    miss "qemu-system-x86_64 no instalado"
fi
if command -v qemu-img >/dev/null 2>&1; then
    info "qemu-img: $(qemu-img --version | head -n 1)"
fi

# ------------------------------------------------------------------ 2
sec "2. dispositivos GL expuestos (INDICIO, no prueba)"
if [ -n "$QEMU" ]; then
    info "--- -device help (filtro gpu/vga)"
    "$QEMU" -device help 2>&1 | grep -iE 'virtio.*(gpu|vga)|bochs|stdvga' | sed 's/^/     /' \
        || info "(sin coincidencias)"
    for dev in virtio-vga-gl virtio-gpu-gl virtio-gpu-gl-pci virtio-vga virtio-gpu-pci; do
        out=$("$QEMU" -device "$dev,help" 2>&1)
        if printf '%s' "$out" | grep -qiE "not found|invalid|can't find|expects a driver"; then
            miss "device $dev NO existe en este QEMU"
        else
            ok "device $dev existe ($(printf '%s\n' "$out" | grep -c .) lineas de propiedades)"
        fi
    done
else
    miss "sin QEMU: no se pueden listar devices"
fi

# ------------------------------------------------------------------ 3
sec "3. ENLAZADO REAL de QEMU contra virgl/GL (prueba de capacidad)"
if [ -n "$QEMU" ]; then
    info "--- ldd $QEMU (filtrado virgl/gl/drm)"
    ldd "$QEMU" 2>&1 | grep -iE 'virgl|epoxy|gbm|libEGL|libGLX|libGL\.|libdrm' | sed 's/^/     /' \
        || info "(ninguna lib GL/virgl/drm enlazada)"
    # Se compara el nombre EXACTO del objeto en la 1a columna de ldd: grep
    # case-insensitive daria falso positivo (libglib-2.0.so.0 contiene "libgl").
    linked() { ldd "$QEMU" 2>/dev/null | awk '{print $1}' | grep -qx "$1"; }
    for lib in libvirglrenderer.so.1 libepoxy.so.0 libgbm.so.1 libEGL.so.1 libGL.so.1; do
        if linked "$lib"; then ok "QEMU enlaza $lib"; else info "QEMU no enlaza $lib"; fi
    done
else
    miss "sin QEMU: no se puede comprobar enlazado"
fi

# ------------------------------------------------------------------ 3b
sec "3b. MODULOS de QEMU (en QEMU 10 la UI/GL se cargan por dlopen, no por ldd)"
MODDIRS=$(ls -d /usr/lib/x86_64-linux-gnu/qemu /usr/lib/qemu 2>/dev/null || true)
hit=0
if [ -n "$MODDIRS" ]; then
    for d in $MODDIRS; do
        info "--- modulos en $d"
        ls -1 "$d" | sed 's/^/     /'
    done
    info "--- modulos que enlazan virgl/epoxy/gbm/EGL"
    while IFS= read -r so; do
        if ldd "$so" 2>/dev/null | grep -qiE 'virgl|epoxy|libgbm|libEGL'; then
            ok "GL-capaz: $so"
            ldd "$so" 2>/dev/null | grep -iE 'virgl|epoxy|libgbm|libEGL' | sed 's/^/     /'
            hit=1
        fi
    done < <(find $MODDIRS -maxdepth 1 -name '*.so' 2>/dev/null)
    [ "$hit" -eq 1 ] || miss "ningun modulo de QEMU enlaza virgl/epoxy/EGL/GBM"
else
    miss "no existe directorio de modulos de QEMU"
fi
info "--- .so del paquete qemu-system-gui"
dpkg -L qemu-system-gui 2>/dev/null | grep -E '[.]so$' | sed 's/^/     /' || info "(dpkg -L sin .so)"

# ------------------------------------------------------------------ 4
sec "4. virglrenderer en el host"
if command -v pkg-config >/dev/null 2>&1 && pkg-config --exists virglrenderer 2>/dev/null; then
    ok "pkg-config virglrenderer $(pkg-config --modversion virglrenderer)"
else
    info "pkg-config virglrenderer no disponible (falta libvirglrenderer-dev o el runtime)"
fi
for p in libvirglrenderer1 libvirglrenderer-dev virglrenderer; do
    st=$(dpkg-query -W -f='${Status} ${Version}' "$p" 2>/dev/null || true)
    case "$st" in
        "install ok installed"*) ok "dpkg $p version ${st#install ok installed }" ;;
        *) info "dpkg $p no instalado" ;;
    esac
done
info "--- ldconfig (filtro virgl)"
ldconfig -p 2>/dev/null | grep -i virgl | sed 's/^/     /' || info "(ldconfig sin virgl)"

# ------------------------------------------------------------------ 5
sec "5. bibliotecas OpenGL/EGL/GBM del host"
ldconfig -p 2>/dev/null | grep -E 'libGL[.]so|libEGL[.]so|libGLESv2|libgbm[.]so|libGLX|libglapi|libdrm[.]so|libvulkan' \
    | sed 's/^/     /' || info "(ninguna lib GL/EGL listada)"
info "--- drivers DRI presentes en el host"
if [ -d /usr/lib/x86_64-linux-gnu/dri ]; then
    ls -1 /usr/lib/x86_64-linux-gnu/dri | sed 's/^/     /'
else
    info "(sin /usr/lib/x86_64-linux-gnu/dri)"
fi
info "--- glxinfo -B"
if command -v glxinfo >/dev/null 2>&1; then
    glxinfo -B 2>&1 | sed 's/^/     /'
else
    info "glxinfo no instalado (paquete mesa-utils)"
fi
info "--- eglinfo (primeras 40 lineas)"
if command -v eglinfo >/dev/null 2>&1; then
    eglinfo 2>&1 | head -n 40 | sed 's/^/     /'
else
    info "eglinfo no instalado (paquete mesa-utils-extra / egl-utils)"
fi

# ------------------------------------------------------------------ 6
sec "6. backends de display y soporte GL del backend"
if [ -n "$QEMU" ]; then
    info "--- -display help"
    "$QEMU" -display help 2>&1 | sed 's/^/     /'
    for b in gtk sdl egl-headless; do
        if "$QEMU" -display help 2>&1 | grep -qw "$b"; then
            ok "backend de display disponible: $b"
        else
            miss "backend de display NO disponible: $b"
        fi
    done
    info "--- -display gtk,help"
    "$QEMU" -display gtk,help 2>&1 | sed 's/^/     /' || true
else
    miss "sin QEMU: no se pueden listar backends"
fi
for p in qemu-system-gui libgtk-3-0t64 libgtk-3-0 libsdl2-2.0-0 libepoxy0; do
    st=$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)
    case "$st" in
        "install ok installed") ok "dpkg $p instalado" ;;
        *) info "dpkg $p no instalado" ;;
    esac
done

# ------------------------------------------------------------------ 7
sec "7. WSLg / DXG / nodos DRM del host"
for d in /mnt/wslg /dev/dxg /dev/dri /dev/dri/renderD128; do
    if [ -e "$d" ]; then ok "existe $d"; else info "no existe $d"; fi
done
if [ -d /mnt/wslg ]; then
    info "--- /mnt/wslg"
    ls -1 /mnt/wslg 2>&1 | sed 's/^/     /'
fi
for s in /mnt/wslg/.X11-unix/X0 /mnt/wslg/runtime-dir/wayland-0; do
    if [ -e "$s" ]; then ok "socket presente: $s"; else info "socket no listado: $s"; fi
done

# ------------------------------------------------------------------ 8
sec "8. variables de entorno graficas"
for v in DISPLAY WAYLAND_DISPLAY XDG_RUNTIME_DIR LIBGL_ALWAYS_SOFTWARE \
         GALLIUM_DRIVER MESA_LOADER_DRIVER_OVERRIDE MESA_GL_VERSION_OVERRIDE; do
    val=$(printenv "$v" 2>/dev/null || true)
    info "$v=${val:-<vacio>}"
done

# ------------------------------------------------------------------ 9
sec "9. conclusion Fase A"
# Capacidad GL: el binario principal o cualquiera de sus modulos dlopen enlazan
# virglrenderer. En QEMU 10 el binario NO enlaza GL directamente.
gl_capable=0
virgl_obj=""
if [ -n "$QEMU" ]; then
    if ldd "$QEMU" 2>/dev/null | grep -qi virglrenderer; then
        gl_capable=1; virgl_obj="$QEMU"
    fi
    if [ -n "$MODDIRS" ]; then
        for so in $MODDIRS/*.so; do
            [ -e "$so" ] || continue
            if ldd "$so" 2>/dev/null | grep -qi virglrenderer; then
                gl_capable=1; virgl_obj="$so"
            fi
        done
    fi
fi
if [ "$gl_capable" -eq 1 ]; then
    echo "HOST_VIRGL=POSSIBLE (enlaza libvirglrenderer: $virgl_obj)"
else
    echo "HOST_VIRGL=NO (ningun objeto de QEMU enlaza libvirglrenderer)"
fi
if [ -e /usr/lib/x86_64-linux-gnu/libvirglrenderer.so.1 ]; then
    echo "HOST_VIRGLCORE_RUNTIME=PRESENTE (libvirglrenderer.so.1)"
else
    echo "HOST_VIRGLCORE_RUNTIME=AUSENTE"
fi
if [ -e /dev/dri/renderD128 ]; then
    echo "HOST_RENDER_NODE=PRESENTE (/dev/dri/renderD128)"
else
    echo "HOST_RENDER_NODE=AUSENTE => virglrenderer dependera de EGL/DXG (WSLg), riesgo alto"
fi
if [ -n "${DISPLAY:-}" ]; then
    echo "HOST_DISPLAY=PRESENTE (DISPLAY=${DISPLAY})"
else
    echo "HOST_DISPLAY=AUSENTE (sin DISPLAY: el backend gtk no abre ventana)"
fi
echo "FIN_FASE_A gl_capable=$gl_capable"
echo "EVIDENCIA=$OUTFILE"
exit 0
