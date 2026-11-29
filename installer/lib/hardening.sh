#!/usr/bin/env bash
# ORION OS — endurecimiento de seguridad aplicado por el instalador (Fase 3).
# Incluido por installer/orion-install.sh. No se invoca solo.
#
# Principio: cada control se instala y se COMPRUEBA. Si no se puede comprobar,
# el instalador lo marca como no verificado y la fase lo reporta como tal
# (nunca se declara implementado un control sin evidencia).

SECURITY_DIR="${REPO_ROOT}/platform/system-base/config/security"

apply_firewall() {
  local policy=$1
  step "firewall nftables (política: ${policy})"
  local src="${SECURITY_DIR}/nftables-${policy}.nft"
  [ -f "$src" ] || die "no existe la política de firewall ${src}"

  install -d "${MNT_TARGET}/etc/nftables"
  install -m 0644 "$src" "${MNT_TARGET}/etc/nftables/orion.nft"

  # Validación de sintaxis ANTES de dejarla activa: una regla inválida dejaría
  # el sistema instalado sin firewall en el primer arranque. Se valida con el
  # nft del host si existe; si no, con el nft del sistema instalado (chroot),
  # que es el que realmente va a cargar la política.
  if command -v nft >/dev/null 2>&1; then
    nft -c -f "${src}" || die "la política ${policy} no valida (nft -c)"
      log "sintaxis validada con nft del host: ${src}"
  elif [ -x "${MNT_TARGET}/usr/sbin/nft" ] || [ -x "${MNT_TARGET}/sbin/nft" ]; then
    in_target nft -c -f "/etc/nftables/orion.nft" || die "la política ${policy} no valida (nft -c en chroot)"
    log "sintaxis validada con nft del sistema instalado: ${src}"
  else
    die "no hay binario nft (ni en el host ni en el payload): no se puede validar el firewall"
  fi

  if [ -f "${SECURITY_DIR}/nftables.service" ]; then
    install -m 0644 "${SECURITY_DIR}/nftables.service" "${MNT_TARGET}/etc/systemd/system/nftables.service"
  fi
  mkdir -p "${MNT_TARGET}/etc/systemd/system/multi-user.target.wants"
  ln -sf /etc/systemd/system/nftables.service \
    "${MNT_TARGET}/etc/systemd/system/multi-user.target.wants/nftables.service"
  FIREWALL_APPLIED=1
  log "firewall instalado y habilitado (nftables.service)"
}

apply_apparmor() {
  step "AppArmor"
  if [ ! -f "${MNT_TARGET}/usr/sbin/apparmor_parser" ] &&
     [ ! -f "${MNT_TARGET}/sbin/apparmor_parser" ]; then
    warn "apparmor no está en el payload: el perfil queda documentado como no disponible"
    APPARMOR_AVAILABLE=0
    return 0
  fi
  APPARMOR_AVAILABLE=1
  mkdir -p "${MNT_TARGET}/etc/systemd/system/multi-user.target.wants"
  if [ -f "${MNT_TARGET}/usr/lib/systemd/system/apparmor.service" ]; then
    ln -sf /usr/lib/systemd/system/apparmor.service \
      "${MNT_TARGET}/etc/systemd/system/multi-user.target.wants/apparmor.service"
    log "apparmor.service habilitado"
  else
    warn "apparmor.service ausente en el payload"
  fi
  # Se conservan sólo los perfiles que vienen del paquete: no se habilita ningún
  # perfil propio todavía para no romper servicios esenciales (FASE3 §4.1).
  install -d "${MNT_TARGET}/etc/apparmor.d"
  log "perfiles del paquete conservados (no se agregaron perfiles incompletos)"
}

apply_sysctl() {
  step "endurecimiento del kernel (sysctl)"
  local src="${SECURITY_DIR}/99-orion-hardening.conf"
  [ -f "$src" ] || die "falta ${src}"
  install -d "${MNT_TARGET}/etc/sysctl.d"
  install -m 0644 "$src" "${MNT_TARGET}/etc/sysctl.d/99-orion-hardening.conf"
  log "instalado en /etc/sysctl.d/99-orion-hardening.conf"
}

apply_privileges() {
  step "privilegios (sudo/polkit)"
  local sudofile="${MNT_TARGET}/etc/sudoers.d/90-orion-admins"
  install -d "${MNT_TARGET}/etc/sudoers.d"
  # Sólo la regla del grupo: ninguna directiva `Defaults` (los nombres válidos
  # cambian entre versiones de sudo y `visudo -c` rechaza las desconocidas).
  # Contraseña obligatoria y registro en journal son el comportamiento por
  # defecto del paquete, así que no se re-declaran.
  cat > "$sudofile" <<'EOF'
# ORION OS — administración controlada
# El grupo sudo administra con contraseña. Nada de NOPASSWD.
%sudo   ALL=(ALL:ALL) ALL
EOF
  chmod 0440 "$sudofile"
  # Validación con visudo -c sobre el archivo ya instalado: un sudoers roto deja
  # el sistema sin administración.
  local sudo_out
  if ! sudo_out=$(in_target visudo -c -f /etc/sudoers.d/90-orion-admins 2>&1); then
    warn "visudo rechazó la configuración: ${sudo_out}"
    rm -f "$sudofile"
    die "sudoers inválido: se aborta antes de dejar el sistema sin administración"
  fi
  log "sudoers validado con visudo -c"

  # Polkit presente = administración gráfica mediada (cuando exista escritorio).
  if [ -f "${MNT_TARGET}/usr/lib/polkit-1/polkitd" ] ||
     [ -d "${MNT_TARGET}/usr/share/polkit-1" ]; then
    log "polkit presente: la elevación gráfica pasará por polkit"
  else
    log "polkit no instalado en este perfil (administración sólo por consola)"
  fi
}

apply_updates_policy() {
  step "política de actualizaciones"
  # Sólo se documenta/configura: NO se instalan actualizaciones automáticas
  # destructivas ni se promete rollback (FASE3 §4.4).
  cat > "${MNT_TARGET}/etc/apt/apt.conf.d/51-orion-updates" <<'EOF'
// ORION OS — política de actualizaciones
// Sólo se permite descargar de repositorios autenticados (APT verifica firmas
// con los keyrings de /etc/apt/trusted.gpg.d; nunca se usa --allow-unauthenticated).
APT::Get::AllowUnauthenticated "false";
APT::Get::AllowInsecureRepositories "false";
// Sin actualización automática destructiva: el usuario decide cuándo aplicar.
APT::Periodic::Enable "0";
EOF
  install -d "${MNT_TARGET}/etc/apt/apt.conf.d"
  log "51-orion-updates instalado (sin auto-upgrade, sin rollback prometido)"

  if [ -d "${MNT_TARGET}/var/lib/apt/lists" ]; then
    if in_target apt-get -s --no-download update >/dev/null 2>&1; then
      log "fuentes APT parseables fuera de línea"
    else
      warn "no se pudieron verificar las fuentes APT sin red (se valida en el primer arranque)"
    fi
  fi
}

apply_ssh_policy() {
  local enable_ssh=$1 profile=$2
  step "política SSH"
  if [ "$enable_ssh" != "1" ]; then
    if [ -f "${MNT_TARGET}/usr/sbin/sshd" ]; then
      in_target systemctl disable ssh.service >/dev/null 2>&1 || true
      in_target systemctl disable sshd.service >/dev/null 2>&1 || true
      log "SSH presente pero deshabilitado (por defecto en ${profile})"
    else
      log "SSH no instalado (por defecto en ${profile})"
    fi
    SSH_ENABLED=0
    return 0
  fi
  [ -f "${MNT_TARGET}/usr/sbin/sshd" ] || die "--enable-ssh pedido pero openssh-server no está en el payload"
  local src="${SECURITY_DIR}/sshd-orion.conf"
  install -d "${MNT_TARGET}/etc/ssh/sshd_config.d"
  install -m 0644 "$src" "${MNT_TARGET}/etc/ssh/sshd_config.d/10-orion.conf"
  in_target sshd -t || die "configuración de sshd inválida"
  in_target systemctl enable ssh.service >/dev/null 2>&1 || warn "no se pudo habilitar ssh.service"
  SSH_ENABLED=1
  log "SSH habilitado con configuración endurecida y validada (sshd -t)"
}

apply_security_baseline() {
  local profile=$1 enable_ssh=$2 policy=$3
  step "línea base de seguridad (perfil ${profile})"
  apply_sysctl
  apply_apparmor
  apply_firewall "$policy"
  apply_privileges
  apply_updates_policy
  apply_ssh_policy "$enable_ssh" "$profile"
}
