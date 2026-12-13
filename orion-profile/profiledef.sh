#!/usr/bin/env bash
# Perfil archiso de ORION OS. Derivado del perfil `releng` oficial de archiso:
# ese es el camino probado que entrega arranque BIOS/UEFI e instalador.
#
# shellcheck disable=SC2034
iso_name="orion-os"
iso_label="ORION_OS"
iso_publisher="ORION OS <https://orion.local>"
iso_application="ORION OS - ligero, rapido, en espanol"
iso_version="0.1.0"
install_dir="arch"
buildmodes=('iso')
bootmodes=('bios.syslinux.mbr' 'bios.syslinux.eltorito'
           'uefi-x86_64.systemd-boot.esp' 'uefi-x86_64.systemd-boot.iso')
arch="x86_64"
# mkarchiso lee `pacman.conf` del directorio del perfil. La variable que lo
# declara es `pacman_conf`; `pacman_chroot` no existe en archiso.
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'xz' '-Xbcj' 'x86' '-b' '1M' '-Xdict-size' '1M')
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/etc/gshadow"]="0:0:400"
  ["/root"]="0:0:750"
  ["/usr/local/bin/orion-asistente"]="0:0:755"
)
