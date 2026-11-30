#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: estado del arranque en curso (solo lectura).
# No arranca ni mata nada. Resume hitos del serial y procesos vivos.
set -uo pipefail
LAB=/var/tmp/orion-lab
LOGS=$LAB/logs
RT=$LAB/runtime

SER=${1:-}
[ -n "$SER" ] || SER=$(ls -1t "$LOGS"/serial*.log 2>/dev/null | head -1)

echo "== ORION lab status $(date -Is) =="
echo "serial analizado: ${SER:-<ninguno>}"
echo

echo "== procesos QEMU vivos =="
if pgrep -af qemu-system-x86_64 >/dev/null 2>&1; then
  pgrep -af qemu-system-x86_64
else
  echo "  (ninguno)"
fi
echo

if [ -z "${SER:-}" ] || [ ! -f "$SER" ]; then
  echo "FATAL: no hay serial.log"; exit 2
fi

SZ=$(stat -c %s "$SER")
MT=$(stat -c %y "$SER")
echo "== serial: $SZ bytes, modificado $MT =="
echo

echo "== hitos (busqueda literal en el serial) =="
hit() { if grep -qaF "$2" "$SER"; then echo "  OK    $1"; else echo "  --    $1"; fi; }
hit "kernel: Linux version"          "Linux version"
hit "kernel: EFI stub"               "EFI stub"
hit "systemd: arranque"              "systemd[1]"
hit "systemd: reached multi-user"    "Reached target multi-user.target"
hit "systemd: reached graphical"     "Reached target graphical.target"
hit "getty"                          "getty"
hit "prompt login:"                  "login:"
hit "orion-session"                  "orion-session"
hit "kwin_wayland"                   "kwin_wayland"
hit "orion-shell"                    "orion-shell"
hit "pam: sesion abierta"            "session opened"
hit "kernel panic"                   "Kernel panic"
hit "systemd failed units"           "Failed to start"
echo

echo "== unidades fallidas citadas en el serial =="
grep -aoE 'Failed to start [^.]*' "$SER" | sort -u | head -20 || echo "  (ninguna)"
echo

echo "== ultimas 50 lineas del serial =="
tail -50 "$SER" | sed 's/\r//'
echo
echo "== fin status =="
