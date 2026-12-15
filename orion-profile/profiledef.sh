#!/usr/bin/env bash
# shellcheck disable=SC2034
# Perfil archiso de ORION OS. Derivado del perfil `releng` oficial de archiso.
#
# Los nombres de bootmode cambiaron en archiso moderno: los validos hoy son
# `bios.syslinux` y `uefi.systemd-boot`. Los antiguos (`bios.syslinux.mbr`,
# `bios.syslinux.eltorito`, `uefi-x86_64.systemd-boot.esp`) hacen abortar el
# build con "not a valid boot mode" — medido en la primera corrida.
iso_name="orion-os"
iso_label="ORION_OS"
iso_publisher="ORION OS <https://orion.local>"
iso_application="ORION OS - ligero, rapido, en espanol"
iso_version="0.3.0"
install_dir="arch"
buildmodes=('iso')
bootmodes=('bios.syslinux'
           'uefi.systemd-boot')
arch="x86_64"
# mkarchiso lee `pacman.conf` del directorio del perfil. La variable que lo
# declara es `pacman_conf`; `pacman_chroot` no existe en archiso.
pacman_conf="pacman.conf"
# Compresion zstd y no xz: xz tarda ~30 min en comprimir 4 GB y descomprime
# lento en el arranque; zstd tarda minutos y arranca mas rapido. Para una ISO
# de uso personal la diferencia de tamano (~15%) no justifica la espera.
airootfs_image_type="squashfs"
# Nivel 6 y no 15: el build es lo que domina la espera (12:31 de 17 min en el
# run 49449987213) y mksquashfs con zstd nivel 15 es la parte mas lenta. El
# nivel 6 comprime casi igual de rapido que el 3 y la ISO crece poco (~5%);
# el arranque del live ademas descomprime mas rapido.
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '6' '-b' '1M')
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/etc/gshadow"]="0:0:400"
  ["/root"]="0:0:750"
  ["/root/.gnupg"]="0:0:700"
  ["/usr/local/bin/orion-asistente"]="0:0:755"
  ["/usr/local/bin/orion-live-setup"]="0:0:755"
  ["/usr/local/bin/orion-wallpaper"]="0:0:755"
  ["/usr/local/bin/orion-escritorio"]="0:0:755"
  ["/usr/local/bin/orion-instalar"]="0:0:755"
  ["/usr/local/bin/orion-instalar-auto"]="0:0:755"
  ["/usr/local/bin/orion-bienvenida"]="0:0:755"
  ["/usr/local/bin/orion-energia"]="0:0:755"
  ["/usr/local/bin/orion-lanzar"]="0:0:755"
  ["/usr/local/bin/orion-identidad"]="0:0:755"
  ["/usr/local/bin/orion-actualizar"]="0:0:755"
  ["/usr/local/bin/orion-drivers"]="0:0:755"
  ["/usr/local/bin/orion-firewall"]="0:0:755"
  ["/usr/local/bin/orion-copias"]="0:0:755"
  # Voz: los permisos del perfil NO viajan al airootfs — archiso rearma los modos.
  # Medido en el run 49641168232: el guest veia piper/espeak-ng 644 aunque
  # preparar.sh imprimiera VOZ_BIN=OK modo=755 -> CHK_FAIL=voz VOZ_FALTA=:piper.
  # Este registro es el que se aplica de verdad, igual que los orion-* de arriba.
  ["/usr/share/orion/voz/piper/piper"]="0:0:755"
  ["/usr/share/orion/voz/piper/espeak-ng"]="0:0:755"
)
