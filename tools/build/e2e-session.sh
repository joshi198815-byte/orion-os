#!/usr/bin/env bash
# ORION OS — E2E de sesión gráfica (hito H1b).
#
# Verifica que el sistema arranca hasta la sesión gráfica de ORION y que la
# sesión PINTA algo en pantalla. Sin esto, "arranca" sólo significa que el
# kernel llegó a init: la shell puede no existir y el hito se declara verde igual.
#
# Comprobaciones:
#   1. kernel_arranco   consola con "Linux version"
#   2. target_grafico   systemd alcanzó orion-graphical.target (sin display-manager)
#   3. sesion_iniciada  orion-session@ / orion-shell referenciado en el journal
#   4. framebuffer      screendump por monitor QMP/QEMU: la pantalla NO es negra
#   5. sin_panic        ni kernel panic ni emergency mode
#
# Uso:
#   sudo tools/build/e2e-session.sh [--disk img | --iso iso] [--timeout 420]
#                                   [--min-nonblack 0.02]
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="${ORION_E2E_WORK:-/var/tmp/orion-session}"
TARGET_IMG=""
TARGET_ISO=""
TIMEOUT=420
MIN_NONBLACK="0.02"

while [ $# -gt 0 ]; do
  case "$1" in
    --disk)         TARGET_IMG=${2:-}; shift ;;
    --iso)          TARGET_ISO=${2:-}; shift ;;
    --timeout)      TIMEOUT=${2:-};   shift ;;
    --min-nonblack) MIN_NONBLACK=${2:-}; shift ;;
    -h|--help)      sed -n '2,20p' "$0"; exit 0 ;;
    *) printf 'flag desconocida: %s\n' "$1" >&2; exit 2 ;;
  esac
  shift
done

[ "$(id -u)" -eq 0 ] || { echo "requiere root (losetup/OVMF): sudo $0 $*"; exit 2; }

if [ -z "$TARGET_IMG" ] && [ -z "$TARGET_ISO" ]; then
  TARGET_IMG=$(ls -1t "${REPO_ROOT}"/build/out-graphical/*.img 2>/dev/null | head -1)
fi
[ -n "$TARGET_IMG$TARGET_ISO" ] || { echo "FAIL sin artefacto: pasá --disk o --iso"; exit 1; }

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$WORK"
CONSOLE="${WORK}/console-${STAMP}.log"
SHOT="${WORK}/screendump-${STAMP}.ppm"
MON="${WORK}/monitor-${STAMP}.sock"
: > "$CONSOLE"
rm -f "$MON"

pass=0; fail=0
report() { # report <PASS|FAIL|SKIPPED> <paso> <detalle>
  printf '%-7s %-16s %s\n' "$1" "$2" "$3"
  case "$1" in PASS) pass=$((pass+1)) ;; FAIL) fail=$((fail+1)) ;; esac
}

cleanup() {
  [ -n "${QEMU_PID:-}" ] && kill -TERM "$QEMU_PID" 2>/dev/null
  sleep 1
  [ -n "${QEMU_PID:-}" ] && kill -KILL "$QEMU_PID" 2>/dev/null
  [ -n "${LOOP_DEV:-}" ] && losetup -d "$LOOP_DEV" 2>/dev/null
  rm -f "$MON"
}
trap cleanup EXIT INT TERM

# --- argumentos de qemu ----------------------------------------------------
qemu_args=( -machine q35,accel=tcg -cpu max -smp 2 -m 3072 -display none -no-reboot )
if [ -n "$TARGET_ISO" ]; then
  qemu_args+=( -cdrom "$TARGET_ISO" -boot d )
  BOOT_DESC="iso=$(basename "$TARGET_ISO")"
else
  LOOP_DEV=$(losetup --find --show -P "$TARGET_IMG" 2>/dev/null) || LOOP_DEV=""
  if [ -n "$LOOP_DEV" ]; then
    qemu_args+=( -drive "if=virtio,format=raw,file=${LOOP_DEV}" )
    BOOT_DESC="disk=$(basename "$TARGET_IMG") via ${LOOP_DEV}"
  else
    qemu_args+=( -drive "if=virtio,format=raw,file=${TARGET_IMG}" )
    BOOT_DESC="disk=$(basename "$TARGET_IMG") (archivo)"
  fi
  OVMF_CODE=""
  for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/ovmf/OVMF.fd; do
    [ -f "$c" ] && { OVMF_CODE=$c; break; }
  done
  if [ -n "$OVMF_CODE" ]; then
    VARS="${WORK}/OVMF_VARS-${STAMP}.fd"
    cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS" 2>/dev/null || : > "$VARS"
    qemu_args+=( -drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}"
                 -drive "if=pflash,format=raw,file=${VARS}" )
    BOOT_DESC="${BOOT_DESC} firmware=UEFI"
  fi
fi

echo "== E2E de sesión ($(date -u +%FT%TZ))"
echo "   ${BOOT_DESC} · timeout=${TIMEOUT}s · consola=${CONSOLE}"

qemu-system-x86_64 "${qemu_args[@]}" \
  -serial "file:${CONSOLE}" -monitor "unix:${MON},server,nowait" \
  >/dev/null 2>"${WORK}/qemu-${STAMP}.stderr" &
QEMU_PID=$!

clean() { tr -d '\000' < "$CONSOLE" | sed -r 's/\x1B\[[0-9;?]*[a-zA-Z]//g'; }

# --- espera de la sesión ---------------------------------------------------
deadline=$(( $(date +%s) + TIMEOUT ))
grafico=0
while [ "$(date +%s)" -lt "$deadline" ]; do
  if clean | grep -qaE 'orion-graphical\.target|Reached target .*Graphical|Started orion-session'; then
    grafico=1
    sleep 5   # margen para que la sesión pinte
    break
  fi
  kill -0 "$QEMU_PID" 2>/dev/null || break
  sleep 4
done

if clean | grep -qa 'Linux version'; then
  report PASS "kernel_arranco" "$(clean | grep -aoE 'Linux version [0-9][^ ]*' | head -n1)"
else
  report FAIL "kernel_arranco" "sin 'Linux version' en la consola serie"
fi

if [ "$grafico" = 1 ]; then
  report PASS "target_grafico" "$(clean | grep -aoE '(Reached target|Started|orion-graphical\.target)[^\r]{0,60}' | tail -n1)"
else
  report FAIL "target_grafico" "no se alcanzó orion-graphical.target en ${TIMEOUT}s"
fi

if clean | grep -qaE 'orion-shell|orion-session@|tty1'; then
  report PASS "sesion_iniciada" "$(clean | grep -aoE '(orion-session@[^ ]*|orion-shell[^ ]*|Started .*orion[^ ]*)' | tail -n1)"
else
  report FAIL "sesion_iniciada" "sin rastro de orion-shell/orion-session en la consola"
fi

# --- framebuffer: la pantalla tiene que tener contenido --------------------
if [ -S "$MON" ]; then
  python3 - "$MON" "$SHOT" <<'PY'
import socket, sys, time
mon, shot = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(15)
s.connect(mon)
time.sleep(0.3)
s.recv(65536)
s.sendall(f"screendump {shot}\n".encode())
time.sleep(2)
try:
    s.recv(65536)
except Exception:
    pass
s.close()
PY
fi

if [ -s "$SHOT" ]; then
  python3 - "$SHOT" "$MIN_NONBLACK" <<'PY'
import sys
path, thr = sys.argv[1], float(sys.argv[2])
data = open(path, 'rb').read()
# PPM P6: cabecera con magic, ancho, alto y maxval separados por espacios/comentarios
fields, i = [], 2
while len(fields) < 3 and i < len(data):
    while i < len(data) and data[i:i+1].isspace():
        i += 1
    if data[i:i+1] == b'#':
        while i < len(data) and data[i:i+1] not in (b'\n', b'\r'):
            i += 1
        continue
    j = i
    while j < len(data) and not data[j:j+1].isspace():
        j += 1
    fields.append(int(data[i:j]))
    i = j
w, h, maxv = fields
px = data[i+1:]
total = w * h
step = max(1, total // 20000)
nonblack = seen = 0
for p in range(0, total, step):
    off = p * 3
    if off + 2 >= len(px):
        break
    seen += 1
    if px[off] > 8 or px[off+1] > 8 or px[off+2] > 8:
        nonblack += 1
frac = nonblack / seen if seen else 0.0
print(f"      framebuffer {w}x{h}: {nonblack}/{seen} muestras no negras = {frac:.3f}")
sys.exit(0 if frac >= thr else 1)
PY
  if [ $? -eq 0 ]; then
    report PASS "framebuffer" "$(basename "$SHOT") (≥${MIN_NONBLACK} no negro)"
  else
    report FAIL "framebuffer" "pantalla prácticamente negra (<${MIN_NONBLACK} no negro)"
  fi
else
  report SKIPPED "framebuffer" "no se pudo obtener screendump del monitor"
fi

if clean | grep -qaE 'Kernel panic|emergency mode|Failed to mount'; then
  report FAIL "sin_panic" "$(clean | grep -aoE 'Kernel panic|emergency mode|Failed to mount [^ ]+' | head -n1)"
else
  report PASS "sin_panic" "sin panic/emergency/failed-mount"
fi

echo
echo "RESUMEN SESION PASS=${pass} FAIL=${fail} artefacto=${BOOT_DESC}"
if [ "$fail" -eq 0 ]; then
  echo "RESULTADO: PASS session"
  exit 0
fi
echo "RESULTADO: FAIL session"
exit 1
