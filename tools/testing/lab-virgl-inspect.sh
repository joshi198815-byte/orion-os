#!/usr/bin/env bash
# ORION OS - Fase 4 / Fase B: inspeccion READ-ONLY del guest para VirGL.
#
# Estrategia: NO monta la imagen. Usa `debugfs` de e2fsprogs con la sintaxis
# `imagen?offset=N`, que lee el filesystem ext4 directamente del fichero en
# modo lectura pura. Motivo: en este WSL2 `mount -o ro,loop,offset=...` falla
# ("cannot mount /dev/loop0 read-only"), y montar no es necesario para
# inspeccionar. Fallback a loop-mount si debugfs no esta.
#
# NO modifica la imagen, NO instala, NO arranca QEMU.
#
# Uso:
#   .jarvis\scripts\wsl-run.cmd tools/testing/lab-virgl-inspect.sh
#   ORION_IMG=/ruta/otra.img .jarvis\scripts\wsl-run.cmd tools/testing/lab-virgl-inspect.sh
#
# Evidencia: docs/evidence/phase4-virgl/guest-virgl.txt
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OUTDIR="$REPO/docs/evidence/phase4-virgl"
OUTFILE="$OUTDIR/guest-virgl.txt"
mkdir -p "$OUTDIR"
exec > >(tee "$OUTFILE") 2>&1

LAB=/var/tmp/orion-lab
ROOT_OFF=${ORION_ROOT_OFF:-537919488}
IMG=${ORION_IMG:-}
TMPD=$(mktemp -d /tmp/orion-virgl.XXXXXX)

sec()  { printf '\n### %s\n' "$*"; }
ok()   { printf 'OK   %s\n' "$*"; }
miss() { printf 'MISS %s\n' "$*"; }
info() { printf '     %s\n' "$*"; }

# ------------------------------------------------------------------ 0
sec "0. imagen objetivo"
if [ -z "$IMG" ]; then
    for c in "$LAB/runtime/orion-os-test.img" "$LAB"/runtime/*.img "$REPO"/build/out/*.img; do
        if [ -f "$c" ]; then IMG="$c"; break; fi
    done
fi
if [ -z "$IMG" ] || [ ! -f "$IMG" ]; then
    echo "IMAGEN_NO_ENCONTRADA: pase ORION_IMG=<ruta .img>"
    exit 2
fi
ok "imagen=$IMG"
SHA=$(sha256sum "$IMG" | awk '{print $1}')
info "sha256=$SHA"
info "tamano=$(du -h "$IMG" | awk '{print $1}')  offset_root=$ROOT_OFF  modo=LECTURA PURA (debugfs)"
if [ -f "$IMG.sha256" ]; then
    SIDECAR=$(awk '{print $1}' "$IMG.sha256")
    info "sha esperado (sidecar)=$SIDECAR"
    if [ "$SHA" = "$SIDECAR" ]; then
        ok "la copia coincide con el sidecar (bit-identica al staging)"
    else
        miss "LA COPIA NO COINCIDE CON EL SIDECAR: los hallazgos describen ESTA copia, no la imagen publicada"
    fi
else
    info "sin sidecar .sha256 junto a la imagen"
fi
info "tabla de particiones (verificacion del offset):"
fdisk -l "$IMG" 2>/dev/null | grep -E '^/.*img[0-9]' | sed 's/^/     /'

# ------------------------------------------------------------------ metodos
MODE=""
if command -v debugfs >/dev/null 2>&1; then
    MODE="debugfs"
    DEV="$IMG?offset=$ROOT_OFF"
    dbg() { debugfs -R "$1" "$DEV" 2>/dev/null; }
    if dbg "stats" | grep -qi 'Filesystem features'; then
        ok "debugfs abre el ext4 en offset $ROOT_OFF (modo lectura, sin montaje)"
    else
        miss "debugfs no pudo leer el ext4 en offset $ROOT_OFF"
        echo "FAIL_FASE_B motivo=debugfs_no_lee_ext4"
        exit 3
    fi
else
    miss "debugfs no instalado (e2fsprogs); se intenta loop-mount"
    MODE="mount"
    MNT="$LAB/runtime/root-virgl"
    mkdir -p "$MNT"
    if mount -o ro,loop,offset="$ROOT_OFF" "$IMG" "$MNT"; then
        ok "rootfs montado read-only en $MNT"
        dbg() { :; }
        ROOTPFX="$MNT"
    else
        echo "FAIL_FASE_B motivo=mount_ro_fallo_y_sin_debugfs"
        exit 3
    fi
fi
info "metodo=$MODE"

# helpers de existencia/listado segun metodo
exists() { # exists <ruta absoluta dentro del guest>
    if [ "$MODE" = "debugfs" ]; then
        debugfs -R "stat $1" "$DEV" 2>/dev/null | grep -qi 'Inode:'
    else
        [ -e "$ROOTPFX$1" ]
    fi
}
listdir() {
    if [ "$MODE" = "debugfs" ]; then
        debugfs -R "ls -l $1" "$DEV" 2>/dev/null
    else
        ls -l "$ROOTPFX$1" 2>/dev/null
    fi
}
# dirhas <dir guest> <ERE>: cierto si algun nombre del directorio encaja.
dirhas() { listdir "$1" | grep -qE "$2"; }

# ------------------------------------------------------------------ 1
sec "1. driver DRM del kernel (guest)"
info "--- kernels instalados en /usr/lib/modules"
listdir /usr/lib/modules | sed 's/^/     /'
KV=$(listdir /usr/lib/modules | awk '{print $NF}' | grep -E '^[0-9]' | sort -V | tail -1)
info "kernel mas reciente en la imagen: ${KV:-?}"
virtdir="/usr/lib/modules/$KV/kernel/drivers/gpu/drm/virtio"
info "--- $virtdir"
listdir "$virtdir" | sed 's/^/     /'
# OJO: el modulo se llama `virtio-gpu.ko` (guion), NO `virtio_gpu.ko`.
# Buscar el guion bajo dio un falso negativo en la primera pasada.
if dirhas "$virtdir" 'virtio.gpu\.ko'; then
    ok "modulo virtio-gpu.ko* presente (driver DRM de la GPU virtual con GL)"
else
    miss "modulo virtio-gpu.ko* AUSENTE en $virtdir"
fi
for d in bochs vkms; do
    dd="/usr/lib/modules/$KV/kernel/drivers/gpu/drm/$d"
    if exists "$dd"; then ok "carpeta drm/$d presente"; else info "sin carpeta drm/$d"; fi
done

# ------------------------------------------------------------------ 2
sec "2. drivers Mesa (DRI) del guest"
DRI=/usr/lib/x86_64-linux-gnu/dri
info "--- $DRI"
listdir "$DRI" | sed 's/^/     /'
for f in virtio_gpu_dri.so swrast_dri.so kms_swrast_dri.so zink_dri.so; do
    if exists "$DRI/$f"; then ok "driver DRI $f"; else miss "driver DRI $f AUSENTE"; fi
done

# ------------------------------------------------------------------ 3
sec "3. bibliotecas EGL / GLES / GBM / DRM del guest"
for f in libEGL.so.1 libEGL_mesa.so.0 libGLESv2.so.2 libgbm.so.1 \
         libGLX_mesa.so.0 libglapi.so.0 libdrm.so.2 libwayland-server.so.0 libepoxy.so.0; do
    found=0
    for libdir in /usr/lib/x86_64-linux-gnu /lib/x86_64-linux-gnu /usr/lib; do
        exists "$libdir/$f" && found=1
    done
    if [ "$found" -eq 1 ]; then ok "$f"; else miss "$f AUSENTE"; fi
done

# ------------------------------------------------------------------ 4
sec "4. paquetes graficos declarados en la imagen (dpkg status offline)"
if debugfs -R "dump /var/lib/dpkg/status $TMPD/status" "$DEV" >/dev/null 2>&1 && [ -s "$TMPD/status" ]; then
    ok "dpkg status extraido a $TMPD/status ($(stat -c %s "$TMPD/status") B)"
    for p in libgl1-mesa-dri libegl-mesa0 libgbm1 libglx-mesa0 libegl1 libgles2 \
             mesa-utils kwin-common kwin-wayland breeze breeze-cursor-theme \
             libkdecorations3-6 qml6-module-org-kde-kcmutils; do
        if grep -q "^Package: $p$" "$TMPD/status"; then
            ver=$(awk -v p="$p" 'BEGIN{RS="";FS="\n"}
                 { if ($1 == "Package: " p) { for (i=1;i<=NF;i++) if ($i ~ /^Version: /) print substr($i,10) } }' \
                 "$TMPD/status" | head -n 1)
            ok "$p = ${ver:-?}"
        else
            miss "$p NO declarado en la imagen"
        fi
    done
else
    miss "no se pudo extraer /var/lib/dpkg/status"
fi

# ------------------------------------------------------------------ 5
sec "5. plugins y backend de KWin en el guest"
for d in /usr/lib/x86_64-linux-gnu/qt6/plugins/kwin \
         /usr/lib/x86_64-linux-gnu/qt6/plugins/kwin/backends \
         /usr/lib/x86_64-linux-gnu/qt6/plugins/kwin/effects \
         /usr/lib/x86_64-linux-gnu/qt6/plugins \
         /usr/share/glvnd/egl_vendor.d; do
    info "--- $d"
    listdir "$d" | head -n 30 | sed 's/^/     /'
done
for f in /usr/share/glvnd/egl_vendor.d/50_mesa.json; do
    if exists "$f"; then ok "$f presente (glvnd resuelve EGL de Mesa)"; else miss "$f AUSENTE"; fi
done
KB=/usr/lib/x86_64-linux-gnu/qt6/plugins/kwin/backends
for f in kwin_wayland_drm.so kwin_wayland_virtual.so; do
    if dirhas "$KB" "$f"; then
        ok "plugin $f presente en $KB"
    else
        info "plugin $f no listado en $KB"
    fi
done
if dirhas "/usr/lib/x86_64-linux-gnu/qt6/plugins" 'kwin'; then
    ok "hay al menos una entrada 'kwin' en los plugins de Qt6 (ver listado arriba)"
else
    miss "sin entradas 'kwin' en /usr/lib/x86_64-linux-gnu/qt6/plugins"
fi

# ------------------------------------------------------------------ 6
sec "6. binarios de la cadena de sesion"
for b in /usr/bin/kwin_wayland /usr/bin/orion-session /usr/bin/orion-shell \
         /usr/bin/orion-session-shell /usr/bin/orion-session-fallback; do
    if exists "$b"; then ok "$b"; else miss "$b AUSENTE"; fi
done

# ------------------------------------------------------------------ 7
sec "7. nodos DRM: no inspeccionables offline"
info "/dev/dri/card0 y /dev/dri/renderD128 son nodos de runtime: NO existen en la imagen."
info "Su verificacion es criterio de exito del proximo boot, no de esta sonda."
info "Evidencia previa (informe 11.2): card0 presente y abrible con bochs-drm;"
info "renderD128 ausente segun KWin ('No render nodes have been found')."

# ------------------------------------------------------------------ 8
sec "8. conclusion Fase B"
gk=0; gd=0; ge=0; gg=0; gv=0
dirhas "/usr/lib/modules/$KV/kernel/drivers/gpu/drm/virtio" 'virtio.gpu\.ko' && gk=1
exists "$DRI/virtio_gpu_dri.so" && gd=1
exists "/usr/lib/x86_64-linux-gnu/libEGL.so.1" && ge=1
exists "/usr/lib/x86_64-linux-gnu/libgbm.so.1" && gg=1
exists "/usr/lib/x86_64-linux-gnu/dri/zink_dri.so" && gv=1
echo "GUEST_KERNEL_VIRTIO_GPU=$gk   (1=modulo DRM virtio_gpu presente)"
echo "GUEST_DRI_VIRTIO_GPU=$gd      (1=driver VirGL de Mesa presente)"
echo "GUEST_DRI_ZINK=$gv            (1=zink/Vulkan presente)"
echo "GUEST_LIBEGL=$ge              (1=libEGL presente)"
echo "GUEST_LIBGBM=$gg              (1=libgbm presente)"
if [ "$gk" -eq 1 ] && [ "$gd" -eq 1 ] && [ "$ge" -eq 1 ] && [ "$gg" -eq 1 ]; then
    echo "GUEST_VIRGL=READY (kernel + dri virgl + egl + gbm; renderD128 a confirmar en boot)"
elif [ "$gk" -eq 1 ] && [ "$ge" -eq 1 ] && [ "$gg" -eq 1 ]; then
    echo "GUEST_VIRGL=PARTIAL (falta virtio_gpu_dri.so: GL caeria a swrast/zink)"
else
    echo "GUEST_VIRGL=NO (faltan piezas base)"
fi
echo "MODO_INSPECCION=$MODE"
echo "EVIDENCIA=$OUTFILE"
echo "FIN_FASE_B"
rm -rf "$TMPD"
exit 0
