#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: arranque grafico real (QEMU + TCG + virtio-gpu)
# sobre la COPIA DE TRABAJO, entrando directo a orion-graphical.target para
# forzar la sesion Wayland (sin display-manager ni login interactivo).
# Evidencia: consola serie + capturas del framebuffer por QMP.
set -uo pipefail

LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
IMG=$RT/orion-os-test.img
QMP=$RT/qmp.sock
SER=$LOGS/serial-c.log
QLOG=$LOGS/qemu-c.log
REP=$LOGS/scenario-c-report.txt
# cache=none (antes writeback): con writeback la evidencia de la sesion se
# quedaba en el page cache del host y se perdia si el guest no apagaba limpio.
# cache=none escribe directo en la imagen, asi el diagnostico por debugfs es
# fiable incluso cuando hay que matar QEMU.
#
# La copia de trabajo puede estar STAGED (fix de la unidad aplicado). En ese caso
# el sha esperado es el del sidecar $IMG.sha256 producido por el staging; el
# original pristino siguen sin tocarse.
# Sin pin hardcodeado: un SHA fijo caduca en el primer rebuild legitimo y
# convierte el chequeo en 'solo pasa con la imagen vieja'. Si hay sidecar,
# manda el sidecar; si no, se avisa y no se puede verificar.
EXPECT=${ORION_EXPECT:-}

ROOT_OFF=537919488
ROOT_MNT=$RT/root
DISP=${ORION_DISP:-gtk}

mkdir -p "$LOGS" "$SHOTS" "$ROOT_MNT"

[ -f "$IMG" ] || { echo "FATAL: falta la copia de trabajo"; exit 2; }
H=$(sha256sum "$IMG" | awk '{print $1}')
if [ -z "${ORION_EXPECT:-}" ] && [ -f "$IMG.sha256" ]; then
  EXPECT=$(awk '{print $1}' "$IMG.sha256")
fi
[ "$H" = "$EXPECT" ] || { echo "FATAL: la copia no coincide con el sha esperado ($H != $EXPECT)"; exit 3; }
echo "OK: copia de trabajo verificada contra sha $EXPECT"

pkill -f "qemu-system-x86_64 .*orion-os-test.img" 2>/dev/null
sleep 1
rm -f "$QMP" "$SER"

# --- kernel/initrd: se reutilizan si ya se extrajeron (los loop mounts cuelgan
# en WSL y dejan /dev/loop* residuales); si no, se extraen en solo lectura. ---
if [ -s "$RT/vmlinuz" ] && [ -s "$RT/initrd.img" ]; then
  echo "kernel/initrd: reutilizados de $RT"
else
  mount -o ro,loop,offset=$ROOT_OFF "$IMG" "$ROOT_MNT" || { echo "FATAL: mount ro de la copia"; exit 4; }
  KV=$(ls -1 "$ROOT_MNT/boot"/vmlinuz-* 2>/dev/null | sort -V | tail -1)
  KI=$(ls -1 "$ROOT_MNT/boot"/initrd.img-* 2>/dev/null | sort -V | tail -1)
  cp -f "$KV" "$RT/vmlinuz" && cp -f "$KI" "$RT/initrd.img"
  umount "$ROOT_MNT"
fi
echo "kernel:  $RT/vmlinuz ($(stat -c %s "$RT/vmlinuz") B)"
echo "initrd:  $RT/initrd.img ($(stat -c %s "$RT/initrd.img") B)"

cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$RT/OVMF_VARS.fd" 2>/dev/null || true

APPEND="root=LABEL=ORIONROOT ro console=tty0 console=ttyS0,115200 \
systemd.unit=orion-graphical.target systemd.show_status=1 \
systemd.log_level=info loglevel=7 panic=10"

echo "== arranque $(date -Is) =="
# GPU del guest. Referencia del laboratorio (P0/P1): virtio-gpu-pci con EDID
# 1280x800. Medido in-guest el 2026-12-01:
#   virtio-gpu-pci,edid=on,xres=1280,yres=800 -> FB=1280x800
#   virtio-vga,edid=on,xres=1280,yres=800     -> FB=640x480 (head VGA legacy)
#   -vga std (bochs-drm)                      -> sin scanout (negro)
# Ver docs/roadmap/LAB-CONFIG-REFERENCIA.md § "Por qué el scanout quedaba en 640x480".
GPU_ARGS=(-device virtio-gpu-pci,edid=on,xres="${ORION_XRES:-1280}",yres="${ORION_YRES:-800}")
case "${ORION_GPU:-ref}" in
  # virtio-vga: NO es la referencia. Sirve solo para reproducir el fallback a
  # 640x480, que es el bug que la referencia evita.
  # virtio|virtio-vga) GPU_ARGS=(-device virtio-vga,id=gpu0) ;;
  # virtio-vga es la unica GPU del laboratorio que combina (a) backend DRM real
  # de KWin -necesario para que el escritorio se componga- y (b) scanout legible
  # por `screendump` de QMP. virtio-gpu-pci compone pero el dump sale negro, y
  # -vga std no expone render node. Medido 2026-12-09:
  # docs/evidence/desktop-mvp/t2-sesion/frame-virtio-vga.png (escritorio real).
  # El EDID se mantiene para no volver al head legacy de 640x480.
  virtio|virtio-vga) GPU_ARGS=(-device virtio-vga,id=gpu0,edid=on,xres="${ORION_XRES:-1280}",yres="${ORION_YRES:-800}") ;;
  # Prueba controlada VirGL (autorizacion sobre 97b5f38): unico camino que
  # habilita el backend GL. Lo selecciona .jarvis/scripts/virgl-run-once.sh.
  # virtio-vga-gl NO expone la propiedad gl=<bool> en QEMU 10.2.1 (evidencia
  # preflight DEVICE_GL): el backend GL es inherente al dispositivo. Quien
  # habilita el contexto es -display <backend>,gl=on.
  virtio-gl|virtio-vga-gl|gl)
      GPU_ARGS=(-device virtio-vga-gl,id=gpu0)
      case "$DISP" in
        gtk|sdl) DISP="$DISP,gl=on" ;;
        *) : ;;
      esac ;;
  # -vga std queda PROHIBIDO como referencia: bochs-drm no expone render node,
  # la sesion cae a kwin_wayland --virtual y el framebuffer sale negro.
  std|stdvga) GPU_ARGS=(-vga std) ;;
  ref|*) : ;;
esac

# El repo del host compartido por 9p: editar QML en C:\ORION OS y verlo en el
# guest sin reconstruir la imagen. `security_model=none` evita que QEMU intente
# mapear uids de NTFS; `multidevs=remap` permite un solo export con varios
# subvolumenes. El guest lo monta con tools/lab/guest-mount-share.sh.
SHARE_ARGS=()
if [ "${ORION_SHARE:-0}" = "1" ]; then
  # Staging angosto: exportar el repo completo cuelga el mount 9p (drvfs +
  # build/ con GB: el serial deja de crecer en "Starting orion-share").
  REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
  SHARE_PATH="${ORION_SHARE_PATH:-$REPO_DIR/.jarvis/share}"
  [ -d "$SHARE_PATH" ] || bash "$REPO_DIR/tools/lab/stage-share.sh" >/dev/null 2>&1
  [ -d "$SHARE_PATH" ] || { echo "FATAL: no existe $SHARE_PATH para compartir"; exit 6; }
  SHARE_ARGS=(-virtfs "local,path=$SHARE_PATH,mount_tag=orionrepo,security_model=none,multidevs=remap")
  echo "share: 9p $SHARE_PATH -> mount_tag=orionrepo"
fi

echo "append: $APPEND"
echo "display: $DISP ; gpu: ${ORION_GPU:-std} ; accel: tcg"

QEMU_CMD=(qemu-system-x86_64
  -name orion-c
  -machine q35,accel=tcg
  -cpu max -smp "${ORION_SMP:-2}" -m "${ORION_MEM:-3072}"
  -kernel "$RT/vmlinuz" -initrd "$RT/initrd.img" -append "$APPEND"
  -drive file="$IMG",format=raw,if=none,id=d0,cache=${ORION_CACHE:-none}
  -device virtio-blk-pci,drive=d0
  "${GPU_ARGS[@]}"
  -display "$DISP"
  -device qemu-xhci -device usb-tablet -device usb-kbd
  ${SHARE_ARGS[@]+"${SHARE_ARGS[@]}"}
  -serial file:"$SER"
  -qmp unix:"$QMP",server=on,wait=off
  -monitor none
)
# El comando que se registra es exactamente el que se ejecuta (el append lleva
# continuaciones de linea: se aplana para que sea copiable tal cual).
QEMU_CMD_ONE=$(printf '%s ' "${QEMU_CMD[@]}" | tr '\n' ' ' | tr -s ' ')
printf '%s\n' "$QEMU_CMD_ONE" > "$LOGS/qemu-c-cmd.txt"
echo "comando: $QEMU_CMD_ONE"

setsid nohup "${QEMU_CMD[@]}" </dev/null >"$QLOG" 2>&1 &

for _ in $(seq 1 40); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || { echo "FATAL: QMP no aparecio"; tail -30 "$QLOG"; exit 5; }
echo "QMP listo: $QMP"
echo "pid: $(pgrep -f 'qemu-system-x86_64 .*orion-c' | head -1)"
echo "== fin arranque =="
