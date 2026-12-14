#!/usr/bin/env bash
# Parchea la ISO NUEVA para que el kernel escriba al puerto serie.
#
# Situacion: la ISO de las 18:20 ya trae el enlace de sddm y /etc/environment con
# render por software, pero NO trae `console=ttyS0`. Consecuencia: la VM arranca,
# la pantalla queda en negro (1280x800, 1 solo color) y el serial solo muestra
# ISOLINUX. No hay forma de saber si sddm arranco, fallo, o si KWin no pudo
# pintar. Se esta diagnosticando a ciegas.
#
# Se parchean solo los archivos de arranque y se repackea con xorriso
# preservando BIOS/UEFI (`-boot_image any replay`): ~5 min, no 40.
set -uo pipefail

REPO="/mnt/c/ORION OS"
ISO_IN=$(ls -t "$REPO/out/"*.iso 2>/dev/null | head -1)
ISO_OUT=/root/orion-diag.iso
WORK=/tmp/patch-diag
MNT=$WORK/mnt
LOG=/root/patch-diag.log

[ -n "${ISO_IN:-}" ] || { echo "PARCHE=FAIL no hay ISO"; exit 2; }
CAB=$(dd if="$ISO_IN" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
[ "$CAB" = "CD001" ] || { echo "PARCHE=FAIL ISO origen invalida"; exit 2; }
echo "ISO_ORIGEN=$(basename "$ISO_IN") bytes=$(stat -c %s "$ISO_IN")"

rm -rf "$WORK" "$ISO_OUT"
mkdir -p "$MNT"
mount -o loop,ro "$ISO_IN" "$MNT" 2>/dev/null || { echo "PARCHE=FAIL montaje"; exit 1; }

PARCHES=0
for f in boot/syslinux/archiso_sys-linux.cfg loader/entries/01-archiso-linux.conf; do
  [ -f "$MNT/$f" ] || continue
  mkdir -p "$WORK/$(dirname "$f")"
  cp "$MNT/$f" "$WORK/$f"
  # console=ttyS0 + console=tty0: el log va AL SERIAL y tambien a la pantalla,
  # asi sddm sigue viendose en VNC.
  sed -i -e '/^APPEND /{/console=ttyS0/!s/$/ console=ttyS0,115200 console=tty0/}' \
         -e '/^options /{/console=ttyS0/!s/$/ console=ttyS0,115200 console=tty0/}' \
         "$WORK/$f"
  grep -q 'console=ttyS0' "$WORK/$f" && PARCHES=$((PARCHES + 1))
done
umount "$MNT"
rmdir "$MNT" 2>/dev/null || true

echo "ARCHIVOS_PARCHADOS=$PARCHES"
[ "$PARCHES" -ge 1 ] || { echo "PARCHE=FAIL nada parcheado"; exit 1; }

ARGS=()
for f in $(cd "$WORK" && find . -type f \( -name '*.cfg' -o -name '*.conf' \) | sed 's|^\./||'); do
  ARGS+=( -map "$WORK/$f" "/$f" )
done

echo "=== repack desacoplado ==="
: > "$LOG"
setsid nohup xorriso -indev "$ISO_IN" -outdev "$ISO_OUT" \
  -boot_image any replay "${ARGS[@]}" -commit >"$LOG" 2>&1 < /dev/null &
sleep 6

if pgrep -f xorriso >/dev/null 2>&1; then
  echo "REPACK=LANZADO pid=$(pgrep -f xorriso | head -1)"
  echo "Consultar con: tools/preview/estado-parche2.sh"
else
  echo "REPACK=FAIL"
  tail -10 "$LOG"
  exit 1
fi
