#!/usr/bin/env bash
# ORION OS — copia e identidad del sistema instalado (Fase 3).
# Incluido por installer/orion-install.sh. No se invoca solo.

# copy_payload <rootfs> — copia el sistema base al destino.
#
# El payload puede estar siendo publicado (build-base-image.sh escribiendo el
# rootfs) mientras corre el instalador. Eso hace que rsync devuelva 24 ("some
# files vanished before they could be transferred") o 23 ("partial transfer
# due to error") sobre archivos que cambian de tamaño a mitad de copia. No es
# un fallo del instalador: se reintenta hasta converger. Sólo se aborta si el
# error persiste tras los intentos o si el código no es reintentable.
copy_payload() {
  local payload=$1
  local max_attempts=${ORION_PAYLOAD_ATTEMPTS:-3}
  local attempt=1 rc=0
  step "copiando el sistema base desde ${payload}"
  [ -d "$payload" ] || die "payload inexistente: ${payload}"
  [ -f "${payload}/usr/lib/os-release" ] || die "payload sin /usr/lib/os-release: no parece un sistema ORION"

  while :; do
    rc=0
    rsync -aHAX --info=stats1 "${payload}/" "${MNT_TARGET}/" || rc=$?
    [ "$rc" -eq 0 ] && break
    # 24 = vanished source files, 23 = partial transfer: transitorios.
    case "$rc" in
      24|23)
        if [ "$attempt" -lt "$max_attempts" ]; then
          log "rsync devolvió ${rc} (origen cambiando durante la copia); reintento ${attempt}/${max_attempts}"
          attempt=$(( attempt + 1 ))
          sleep 2
          continue
        fi
        ;;
    esac
    die "rsync del payload falló (rc=${rc}, intentos=${attempt})"
  done
  log "copiado: $(du -sh "${MNT_TARGET}" | cut -f1)"
}

# bind_mounts — prepara el entorno para chroot.
bind_mounts() {
  step "preparando chroot"
  for d in dev dev/pts proc sys run; do
    mkdir -p "${MNT_TARGET}/$d"
  done
  mount --bind /dev     "${MNT_TARGET}/dev"
  mount --bind /dev/pts "${MNT_TARGET}/dev/pts"
  mount -t proc  proc  "${MNT_TARGET}/proc"
  mount -t sysfs sysfs "${MNT_TARGET}/sys"
  mount -t tmpfs tmpfs "${MNT_TARGET}/run"
}

# in_target <cmd...> — ejecuta dentro del sistema instalado.
in_target() {
  chroot "${MNT_TARGET}" /usr/bin/env \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    DEBIAN_FRONTEND=noninteractive "$@"
}

# configure_identity — hostname, hosts, fstab, perfil, locale.
configure_identity() {
  local hostname=$1 profile=$2
  step "identidad del sistema (hostname=${hostname}, perfil=${profile})"

  printf '%s\n' "$hostname" > "${MNT_TARGET}/etc/hostname"
  cat > "${MNT_TARGET}/etc/hosts" <<EOF
127.0.0.1   localhost
127.0.1.1   ${hostname}
::1         localhost ip6-localhost ip6-loopback
ff02::1     ip6-allnodes
ff02::2     ip6-allrouters
EOF

  # fstab por etiqueta: independiente del orden de enumeración de discos.
  cat > "${MNT_TARGET}/etc/fstab" <<EOF
# ORION OS — generado por el instalador. Montajes por etiqueta.
LABEL=${ORION_LABEL_ROOT}   /           ext4  errors=remount-ro  0 1
LABEL=${ORION_LABEL_ESP}    /boot/efi   vfat  umask=0077         0 2
EOF
  if [ "${part_swap_mib:-0}" -gt 0 ]; then
    printf 'LABEL=%s   none   swap  sw  0 0\n' "${ORION_LABEL_SWAP:-ORIONSWAP}" >> "${MNT_TARGET}/etc/fstab"
  fi
  printf 'tmpfs                       /tmp        tmpfs defaults,nosuid,nodev 0 0\n' >> "${MNT_TARGET}/etc/fstab"
  log "fstab escrito"

  # Marca de perfil: la consumen los servicios y la verificación post-instalación.
  install -d "${MNT_TARGET}/etc/orion"
  cat > "${MNT_TARGET}/etc/orion/profile" <<EOF
# ORION OS — perfil de instalación aplicado
PROFILE=${profile}
PROFILE_DESCRIPTION=${PRE_DESCRIPTION:-}
INSTALLED_VERSION=${ORION_VERSION}
INSTALLED_ARCH=${ORION_ARCH}
INSTALL_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
INSTALLER=${INSTALLER_VERSION:-3.0}
EOF

  # machine-id vacío: systemd lo genera en el primer arranque del sistema instalado.
  : > "${MNT_TARGET}/etc/machine-id"
}

# configure_user — usuario inicial con sudo, sin contraseña en logs.
configure_user() {
  local user=$1 password=$2
  step "usuario inicial: ${user}"
  [ -n "$user" ] || die "usuario vacío"
  [ -n "$password" ] || die "contraseña vacía"
  if in_target id -u "$user" >/dev/null 2>&1; then
    log "el usuario ${user} ya existía: se actualiza la contraseña"
  else
    # sudo + adm: administración controlada y lectura de logs del sistema.
    in_target useradd --create-home --shell /bin/bash \
        --groups sudo,adm,video,render,input,audio "$user" \
        || die "useradd falló para ${user}"
    # Igual que en la imagen base: la sesion grafica necesita DRM y evdev.
    in_target usermod -aG video,render,input,audio "$user" \
        || die "usermod falló para ${user}"
  fi
  # La contraseña viaja por stdin de chpasswd: nunca se escribe en disco ni en el log.
  printf '%s:%s\n' "$user" "$password" | in_target chpasswd || die "chpasswd falló"
  # root bloqueada: la administración es vía usuario con sudo (política del perfil).
  in_target passwd -l root >/dev/null 2>&1 || warn "no se pudo bloquear la cuenta root"
  log "contraseña establecida (no se registra en el log)"
}

# configure_services — habilita/deshabilita unidades según el perfil.
configure_services() {
  local enable_csv=$1 disable_csv=$2
  step "servicios del perfil"

  enable_unit_target() {
    local unit=$1
    # systemctl enable dentro del chroot deja los symlinks aunque systemd no corra.
    if [ -f "${MNT_TARGET}/usr/lib/systemd/system/${unit}" ] ||
       [ -f "${MNT_TARGET}/lib/systemd/system/${unit}" ]; then
      in_target systemctl enable "$unit" >/dev/null 2>&1 \
        || warn "no se pudo habilitar ${unit}"
      log "habilitado: ${unit}"
    else
      warn "unidad ausente, no se habilita: ${unit}"
    fi
  }
  disable_unit_target() {
    local unit=$1
    if [ -e "${MNT_TARGET}/etc/systemd/system/multi-user.target.wants/${unit}" ] ||
       [ -e "${MNT_TARGET}/etc/systemd/system/sockets.target.wants/${unit}" ]; then
      in_target systemctl disable "$unit" >/dev/null 2>&1 || warn "no se pudo deshabilitar ${unit}"
      log "deshabilitado: ${unit}"
    fi
  }

  local u
  IFS=',' read -ra _en <<< "${enable_csv:-}"
  for u in "${_en[@]}"; do [ -n "$u" ] && enable_unit_target "$u"; done
  IFS=',' read -ra _dis <<< "${disable_csv:-}"
  for u in "${_dis[@]}"; do [ -n "$u" ] && disable_unit_target "$u"; done
}

# install_bootloader — GRUB EFI standalone + config determinística.
install_bootloader() {
  step "instalando GRUB (x86_64-efi standalone)"
  local kver
  kver=$(ls "${MNT_TARGET}/lib/modules" 2>/dev/null | sort -V | tail -n1)
  [ -n "$kver" ] || die "el payload no tiene kernel (/lib/modules vacío)"
  [ -f "${MNT_TARGET}/boot/vmlinuz-${kver}" ] || die "falta /boot/vmlinuz-${kver}"
  [ -f "${MNT_TARGET}/boot/initrd.img-${kver}" ] || die "falta /boot/initrd.img-${kver}"

  local esp="${MNT_TARGET}/boot/efi"
  install -d "${esp}/EFI/BOOT" "${esp}/grub" "${MNT_TARGET}/boot/grub"

  local cmdline="${ORION_KERNEL_CMDLINE:-ro quiet console=tty0 console=ttyS0,115200n8 loglevel=6}"
  local cfg="${WORK_DIR}/grub.cfg"
  install -d "$(dirname "$cfg")"
  cat > "$cfg" <<EOF
# ORION OS ${ORION_VERSION} — generado por el instalador (perfil ${PRE_PROFILE_NAME})
set default=0
set timeout=${ORION_BOOT_TIMEOUT:-3}
insmod part_gpt
insmod fat
insmod ext2
insmod search_label
search --no-floppy --label --set=root ${ORION_LABEL_ROOT}

menuentry 'ORION OS ${ORION_VERSION} (${kver})' --class orion {
  linux /boot/vmlinuz-${kver} root=LABEL=${ORION_LABEL_ROOT} ${cmdline}
  initrd /boot/initrd.img-${kver}
}
menuentry 'ORION OS ${ORION_VERSION} (recovery, single user)' --class recovery {
  linux /boot/vmlinuz-${kver} root=LABEL=${ORION_LABEL_ROOT} single console=tty0 console=ttyS0,115200n8
  initrd /boot/initrd.img-${kver}
}
EOF

  grub-mkstandalone -O x86_64-efi \
    -o "${esp}/EFI/BOOT/BOOTX64.EFI" \
    --locales= --themes= --fonts= \
    "boot/grub/grub.cfg=${cfg}" || die "grub-mkstandalone falló"
  [ -f "${esp}/EFI/BOOT/BOOTX64.EFI" ] || die "no se generó BOOTX64.EFI"
  install -m 0644 "$cfg" "${esp}/grub/grub.cfg"
  install -m 0644 "$cfg" "${MNT_TARGET}/boot/grub/grub.cfg"
  sync
  KERNEL_VERSION="$kver"
  log "GRUB instalado — kernel ${kver}"
}
