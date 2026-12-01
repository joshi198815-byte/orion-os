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
EXPECT=${ORION_EXPECT:-b3f85e480ca54b1a6ed314d1fe7dd95aff5b4e1861655f689752d50d16d02469}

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
# GPU del invitado. virtio-vga en QEMU/TCG entrega el nodo /dev/dri/card0
# pero el kernel niega los dumb buffers GEM que KWin pide
# (DRM_IOCTL_MODE_CREATE_DUMB: Permission denied), asi que kwin_wayland_drm
# no puede componer y la sesion cae al backend virtual. VGA std (bochs-drm)
# si soporta dumb buffers bajo TCG: es la unica forma de ejercitar el camino
# DRM real de la sesion en el laboratorio.
GPU_ARGS=(-vga std)
case "${ORION_GPU:-std}" in
  virtio) GPU_ARGS=(-device virtio-vga,id=gpu0) ;;
  # Prueba controlada VirGL (autorizacion sobre 97b5f38): unico camino que
  # habilita el backend GL. El default del laboratorio sigue siendo VGA std
  # (bochs-drm), asi que sin ORION_GPU=virtio-gl nada cambia respecto del
  # arranque ya validado. Lo selecciona .jarvis/scripts/virgl-run-once.sh.
  # virtio-vga-gl NO expone la propiedad gl=<bool> en QEMU 10.2.1 (evidencia
  # preflight DEVICE_GL): el backend GL es inherente al dispositivo. Quien
  # habilita el contexto es -display <backend>,gl=on.
  virtio-gl|virtio-vga-gl|gl)
      GPU_ARGS=(-device virtio-vga-gl,id=gpu0)
      case "$DISP" in
        gtk|sdl) DISP="$DISP,gl=on" ;;
        *) : ;;
      esac ;;
  std|stdvga|*) GPU_ARGS=(-vga "${ORION_GPU:-std}") ;;
esac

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
