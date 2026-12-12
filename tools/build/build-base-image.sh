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
require_cmd mmdebstrap dpkg-divert sed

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
log "script: $(readlink -f "$0")"
# apt del chroot: by-hash evita el desfase Release↔Packages mientras el espejo
# republica índices, y el orden de compresión fija gz primero porque los
# índices planos ya no se publican (404). El rootfs debe vivir en un filesystem
# POSIX real: en drvfs/9p apt falla con fchmod (1: Operation not permitted) al
# escribir var/lib/apt/lists/partial y termina pidiendo el índice plano.
mmdebstrap \
  --mode=root \
  --variant=minbase \
  --arch="${ORION_ARCH}" \
  --components="${ORION_COMPONENTS}" \
  --include="${include}" \
  --aptopt='Acquire::By-Hash "yes";' \
  --aptopt='Acquire::Retries "3";' \
  --aptopt='Acquire::CompressionTypes::Order { "gz"; "xz"; };' \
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

# --- unidades de sesion ORION ----------------------------------------------
# `orion-graphical.target` + `orion-session@.service` son lo que arranca la
# sesion grafica y, con ella, el control rápido. El rootfs se reconstruye desde
# cero, así que las unidades se instalan acá; si faltan, el arranque con
# `systemd.unit=orion-graphical.target` cae a rescue ("Unit ... not found").
step "unidades de sesion"
install -d -m 0755 "${ORION_ROOTFS}/usr/lib/systemd/system" \
    "${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants" \
    "${ORION_ROOTFS}/usr/share/wayland-sessions"
for u in "${ORION_ROOT_DIR}/desktop/session/units/"*; do
  [ -f "$u" ] || continue
  install -m 0644 "$u" "${ORION_ROOTFS}/usr/lib/systemd/system/$(basename "$u")"
done
for w in "${ORION_ROOT_DIR}/desktop/session/wayland-sessions/"*; do
  [ -f "$w" ] || continue
  install -m 0644 "$w" "${ORION_ROOTFS}/usr/share/wayland-sessions/$(basename "$w")"
done
# Habilitacion determinista (en chroot no corre systemd): el symlink que crearia
# `systemctl enable orion-session@orion.service`.
ln -sfn /usr/lib/systemd/system/orion-session@.service \
    "${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants/orion-session@orion.service"
log "unidades de sesion: $(ls -1 "${ORION_ROOTFS}/usr/lib/systemd/system/" | grep -c '^orion-' || true) orion-* + wants de sesion"

# --- lanzadores de sesion ----------------------------------------------------
# `orion-session@.service` ejecuta /usr/bin/orion-session, que a su vez lanza
# orion-session-shell y, si todo falla, orion-session-fallback. Los tres viven
# en desktop/session/ y hasta ahora solo llegaban a la imagen por un stage manual
# del laboratorio: un build limpio dejaba la unidad sin binario.
step "lanzadores de sesion"
for s in orion-session orion-session-shell orion-session-fallback; do
  if [ -f "${ORION_ROOT_DIR}/desktop/session/$s" ]; then
    install -m 0755 "${ORION_ROOT_DIR}/desktop/session/$s" "${ORION_ROOTFS}/usr/bin/$s"
  else
    log "aviso: falta desktop/session/$s (la sesion no podra arrancar)"
  fi
done
# Regresion T2 (2026-12-09): con `set -u`, leer ORION_PIPEWIRE_PID sin default
# abortaba la sesion en el mensaje de audio, ANTES de KWin: el guest se quedaba
# en consola de texto para siempre. El build falla si el patron vuelve.
if grep -q 'ORION_PIPEWIRE_PID wireplumber' "${ORION_ROOTFS}/usr/bin/orion-session" 2>/dev/null; then
  log "ERROR: orion-session lee ORION_PIPEWIRE_PID sin default (bug T2)"
  exit 1
fi
log "lanzadores de sesion: $(ls -1 "${ORION_ROOTFS}/usr/bin/" 2>/dev/null | grep -c '^orion-session' || true) instalados"

# --- guard de display-manager (ADR-0007) -------------------------------------
# v0.1 arranca por orion-graphical.target, sin display-manager. Si un cambio de
# manifiesto mete un DM, la sesion deja de arrancar por la ruta medida en T2 y
# la verificacion in-guest pasa a medir otra cosa. El symlink es el contrato de
# systemd: si esta, el build falla. Un binario de DM sin symlink solo avisa.
step "guard de display-manager (ADR-0007)"
if [ -e "${ORION_ROOTFS}/etc/systemd/system/display-manager.service" ]; then
  log "ERROR: display-manager.service presente en el rootfs (ADR-0007 exige arranque por orion-graphical.target)"
  exit 1
fi
DM_BINS=""
for b in /usr/sbin/sddm /usr/sbin/gdm3 /usr/bin/greetd /usr/sbin/lightdm; do
  [ -e "${ORION_ROOTFS}${b}" ] && DM_BINS="$DM_BINS $b"
done
if [ -n "$DM_BINS" ]; then
  log "aviso: binarios de display-manager en el rootfs (sin symlink de systemd):$DM_BINS"
  log "DM_ABSENT=NO"
else
  log "DM_ABSENT=SI (sin display-manager ni binarios de DM; arranque por orion-graphical.target)"
fi
# Regresion T2 (2026-12-09): la imagen traia orion-session pero NO el wrapper
# del shell ni el fallback; la sesion moria con `orion-session-shell: command
# not found` (127) y el guest quedaba en consola de texto. El build falla si
# falta cualquiera de los lanzadores que la sesion invoca.
for _s in orion-session orion-session-shell orion-session-fallback; do
  if [ ! -x "${ORION_ROOTFS}/usr/bin/${_s}" ]; then
    log "ERROR: falta /usr/bin/${_s} en la imagen (bug T2: sesion sin shell)"
    exit 1
  fi
done

# --- servicio orion-hardware (T7) -------------------------------------------
# Unico proceso que lee/escribe bateria, brillo y sensores. El shell deja de
# tocar sysfs de forma directa: consulta org.orion.Hardware1 en el bus de
# sistema (desktop/shell/orion-shell/src/systemstatus.cpp).
#
# El binario se compila en el HOST (no en el chroot: ahi no hay cmake ni Qt6 y
# el build cruzado seria otra variable). Si falta cmake o Qt6 se instala igual
# la unidad + la politica D-Bus y se avisa: el servicio queda sin binario y el
# shell cae al fallback sysfs documentado, sin inventar datos.
step "servicio orion-hardware (T7)"
ORION_HW_SRC="${ORION_ROOT_DIR}/services/hardware/orion-hardware"
ORION_HW_BUILD="${ORION_ROOT_DIR}/out/orion-hardware-build"
if command -v cmake >/dev/null 2>&1; then
  rm -rf "$ORION_HW_BUILD"
  if cmake -S "$ORION_HW_SRC" -B "$ORION_HW_BUILD" -DCMAKE_BUILD_TYPE=Release \
        >/dev/null 2>&1 && cmake --build "$ORION_HW_BUILD" -j"$(nproc)" >/dev/null 2>&1; then
    install -d -m 0755 "${ORION_ROOTFS}/usr/bin"
    install -m 0755 "$ORION_HW_BUILD/orion-hardware" "${ORION_ROOTFS}/usr/bin/orion-hardware"
    log "orion-hardware: binario instalado en el rootfs"
  else
    log "aviso: orion-hardware no compilo; el shell usara el fallback sysfs"
  fi
else
  log "aviso: cmake ausente en el host; orion-hardware no se compila (fallback sysfs)"
fi
install -m 0644 "${ORION_HW_SRC}/data/orion-hardware.service" \
  "${ORION_ROOTFS}/usr/lib/systemd/system/orion-hardware.service"
install -d -m 0755 "${ORION_ROOTFS}/usr/share/dbus-1/system.d"
install -m 0644 "${ORION_HW_SRC}/data/org.orion.Hardware1.conf" \
  "${ORION_ROOTFS}/usr/share/dbus-1/system.d/org.orion.Hardware1.conf"
# Habilitacion determinista (en chroot no corre systemd): equivale a
# `systemctl enable orion-hardware.service`.
ln -sfn /usr/lib/systemd/system/orion-hardware.service \
  "${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants/orion-hardware.service"
log "orion-hardware: unidad + politica D-Bus + wants de multi-user.target"

# --- audio de sesion (T4) ----------------------------------------------------
# El control rápido (SystemStatus::probeAudio) ejecuta `wpctl get-volume` /
# `pactl get-sink-volume`, que hablan con el *user manager* del usuario por
# /run/user/<uid>. Sin `loginctl enable-linger`, /run/user/1000 no existe hasta
# que hay un login interactivo y, cuando la unidad de sesion arranca, PipeWire
# falla con "Failed to connect to session bus: ... /run/user/1000/bus" y
# `pactl` con "Failed to create secure directory (/run/user/1000/pulse)"
# (docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt §0c/§5).
# El symlink es exactamente el que crea `systemctl enable --now` para el linger
# (en chroot no corre systemd, se escribe el fichero igual que hace la tool).
step "audio de sesion (linger + unidades de usuario)"
install -d -m 0755 "${ORION_ROOTFS}/var/lib/systemd/linger"
: > "${ORION_ROOTFS}/var/lib/systemd/linger/${ORION_USER}"
# Unidades de usuario de PipeWire: `pipewire.socket`/`pipewire-pulse.socket`
# escuchan siempre; wireplumber solo se levanta cuando hay servidor. Se habilitan
# en el user manager del usuario (wants de default.target del usuario).
ORION_USER_WANTS="${ORION_ROOTFS}/etc/systemd/user/default.target.wants"
install -d -m 0755 "$ORION_USER_WANTS"
for u in pipewire.socket pipewire-pulse.socket wireplumber.service; do
  if [ -f "${ORION_ROOTFS}/usr/lib/systemd/user/${u}" ]; then
    ln -sf "/usr/lib/systemd/user/${u}" "${ORION_USER_WANTS}/${u}"
  else
    log "aviso: unidad de usuario ausente ${u} (audio de sesion sin ese servicio)"
  fi
done
log "audio de sesion: linger=${ORION_USER} user-wants=$(ls -1 "$ORION_USER_WANTS" 2>/dev/null | tr '\n' ' ')"

# --- brillo (T4) -------------------------------------------------------------
# `SystemStatus::setBrightness` ejecuta `brightnessctl set <n>%`, que escribe en
# /sys/class/backlight/<dev>/brightness. Ese nodo nace root:root 0644, así que
# como usuario de sesión falla con "Permission denied" (evidencia T4, §6). La
# regla udev le da el grupo `video` (el usuario `orion` ya está en él) y modo
# 0664: el control queda escribible sin setuid ni privilegios extra.
# En QEMU no hay dispositivo ACPI de backlight, así que la regla queda instalada
# pero sin nodo que la dispare: el brillo sigue sin poder medirse in-guest.
step "brillo (regla udev de backlight)"
ORION_UDEV_RULES="${ORION_ROOTFS}/etc/udev/rules.d"
install -d -m 0755 "$ORION_UDEV_RULES"
install -m 0644 "${ORION_ROOT_DIR}/platform/system-base/config/90-orion-backlight.rules" \
    "${ORION_UDEV_RULES}/90-orion-backlight.rules"
log "brillo: 90-orion-backlight.rules instalada ($(wc -l < "${ORION_UDEV_RULES}/90-orion-backlight.rules") lineas)"

# --- configuracion del sistema (T5) ------------------------------------------
# `SettingsPanel` llama a timedated/hostnamed por D-Bus; sin agente de
# autenticacion en la sesion ORION la politica de serie (`auth_admin`) aborta con
# "Interactive authentication required". La regla concede a las sesiones locales
# activas del grupo administrador (`sudo` en la imagen; `wheel` por portabilidad):
# mismo criterio que la regla udev de brillo del bloque anterior.
step "polkit (regla de configuracion del sistema)"
ORION_POLKIT_RULES="${ORION_ROOTFS}/etc/polkit-1/rules.d"
if [ -d "${ORION_ROOTFS}/usr/share/polkit-1" ] || [ -d "${ORION_ROOTFS}/etc/polkit-1" ]; then
  install -d -m 0755 "$ORION_POLKIT_RULES"
  install -m 0644 "${ORION_ROOT_DIR}/platform/system-base/config/polkit/50-orion-settings.rules" \
      "${ORION_POLKIT_RULES}/50-orion-settings.rules"
  log "polkit: 50-orion-settings.rules instalada ($(wc -l < "${ORION_POLKIT_RULES}/50-orion-settings.rules") lineas)"
else
  log "aviso: polkit ausente en el rootfs; sin regla de timedated/hostnamed (Settings usara la politica de serie)"
fi

# --- PAM de la sesion grafica (P7) -------------------------------------------
# `orion-session@.service` usa `PAMName=orion-session`; si el archivo no existe
# en el rootfs, systemd no abre la sesion PAM y la unidad falla antes del exec
# (el guest queda en `orion login:` y toda evidencia in-guest da NO_SESSION).
# El build no lo genera: se declara en el repo y se instala aca.
step "pam (sesion grafica orion-session)"
if [ -d "${ORION_ROOTFS}/etc/pam.d" ]; then
  install -m 0644 "${ORION_ROOT_DIR}/platform/system-base/config/pam.d/orion-session" \
      "${ORION_ROOTFS}/etc/pam.d/orion-session"
  log "pam: /etc/pam.d/orion-session instalado ($(wc -l < "${ORION_ROOTFS}/etc/pam.d/orion-session") lineas)"
else
  log "aviso: sin /etc/pam.d en el rootfs; orion-session@ no podra abrir sesion PAM"
fi

# --- seguridad: firewall, sysctl, sshd (T12) ---------------------------------
# T12 audita el guest con `tools/lab/guest-t12-security-baseline.sh`. Para que la
# auditoria tenga algo que verificar, la configuracion DECLARADA del repo
# (platform/system-base/config/security/) tiene que llegar al rootfs:
#   nftables-<perfil>.nft -> /etc/nftables/orion.nft  (+ nftables.service)
#   99-orion-hardening.conf -> /etc/sysctl.d/  (lo aplica systemd-sysctl al inicio)
#   sshd-orion.conf -> /etc/ssh/sshd_config.d/10-orion.conf (solo con sshd)
step "seguridad (nftables, sysctl, sshd)"
ORION_SEC_DIR="${ORION_ROOT_DIR}/platform/system-base/config/security"
ORION_PROFILE_SAFE="${ORION_PROFILE:-desktop}"
case "$ORION_PROFILE_SAFE" in desktop|server) : ;; *) ORION_PROFILE_SAFE=desktop ;; esac
if [ -f "${ORION_SEC_DIR}/nftables-${ORION_PROFILE_SAFE}.nft" ] &&
   [ -x "${ORION_ROOTFS}/usr/sbin/nft" ]; then
  install -d -m 0755 "${ORION_ROOTFS}/etc/nftables"
  install -m 0644 "${ORION_SEC_DIR}/nftables-${ORION_PROFILE_SAFE}.nft" \
      "${ORION_ROOTFS}/etc/nftables/orion.nft"
  install -m 0644 "${ORION_SEC_DIR}/nftables.service" \
      "${ORION_ROOTFS}/etc/systemd/system/nftables.service"
  install -d -m 0755 "${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants"
  ln -sf ../nftables.service \
      "${ORION_ROOTFS}/etc/systemd/system/multi-user.target.wants/nftables.service"
  log "seguridad: nftables-${ORION_PROFILE_SAFE}.nft -> /etc/nftables/orion.nft (unit habilitada)"
else
  log "aviso: sin nft en el rootfs o sin perfil valido; no se instala la politica de firewall"
fi
if [ -d "${ORION_ROOTFS}/usr/lib/sysctl.d" ] || [ -d "${ORION_ROOTFS}/etc/sysctl.d" ]; then
  install -d -m 0755 "${ORION_ROOTFS}/etc/sysctl.d"
  install -m 0644 "${ORION_SEC_DIR}/99-orion-hardening.conf" \
      "${ORION_ROOTFS}/etc/sysctl.d/99-orion-hardening.conf"
  log "seguridad: 99-orion-hardening.conf instalado en /etc/sysctl.d"
fi
if [ -x "${ORION_ROOTFS}/usr/sbin/sshd" ]; then
  install -d -m 0755 "${ORION_ROOTFS}/etc/ssh/sshd_config.d"
  install -m 0644 "${ORION_SEC_DIR}/sshd-orion.conf" \
      "${ORION_ROOTFS}/etc/ssh/sshd_config.d/10-orion.conf"
  log "seguridad: sshd presente; 10-orion.conf instalado (servicio sigue sin habilitar)"
else
  log "seguridad: sshd ausente del rootfs (perfil sin --enable-ssh); sin config de sshd"
fi

# --- tipografia por defecto (T6) ---------------------------------------------
# `fonts-inter` entra por el manifiesto de paquetes graficos
# (platform/system-base/config/packages-graphical.txt) y se instala con
# apt-get, no se vendoriza: la distro ya lo publica como package name y la
# familia resultante es "Inter" (ver platform/.../fontconfig/60-orion-inter.conf).
# La regla fontconfig es lo que hace que Inter sea el default del sistema y no
# solo un nombre que Theme.qml pide y fontconfig no conoce.
step "tipografia (Inter como familia por defecto)"
ORION_FONTCONF_D="${ORION_ROOTFS}/etc/fonts/conf.d"
if [ -d "${ORION_ROOTFS}/usr/share/fonts" ]; then
  install -d -m 0755 "$ORION_FONTCONF_D"
  install -m 0644 "${ORION_ROOT_DIR}/platform/system-base/config/fontconfig/60-orion-inter.conf" \
      "${ORION_FONTCONF_D}/60-orion-inter.conf"
  if [ -d "${ORION_ROOTFS}/usr/share/fonts/opentype/inter" ]; then
    log "tipografia: 60-orion-inter.conf instalada; fonts-inter presente ($(find "${ORION_ROOTFS}/usr/share/fonts/opentype/inter" -name '*.otf' | wc -l) otf)"
  else
    log "tipografia: 60-orion-inter.conf instalada, pero fonts-inter NO esta en el rootfs (la regla cae a Noto Sans)"
  fi
else
  log "aviso: rootfs sin /usr/share/fonts; no se instala la regla de tipografia"
fi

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
