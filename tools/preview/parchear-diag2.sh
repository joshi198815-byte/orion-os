#!/usr/bin/env bash
# Parchea con console=ttyS0 la ISO NUEVA que se esta probando.
#
# Por que: la ISO verificada (16/16 OK) arranca y cambia a 1280x800, pero la
# captura da 1 SOLO COLOR. El serial no muestra nada porque el cmdline no tiene
# `console=ttyS0`: el log del kernel va a la VGA y no queda registrado. Sin ese
# log no se puede saber si sddm arranco, si Xorg fallo o si KWin no pinto.
#
# Se parchean solo los archivos de arranque y se repackea con xorriso
# preservando BIOS/UEFI. Resultado: /root/orion-diag2.iso
set -uo pipefail

ISO_IN="${1:-/root/orion-out/orion-os-0.2.0-x86_64.iso}"
ISO_OUT=/root/orion-diag2.iso
WORK=/tmp/patch-diag2
MNT=$WORK/mnt
LOG=/root/patch-diag2.log

[ -f "$ISO_IN" ] || { echo "PARCHE=FAIL falta $ISO_IN"; exit 2; }
CAB=$(dd if="$ISO_IN" bs=1 skip=32769 count=5 2>/dev/null | tr -d '\0')
[ "$CAB" = "CD001" ] || { echo "PARCHE=FAIL ISO origen invalida ([$CAB])"; exit 2; }
echo "ISO_ORIGEN=$(basename "$ISO_IN") bytes=$(stat -c %s "$ISO_IN")"

rm -rf "$WORK" "$ISO_OUT"
mkdir -p "$MNT"
mount -o loop,ro "$ISO_IN" "$MNT" 2>/dev/null || { echo "PARCHE=FAIL montaje"; exit 1; }

PARCHES=0
for f in boot/syslinux/archiso_sys-linux.cfg loader/entries/01-archiso-linux.conf; do
  [ -f "$MNT/$f" ] || continue
  mkdir -p "$WORK/$(dirname "$f")"
  cp "$MNT/$f" "$WORK/$f"
  # console=ttyS0 Y console=tty0: log al serial Y a la pantalla, asi sddm se
  # sigue viendo por VNC y ademas queda el diagnostico por escrito.
  sed -i -e '/^APPEND /{/console=ttyS0/!s/$/ console=ttyS0,115200 console=tty0/}' \
         -e '/^options /{/console=ttyS0/!s/$/ console=ttyS0,115200 console=tty0/}' \
         "$WORK/$f"
  grep -q 'console=ttyS0' "$WORK/$f" && PARCHES=$((PARCHES + 1))
done
umount "$MNT"; rmdir "$MNT" 2>/dev/null || true

echo "ARCHIVOS_PARCHADOS=$PARCHES"
[ "$PARCHES" -ge 1 ] || { echo "PARCHE=FAIL nada parcheado"; exit 1; }

ARGS=()
for f in $(cd "$WORK" && find . -type f \( -name '*.cfg' -o -name '*.conf' \) | sed 's|^\./||'); do
  ARGS+=( -map "$WORK/$f" "/$f" )
done

: > "$LOG"
setsid nohup xorriso -indev "$ISO_IN" -outdev "$ISO_OUT" \
  -boot_image any replay "${ARGS[@]}" -commit >"$LOG" 2>&1 < /dev/null &
sleep 8

if pgrep -f xorriso >/dev/null 2>&1; then
  echo "REPACK=LANZADO pid=$(pgrep -f xorriso | head -1)"
else
  echo "REPACK=FAIL"
  tail -10 "$LOG"
  exit 1
fi
