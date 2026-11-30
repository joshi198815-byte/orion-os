#!/usr/bin/env bash
# ORION OS — construye el rootfs base (Etapa 2.3).
# Entrada:  platform/system-base/config/packages-{base,optional,diagnostics}.txt
# Salida:   build/work/rootfs  (árbol de sistema de archivos completo)
# Idempotente: borra el rootfs previo antes de reconstruir.
#
# Variables: ORION_WITH_OPTIONAL=1, ORION_WITH_DIAGNOSTICS=1
set -euo pipefail
. "$(dirname "$0")/lib/common.sh"

require_root "$@"
require_cmd mmdebstrap dpkg-divert sed rsync

CONFIG_DIR="${ORION_ROOT_DIR}/platform/system-base/config"

pkg_list() { # pkg_list <archivo>  → líneas válidas, una por línea
  local f=$1
  [ -f "$f" ] || die "no existe el manifiesto $f"
  sed -e 's/#.*//' -e 's/[[:space:]]//g' "$f" | grep -v '^$' || true
}

step "ORION OS ${ORION_VERSION} — rootfs base (${ORION_SUITE}/${ORION_ARCH})"
log "mirror:   ${ORION_MIRROR}"
log "rootfs:   ${ORION_ROOTFS}"

mkdir -p "$ORION_WORK" "$ORION_OUT"
if [ -e "$ORION_ROOTFS" ]; then
  log "limpiando rootfs previo"
  # Un build interrumpido puede dejar /proc, /sys y /dev/* montados dentro del
  # rootfs: sin desmontarlos, rm -rf --one-file-system los salta y el árbol
  # queda corrupto para el siguiente intento.
  for _ in 1 2 3; do
    if umount -R "$ORION_ROOTFS" 2>/dev/null; then break; fi
    sleep 1
  done
  rm -rf --one-file-system "$ORION_ROOTFS"
fi

# --- lista de paquetes ------------------------------------------------------
pkgs=()
while IFS= read -r p; do pkgs+=("$p"); done < <(pkg_list "${CONFIG_DIR}/packages-base.txt")

if [ "${ORION_WITH_DIAGNOSTICS:-0}" = "1" ]; then
  while IFS= read -r p; do pkgs+=("$p"); done < <(pkg_list "${CONFIG_DIR}/packages-diagnostics.txt")
fi
if [ "${ORION_WITH_OPTIONAL:-0}" = "1" ]; then
  while IFS= read -r p; do pkgs+=("$p"); done < <(pkg_list "${CONFIG_DIR}/packages-optional.txt")
fi
# Fase 4: capa grafica (Wayland, Qt 6, KWin, XWayland). Opcional por diseno:
# sin ORION_WITH_GRAPHICAL=1 el rootfs es identico al de la Fase 2/3 y el
# sistema arranca en consola. Los assets de marca y el shell se instalan
# despues con tools/graphical/install-graphical.sh (ver BUILD-PIPELINE.md).
if [ "${ORION_WITH_GRAPHICAL:-0}" = "1" ]; then
  while IFS= read -r p; do pkgs+=("$p"); done < <(pkg_list "${CONFIG_DIR}/packages-graphical.txt")
  log "capa grafica solicitada (Etapa 4)"
fi

include="${pkgs[0]}"
for p in "${pkgs[@]:1}"; do include="${include},${p}"; done
log "paquetes solicitados: ${#pkgs[@]}"

# --- debootstrap ------------------------------------------------------------
step "mmdebstrap (variant=minbase)"
mmdebstrap \
  --mode=root \
  --variant=minbase \
  --arch="${ORION_ARCH}" \
  --components="${ORION_COMPONENTS}" \
  --include="${include}" \
  --aptopt='APT::Install-Recommends "false"' \
  --aptopt='APT::Install-Suggests "false"' \
  "${ORION_SUITE}" "${ORION_ROOTFS}" "${ORION_MIRROR}"
# Nota: NO se pasa --hook-dir=merged-usr. En resolute (>=24.04) el esquema
# /usr-merged ya es el default y el paquete usr-is-merged viene en la base:
# pasar el hook hace que essential00.sh intente reinstalarlo y falle.

# --- identidad del sistema --------------------------------------------------
step "personalización (os-release, hostname, fstab, systemd)"
osrel_src="${CONFIG_DIR}/os-release.in/orion-os-release"
[ -f "$osrel_src" ] || die "falta ${osrel_src}"
sed -e "s/0\.1\.0-dev/${ORION_VERSION}-dev/g" \
    -e "s/\"0\.1\.0\"/\"${ORION_VERSION}\"/" \
    "$osrel_src" > "${ORION_ROOTFS}/usr/lib/os-release"
# En resolute /etc/os-release es un symlink a ../usr/lib/os-release, así que el
# contenido ya quedó aplicado; solo se materializa el archivo si no es un enlace.
if [ -L "${ORION_ROOTFS}/etc/os-release" ]; then
  rm -f "${ORION_ROOTFS}/etc/os-release"
  ln -s ../usr/lib/os-release "${ORION_ROOTFS}/etc/os-release"
elif [ -f "${ORION_ROOTFS}/etc/os-release" ] &&
     ! cmp -s "${ORION_ROOTFS}/usr/lib/os-release" "${ORION_ROOTFS}/etc/os-release"; then
  cp "${ORION_ROOTFS}/usr/lib/os-release" "${ORION_ROOTFS}/etc/os-release"
fi
grep -q "^PRETTY_NAME=" "${ORION_ROOTFS}/usr/lib/os-release" || die "os-release sin PRETTY_NAME"

echo "${ORION_HOSTNAME}" > "${ORION_ROOTFS}/etc/hostname"
cat > "${ORION_ROOTFS}/etc/hosts" <<EOF
127.0.0.1   localhost
127.0.1.1   ${ORION_HOSTNAME}
::1         localhost ip6-localhost ip6-loopback
EOF

cat > "${ORION_ROOTFS}/etc/fstab" <<EOF
# ORION OS — montajes por etiqueta (independientes del orden de discos)
LABEL=${ORION_LABEL_ROOT}   /           ext4  errors=remount-ro  0 1
LABEL=${ORION_LABEL_ESP}    /boot/efi   vfat  umask=0077         0 2
tmpfs                       /tmp        tmpfs defaults,nosuid,nodev 0 0
EOF

cat > "${ORION_ROOTFS}/etc/apt/sources.list" <<EOF
deb ${ORION_MIRROR} ${ORION_SUITE} main universe
deb ${ORION_MIRROR} ${ORION_SUITE}-updates main universe
deb ${ORION_MIRROR} ${ORION_SUITE}-security main universe
EOF
rm -rf "${ORION_ROOTFS}/etc/apt/sources.list.d"/*.sources 2>/dev/null || true

# machine-id vacío: se genera en el primer arranque
: > "${ORION_ROOTFS}/etc/machine-id"

# servicios mínimos
enable_unit() {
  local unit=$1 want="${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants"
  local src="${ORION_ROOTFS}/usr/lib/systemd/system/${unit}"
  # Las unidades plantilla (getty@tty1.service) no existen como archivo: se
  # enlaza el template getty@.service al nombre instanciado.
  case "$unit" in
    *@*.service)
      local tmpl="${unit%%@*}@.service"
      [ -f "${ORION_ROOTFS}/usr/lib/systemd/system/${tmpl}" ] || { log "aviso: unidad ausente ${tmpl}"; return 0; }
      src="${ORION_ROOTFS}/usr/lib/systemd/system/${tmpl}" ;;
    *)
      [ -f "$src" ] || { log "aviso: unidad ausente ${unit}"; return 0; } ;;
  esac
  mkdir -p "$want"
  ln -sf "$src" "${want}/${unit}"
}
enable_unit NetworkManager.service
enable_unit systemd-timesyncd.service
enable_unit getty@tty1.service
# getty@tty1 vía getty.target (camino que usa systemd en el arranque real)
getty_target="${ORION_ROOTFS}/etc/systemd/system/getty.target.wants"
if [ -f "${ORION_ROOTFS}/usr/lib/systemd/system/getty@tty1.service" ] ||
   [ -f "${ORION_ROOTFS}/usr/lib/systemd/system/getty@.service" ]; then
  mkdir -p "$getty_target"
  ln -sf /usr/lib/systemd/system/getty@tty1.service "${getty_target}/getty@tty1.service"
else
  log "aviso: getty@.service ausente en el rootfs"
fi
# Sin autologin: la validación de arranque exige ver el prompt de login real.
rm -rf "${ORION_ROOTFS}/etc/systemd/system/getty@tty1.service.d"

# usuario de consola para pruebas de arranque (credenciales dev, documentadas)
if ! grep -q "^${ORION_USER}:" "${ORION_ROOTFS}/etc/passwd"; then
    # video/render/input/audio: sin ellos el usuario no puede abrir /dev/dri/card0
    # (root:video) y KWin Wayland aborta con "No suitable DRM devices have been
    # found" (ver .jarvis/scripts/lab-seat-probe.sh).
    in_chroot "$ORION_ROOTFS" useradd --create-home --shell /bin/bash \
        --groups sudo,adm,video,render,input,audio "${ORION_USER}" || true
fi
echo "root:root"     | in_chroot "$ORION_ROOTFS" chpasswd
# Imagen incremental o usuario preexistente: se completan los grupos.
in_chroot "$ORION_ROOTFS" usermod -aG video,render,input,audio "${ORION_USER}" || true

echo "${ORION_USER}:${ORION_USER}" | in_chroot "$ORION_ROOTFS" chpasswd

# --- aceleración gráfica ----------------------------------------------------
# kwin_wayland aborta con "No suitable DRM devices have been found" cuando
# virtio-gpu no está cargado (/dev/dri/card0 inexistente), y sin DRM no hay
# sesión Wayland posible. Se declara la carga explícita y se incluye en el
# initramfs para que el nodo exista antes de abrir la sesión gráfica.
step "carga temprana de modulos DRM"
mkdir -p "${ORION_ROOTFS}/etc/modules-load.d" "${ORION_ROOTFS}/etc/initramfs-tools"
cat > "${ORION_ROOTFS}/etc/modules-load.d/orion-gpu.conf" <<'EOF'
# ORION OS — DRM requerido por la sesión Wayland/KWin (VM: virtio-gpu)
virtio_gpu
drm
EOF
touch "${ORION_ROOTFS}/etc/initramfs-tools/modules"
for mod in virtio_gpu drm; do
  grep -qx "$mod" "${ORION_ROOTFS}/etc/initramfs-tools/modules" 2>/dev/null ||
    echo "$mod" >> "${ORION_ROOTFS}/etc/initramfs-tools/modules"
done
in_chroot "$ORION_ROOTFS" update-initramfs -u >/dev/null 2>&1 ||
  log "aviso: initramfs no regenerado en chroot (se regenera en el primer arranque)"

# --- manifiesto -------------------------------------------------------------
step "manifiesto de paquetes"
manifest="${ORION_OUT}/${ORION_IMAGE_BASENAME}.rootfs.manifest"
mkdir -p "$ORION_OUT"
in_chroot "$ORION_ROOTFS" dpkg-query -W -f='${Package} ${Version} ${Architecture}\n' \
  | LC_ALL=C sort > "${manifest}.packages"
write_manifest "$manifest" \
  "rootfs_manifest=$(basename "${manifest}.packages")" \
  "package_count=$(wc -l < "${manifest}.packages" | tr -d ' ')" \
  "du_bytes=$(du -sb "$ORION_ROOTFS" | cut -f1)" \
  "osrelease=$(grep -E '^(PRETTY_NAME|VERSION_ID)=' "${ORION_ROOTFS}/etc/os-release" | tr '\n' ' ')"
log "rootfs listo: $(du -sh "$ORION_ROOTFS" | cut -f1), ${manifest}.packages"
