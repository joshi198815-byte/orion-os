#!/usr/bin/env bash
# ORION OS — verificación de punta a punta del backend DRM de la sesión.
#
# Responde una sola pregunta, con evidencia y sin GL de por medio:
#   ¿kwin_wayland crea contexto GBM/EGL sobre /dev/dri/card0 y compone?
#
# Método (no depende de que el host tenga GPU):
#   1. Aplica el lanzador de sesión del repo dentro de la copia de trabajo.
#   2. Arranca QEMU/TCG con `-vga std` (bochs-drm: la GPU virtual que NO tiene
#      driver DRI en Mesa y por eso reproducía el fallo original).
#   3. Espera la sesión y pide un screendump por QMP (formato PPM).
#   4. Lee session.log/kwin.log del guest por debugfs (sin montar el ext4).
#   5. Veredicto: compositor vivo + frame con contenido + sin error de contexto.
#
# Uso: sudo ./tools/testing/check-session-drm.sh [--keep]
# Sale 0 solo si los tres criterios se cumplen.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
LAB=${ORION_LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
OUT=$LAB/logs/drm-root
IMG=${ORION_IMG:-$RT/orion-os-test.img}
ROOT_OFF=${ORION_ROOT_OFF:-537919488}
MNT=$RT/root
SER=$OUT/serial.log
QMP=$OUT/qmp.sock
QLOG=$OUT/qemu.log
SHOT=$OUT/frame.ppm
REP=$OUT/report.txt
WAIT=${ORION_WAIT:-240}

mkdir -p "$OUT" "$MNT"
: > "$REP"
say() { printf '%s\n' "$*" | tee -a "$REP"; }
verdict() { say ""; say "VEREDICTO=$1"; say "EVIDENCIA=$REP"; exit "$2"; }

say "=== CHECK_SESSION_DRM begin $(date -Is) ==="
say "repo    $REPO"
say "imagen  $IMG"
[ -f "$IMG" ] || { say "FATAL: no existe la copia de trabajo"; verdict SETUP_FAIL 2; }
say "sha256  $(sha256sum "$IMG" | awk '{print $1}')"

# --- 1. aplicar el lanzador de sesión del repo en la copia de trabajo --------
mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null
if ! mount -o rw,loop,offset=$ROOT_OFF "$IMG" "$MNT"; then
    say "FATAL: no se pudo montar la copia en $MNT"
    verdict MOUNT_FAIL 2
fi
trap 'mountpoint -q "$MNT" && umount -l "$MNT" 2>/dev/null' EXIT
install -m 0755 "$REPO/desktop/session/orion-session" "$MNT/usr/bin/orion-session" \
    && say "stage   orion-session -> /usr/bin/orion-session ($(wc -c < "$MNT/usr/bin/orion-session") B)"
install -m 0755 "$REPO/desktop/session/orion-session-shell" "$MNT/usr/bin/orion-session-shell" \
    && say "stage   orion-session-shell -> /usr/bin/orion-session-shell"

# kernel/initrd de la propia imagen (se reutilizan si ya están extraídos)
if [ ! -s "$RT/vmlinuz" ] || [ ! -s "$RT/initrd.img" ]; then
    KV=$(ls -1 "$MNT/boot"/vmlinuz-* 2>/dev/null | sort -V | tail -1)
    KI=$(ls -1 "$MNT/boot"/initrd.img-* 2>/dev/null | sort -V | tail -1)
    [ -n "$KV" ] && cp -f "$KV" "$RT/vmlinuz"
    [ -n "$KI" ] && cp -f "$KI" "$RT/initrd.img"
fi
say "kernel  $(stat -c %s "$RT/vmlinuz" 2>/dev/null || echo '?') B"
say "initrd  $(stat -c %s "$RT/initrd.img" 2>/dev/null || echo '?') B"
umount -l "$MNT" 2>/dev/null
trap - EXIT

# --- 2. arranque: la GPU que reproducía el fallo (-vga std => bochs-drm) -----
# La imagen solo admite un QEMU a la vez (write lock). Un QEMU residual de
# cualquier corrida anterior deja este arranque sin poder abrir el disco, y el
# sintoma es un serial.log vacio: se mata por ruta de imagen, no por nombre.
pkill -f 'qemu-system-x86_64 .*orion-os-test.img' 2>/dev/null
sleep 2
rm -f "$QMP" "$SER" "$SHOT"
APPEND="root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 \
systemd.unit=orion-graphical.target systemd.show_status=1 loglevel=7 panic=10"
QEMU_CMD=(qemu-system-x86_64
  -name orion-drmroot
  -machine q35,accel=tcg -cpu max -smp 2 -m 3072
  -kernel "$RT/vmlinuz" -initrd "$RT/initrd.img" -append "$APPEND"
  -drive file="$IMG",format=raw,if=none,id=d0,cache=${ORION_CACHE:-unsafe}
  -device virtio-blk-pci,drive=d0
  -vga std
  -display none
  -serial file:"$SER"
  -qmp unix:"$QMP",server=on,wait=off
  -monitor none
  -no-reboot
)
printf '%s\n' "${QEMU_CMD[*]}" > "$OUT/qemu-cmd.txt"
say "qemu    ${QEMU_CMD[*]}"
setsid nohup "${QEMU_CMD[@]}" </dev/null >"$QLOG" 2>&1 &
for _ in $(seq 1 30); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || { say "FATAL: QMP no apareció"; tail -20 "$QLOG" | sed 's/^/  qemu| /' | tee -a "$REP"; verdict QMP_FAIL 3; }
sleep 3
if grep -qaE 'Failed to get "write" lock|could not open disk|Is another process' "$QLOG" 2>/dev/null; then
    say "FATAL: la imagen está en uso por otro QEMU"; tail -5 "$QLOG" | sed 's/^/  qemu| /' | tee -a "$REP"
    pkill -f 'qemu-system-x86_64 .*orion-os-test.img' 2>/dev/null
    verdict IMG_LOCK_FAIL 3
fi
say "qmp     listo"

qmp() { python3 - "$QMP" "$@" <<'PY'
import json, socket, sys, time
sock, cmd = sys.argv[1], sys.argv[2]
args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(15); s.connect(sock)
f = s.makefile("rw")
f.readline()
for _ in range(3):
    f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n"); f.flush()
    try:
        line = f.readline()
    except Exception:
        line = ""
    if "return" in line:
        break
    time.sleep(0.2)
f.write(json.dumps({"execute": cmd, "arguments": args}) + "\n"); f.flush()
print(f.readline().strip())
s.close()
PY
}

# --- 3. esperar la sesión y capturar el framebuffer -------------------------
deadline=$(( $(date +%s) + WAIT ))
alive=0
while [ "$(date +%s)" -lt "$deadline" ]; do
    if grep -qa 'orion-session: deteccion DRM finalizada' "$SER" 2>/dev/null; then
        # margen para que el compositor cree la superficie y el shell dibuje
        sleep 25; alive=1; break
    fi
    grep -qa 'login:' "$SER" 2>/dev/null && sleep 20 && alive=1 && break
    sleep 5
done
say "boot    $( [ "$alive" = 1 ] && echo 'sesion detectada' || echo 'sin marca de sesion en consola') tras $(( WAIT - (deadline - $(date +%s)) ))s"
say "qmp_screendump $(qmp screendump "{\"filename\":\"$SHOT\",\"format\":\"ppm\"}" | tee -a "$REP")"
sleep 3
qmp quit >/dev/null 2>&1
sleep 3
pkill -f 'qemu-system-x86_64 .*orion-drmroot' 2>/dev/null
sleep 1

# --- 4. leer los logs del guest sin montar (debugfs sobre la partición) -----
guest_cat() {
    debugfs -R "cat $1" "$IMG?offset=$ROOT_OFF" 2>/dev/null
}
SLOG=$(guest_cat /home/orion/.local/state/orion/session.log)
KLOG=$(guest_cat /home/orion/.local/state/orion/kwin.log)
say ""
say "--- session.log (guest) ---"
printf '%s\n' "$SLOG" | sed 's/^/  s| /' | tee -a "$REP"
say "--- kwin.log (guest) ---"
printf '%s\n' "$KLOG" | sed 's/^/  k| /' | tee -a "$REP"

# --- 5. veredicto -----------------------------------------------------------
fail=0
printf '%s' "$SLOG" | grep -qa 'inicio de sesion grafica' || { say "FAIL  la sesion no arranco"; fail=1; }
if printf '%s' "$SLOG" | grep -qa 'kwin_wayland termino con estado 0'; then
    say "FAIL  el compositor termino (la sesion no quedo viva)"; fail=1
fi
if printf '%s' "$KLOG" | grep -qaE 'Failed to create GBM|EGL_BAD_PARAMETER|No render nodes|Failed to create EGL|gbm_create_device'; then
    say "FAIL  el compositor no pudo crear el contexto GBM/EGL"; fail=1
else
    say "PASS  sin errores de contexto GBM/EGL en kwin.log"
fi
case "$(printf '%s' "$SLOG" | sed -n 's/.*backend elegido: \([a-z]*\).*/\1/p' | tail -1)" in
    virtual) say "FAIL  la sesion cayo al backend virtual (el DRM no compuso)"; fail=1 ;;
esac

COLORS=$(python3 - "$SHOT" <<'PY'
import sys
try:
    data = open(sys.argv[1], "rb").read()
except Exception:
    print("no-shot"); raise SystemExit
# P6 = binario; cabecera: magic, w, h, maxval (comentarios con #)
if not data.startswith(b"P6"):
    print("bad-format"); raise SystemExit
parts, i = [], 0
while len(parts) < 4:
    while data[i:i+1].isspace(): i += 1
    if data[i:i+1] == b"#":
        while data[i:i+1] not in (b"\n", b""): i += 1
        continue
    j = i
    while not data[j:j+1].isspace(): j += 1
    parts.append(data[i:j]); i = j
i += 1
w, h = int(parts[1]), int(parts[2])
px = data[i:]
step = max(1, (w * h) // 20000)
seen = set()
for k in range(0, w * h, step):
    o = k * 3
    if o + 2 < len(px):
        seen.add(px[o:o+3])
print(f"{w}x{h} colores={len(seen)}")
PY
)
say "frame   $COLORS"
NCOL=$(printf '%s' "$COLORS" | sed -n 's/.*colores=\([0-9]*\).*/\1/p')
if [ -z "$NCOL" ] || [ "$NCOL" -lt 20 ]; then
    say "FAIL  el framebuffer no tiene contenido (pantalla uniforme: no compuso)"; fail=1
else
    say "PASS  el framebuffer tiene contenido dibujado ($NCOL colores)"
fi

[ "$fail" -eq 0 ] && verdict PASS_SESSION_DRM 0
verdict FAIL_SESSION_DRM 1
