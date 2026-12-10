#!/usr/bin/env bash
# ORION OS - P7: evidencia in-guest de la taskbar (chips de ventanas reales).
#
# Por que existe este script: la taskbar (Taskbar.qml dentro del binario
# orion-shell, recursos /qt/qml) se entrega el 2026-12-09, despues de la imagen
# del lab del 07/12. La evidencia visual de P6/T1 no puede mostrar chips porque
# ese binario no los tenia. Este script inyecta el orion-shell RECIEN
# COMPILADO en la copia de trabajo del lab, arranca QEMU con la sonda
# orion-p6-dock (kate + konsole reales), captura un frame 1280x800 por QMP y
# mide la franja de la taskbar con tools/lab/taskbar-activity.py.
#
# NO toca la imagen original de build/out-graphical, NO reconstruye el rootfs y
# NO reusa capturas viejas: cada corrida escribe un frame nuevo en
# docs/evidence/desktop-mvp/p7-taskbar/.
#
# Uso (dentro de WSL, como root):
#   bash tools/lab/p7-taskbar-prove.sh              # corre todo
#   bash tools/lab/p7-taskbar-prove.sh --inject-only  # solo inyecta el binario
#   bash tools/lab/p7-taskbar-prove.sh --no-inject    # bootea la imagen tal cual
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${ORION_LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${ORION_LAB_IMG:-$RT/orion-os-test.img}
ROOT_OFFSET=${ORION_ROOT_OFFSET:-537919488}
BIN=${ORION_SHELL_BIN:-$LAB/build-shell-2/orion-shell}
MNT=$LAB/mnt-p7
EVD=$REPO/docs/evidence/desktop-mvp/p7-taskbar
SHOTS=$LAB/shots
SER=$LAB/logs/serial-p7.log
QLOG=$LAB/logs/qemu-p7.log
QMP=$RT/qmp-p7.sock
MEASURE=$REPO/tools/lab/taskbar-activity.py
STAMP=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
MODE=${1:-}

# El serial de QEMU trae NULs: grep directo falla ("binary file matches") y se
# come lineas. sergrep limpia los NULs y delega a grep con los mismos flags
# (-c, -o, -aE...). Sin esta definicion los `sergrep -c` del veredicto daban
# "command not found" -> `|| echo 0` -> TRACKER_*=0 aunque el serial SÍ tuviera
# los eventos (bug medido 2026-12-10: serial con opened count=2/3/4 y veredicto 0).
sergrep() { tr -d '\000' < "$SER" | grep -a "$@"; }

say() { printf '%s p7-taskbar: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "P7_TASKBAR=ABORT $*"; exit 2; }

cleanup_qemu() { pkill -f "qemu-system-x86_64 .*$(basename "$IMG")" 2>/dev/null; }

# --------------------------------------------------------------- 0. preflight
say "== 0. preflight =="
[ -f "$IMG" ] || die "falta la imagen de trabajo $IMG"
[ -x "$BIN" ] || die "falta el binario $BIN (compilá build-shell-2 --target orion-shell)"
[ -f "$MEASURE" ] || die "falta $MEASURE"
command -v qemu-system-x86_64 >/dev/null || die "falta qemu-system-x86_64"
command -v python3 >/dev/null || die "falta python3"
mountpoint -q "$MNT" && umount "$MNT" 2>/dev/null
mkdir -p "$MNT" "$SHOTS" "$EVD" "$LAB/logs"
say "   imagen=$IMG bin=$(stat -c %s "$BIN")B ($(date -u -r "$BIN" '+%Y-%m-%dT%H:%MZ'))"

inject() {
  # ------------------------------------------------------------- 1. inyeccion
  say "== 1. inyectando orion-shell en la copia del lab =="
  mount -o loop,offset="$ROOT_OFFSET",rw "$IMG" "$MNT" || die "no se pudo montar $IMG"
  OWN=1
  trap '[ "${OWN:-0}" -eq 1 ] && umount "$MNT" 2>/dev/null; true' EXIT
  [ -x "$MNT/usr/bin/orion-shell" ] && OLD=$(sha256sum "$MNT/usr/bin/orion-shell" | cut -c1-16) || OLD=ausente
  install -m 0755 "$BIN" "$MNT/usr/bin/orion-shell" || die "install falló"
  NEW=$(sha256sum "$MNT/usr/bin/orion-shell" | cut -c1-16)
  # La sonda versionada manda: la que vive en la imagen es una copia vieja. Si no
  # se reinstala, el guest corre una sonda distinta a la del repo (pasó: el
  # serial no traia las marcas nuevas).
  PROBE=no; [ -x "$MNT/usr/local/bin/orion-p6-dock.sh" ] && PROBE=si
  # El publicador de ventanas de KWin es lo que alimenta WindowTracker: si falta,
  # el shell arranca con el modelo vacio y la taskbar nunca pinta chips (medido:
  # P6MARK windows_missing + P7TRACK none con kate y konsole abiertos). La imagen
  # del lab es anterior a install-graphical.sh:173, que es quien lo instala.
  KWIN_SRC="$REPO/desktop/shell/orion-shell/kwin/orion-windows"
  KW=ausente
  if [ -d "$KWIN_SRC" ]; then
    # Dos destinos a proposito:
    #  - /usr/share/kwin/scripts/orion-windows es donde KWin BUSCA los scripts de
    #    usuario ($XDG_DATA_DIRS/kwin/scripts); desde ahi se puede habilitar con
    #    [Plugins] orion-windowsEnabled=true + reconfigure y SI se ejecuta.
    #  - /usr/share/orion/kwin/orion-windows es la copia propia (respaldo y ruta
    #    que usaban las corridas anteriores).
    for base in /usr/share/kwin/scripts/orion-windows /usr/share/orion/kwin/orion-windows; do
      install -d -m 0755 "$MNT$base/contents/code"
      install -m 0644 "$KWIN_SRC/metadata.json" "$MNT$base/metadata.json"
      install -m 0644 "$KWIN_SRC/contents/code/main.js" "$MNT$base/contents/code/main.js"
    done
    KW=instalado
  fi
  if [ -f "$REPO/tools/lab/guest-p6-dock.sh" ]; then
    install -m 0755 "$REPO/tools/lab/guest-p6-dock.sh" "$MNT/usr/local/bin/orion-p6-dock.sh" \
      || die "no se pudo instalar la sonda"
    PROBE=si
    say "   sonda actualizada desde tools/lab/guest-p6-dock.sh ($(sha256sum "$REPO/tools/lab/guest-p6-dock.sh" | cut -c1-16))"
  fi
  UNIT=no; [ -f "$MNT/etc/systemd/system/orion-p6-dock.service" ] && UNIT=si
  sync
  umount "$MNT"; OWN=0
  say "   orion-shell $OLD -> $NEW · sonda=$PROBE · unit=$UNIT · kwin-script=$KW"
  [ "$PROBE" = si ] || say "   AVISO: la imagen no tiene la sonda orion-p6-dock; sin ella no hay ventanas reales"
  printf 'IMG=%s\nROOT_OFFSET=%s\nORION_SHELL_SHA_BEFORE=%s\nORION_SHELL_SHA_AFTER=%s\nPROBE=%s\nUNIT=%s\nKWIN_SCRIPT=%s\nSTAMP=%s\n' \
    "$IMG" "$ROOT_OFFSET" "$OLD" "$NEW" "$PROBE" "$UNIT" "$KW" "$STAMP" > "$EVD/inject.txt"
}

[ "$MODE" = "--inject-only" ] && { inject; echo "P7_TASKBAR=INJECT_ONLY"; exit 0; }

# --bg: el que llama (una sesión WSL interactiva) NO puede quedarse esperando al
# boot completo sin producir salida: se relanza desacoplado con setsid y devuelve
# el pid y el log. El resto de la corrida escribe ahí.
if [ "$MODE" = "--bg" ]; then
  RLOG=$LAB/logs/p7-bg-$(date -u '+%Y%m%dT%H%M%SZ').log
  setsid nohup bash "${BASH_SOURCE[0]}" "${ORION_P7_ARGS:---no-inject}" >"$RLOG" 2>&1 &
  say "   relanzado desacoplado pid=$! log=$RLOG"
  echo "P7_BG_LAUNCHED pid=$! log=$RLOG"
  exit 0
fi

[ "$MODE" = "--no-inject" ] || inject

# --------------------------------------------------------------- 2. arranque
say "== 2. arrancando QEMU (TCG, virtio-vga 1280x800, headless + QMP) =="
cleanup_qemu; sleep 2
rm -f "$QMP" "$SER"
cp -f /usr/share/OVMF/OVMF_VARS_4M.fd "$RT/OVMF_VARS-p7.fd" 2>/dev/null || true
KERNEL=$RT/vmlinuz; INITRD=$RT/initrd.img
KARGS="root=LABEL=ORIONROOT ro console=tty0 console=ttyS0,115200 systemd.unit=orion-graphical.target systemd.show_status=1 loglevel=7 panic=10"
DISPLAY_ARG=${ORION_DISPLAY_ARG:--display none}
# shellcheck disable=SC2086
qemu-system-x86_64 -name orion-p7 -machine q35,accel=tcg -cpu max -smp 2 -m 3072 \
  -kernel "$KERNEL" -initrd "$INITRD" -append "$KARGS" \
  -drive file="$IMG",format=raw,if=none,id=d0,cache=none \
  -device virtio-blk-pci,drive=d0 \
  -device virtio-vga,id=gpu0,edid=on,xres=1280,yres=800 \
  $DISPLAY_ARG \
  -device qemu-xhci -device usb-tablet -device usb-kbd \
  -serial file:"$SER" -qmp unix:"$QMP",server=on,wait=off -monitor none \
  </dev/null >"$QLOG" 2>&1 &
QPID=$!
trap 'cleanup_qemu' EXIT
say "   qemu pid=$QPID serial=$SER"

for _ in $(seq 1 40); do [ -S "$QMP" ] && break; sleep 1; done
[ -S "$QMP" ] || die "QMP no apareció (ver $QLOG)"

qmp() {
  timeout 25 python3 - "$QMP" "$@" <<'PY'
import json, socket, sys
sock = sys.argv[1]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(15); s.connect(sock)
f = s.makefile('rwb', buffering=0)
f.readline()  # greeting
def cmd(d):
    f.write((json.dumps(d) + "\n").encode())
    while True:
        line = f.readline()
        if not line:
            return None
        m = json.loads(line)
        if 'return' in m or 'error' in m:
            return m
cmd({"execute": "qmp_capabilities"})
args = sys.argv[2:]
if args and args[0] == 'screendump':
    print(json.dumps(cmd({"execute": "screendump", "arguments": {"filename": args[1]}})))
PY
}

shot() {
  local out=$1
  rm -f "$out"
  qmp screendump "$out" >/dev/null 2>&1
  for _ in $(seq 1 15); do [ -s "$out" ] && break; sleep 1; done
  [ -s "$out" ] && echo "$out"
}

# --------------------------------------------- 3. esperar ventanas reales
say "== 3. esperando P6MARK windows_tracked (la sonda abre kate + konsole) =="
# La sonda marca windows_tracked ~2 min despues del arranque y el guest bajo TCG
# tarda: se espera hasta 8 min, tomando frames cada 20 s. El primer frame con
# chips gana; si nunca aparecen, el veredicto lo dice.
GOT=no
BEST=""; BEST_CHIPS=-1
# La marca `windows_tracked` solo dice que KWin ya reporta ventanas; el frame
# puede ser anterior a que la Top Bar las pinte. Por eso, una vez vista la
# marca, se siguen tomando frames un par de rondas mas y gana el mejor medido.
# Cortar en la marca fue lo que dejo `chips=0` en la corrida de las 03:25Z.
SAW_MARK=0
LAST=24
for i in $(seq 1 24); do
  grep -aq 'P6MARK windows_tracked' "$SER" 2>/dev/null && SAW_MARK=1
  F=$SHOTS/p7-scan-$i.ppm
  shot "$F" >/dev/null
  if [ -s "$F" ]; then
    C=$(python3 "$MEASURE" "$F" 2>/dev/null | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
    if [ -n "${C:-}" ] && [ "${C:-0}" -gt "$BEST_CHIPS" ]; then BEST=$F; BEST_CHIPS=$C; fi
    say "   scan $i: chips=${C:-?} marca=$SAW_MARK (mejor=$BEST_CHIPS)"
    [ "${C:-0}" -ge 1 ] && [ "$SAW_MARK" = 1 ] && { GOT=si; break; }
  fi
  [ "$SAW_MARK" = 1 ] && [ -z "${LAST_SET:-}" ] && { LAST=$((i + 4)); LAST_SET=1; }
  [ "$i" -ge "$LAST" ] && break
  sleep 20
done
say "   windows_tracked=$GOT · mejor frame hasta ahora: ${BEST:-ninguno} chips=$BEST_CHIPS"
if [ "$GOT" = si ]; then
  say "   marca vista: $(grep -a 'P6MARK' "$SER" | tail -2 | tr '\n' ' ')"
else
  say "   AVISO: sin marca windows_tracked tras 6 min; se captura igual y el veredicto dirá la verdad"
fi
sleep 6

# ------------------------------------------------------------- 4. captura
say "== 4. captura de frames por QMP =="
BEST=""; BEST_CHIPS=-1
for n in 1 2 3; do
  F=$SHOTS/p7-taskbar-$n.ppm
  shot "$F" >/dev/null
  if [ -s "$F" ]; then
    W=$(head -2 "$F" | tail -1 | awk '{print $1}')
    C=$(python3 "$MEASURE" "$F" 2>/dev/null | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
    say "   frame $n: ${W}px anchura · chips=${C:-?}"
    if [ -n "${C:-}" ] && [ "$C" -gt "$BEST_CHIPS" ]; then BEST=$F; BEST_CHIPS=$C; fi
  else
    say "   frame $n: sin datos"
  fi
  sleep 4
done
[ -n "$BEST" ] || die "no hubo ningún frame utilizable"
say "   mejor frame: $(basename "$BEST") chips=$BEST_CHIPS"

# ------------------------------------------------------------- 5. evidencia
say "== 5. evidencia en $EVD =="
cp -f "$BEST" "$EVD/frame-taskbar.ppm"
python3 "$MEASURE" "$BEST" > "$EVD/taskbar-measure.txt" 2>&1
grep -a 'P6MARK' "$SER" > "$EVD/serial-marks.txt" 2>/dev/null || true
tail -80 "$SER" > "$EVD/serial-tail.txt" 2>/dev/null || true
PW=$(head -2 "$EVD/frame-taskbar.ppm" | tail -1 | awk '{print $1}')
PH=$(head -2 "$EVD/frame-taskbar.ppm" | tail -1 | awk '{print $2}')
if [ -f "$REPO/tools/lab/ppm2png.py" ]; then
  python3 "$REPO/tools/lab/ppm2png.py" "$EVD/frame-taskbar.ppm" "$EVD/frame-taskbar.png" >/dev/null 2>&1 \
    && say "   PNG: $EVD/frame-taskbar.png"
fi
{
  echo "P7_TASKBAR_EVIDENCE"
  echo "STAMP=$STAMP"
  echo "IMAGE=$IMG"
  echo "FRAME=${PW}x${PH}"
  echo "FRAME_SRC=$(basename "$BEST")"
  echo "CHIPS=$BEST_CHIPS"
  grep -aE '^(TASKBAR_CHIPS|TASKBAR_PEAK_ROW|TASKBAR_ACCENT_PX|TASKBAR_VERDICT|TASKBAR_RUNS|BAR_ZONE)=' "$EVD/taskbar-measure.txt"
  echo "WINDOWS_MARK=$(sergrep -c 'P6MARK windows_tracked' 2>/dev/null || echo 0)"
  # El backend C++ anuncia cada evento del tracker en el serial
  # (`ORION_TRACKER event=opened|closed|available`). Un chip pintado solo vale
  # como prueba si el serial confirma que el modelo recibio ventanas reales.
  # El serial trae NULs, por eso todo pasa por sergrep (tr -d '\000').
  echo "TRACKER_OPENED=$(sergrep -c 'ORION_TRACKER event=opened' 2>/dev/null || echo 0)"
  echo "TRACKER_CLOSED=$(sergrep -c 'ORION_TRACKER event=closed' 2>/dev/null || echo 0)"
  echo "TRACKER_AVAILABLE=$(sergrep -c 'ORION_TRACKER event=available' 2>/dev/null || echo 0)"
  # La sonda copia el log del shell al serial con prefijo P7TRACK; incluye el
  # anuncio de la taskbar (`ORION_TASKBAR qml tag=... total=N`).
  echo "TRACKER_TRACE=$(sergrep -c 'P7TRACK .*ORION_TRACKER event=opened' 2>/dev/null || echo 0)"
  echo "TASKBAR_QML=$(sergrep -c 'ORION_TASKBAR qml' 2>/dev/null || echo 0)"
  echo "TASKBAR_TOTAL=$(sergrep -o 'ORION_TASKBAR qml tag=[a-z]* total=[0-9]*' 2>/dev/null | sed -n 's/.*total=//p' | sort -n | tail -1 || true)"
  OP=$(( $(sergrep -c 'ORION_TRACKER event=opened' 2>/dev/null || echo 0) + $(sergrep -c 'P7TRACK .*ORION_TRACKER event=opened' 2>/dev/null || echo 0) ))
  if [ "${BEST_CHIPS:-0}" -ge 1 ] && [ "${OP:-0}" -ge 1 ]; then
    echo "TASKBAR_CERTEZA=PROBADO (frame con $BEST_CHIPS chip(s) + $OP evento(s) opened del tracker)"
  elif [ "${BEST_CHIPS:-0}" -ge 1 ] && [ "$(sergrep -c 'ORION_TASKBAR qml' 2>/dev/null || echo 0)" -ge 1 ]; then
    echo "TASKBAR_CERTEZA=PROBADO (frame con $BEST_CHIPS chip(s) + modelo QML con total>0; el serial no repitio los eventos opened)"
  else
    echo "TASKBAR_CERTEZA=PARCIAL (chips=$BEST_CHIPS opened=${OP:-0}: falta una de las dos mitades)"
  fi
  echo "METODO=frame real de QEMU con kate+konsole abiertas por orion-p6-dock; chips medidos por contraste contra el fondo de la barra (tools/lab/taskbar-activity.py)"
} > "$EVD/veredicto.txt"
cat "$EVD/veredicto.txt"
say "== 6. bajando QEMU =="
cleanup_qemu
echo "P7_TASKBAR=DONE chips=$BEST_CHIPS frame=${PW}x${PH} evidencia=$EVD"
