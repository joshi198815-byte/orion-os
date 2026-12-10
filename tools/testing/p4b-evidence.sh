#!/usr/bin/env bash
# ORION OS — P4 (PARTE 1/2): evidencia in-guest del Dock con app real y del
# panel Configuración con los servicios reales.
#
# Qué hace, en orden:
#   1. verifica la imagen nueva (sha, /usr/bin/orion-shell, unidades orion*)
#   2. prepara una copia de trabajo en ext4 e inyecta SÓLO en la copia una
#      unidad user que abre Konsole al iniciar la sesión: la app es real y la
#      corrida queda declarada como asistida (no hubo click humano)
#   3. arranca QEMU (TCG, virtio-vga, QMP) y captura:
#        dock-konsole.png   → Dock con ventana real (punto de actividad)
#        settings-f10.png   → panel Configuración tras F10 (servicios reales)
#   4. escribe verdict.txt con lo medido, sin adjetivos
#
# Uso:  sudo bash tools/testing/p4b-evidence.sh [--capture-only]
# Salida: docs/evidence/desktop-mvp/p4-parte2/  (+ logs en /var/tmp/orion-lab)
set -uo pipefail

REPO="${REPO:-/mnt/c/ORION OS}"
SRC="$REPO/build/out-graphical/orion-os-0.1.0-amd64.img"
LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
EVID="$REPO/docs/evidence/desktop-mvp/p4-parte2"
IMG=$RT/orion-p4b.img
QMP=$RT/qmp-p4b.sock
SER=$LOGS/serial-p4b.log
QLOG=$LOGS/qemu-p4b.log
ROOT_OFFSET=537919488   # 513 MiB — layout.txt: p2 arranca en 513MiB
MEM=${ORION_MEM:-3072}
SMP=${ORION_SMP:-2}
GPU=${ORION_GPU:-virtio-vga}

mkdir -p "$RT" "$LOGS" "$EVID"
log() { printf '%s %s\n' "$(date -u '+%H:%M:%SZ')" "$*" | tee -a "$LOGS/p4b.log"; }
die() { log "FATAL: $*"; exit 1; }

[ -f "$SRC" ] || die "falta la imagen $SRC (corré tools/build/build.sh --with-graphical)"
NEWSUM=$(sha256sum "$SRC" | awk '{print $1}')
log "imagen: $SRC"
log "sha256: $NEWSUM"

# --- 1. verificación del artefacto ------------------------------------------
mnt=$RT/mnt-p4b
mkdir -p "$mnt"
LOOP=$(losetup -f --show -o "$ROOT_OFFSET" "$SRC") || die "losetup falló"
trap 'umount "$mnt" 2>/dev/null; losetup -d "$LOOP" 2>/dev/null' EXIT
mount -o ro "$LOOP" "$mnt" || die "mount ro falló"

CHECK=()
[ -x "$mnt/usr/bin/orion-shell" ] && CHECK+=("orion-shell=presente") || CHECK+=("orion-shell=AUSENTE")
UNITS=$(ls "$mnt/usr/lib/systemd/system" 2>/dev/null | grep -c '^orion')
CHECK+=("unidades_orion=$UNITS")
SHELLSUM=$( [ -x "$mnt/usr/bin/orion-shell" ] && sha256sum "$mnt/usr/bin/orion-shell" | cut -d' ' -f1 || echo none)
CHECK+=("shell_sha256=$SHELLSUM")
QMLDIR=$(ls "$mnt/usr/share/orion-shell" 2>/dev/null | wc -l)
CHECK+=("qml_files=$QMLDIR")
umount "$mnt"
losetup -d "$LOOP"
trap - EXIT
printf '%s\n' "${CHECK[@]}" | tee "$EVID/artifact.txt"

[ "${1:-}" = "--capture-only" ] || {
  # --- 2. copia de trabajo + app real en la sesión ---------------------------
  log "copiando imagen de trabajo ($(du -h "$SRC" | cut -f1))"
  rm -f "$IMG"
  cp --sparse=always "$SRC" "$IMG" || die "cp falló"
  sync

  LOOP=$(losetup -f --show -o "$ROOT_OFFSET" "$IMG") || die "losetup copia falló"
  trap 'umount "$mnt" 2>/dev/null; losetup -d "$LOOP" 2>/dev/null' EXIT
  mount "$LOOP" "$mnt" || die "mount rw falló"

  USERDIR="$mnt/home/orion"
  if [ -d "$USERDIR" ]; then
    install -d -m 0755 "$USERDIR/.config/systemd/user/default.target.wants"
    cat > "$USERDIR/.config/systemd/user/orion-evidence-konsole.service" <<'EOF'
# Sólo existe en la copia de trabajo del laboratorio: abre una app real
# (Konsole) para que el Dock tenga una ventana que trackear. No va en la imagen.
[Unit]
Description=ORION lab evidence - Konsole in the user session
[Service]
Type=simple
ExecStart=/usr/bin/konsole
Restart=no
[Install]
WantedBy=default.target
EOF
    ln -sf ../orion-evidence-konsole.service \
      "$USERDIR/.config/systemd/user/default.target.wants/orion-evidence-konsole.service"
    chown -R 1000:1000 "$USERDIR/.config" 2>/dev/null
    log "unidad de evidencia instalada (sólo en la copia de trabajo)"
  else
    log "AVISO: no existe /home/orion; no se puede inyectar la app"
  fi

  sync
  umount "$mnt"
  losetup -d "$LOOP"
  trap - EXIT
}

# --- 3. arranque y captura ---------------------------------------------------
log "arrancando QEMU (TCG, $GPU, ${MEM}MB)"
pkill -f "qemu-system-x86_64 .*orion-p4b.img" 2>/dev/null
sleep 1
rm -f "$QMP" "$SER"
cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$RT/OVMF_VARS-p4b.fd"
CODE=/usr/share/OVMF/OVMF_CODE_4M.fd
[ -f "$CODE" ] || CODE=/usr/share/OVMF/OVMF_CODE.fd

setsid nohup qemu-system-x86_64 \
  -name orion-p4b \
  -machine q35,accel=tcg -cpu max -smp "$SMP" -m "$MEM" \
  -drive if=pflash,format=raw,readonly=on,file="$CODE" \
  -drive if=pflash,format=raw,file="$RT/OVMF_VARS-p4b.fd" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=writeback \
  -device virtio-blk-pci,drive=d0 \
  -device "$GPU",id=gpu0 \
  -display none \
  -device qemu-xhci -device usb-tablet -device usb-kbd \
  -serial file:"$SER" \
  -qmp unix:"$QMP",server=on,wait=off \
  -monitor none \
  </dev/null >"$QLOG" 2>&1 &
QEMU_PID=$!
for _ in $(seq 1 30); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || die "QMP no apareció (ver $QLOG)"

QMPPY="python3 $REPO/tools/testing/qemu-lab-qmp.py --sock $QMP"
shot() { $QMPPY screendump "$EVID/$1.png" >/dev/null 2>&1; }

# La sesión arranca en TCG: se espera el marcador del shell en el serial.
LOGIN_OK=0
for i in $(seq 1 60); do
  sleep 10
  if grep -aq 'orion-shell' "$SER" 2>/dev/null; then LOGIN_OK=1; log "shell visto en serial tras $((i*10))s"; break; fi
done
[ "$LOGIN_OK" = 1 ] || log "AVISO: 'orion-shell' no apareció en serial; se captura igual"

sleep 60
shot dock-konsole
sleep 5

# F10 = Configuración (Shortcut declarado en Main.qml)
$QMPPY key f10 >/dev/null 2>&1
sleep 8
shot settings-f10

# --- 4. verdict --------------------------------------------------------------
{
  echo "IMAGE=$SRC"
  echo "IMAGE_SHA256=$NEWSUM"
  echo "${CHECK[@]}"
  echo "SERIAL_BYTES=$(stat -c %s "$SER" 2>/dev/null || echo 0)"
  for mark in 'orion-shell' 'kwin_wayland' 'orion-session' 'konsole' 'Failed to start'; do
    echo "SERIAL_${mark// /_}=$(grep -ac -- "$mark" "$SER" 2>/dev/null || true)"
  done
  echo "SHOT_DOCK=$(stat -c %s "$EVID/dock-konsole.png" 2>/dev/null || echo 0)"
  echo "SHOT_SETTINGS=$(stat -c %s "$EVID/settings-f10.png" 2>/dev/null || echo 0)"
  echo "APP_REAL=konsole (unidad user, corrida asistida)"
} > "$EVID/verdict.txt"
cat "$EVID/verdict.txt"

log "QEMU sigue vivo (pid $QEMU_PID) para inspección: QMP=$QMP serial=$SER"
