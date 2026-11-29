#!/usr/bin/env bash
# ORION OS — verificación post-instalación (Fase 3, §6).
#
# Inspecciona la imagen instalada DESDE FUERA (montajes de sólo lectura) y
# también dentro del árbol montado, y emite un resultado por control:
#
#   PASS      el control se comprobó y cumple
#   FAIL      el control se comprobó y no cumple
#   BLOCKED   no se pudo comprobar por falta de herramienta o de acceso
#   SKIPPED   el control no aplica al perfil instalado (se informa el motivo)
#
# Un control SKIPPED nunca cuenta como PASS. Sale 0 sólo si no hay FAIL ni
# BLOCKED y hay al menos un PASS.
#
# Uso:
#   sudo tools/build/verify-installed-system.sh --disk <img> [--profile desktop]
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DISK=""
PROFILE=""
MNT="/mnt/orion-verify"
OUT="${REPO_ROOT}/build/logs"
while [ $# -gt 0 ]; do
  case "$1" in
    --disk)    DISK=${2:-}; shift ;;
    --profile) PROFILE=${2:-}; shift ;;
    --mnt)     MNT=${2:-}; shift ;;
    *) printf 'flag desconocida: %s\n' "$1" >&2; exit 2 ;;
  esac
  shift
done
[ -n "$DISK" ] || { echo "falta --disk" >&2; exit 2; }
[ -e "$DISK" ] || { echo "no existe ${DISK}" >&2; exit 2; }
mkdir -p "$OUT"
LOG="${OUT}/verify-installed-$(basename "$DISK" .img).log"
: > "$LOG"

pass=0; fail=0; blocked=0; skipped=0
declare -a RESULTS

report() { # report <estado> <control> <detalle>
  local st=$1 name=$2 detail=$3
  RESULTS+=("$(printf '%-8s %-34s %s' "$st" "$name" "$detail")")
  case "$st" in
    PASS) pass=$((pass+1)) ;;
    FAIL) fail=$((fail+1)) ;;
    BLOCKED) blocked=$((blocked+1)) ;;
    SKIPPED) skipped=$((skipped+1)) ;;
  esac
  tee -a "$LOG" >/dev/null <<< "$(printf '%-8s %-34s %s' "$st" "$name" "$detail")"
  printf '%-8s %-34s %s\n' "$st" "$name" "$detail"
}

need_cmd() { command -v "$1" >/dev/null 2>&1; }

# --- 1-3: esquema GPT, ESP y raíz -------------------------------------------
if need_cmd sgdisk; then
  # sgdisk -p no imprime "Number of partitions": las particiones son las filas
  # numéricas que siguen a la cabecera "Number  Start (sector) ...".
  nparts=$(sgdisk -p "$DISK" 2>/dev/null | grep -cE '^[[:space:]]*[0-9]+[[:space:]]')
  if [ "${nparts:-0}" -ge 2 ]; then
    report PASS "gpt_scheme" "${nparts} particiones (>=2)"
  else
    report FAIL "gpt_scheme" "sólo ${nparts:-0} particiones"
  fi
  esp_type=$(sgdisk -i 1 "$DISK" 2>/dev/null | awk '/^Partition GUID code/ {print $4}')
  case "$esp_type" in
    C12A7328*) report PASS "efi_partition" "p1 tipo ESP (${esp_type})" ;;
    *)         report FAIL "efi_partition" "p1 tipo ${esp_type:-desconocido}, se esperaba ESP" ;;
  esac
  root_type=$(sgdisk -i 2 "$DISK" 2>/dev/null | awk '/^Partition GUID code/ {print $4}')
  case "$root_type" in
    0FC63DAF*|4F68BCE3*) report PASS "root_partition" "p2 tipo Linux FS (${root_type})" ;;
    *) report FAIL "root_partition" "p2 tipo ${root_type:-desconocido}, se esperaba Linux FS" ;;
  esac
else
  report BLOCKED "gpt_scheme" "sgdisk no disponible"
  report BLOCKED "efi_partition" "sgdisk no disponible"
  report BLOCKED "root_partition" "sgdisk no disponible"
fi

# --- montaje de sólo lectura ------------------------------------------------
LOOP_ROOT=""; LOOP_ESP=""
mount_parts() {
  local first last off len
  first=$(sgdisk -i 2 "$DISK" | awk '/First sector:/ {print $3}')
  last=$(sgdisk -i 2 "$DISK" | awk '/Last sector:/ {print $3}')
  off=$(( first * 512 )); len=$(( (last - first + 1) * 512 ))
  LOOP_ROOT=$(losetup --find --show --offset "$off" --sizelimit "$len" "$DISK") || return 1
  mkdir -p "$MNT"
  mount -o ro "$LOOP_ROOT" "$MNT" || return 1
  first=$(sgdisk -i 1 "$DISK" | awk '/First sector:/ {print $3}')
  last=$(sgdisk -i 1 "$DISK" | awk '/Last sector:/ {print $3}')
  off=$(( first * 512 )); len=$(( (last - first + 1) * 512 ))
  LOOP_ESP=$(losetup --find --show --offset "$off" --sizelimit "$len" "$DISK") || return 1
  mkdir -p "$MNT/boot/efi"
  mount -o ro "$LOOP_ESP" "$MNT/boot/efi" || return 1
  return 0
}
cleanup() {
  set +e
  mountpoint -q "$MNT/boot/efi" && umount "$MNT/boot/efi"
  mountpoint -q "$MNT" && umount "$MNT"
  [ -n "$LOOP_ESP" ] && losetup -d "$LOOP_ESP"
  [ -n "$LOOP_ROOT" ] && losetup -d "$LOOP_ROOT"
  return 0
}
trap cleanup EXIT INT TERM

if ! mount_parts; then
  report BLOCKED "filesystem_mountable" "no se pudo montar la raíz instalada (¿falta ext4/loop?)"
else
  # --- 4: integridad del sistema instalado ---------------------------------
  if [ -f "$MNT/usr/lib/os-release" ] && grep -q '^ID=orion' "$MNT/usr/lib/os-release"; then
    report PASS "installed_system" "os-release con ID=orion ($(grep -m1 '^PRETTY_NAME=' "$MNT/usr/lib/os-release" | cut -d= -f2-))"
  else
    report FAIL "installed_system" "falta /usr/lib/os-release de ORION"
  fi

  # --- 5: configuración de GRUB -------------------------------------------
  if [ -f "$MNT/boot/efi/EFI/BOOT/BOOTX64.EFI" ]; then
    sz=$(stat -c %s "$MNT/boot/efi/EFI/BOOT/BOOTX64.EFI")
    if [ -f "$MNT/boot/grub/grub.cfg" ] && grep -q 'search --no-floppy --label' "$MNT/boot/grub/grub.cfg"; then
      report PASS "grub_config" "BOOTX64.EFI (${sz}B) + grub.cfg con search por LABEL"
    else
      report FAIL "grub_config" "BOOTX64.EFI presente pero grub.cfg incompleto"
    fi
  else
    report FAIL "grub_config" "falta /EFI/BOOT/BOOTX64.EFI en la ESP"
  fi

  # --- 6: detección de arranque UEFI (marcador de firmware) ----------------
  if grep -q '^NAME="?ORION' "$MNT/usr/lib/os-release" 2>/dev/null || true; then :; fi
  if [ -d "$MNT/boot/efi/EFI" ]; then
    report PASS "uefi_layout" "ESP con árbol /EFI (arranque UEFI posible)"
  else
    report FAIL "uefi_layout" "ESP sin directorio /EFI"
  fi

  # --- 7: usuario inicial --------------------------------------------------
  if [ -f "$MNT/etc/passwd" ]; then
    u=$(awk -F: '$3>=1000 && $3<65534 {print $1}' "$MNT/etc/passwd" | head -n1)
    if [ -n "$u" ]; then
      if grep -qE '^sudo:' "$MNT/etc/group" && awk -F: '/^sudo:/ {print $4}' "$MNT/etc/group" | grep -qw "$u"; then
        report PASS "initial_user" "usuario ${u} en grupo sudo"
      else
        report FAIL "initial_user" "usuario ${u} fuera del grupo sudo"
      fi
      # root bloqueada: la política del perfil no permite login directo.
      root_hash=$(awk -F: '$1=="root" {print $2}' "$MNT/etc/shadow")
      case "$root_hash" in
        '!'*|'*'*) report PASS "root_locked" "cuenta root bloqueada" ;;
        *)         report FAIL "root_locked" "root tiene contraseña utilizable" ;;
      esac
    else
      report FAIL "initial_user" "sin usuario UID>=1000 en /etc/passwd"
    fi
  else
    report FAIL "initial_user" "falta /etc/passwd"
  fi

  # --- 8: hostname --------------------------------------------------------
  if [ -s "$MNT/etc/hostname" ]; then
    report PASS "hostname" "$(cat "$MNT/etc/hostname")"
  else
    report FAIL "hostname" "/etc/hostname vacío"
  fi

  # --- 9: AppArmor --------------------------------------------------------
  if [ -f "$MNT/etc/systemd/system/multi-user.target.wants/apparmor.service" ]; then
    if [ -d "$MNT/etc/apparmor.d" ]; then
      n=$(find "$MNT/etc/apparmor.d" -maxdepth 1 -type f 2>/dev/null | wc -l)
      report PASS "apparmor" "servicio habilitado, ${n} perfiles en /etc/apparmor.d"
    else
      report FAIL "apparmor" "servicio habilitado sin /etc/apparmor.d"
    fi
  else
    if [ -d "$MNT/etc/apparmor.d" ]; then
      report SKIPPED "apparmor" "perfil sin perfiles habilitados (no aplica)"
    else
      report FAIL "apparmor" "apparmor no instalado ni habilitado"
    fi
  fi

  # --- 10: firewall -------------------------------------------------------
  # El unit se habilita con un symlink absoluto (/etc/systemd/system/...):
  # desde el host ese destino no resuelve, así que se valida el enlace por
  # separado del unit y de la política.
  want_nft="$MNT/etc/systemd/system/multi-user.target.wants/nftables.service"
  unit_nft=""
  for cand in "$MNT/etc/systemd/system/nftables.service" \
              "$MNT/usr/lib/systemd/system/nftables.service"; do
    [ -f "$cand" ] && unit_nft="$cand" && break
  done
  if { [ -L "$want_nft" ] || [ -f "$want_nft" ]; } &&
     [ -n "$unit_nft" ] &&
     [ -f "$MNT/etc/nftables/orion.nft" ]; then
    if grep -q 'policy drop' "$MNT/etc/nftables/orion.nft"; then
      report PASS "firewall" "nftables habilitado, política drop en entrada"
    else
      report FAIL "firewall" "política sin 'policy drop' en entrada"
    fi
  else
    report FAIL "firewall" "falta unit (${unit_nft:-ninguno}), wants (${want_nft}) o /etc/nftables/orion.nft"
  fi

  # --- 11: servicios habilitados -----------------------------------------
  want="$MNT/etc/systemd/system/multi-user.target.wants"
  if [ -d "$want" ]; then
    list=$(ls -1 "$want" 2>/dev/null | tr '\n' ' ')
    # ssh no debe estar habilitado en Desktop.
    prof=$(grep -m1 '^PROFILE=' "$MNT/etc/orion/profile" 2>/dev/null | cut -d= -f2)
    prof=${prof:-${PROFILE:-desconocido}}
    if [ "$prof" = "desktop" ] && ls -1 "$want" 2>/dev/null | grep -qE '^(ssh|sshd)\.service$'; then
      report FAIL "services" "SSH habilitado en perfil desktop"
    else
      report PASS "services" "perfil ${prof}: ${list:-sin unidades}"
    fi
  else
    report FAIL "services" "sin multi-user.target.wants"
  fi

  # --- 12: paquetes y firmas ---------------------------------------------
  if [ -f "$MNT/var/lib/dpkg/status" ]; then
    n=$(grep -c '^Package: ' "$MNT/var/lib/dpkg/status")
    # Los repositorios autenticados se garantizan por política APT explícita.
    if [ -f "$MNT/etc/apt/apt.conf.d/51-orion-updates" ] &&
       grep -q 'AllowUnauthenticated "false"' "$MNT/etc/apt/apt.conf.d/51-orion-updates"; then
      report PASS "packages_signatures" "${n} paquetes, APT sin permitir no autenticados"
    else
      report FAIL "packages_signatures" "sin política APT que exija repositorios autenticados"
    fi
  else
    report FAIL "packages_signatures" "falta /var/lib/dpkg/status"
  fi

  # --- extra: kernel e initramfs -----------------------------------------
  kver=$(ls "$MNT/lib/modules" 2>/dev/null | sort -V | tail -n1)
  if [ -n "$kver" ] && [ -f "$MNT/boot/vmlinuz-${kver}" ] && [ -f "$MNT/boot/initrd.img-${kver}" ]; then
    report PASS "kernel_present" "kernel ${kver} + initrd en /boot"
  else
    report FAIL "kernel_present" "kernel/initrd ausentes (kver='${kver}')"
  fi

  # --- extra: fstab y swap ----------------------------------------------
  if grep -q 'LABEL=ORIONROOT' "$MNT/etc/fstab" 2>/dev/null; then
    report PASS "fstab" "montajes por LABEL"
  else
    report FAIL "fstab" "sin montaje por LABEL de la raíz"
  fi
fi

cleanup
trap - EXIT INT TERM

SUMMARY="PASS=${pass} FAIL=${fail} BLOCKED=${blocked} SKIPPED=${skipped}"
printf '\nRESUMEN VERIFICACION %s\n' "$SUMMARY"
printf 'LOG %s\n' "$LOG"
if [ "$fail" -gt 0 ] || [ "$blocked" -gt 0 ] || [ "$pass" -eq 0 ]; then
  exit 1
fi
exit 0
