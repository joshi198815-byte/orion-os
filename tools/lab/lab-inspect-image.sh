#!/usr/bin/env bash
# Inspección READ-ONLY del rootfs de una imagen de laboratorio ORION OS.
# Monta la partición ORIONROOT en modo lectura y reporta los artefactos que
# importan al arranque gráfico (shell QML, qmldir, libs GL, modos de sesión).
#
# Uso:  sudo tools/lab/lab-inspect-image.sh [imagen]
# Sale 0 si pudo inspeccionar todo; 1 si algo falta.
set -uo pipefail

IMG="${1:-/var/tmp/orion-lab/runtime/orion-os-test.img}"
MNT_DIR=/var/tmp/orion-lab/inspect-new
FAIL=0

[ "$(id -u)" -eq 0 ] || { echo "FAIL  ROOT  requiere sudo"; exit 1; }
[ -f "$IMG" ] || { echo "FAIL  IMAGEN  no existe: $IMG"; exit 1; }

LOOP=$(losetup -fP --show "$IMG") || { echo "FAIL  LOOP  no se pudo asociar"; exit 1; }
echo "IMG=$IMG"
echo "LOOP=$LOOP"
PART="${LOOP}p2"
[ -b "$PART" ] || PART="${LOOP}p1"
echo "PART=$PART"

mkdir -p "$MNT_DIR"
cleanup() { umount "$MNT_DIR" 2>/dev/null; losetup -d "$LOOP" 2>/dev/null; }
trap cleanup EXIT

mount -o ro "$PART" "$MNT_DIR" || { echo "FAIL  MOUNT  no se pudo montar $PART"; exit 1; }
echo "ROOTFS=montado ro en $MNT_DIR"

echo
echo "== 1. binario del shell =="
if [ -x "$MNT_DIR/usr/bin/orion-shell" ]; then
    ls -la "$MNT_DIR/usr/bin/orion-shell"
    echo "mtime=$(date -u -r "$MNT_DIR/usr/bin/orion-shell" +%Y-%m-%dT%H:%M:%SZ)"
    echo "PASS  SHELL_BIN  presente"
else
    echo "FAIL  SHELL_BIN  ausente /usr/bin/orion-shell"
    FAIL=1
fi

echo
echo "== 2. qmldir y prefijo de recursos =="
QMLDIR=$(find "$MNT_DIR" -path '*Orion/Shell/qmldir' -print -quit 2>/dev/null)
if [ -n "$QMLDIR" ]; then
    echo "QMLDIR=$QMLDIR"
    sed -n '1,25p' "$QMLDIR"
    if grep -q '^prefer' "$QMLDIR"; then
        PREFER=$(grep '^prefer' "$QMLDIR")
        echo "PREFER=$PREFER"
        case "$PREFER" in
            *:/qt/qml/*) echo "PASS  QML_PREFIX  apunta a :/qt/qml (resoluble por QQmlEngine)" ;;
            *)           echo "FAIL  QML_PREFIX  no apunta a :/qt/qml -> loadFromModule no resolvera"; FAIL=1 ;;
        esac
    else
        echo "WARN  QML_PREFIX  qmldir sin linea prefer"
    fi
else
    echo "WARN  QMLDIR  sin qmldir en disco (modulo embebido en el binario)"
fi

echo
echo "== 3. modulos QML instalados =="
QMLROOT="$MNT_DIR/usr/lib/x86_64-linux-gnu/qt6/qml"
if [ -d "$QMLROOT" ]; then
    ls "$QMLROOT" | head -30
    echo "PASS  QML_TREE  $QMLROOT existe"
else
    echo "WARN  QML_TREE  $QMLROOT no existe"
fi

echo
echo "== 4. dependencias graficas del guest =="
LIBDIR="$MNT_DIR/usr/lib/x86_64-linux-gnu"
for lib in libGLESv2.so.2 libEGL.so.1 libgbm.so.1 libepoxy.so.0; do
    if [ -e "$LIBDIR/$lib" ]; then
        echo "PASS  LIB_$lib"
    else
        echo "FAIL  LIB_$lib  ausente"
        FAIL=1
    fi
done

# libvirglrenderer corre en el HOST: el guest solo habla virtio-gpu.
# Lo que el guest necesita es el driver DRI del dispositivo virtio-gpu.
VIRGL_LIB="$LIBDIR/libvirglrenderer.so.1"
if [ -e "$VIRGL_LIB" ]; then
    echo "PASS  LIB_libvirglrenderer.so.1 (extra, no requerida en guest)"
else
    echo "INFO  LIB_libvirglrenderer.so.1 ausente (correcto: vive en el host)"
fi
GPU_DRI=$(find "$LIBDIR/dri" -maxdepth 1 -name 'virtio_gpu_dri.so' -print -quit 2>/dev/null)
if [ -n "$GPU_DRI" ]; then
    echo "PASS  DRI_virtio_gpu  $GPU_DRI"
else
    echo "FAIL  DRI_virtio_gpu  ausente: el guest no podra hacer 3D sobre virtio-gpu"
    FAIL=1
fi

echo
echo "== 5. unidades y modo por defecto =="
grep -h '^WantedBy' "$MNT_DIR"/usr/lib/systemd/system/orion-graphical.target 2>/dev/null || true
ls "$MNT_DIR"/etc/systemd/system/*.target.wants 2>/dev/null | head
DEFAULT=$(readlink "$MNT_DIR/etc/systemd/system/default.target" 2>/dev/null || true)
echo "DEFAULT_TARGET=${DEFAULT:-<no es symlink>}"

echo
echo "== 6. archivos de sesion =="
for f in /usr/bin/orion-session /usr/bin/orion-session-shell \
         /usr/lib/systemd/system/orion-session@.service; do
    if [ -e "$MNT_DIR$f" ]; then echo "PASS  FILE_$f"; else echo "WARN  FILE_$f"; fi
done

echo
if [ "$FAIL" -eq 0 ]; then echo "INSPECT=PASS"; else echo "INSPECT=FAIL"; fi
exit "$FAIL"
