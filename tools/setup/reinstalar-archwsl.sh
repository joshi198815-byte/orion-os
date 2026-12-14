#!/usr/bin/env bash
# Reinstala ArchWSL con todo lo necesario para compilar la ISO de ORION.
#
# Por que existe: ArchWSL se borro porque su disco virtual ocupaba 35.32 GB
# cuando adentro solo habia 7 GB usados, y el vhdx NO se encoge solo (medido:
# `--set-sparse` marca el flag, `fstrim` libera bloques dentro de Linux, pero
# ninguno de los dos devuelve los bloques ya asignados a Windows).
#
# Dejarlo borrado es la unica forma de recuperar esos 35 GB sin permisos de
# administrador (diskpart y Optimize-VHD los requieren). Reinstalar tarda ~10 min.
#
# Uso (desde Windows PowerShell):
#   wsl --install -d archlinux --no-launch --web-download
#   wsl -d archlinux -u root -- bash "/mnt/c/ORION OS/tools/setup/reinstalar-archwsl.sh"
set -uo pipefail

REPO="/mnt/c/ORION OS"
LOG=/root/reinstalar.log
: > "$LOG"

echo "=== 1. verificar que es Arch ===" | tee -a "$LOG"
. /etc/os-release 2>/dev/null || true
echo "DISTRO=${ID:-?} ${PRETTY_NAME:-?}" | tee -a "$LOG"
if [ "${ID:-}" != "arch" ]; then
  echo "REINSTALAR=FAIL esta distro no es Arch"
  exit 1
fi

echo "=== 2. systemd (lo necesita mkarchiso) ===" | tee -a "$LOG"
if [ ! -f /etc/wsl.conf ] || ! grep -q '^systemd=true' /etc/wsl.conf; then
  if grep -q '^\[boot\]' /etc/wsl.conf 2>/dev/null; then
    sed -i '/^\[boot\]/a systemd=true' /etc/wsl.conf
  else
    printf '\n[boot]\nsystemd=true\n' >> /etc/wsl.conf
  fi
fi
grep -q '^systemd=true' /etc/wsl.conf && echo "WSLCONF=OK" | tee -a "$LOG" \
  || { echo "REINSTALAR=FAIL wsl.conf"; exit 1; }

echo "=== 3. keyring (ArchWSL lo trae roto) ===" | tee -a "$LOG"
# Sintoma ya medido: "You do not have sufficient permissions to read the pacman
# keyring". El directorio existe con dueno/permisos incorrectos y `--init` no lo
# arregla si ya existe: hay que borrarlo.
rm -rf /etc/pacman.d/gnupg
mkdir -p /etc/pacman.d/gnupg
chown root:root /etc/pacman.d/gnupg
chmod 700 /etc/pacman.d/gnupg
pacman-key --init >>"$LOG" 2>&1 || { echo "REINSTALAR=FAIL keyring init"; exit 1; }
pacman-key --populate archlinux >>"$LOG" 2>&1 || { echo "REINSTALAR=FAIL populate"; exit 1; }
echo "KEYRING=OK claves=$(pacman-key --list-keys 2>/dev/null | grep -c '^pub' || echo 0)" | tee -a "$LOG"

echo "=== 4. mirrors que no se caen ===" | tee -a "$LOG"
# El mirror de fastly aborto una instalacion de 890 paquetes con
# "Operation too slow. Less than 1 bytes/sec".
cat > /etc/pacman.d/mirrorlist <<'EOF'
Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch
Server = https://america.mirror.pkgbuild.com/$repo/os/$arch
Server = https://mirrors.kernel.org/archlinux/$repo/os/$arch
Server = https://mirror.rackspace.com/archlinux/$repo/os/$arch
EOF
echo "MIRRORS=OK servidores=$(grep -c '^Server' /etc/pacman.d/mirrorlist)" | tee -a "$LOG"

echo "=== 5. multilib (steam vive ahi) ===" | tee -a "$LOG"
if ! grep -q '^\[multilib\]' /etc/pacman.conf; then
  printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> /etc/pacman.conf
fi
grep -q '^\[multilib\]' /etc/pacman.conf && echo "MULTILIB=OK" | tee -a "$LOG"

echo "=== 6. timeout de descarga ===" | tee -a "$LOG"
if ! grep -q '^DisableDownloadTimeout' /etc/pacman.conf; then
  awk '/^\[options\]$/{print; print "DisableDownloadTimeout"; next}{print}' \
    /etc/pacman.conf > /tmp/p.conf && mv /tmp/p.conf /etc/pacman.conf
fi
echo "TIMEOUT=OK" | tee -a "$LOG"

echo "=== 7. paquetes del build ===" | tee -a "$LOG"
if ! pacman -Sy --noconfirm --needed archiso squashfs-tools libisoburn mtools \
     dosfstools python python-pip >>"$LOG" 2>&1; then
  echo "REINSTALAR=FAIL pacman"; tail -15 "$LOG"; exit 1
fi
echo "PACMAN=OK" | tee -a "$LOG"

echo "=== 8. verificacion final ===" | tee -a "$LOG"
command -v mkarchiso >/dev/null 2>&1 && echo "MKARCHISO=OK" | tee -a "$LOG" \
  || { echo "REINSTALAR=FAIL sin mkarchiso"; exit 1; }
[ -d /usr/share/archiso/configs/releng ] && echo "RELENG=OK" | tee -a "$LOG" \
  || { echo "REINSTALAR=FAIL sin perfil releng"; exit 1; }
python3 -c 'import PIL' 2>/dev/null && echo "PIL=OK" | tee -a "$LOG" \
  || echo "PIL=falta (pacman -S python-pillow)" | tee -a "$LOG"

echo "REINSTALAR=OK" | tee -a "$LOG"
echo "Siguiente:  bash \"$REPO/tools/preview/rebuild-definitivo.sh\""
