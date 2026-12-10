#!/usr/bin/env bash
# ORION OS — prueba E2E de instalación y segundo arranque (Fase 3 §6.1).
#
# Recorrido completo sobre discos VIRTUALES desechables:
#   1. crea un disco virtual nuevo (archivo de imagen, nunca un disco físico)
#   2. ejecuta el instalador sobre ese disco
#   3. verifica la imagen instalada desde fuera (verify-installed-system.sh)
#   4. arranca el disco instalado en QEMU con UEFI/OVMF
#   5. comprueba la secuencia real de arranque en la consola serie:
#      GRUB → kernel → systemd → login → controles de seguridad
#
# Resultado por paso: PASS / FAIL / BLOCKED / SKIPPED (un SKIPPED no es PASS).
# Sale 0 sólo si todos los pasos obligatorios son PASS.
#
# Uso:
#   sudo tools/build/e2e-install.sh [--profile desktop|server] [--disk-mib 6144]
#                                   [--timeout 300] [--payload <rootfs>]
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOG_DIR="${REPO_ROOT}/build/logs"
WORK="${ORION_E2E_WORK:-/var/tmp/orion-e2e}"
PROFILE="desktop"
DISK_MIB=6144
TIMEOUT=300
PAYLOAD=""
# file = archivo .img (default) | loop = dispositivo de bloque real (/dev/loopN).
# El camino loop prueba lo que el archivo no: losetup, lsblk y los nodos /dev,
# que es donde el instalador se comporta distinto.
DISK_KIND="file"
HOSTNAME_E2E="orion"
INSTALL_USER="orion"
EMPTY_PASSWORD=0

while [ $# -gt 0 ]; do
  case "$1" in
    --profile)   PROFILE=${2:-}; shift ;;
    --disk-mib)  DISK_MIB=${2:-}; shift ;;
    --timeout)   TIMEOUT=${2:-}; shift ;;
    --payload)   PAYLOAD=${2:-}; shift ;;
    --disk-kind) DISK_KIND=${2:-file}; shift ;;
    --empty-password) EMPTY_PASSWORD=1 ;;
    *) printf 'flag desconocida: %s\n' "$1" >&2; exit 2 ;;
  esac
  shift
done

mkdir -p "$LOG_DIR" "$WORK"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
# El log se escribe en $WORK (/var/tmp, ext4) y se copia al repo al salir.
# Sobre drvfs (9p) el archivo se vuelve inestable durante montajes/chroot: el
# propio `tee` recibe "No such file or directory" y se pierden las líneas.
LOG="${WORK}/e2e-install-${STAMP}.log"
FINAL_LOG="${LOG_DIR}/e2e-install-${STAMP}.log"
trap 'cp -f "$LOG" "$FINAL_LOG" 2>/dev/null || true' EXIT
CONSOLE="${WORK}/console-${STAMP}.log"
DISK="${WORK}/e2e-disk-${STAMP}.img"

pass=0; fail=0; blocked=0; skipped=0
say() { printf '%s\n' "$*" | tee -a "$LOG"; }
report() {
  local st=$1 name=$2 detail=$3
  printf '%-8s %-26s %s\n' "$st" "$name" "$detail" | tee -a "$LOG"
  case "$st" in PASS) pass=$((pass+1));; FAIL) fail=$((fail+1));;
               BLOCKED) blocked=$((blocked+1));; SKIPPED) skipped=$((skipped+1));; esac
}

say "ORION OS — E2E de instalación ($(date -u +%FT%TZ))"
say "perfil=${PROFILE} disco=${DISK_MIB}MiB timeout=${TIMEOUT}s"
say "log=${FINAL_LOG}"
say "consola=${CONSOLE}"

[ "$(id -u)" -eq 0 ] || { report BLOCKED "root" "la prueba E2E requiere root (montajes/chroot)"; exit 1; }
for c in qemu-system-x86_64 truncate sgdisk losetup; do
  command -v "$c" >/dev/null || { report BLOCKED "dependencias" "falta ${c}"; exit 1; }
done

OVMF_CODE=""
for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd; do
  [ -f "$c" ] && { OVMF_CODE=$c; break; }
done
[ -n "$OVMF_CODE" ] || { report BLOCKED "ovmf" "no se encontró firmware OVMF"; exit 1; }

# --- 0. payload (rootfs base) ---------------------------------------------
# Un rootfs incompleto (build interrumpido) hace fallar el instalador a mitad
# de la copia y deja un disco a medio escribir: se valida ANTES de tocar nada.
PAYLOAD="${PAYLOAD:-${REPO_ROOT}/build/work/rootfs}"
if [ ! -d "$PAYLOAD" ]; then
  report BLOCKED "payload" "no existe ${PAYLOAD} — corré tools/build/build-base-image.sh"
  exit 1
fi
for _need in usr/lib/os-release boot etc/passwd; do
  if [ ! -e "${PAYLOAD}/${_need}" ]; then
    report BLOCKED "payload" "rootfs incompleto: falta /${_need} en ${PAYLOAD}"
    exit 1
  fi
done
report PASS "payload" "$(basename "$PAYLOAD") ($(du -sh "$PAYLOAD" 2>/dev/null | cut -f1))"

# --- 1. disco virtual desechable ------------------------------------------
say ""
say "== PASO 1: disco virtual desechable"
# Estado residual de una corrida anterior interrumpida (montajes del destino,
# loops de imágenes viejas): se limpia antes de tocar el disco nuevo.
for m in $(findmnt -R -n -o TARGET --target /mnt/orion-install 2>/dev/null | tac); do
  [ -n "$m" ] && { umount "$m" 2>/dev/null || umount -l "$m" 2>/dev/null || true; }
done
for dev in $(losetup -a 2>/dev/null | awk -F: '/orion-e2e/ {print $1}'); do
  losetup -d "$dev" 2>/dev/null || true
done
if mountpoint -q /mnt/orion-install; then
  report FAIL "preclean" "/mnt/orion-install sigue montado: no se puede instalar"
  exit 1
fi
report PASS "preclean" "sin montajes ni loops residuales"
truncate -s "${DISK_MIB}M" "$DISK" || { report FAIL "disk_create" "truncate falló"; exit 1; }
report PASS "disk_create" "$(basename "$DISK") ${DISK_MIB}MiB (archivo, no disco físico)"

# Dispositivo de bloque real cuando se pide --disk-kind loop. Los dos caminos
# comparten el resto del script; sólo cambia a quién se le pasa --disk.
TARGET="$DISK"
if [ "$DISK_KIND" = "loop" ]; then
  LOOP_DEV=$(losetup --find --show "$DISK" 2>/dev/null) || LOOP_DEV=""
  if [ -z "$LOOP_DEV" ]; then
    report FAIL "loop_setup" "losetup no pudo crear un dispositivo de bloque sobre $DISK"
    exit 1
  fi
  TARGET="$LOOP_DEV"
  report PASS "loop_setup" "${LOOP_DEV} → $(basename "$DISK") ($(lsblk -dno SIZE "$LOOP_DEV" 2>/dev/null | tr -d ' '))"
  trap 'losetup -d "$LOOP_DEV" 2>/dev/null || true' EXIT
elif [ "$DISK_KIND" != "file" ]; then
  report FAIL "disk_kind" "valor inválido: ${DISK_KIND} (file|loop)"
  exit 2
fi

# --- 2. instalación --------------------------------------------------------
say ""
say "== PASO 2: instalación (installer/orion-install.sh)"
# Preflight: sobre drvfs (9p, /mnt/c) el árbol puede volverse inestable bajo
# carga de montajes/chroot y el script "desaparece" (bash: No such file or
# directory / rc=127) aunque exista. Se comprueba antes de invocarlo y se
# recomienda el espejo en ext4 para que el fallo se explique solo.
if [ ! -r "${REPO_ROOT}/installer/orion-install.sh" ]; then
  report FAIL "install" "no se puede leer ${REPO_ROOT}/installer/orion-install.sh"
  exit 1
fi
case "$REPO_ROOT" in
  /mnt/[a-z]/*)
    say "NOTA: repo sobre drvfs (${REPO_ROOT}); si el instalador falla con rc=127 usá"
    say "      bash .jarvis/scripts/e2e-bg.sh (espejo del repo y payload en ext4)."
    ;;
esac
export ORION_INSTALL_PASSWORD="orion-e2e-pw"
# El punto de montaje NO va bajo /mnt: en WSL2 /mnt es donde se cuelgan las
# unidades de Windows y se desmonta bajo carga, y mount(2) entonces devuelve
# ENOENT sobre un directorio que existía. En ext4 el árbol no se mueve.
export MNT_TARGET="${WORK}/mnt-destino"
mkdir -p "$MNT_TARGET" || report FAIL "mnt_target" "no se pudo crear ${MNT_TARGET}"
report PASS "mnt_target" "${MNT_TARGET} (ext4, fuera de /mnt)"
# Ningún hijo debe heredar un cwd sobre drvfs: cuando /mnt/c se desmonta bajo
# carga, getcwd() falla, los helpers de mount no pueden canonicalizar rutas y el
# instalador muere con un ENOENT que parece del dispositivo. Medido en la corrida
# del 2026-12-10T21:03 (`getcwd: cannot access parent directories` ×4).
cd / || cd /
inst_args=( --disk "$TARGET" --hostname "$HOSTNAME_E2E" --user "$INSTALL_USER"
            --profile "$PROFILE" --yes --password-env ORION_INSTALL_PASSWORD
            --work-dir "${WORK}/installer" )
[ -n "$PAYLOAD" ] && inst_args+=( --payload "$PAYLOAD" )
if bash "${REPO_ROOT}/installer/orion-install.sh" "${inst_args[@]}" >>"$LOG" 2>&1; then
  kv=$(grep -m1 '^kernel=' "$LOG" | cut -d= -f2)
  report PASS "install" "instalación completa (kernel=${kv:-?}, perfil=${PROFILE})"
else
  rc=$?
  report FAIL "install" "el instalador salió con rc=${rc} — ver ${LOG}"
  case "$rc" in
    126|127)
      report FAIL "install_diagnosis" \
        "rc=${rc}: el intérprete no pudo ejecutar el instalador (árbol inestable o script ilegible)"
      say "      Remedio: bash .jarvis/scripts/e2e-bg.sh  (espejo en ext4, sin drvfs)"
      [ "$(id -u)" -eq 0 ] || say "      Requiere root: el script se re-ejecuta con sudo -n."
      ;;
  esac
  say "--- últimas líneas del instalador ---"
  tail -n 30 "$LOG" | tee -a /dev/null
  exit 1
fi

# --- 3. verificación de la imagen instalada -------------------------------
say ""
say "== PASO 3: verificación del sistema instalado"
if bash "${REPO_ROOT}/tools/build/verify-installed-system.sh" --disk "$TARGET" >>"$LOG" 2>&1; then
  vsum=$(grep -m1 '^RESUMEN VERIFICACION' "$LOG")
  report PASS "verify_installed" "${vsum#RESUMEN VERIFICACION }"
else
  report FAIL "verify_installed" "controles fallidos — ver $(basename "$LOG")"
  grep -aE '^(FAIL|BLOCKED)' "$LOG" | tail -n 8 | tee -a /dev/null
  exit 1
fi

# --- 4. segundo arranque desde el disco instalado -------------------------
say ""
say "== PASO 4: arranque del disco instalado (UEFI/OVMF)"
VARS="${WORK}/OVMF_VARS-${STAMP}.fd"
cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS" 2>/dev/null || : > "$VARS"
: > "$CONSOLE"
qemu-system-x86_64 \
  -machine q35,accel=tcg -cpu max -smp 2 -m 2048 \
  -drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}" \
  -drive "if=pflash,format=raw,file=${VARS}" \
  -drive "if=virtio,format=raw,file=${TARGET}" \
  -netdev user,id=net0 -device virtio-net-pci,netdev=net0 \
  -nographic -no-reboot -serial mon:stdio \
  >>"$CONSOLE" 2>&1 &
QPID=$!
stop_qemu() { kill "$QPID" 2>/dev/null || true; wait "$QPID" 2>/dev/null || true; }
trap stop_qemu EXIT INT TERM

deadline=$(( $(date +%s) + TIMEOUT ))
while :; do
  if grep -qaE 'login:' "$CONSOLE"; then break; fi
  kill -0 "$QPID" 2>/dev/null || break
  [ "$(date +%s)" -ge "$deadline" ] && break
  sleep 3
done
stop_qemu
trap - EXIT INT TERM

clean() { sed -e 's/\x1b\[[0-9;]*[a-zA-Z]//g' -e 's/\r//g' "$CONSOLE" 2>/dev/null; }

# --- 5. comprobaciones de la secuencia de arranque -----------------------
say ""
say "== PASO 5: secuencia de arranque observada en la consola serie"
if clean | grep -qaE 'GNU GRUB|ORION OS .*\(.*\)'; then
  grub_ver=$(clean | grep -aoE 'GRUB version [0-9.]+' | head -n1)
  report PASS "grub_menu" "menú de GRUB visible (${grub_ver:-GRUB})"
else
  report FAIL "grub_menu" "no se vio el menú de GRUB en la consola"
fi
if clean | grep -qa 'Linux version'; then
  report PASS "kernel_boot" "$(clean | grep -ao 'Linux version [^ ]*' | head -n1)"
else
  report FAIL "kernel_boot" "el kernel no arrancó"
fi
# OJO: con `quiet` en la cmdline del kernel, systemd[1] no escribe su banner en
# ttyS0. Exigir sólo esa cadena daba FAIL con el sistema perfectamente arrancado
# (la corrida del 2026-12-10 llegó a `orion login:` y aun así reportaba
# "systemd no arrancó"). Se acepta cualquier prueba de que PID1 llegó a
# multi-user, y se dice cuál se usó.
if clean | grep -qa 'systemd\[1\]'; then
  report PASS "systemd" "systemd[1] inicializado"
elif clean | grep -qaE "${HOSTNAME_E2E} login:| login:"; then
  report PASS "systemd" "systemd arrancó (agetty lanzado por PID1: prompt de login en ttyS0)"
elif clean | grep -qaE 'Reached target|Started '; then
  report PASS "systemd" "systemd arrancó (unidades reportadas en consola)"
else
  report FAIL "systemd" "systemd no arrancó (sin banner, sin unidades y sin prompt de login)"
fi
if clean | grep -qaE 'Reached target .*(Multi-User|Graphical)|Started .*Login'; then
  report PASS "systemd_target" "$(clean | grep -aoE 'Reached target [A-Za-z -]+' | tail -n1)"
elif clean | grep -qaE "${HOSTNAME_E2E} login:| login:"; then
  report PASS "systemd_target" "multi-user alcanzado (getty en ttyS0 respondió)"
else
  report SKIPPED "systemd_target" "no se capturó el target final (consola truncada)"
fi
if clean | grep -qaE "${HOSTNAME_E2E} login:| login:"; then
  report PASS "login_prompt" "$(clean | grep -aoE "[A-Za-z0-9._-]+ login:" | tail -n1)"
else
  report FAIL "login_prompt" "sin prompt de login en el disco instalado"
fi
if clean | grep -qa 'nftables\|nft '; then
  report PASS "firewall_boot" "servicio de firewall referenciado en el arranque"
else
  report SKIPPED "firewall_boot" "el journal no se inspeccionó en vivo (se validó en la imagen)"
fi
if clean | grep -qa 'apparmor'; then
  report PASS "apparmor_boot" "apparmor presente en el arranque"
else
  report SKIPPED "apparmor_boot" "apparmor no apareció en la consola (se validó en la imagen)"
fi
# Sin errores fatales de arranque: un fallo bloqueante no deja llegar al login.
if clean | grep -qaE 'Failed to mount|Kernel panic|emergency mode'; then
  report FAIL "boot_errors" "$(clean | grep -aoE 'Kernel panic|Failed to mount [^ ]+|emergency mode' | head -n1)"
else
  report PASS "boot_errors" "sin panic/emergency/failed-mount en la consola"
fi

say ""
say "RESUMEN E2E PASS=${pass} FAIL=${fail} BLOCKED=${blocked} SKIPPED=${skipped}"
say "consola completa: ${CONSOLE}"
say "log: ${LOG}"
# El disco desechable se conserva para inspección; se borra con --clean (no implementado
# a propósito: la evidencia prima sobre el espacio en disco).
if [ "$fail" -gt 0 ] || [ "$blocked" -gt 0 ] || [ "$pass" -eq 0 ]; then
  say "E2E_RESULT=FAIL"
  exit 1
fi
say "E2E_RESULT=PASS"
exit 0
