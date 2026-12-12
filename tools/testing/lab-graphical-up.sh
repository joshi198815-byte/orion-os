#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: arranque grafico sobre copia prístina verificada.
# Crea (si falta) la copia de trabajo desde la imagen original /mnt/c, verifica
# el sha256 antes y despues, arranca QEMU en TCG + WSLg (display gtk) y deja
# QMP + serial + capturas en /var/tmp/orion-lab/logs.
# NO modifica la imagen original.
set -uo pipefail

# Imagen: build/out por defecto (out-graphical ya no existe) y el sha se lee
# del sidecar que escribe build-disk-image.sh, no de un pin a mano.
SRC="${ORION_IMG:-/mnt/c/ORION OS/build/out/orion-os-0.1.0-amd64.img}"
[ -f "$SRC" ] || SRC="/mnt/c/ORION OS/build/out-graphical/orion-os-0.1.0-amd64.img"
EXPECT="${ORION_EXPECT_SHA:-$(cut -d' ' -f1 "$SRC.sha256" 2>/dev/null | tr -d '[:space:]')}"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
SHOTS=$LOGS/shots
IMG=$RT/orion-os-gui.img
QMP=$RT/qmp-gui.sock
SER=$LOGS/serial-gui.log
QLOG=$LOGS/qemu-gui.log
LOG=$LOGS/graphical-up.log
GPU=${ORION_GPU:-virtio-vga}
MEM=${ORION_MEM:-3072}
SMP=${ORION_SMP:-2}

mkdir -p "$RT" "$LOGS" "$SHOTS"
log() { printf '%s %s\n' "$(date -u '+%H:%M:%SZ')" "$*" | tee -a "$LOG"; }

log "== arranque grafico $(date -Is) =="
[ -f "$SRC" ] || { log "FATAL: falta la imagen original"; exit 2; }
S=$(sha256sum "$SRC" | awk '{print $1}')
log "sha256 original: $S"
[ "$S" = "$EXPECT" ] || { log "FATAL: el original no coincide con $EXPECT"; exit 3; }

if [ -f "$IMG" ] && [ "$(sha256sum "$IMG" | awk '{print $1}')" = "$EXPECT" ]; then
  log "copia de trabajo gui valida: se reutiliza ($IMG)"
else
  log "creando copia prístina en $IMG ..."
  rm -f "$IMG"
  cp --sparse=always "$SRC" "$IMG" || { log "FATAL: cp fallo"; exit 4; }
  sync
  I=$(sha256sum "$IMG" | awk '{print $1}')
  log "sha256 copia: $I"
  [ "$I" = "$EXPECT" ] || { log "FATAL: la copia no coincide con el original"; exit 5; }
  log "OK: copia identica al original"
fi
log "original post-copia: $(sha256sum "$SRC" | awk '{print $1}')"

pkill -f "qemu-system-x86_64 .*orion-os-" 2>/dev/null
sleep 1
rm -f "$QMP" "$SER"
cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$RT/OVMF_VARS-gui.fd"
CODE=/usr/share/OVMF/OVMF_CODE_4M.fd
[ -f "$CODE" ] || CODE=/usr/share/OVMF/OVMF_CODE.fd

DISP=${ORION_DISPLAY:-gtk}
if [ -z "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]; then
  log "AVISO: sin sesion grafica (DISPLAY/WAYLAND_DISPLAY vacios) -> display none"
  DISP=none
fi

log "qemu: accel=tcg gpu=$GPU display=$DISP mem=${MEM}M smp=$SMP firmware=$CODE"
setsid nohup qemu-system-x86_64 \
  -name orion-gui \
  -machine q35,accel=tcg \
  -cpu max -smp "$SMP" -m "$MEM" \
  -drive if=pflash,format=raw,readonly=on,file="$CODE" \
  -drive if=pflash,format=raw,file="$RT/OVMF_VARS-gui.fd" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=writeback \
  -device virtio-blk-pci,drive=d0 \
  -device "$GPU",id=gpu0 \
  -display "$DISP" \
  -device qemu-xhci -device usb-tablet -device usb-kbd \
  -serial file:"$SER" \
  -qmp unix:"$QMP",server=on,wait=off \
  -monitor none \
  </dev/null >"$QLOG" 2>&1 &
QPID=$!
log "qemu lanzado pid=$QPID"

for _ in $(seq 1 60); do [ -S "$QMP" ] && break; sleep 1; done
if [ -S "$QMP" ]; then
  log "OK: QMP listo en $QMP"
else
  log "FATAL: QMP no aparecio; ultimas lineas de qemu.log:"
  tail -20 "$QLOG" | tee -a "$LOG"
  exit 6
fi
pgrep -af qemu-system-x86_64 | tee -a "$LOG"
log "== arranque lanzado; usar lab-graphical-shot.sh para observar =="
