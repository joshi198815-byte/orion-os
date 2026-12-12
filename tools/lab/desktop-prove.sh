#!/usr/bin/env bash
# ORION OS - Fase 4/E: arranque grafico y prueba VISUAL del escritorio.
#
# Diferencia con las corridas anteriores (que dejaron PNG truncado):
#   1. NO se convierte el PPM hasta que QEMU confirmo el tamano exacto del
#      framebuffer (1280x800x3 + cabecera); antes se leia el fichero mientras
#      QEMU lo seguia escribiendo -> "incomplete or truncated stream".
#   2. Se espera una senal del guest (orion-session-shell lanzando el shell) y
#      ademas se toma una SERIE de frames, para no depender de un instante.
#   3. QEMU queda VIVO al terminar: el usuario tiene que poder ver la ventana
#      GTK en el escritorio de Windows. No se mata el proceso.
#
# Uso:  setsid nohup bash tools/lab/desktop-prove.sh > log 2>&1 &
set -uo pipefail

# Raiz del repo derivada de la ubicacion del script: tools/lab/ -> repo.
# Antes era la ruta fija `/mnt/c/ORION\ OS`, que solo existe en esta maquina.
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=/var/tmp/orion-lab
LOGS=$LAB/logs
SHOTS=$LOGS/shots
SER=$LOGS/serial-c.log
QMP=$LAB/runtime/qmp.sock
EV=$REPO/docs/evidence/phase4-desktop
mkdir -p "$SHOTS" "$EV"

say() { printf '%s desktop-prove: %s\n' "$(date -u '+%H:%M:%S')Z" "$*"; }
say "=== DESKTOP PROVE $(date -Is) ==="

# ------------------------------------------------- 0. dependencias del veredicto
# Los medidores viven en tools/lab/ (versionado). Si falta alguno NO se degrada
# el veredicto a 0: se corta ruidoso con el path que falta.
for dep in tools/lab/desktop-verdict.py tools/lab/dock-activity.py \
           tools/lab/ppm2png.py tools/lab/t1-dock-gate.sh; do
  if [ ! -f "$REPO/$dep" ]; then
    say "DEPS=FAIL falta $REPO/$dep"
    echo "DESKTOP_PROVE=ABORT dependencia_faltante=$REPO/$dep"
    exit 3
  fi
done
command -v python3 >/dev/null 2>&1 || { say "DEPS=FAIL falta python3"; exit 3; }
say "DEPS=OK tools/lab/{desktop-verdict,dock-activity,ppm2png}.py + t1-dock-gate.sh"

# ---------------------------------------------------------------- 1. arranque
say "== 1. detener cualquier QEMU previo =="
pkill -f "qemu-system-x86_64 .*orion-os-test.img" 2>/dev/null
sleep 2

say "== 2. arrancar QEMU (GPU ${ORION_GPU:-ref} / display ${ORION_DISP:-gtk}, ventana visible) =="
cd "$REPO"
# GPU: la referencia del laboratorio es virtio-gpu-pci con EDID
# (lab-boot-c.sh:66-72). `-vga std` (bochs-drm) no expone scanout —lo dice
# lab-boot-c.sh:70,88— y el screendump devuelve la superficie de la consola de
# texto: de ahi salian los "frames" de fbcon y el desktop=FAIL de cada corrida.
export ORION_GPU=${ORION_GPU:-ref}
export ORION_DISP=${ORION_DISP:-gtk}
export ORION_SMP=${ORION_SMP:-2}
export ORION_MEM=${ORION_MEM:-3072}
export ORION_CACHE=${ORION_CACHE:-writeback}
# El gate de lab-boot-c.sh compara la copia contra $IMG.sha256 y aborta si no
# coincide. Un arranque anterior ensucia la copia (cache=writeback), asi que sin
# refrescar el sidecar la segunda corrida muere en BOOT=FAIL — medido
# 2026-12-11 00:32Z: "la copia no coincide con el sha esperado (ec99714b !=
# f6fd311c)". El sidecar solo acredita que la copia es la que se stageo.
# El resultado del refresco NO se descarta: antes iba a /dev/null con `|| true`
# y un rechazo del gate (exit 2) se veia recien como BOOT=FAIL sin causa. Ahora
# se reporta SIDECAR_REFRESH=OK/FAIL con la linea que lo explica.
if REFRESH_OUT=$(bash tools/lab/lab-refresh-image-sha.sh 2>&1); then
  say "SIDECAR_REFRESH=OK $(printf '%s\n' "$REFRESH_OUT" | awk -F= '/^sha_nuevo=/{print $2}')"
else
  say "SIDECAR_REFRESH=FAIL $(printf '%s\n' "$REFRESH_OUT" | awk '/^FAIL:/{print; exit}')"
fi
bash tools/testing/lab-boot-c.sh || { say "BOOT=FAIL el runner devolvio error"; exit 1; }
say "runner OK; QMP=$QMP"

# ---------------------------------------------------------------- 3. espera
say "== 3. esperar a que la sesion lance el shell (max 16s) =="
seen_shell=0
for i in $(seq 1 8); do
  sleep 2
  if grep -aq 'lanzando /usr/bin/orion-shell' "$SER" 2>/dev/null; then
    seen_shell=1
    say "  senal: shell lanzado a los $((i * 2))s"
    break
  fi
done
[ "$seen_shell" -eq 1 ] || say "  AVISO: no aparecio la senal del shell; se captura igual"
say "== 4. margen de dibujo 10s =="
sleep 10

# ---------------------------------------------------------------- 5. capturas
say "== 5. serie de capturas QMP =="
capture() { # capture <n> <espera_s>
  local n=$1 wait=$2 ppm=$SHOTS/desk-$1.ppm
  rm -f "$ppm"
  sleep "$wait"
  python3 - "$QMP" "$ppm" <<'PY'
import json, os, socket, sys, time
qmp, out = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(30)
try: s.connect(qmp)
except Exception as e:
    print("QMP_CONNECT=FAIL", e); sys.exit(3)
f = s.makefile("rwb", buffering=0)
def cmd(**kw):
    f.write((json.dumps(kw) + "\n").encode())
    while True:
        line = f.readline()
        if not line: return None
        try: m = json.loads(line)
        except Exception: continue
        if "return" in m or "error" in m: return m
cmd(execute="qmp_capabilities")
waited = 0.0
while waited < 50:
    r = cmd(execute="screendump", arguments={"filename": out})
    if isinstance(r, dict) and "return" in r:
        # Un PPM 1280x800 P6 ocupa 3.072.015 B. Esperar ese tamano exacto
        # (o el que declare la cabecera) evita leer a mitad de escritura.
        for _ in range(60):
            if os.path.exists(out):
                sz = os.path.getsize(out)
                head = open(out, "rb").read(64)
                if head[:2] == b"P6":
                    try:
                        wh = head.split(b"\n")[1].split()
                        need = int(wh[0]) * int(wh[1]) * 3
                        if sz >= need:
                            print("PPM_OK size=%dx%d bytes=%d" % (int(wh[0]), int(wh[1]), sz))
                            sys.exit(0)
                    except Exception:
                        pass
            time.sleep(0.5)
        print("PPM_SHORT bytes=%d" % (os.path.getsize(out) if os.path.exists(out) else 0))
        sys.exit(4)
    print("SCREENDUMP_ERR", json.dumps(r))
    time.sleep(1); waited += 1
print("PPM_FAIL timeout"); sys.exit(5)
PY
  say "  frame $n: $ppm ($(stat -c %s "$ppm" 2>/dev/null || echo 0) B)"
}

# La serie P5 va PRIMERO: la sonda in-guest abre el selector ~2 min despues
# del arranque de la sesion y lo mantiene ~90s. Si se capturaran antes los
# frames base, la ventana del selector quedaria atras.
# ------------------------------------------------- 5b. P5 escritorios virtuales
# Dos fuentes: la sonda in-guest anuncia por el puerto serie cuando abre el
# selector (P5MARK) y, ademas, se muestrea el framebuffer cada 5 s. El frame se
# elige por contenido medido -la banda central, donde vive el panel del
# selector, poblada frente al escritorio vacio-, no por reloj ni por suposicion.
P5_EV="$REPO/docs/evidence/desktop-mvp/p5-escritorios/in-guest"
mkdir -p "$P5_EV"
say "== 5b. serie P5: un frame cada 5s buscando el selector de escritorios =="
P5_BEST=""
P5_BEST_MID=0
# 150s de muestreo: la ventana del selector arranca ~90s despues del
# arranque de la sesion y dura ~90s (hold 45 + hold 45 en la sonda).
for n in $(seq 1 30); do
  if grep -aq 'P5MARK selector_open' "$SER" 2>/dev/null; then
    say "  frame $n: marca selector_open vista"
  fi
  capture "p5-$n" 5
  F="$SHOTS/desk-p5-$n.ppm"
  [ -f "$F" ] || continue
  # Un frame de consola de texto (720x400 de la BIOS/VGA) tambien "llena" la
  # banda central: se descarta por resolucion antes de medir nada.
  FW=$(head -2 "$F" | tail -1 | awk '{print $1}')
  if [ "${FW:-0}" != "${ORION_XRES:-1280}" ]; then
    say "  frame $n: ${FW}px de ancho (no es el escritorio); se descarta"
    continue
  fi
  MID=$(python3 "$REPO/tools/lab/desktop-verdict.py" "$F" 2>&1)
  MID_RC=$?
  if [ "$MID_RC" -gt 1 ]; then
    say "  frame $n: desktop-verdict.py fallo (rc=$MID_RC): $(printf '%s' "$MID" | head -1)"
    exit 3
  fi
  MID=$(printf '%s\n' "$MID" | sed -n 's/^MID=[^ ]* peak=\([0-9.]*\)%.*/\1/p' | head -1)
  if [ -z "$MID" ]; then
    say "  frame $n: desktop-verdict.py sin salida MID (frame $F)"
    exit 3
  fi
  say "  frame $n: MID_peak=${MID}%"
  if awk "BEGIN{exit !($MID > $P5_BEST_MID)}"; then P5_BEST="$F"; P5_BEST_MID="$MID"; fi
  if grep -aq 'P5MARK selector_closed' "$SER" 2>/dev/null; then
    say "  selector cerrado (marca): fin de la serie"
    break
  fi
done
if [ -n "${P5_BEST:-}" ]; then
  cp -f "$P5_BEST" "$P5_EV/selector-abierto.ppm" 2>/dev/null
  # Veredicto PROPIO de P5 (panel del selector), no el volcado generico de
  # desktop-verdict.py: ese volcado aplica heuristicas de Dock/consola que en un
  # frame con el selector abierto dan FAIL=DOCK_AUSENTE / CENTRO_OCUPADO y
  # dejaban la evidencia de P5 en FAIL cada vez que corria una serie distinta.
  if awk "BEGIN{exit !($P5_BEST_MID >= 2)}"; then P5_SELECTOR=PRESENTE; else P5_SELECTOR=AUSENTE; fi
  {
    echo "FRAME=$P5_BEST"
    echo "MID_peak=${P5_BEST_MID}% (umbral 2%)"
    echo "P5_SELECTOR=$P5_SELECTOR"
    echo "NOTA=medicion de la banda media; el veredicto de superficie del\
 escritorio se emite en fb-desktop.txt sobre los frames base"
  } > "$P5_EV/p5-frame-verdict.txt"
  say "  P5_SELECTOR=$P5_SELECTOR (MID_peak=${P5_BEST_MID}% en $(basename "$P5_BEST"))"
else
  say "  P5_SELECTOR=SIN_FRAMES"
  echo "P5_SELECTOR=SIN_FRAMES" > "$P5_EV/p5-frame-verdict.txt"
fi
# Marcas P5: solo se escriben si esta corrida emitio alguna. Un `>` a secas
# truncaba serial-marks.txt a 0 lineas cuando el guest no corrio la sonda P5 y
# dejaba la evidencia versionada sin marcas (medido 2026-12-11T00:55Z).
P5_MARKS_TMP=$(mktemp)
grep -a 'P5MARK' "$SER" > "$P5_MARKS_TMP" 2>/dev/null || true
if [ -s "$P5_MARKS_TMP" ]; then
  cp -f "$P5_MARKS_TMP" "$P5_EV/serial-marks.txt"
else
  say "  AVISO: la corrida no emitio P5MARK; se conserva serial-marks.txt versionado"
fi
rm -f "$P5_MARKS_TMP"

# Frames base del escritorio, despues de la ventana del selector.
say "== 5. serie de capturas QMP del escritorio =="
capture 1 0
capture 2 15
capture 3 15

# ------------------------------------------- 5c. T1: Dock con ventanas reales
# La sonda in-guest (orion-p6-dock.service) abre kate y konsole y sostiene el
# estado varios minutos, anunciando hitos por el puerto serie (P6MARK). El dock
# se auto-oculta al salir el puntero, asi que antes de cada frame se lleva el
# puntero al borde inferior con eventos REALES de QMP (input-send-event): sin
# puntero encima, el frame saldria con el dock fuera de pantalla.
# P6_EV = raiz de la evidencia P6 (los frames y el veredicto quedan ahi, como
# espera el README). Lo de la sonda/veredicto crudo va aparte en P6_INGUEST; antes
# esta variable apuntaba a `.../in-guest`, que ya era el destino de las marcas, y
# el snapshot terminaba en `in-guest/in-guest/`.
P6_EV="$REPO/docs/evidence/desktop-mvp/p6-dock"
P6_INGUEST="$P6_EV/in-guest"
mkdir -p "$P6_EV" "$P6_INGUEST"
say "== 5c. serie T1: dock con ventanas reales =="
pointer_to_dock() {
  python3 - "$QMP" <<'PY'
import json, socket, sys
qmp = sys.argv[1]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(15)
try: s.connect(qmp)
except Exception as e:
    print("QMP_CONNECT=FAIL", e); sys.exit(3)
f = s.makefile("rwb", buffering=0)
def cmd(**kw):
    f.write((json.dumps(kw) + "\n").encode())
    while True:
        line = f.readline()
        if not line: return None
        try: m = json.loads(line)
        except Exception: continue
        if "return" in m or "error" in m: return m
cmd(execute="qmp_capabilities")
# Relativo y no absoluto: no depende del tamano del framebuffer. Se repite
# para garantizar que el puntero queda pegado al borde inferior (el dock vive
# ahi y su zona de revelado es la franja inferior).
for _ in range(4):
    cmd(execute="input-send-event",
        arguments={"events": [{"type": "rel", "data": {"axis": "y", "value": 400}}]})
cmd(execute="input-send-event",
    arguments={"events": [{"type": "btn", "data": {"down": False, "button": "left"}}]})
print("POINTER=OK")
PY
}
P6_BEST=""
P6_BEST_DOCK=0
P6_SAW_TRACKED=0
P6_ACT_DOTS=""
# Instante (epoch) de captura del frame que califica: la marca windows_tracked
# solo vale si es de ese momento o anterior (una marca posterior no prueba que
# el shell trackeara cuando se saco el frame).
P6_CAP_EPOCH=""
# Evidencia de corridas anteriores FUERA: los frames se copian por glob a la
# carpeta de evidencia y no deben mezclarse con los de esta corrida (el README
# ya declaro frames viejos como si fueran de la corrida nueva).
rm -f "$SHOTS"/desk-p6-*.ppm "$P6_EV"/desk-p6-*.ppm "$P6_EV"/desk-p6-*.png \
      "$P6_EV/t1-dock-verdict.txt" "$P6_EV/dock-activity-verdict.txt" 2>/dev/null || true
# La sonda abre kate y konsole DESPUES de que arranque la sesion; si se captura
# antes, el frame sale con el dock fijado pero sin puntos de actividad y no
# prueba nada de la deuda del §2. Se espera la marca windows_opened.
# Presupuesto REAL de la sonda (guest-p6-dock.sh): espera WAYLAND_DISPLAY hasta
# 60 s, bus de sesion hasta 180 s y dueno del tracker hasta 60 s antes de su
# primera marca; con TCG eso son hasta ~300 s solo para llegar al bus. Con el
# borde anterior (180 s) la corrida abortaba la serie mientras la sonda seguia
# esperando: medido 2026-12-11T00:44Z, 0 marcas en el serial a los 180 s con
# orion-session ya iniciada. 150 x 3 s = 450 s cubre el peor caso.
say "  esperando P6MARK windows_opened (max 450 s)"
for i in $(seq 1 150); do
  if grep -aq 'P6MARK windows_opened' "$SER" 2>/dev/null; then
    say "  marca windows_opened vista (i=$i)"
    break
  fi
  sleep 3
done
# La marca windows_tracked la emite la sonda DESPUES de abrir kate+konsole, contar
# las ventanas por D-Bus y confirmarlas (guest-p6-dock.sh:104-116): en la corrida
# 19:31Z llego 66 s despues de windows_opened (t=1796671877 -> 1796671943) y la
# serie, que arrancaba al ver windows_opened, capturo sus 12 frames ANTES de la
# marca -> dots=48 con tracked=0 y T1_DOCK=AUSENTE por orden, no por contenido.
# Por eso la serie espera la marca (borde 150 s) antes de capturar; si no llega,
# la serie corre igual y el gate devuelve AUSENTE con la causa en el veredicto.
say "  esperando P6MARK windows_tracked (max 150 s) antes de capturar"
for i in $(seq 1 50); do
  if grep -aq 'P6MARK windows_tracked' "$SER" 2>/dev/null; then
    P6_SAW_TRACKED=1
    say "  marca windows_tracked vista (i=$i); arranca la serie"
    break
  fi
  sleep 3
done
[ "$P6_SAW_TRACKED" -eq 1 ] || say "  AVISO: windows_tracked no llego en 150 s; la serie corre igual"
for n in $(seq 1 12); do
  if grep -aq 'P6MARK windows_tracked' "$SER" 2>/dev/null; then
    P6_SAW_TRACKED=1
    say "  frame $n: marca windows_tracked vista"
  fi
  pointer_to_dock >/dev/null 2>&1
  capture "p6-$n" 3
  FRAME_EPOCH=$(date +%s)
  F="$SHOTS/desk-p6-$n.ppm"
  [ -f "$F" ] || continue
  FW=$(head -2 "$F" | tail -1 | awk '{print $1}')
  if [ "${FW:-0}" != "${ORION_XRES:-1280}" ]; then
    say "  frame $n: ${FW}px de ancho (no es el escritorio); se descarta"
    continue
  fi
  # La banda del dock (inferior) es la que tiene que mostrar estructura.
  DOCKP=$(python3 "$REPO/tools/lab/desktop-verdict.py" "$F" 2>&1)
  DOCKP_RC=$?
  if [ "$DOCKP_RC" -gt 1 ]; then
    say "  frame $n: desktop-verdict.py fallo (rc=$DOCKP_RC): $(printf '%s' "$DOCKP" | head -1)"
    exit 3
  fi
  DOCKP=$(printf '%s\n' "$DOCKP" | sed -n 's/^DOCK=.* peak=\([0-9.]*\)%.*/\1/p' | head -1)
  if [ -z "$DOCKP" ]; then
    # Antes: DOCKP=${DOCKP:-0} convertia una dependencia rota en "0%" y el
    # veredicto salia limpio. Ahora falla ruidoso con el path medido.
    say "  DEPS=FAIL desktop-verdict.py no imprimio DOCK peak sobre $F"
    echo "DESKTOP_PROVE=ABORT medidor_sin_salida=desktop-verdict.py frame=$F"
    exit 3
  fi
  # Criterio T1: el peak de luminancia NO distingue "Dock revelado con dos
  # ventanas" de "Dock oculto" (2.82% sobre ruido 1.72%, x1.6, bajo el umbral
  # x2.5 del veredicto generico). Lo que si distingue son las firmas de color
  # del panel y de los glifos, mas los puntos de actividad bajo los iconos.
  DA=$(python3 "$REPO/tools/lab/dock-activity.py" "$F" 2>&1)
  DA_RC=$?
  if [ "$DA_RC" -ne 0 ]; then
    say "  frame $n: dock-activity.py fallo (rc=$DA_RC): $(printf '%s' "$DA" | head -1)"
    exit 3
  fi
  printf '%s\n' "$DA" > "$P6_EV/dock-activity-verdict.txt"
  DA_OK=$(printf '%s\n' "$DA" | sed -n 's/^DOCK_ACTIVITY=\([A-Z]*\)/\1/p' | head -1)
  DOTS=$(printf '%s\n' "$DA" | sed -n 's/.*DOCK_DOTS=\([0-9]*\).*/\1/p' | head -1)
  if [ -z "$DA_OK" ] || [ -z "$DOTS" ]; then
    say "  DEPS=FAIL dock-activity.py sin DOCK_ACTIVITY/DOCK_DOTS sobre $F"
    exit 3
  fi
  say "  frame $n: DOCK_peak=${DOCKP}% dock_activity=${DA_OK} dots=${DOTS} tracked=${P6_SAW_TRACKED}"
  # El frame solo sirve si el shell estaba trackeando las ventanas de la sonda
  # CUANDO se saco: la marca windows_tracked gatea el veredicto (antes se
  # logueaba y no se usaba).
  if [ "$DA_OK" = SI ] && [ "$DOTS" -gt 0 ] && [ "$P6_SAW_TRACKED" -eq 1 ]; then
    P6_BEST="$F"; P6_BEST_DOCK="$DOCKP"; P6_ACT_DOTS="$DOTS"
    P6_CAP_EPOCH="$FRAME_EPOCH"
    # CONGELADO DE MARCAS EN EL INSTANTE DE CALIFICACION.
    # Antes las marcas se copiaban recien en el paso 7 (al cerrar la corrida): si
    # el serial se cortaba o el paso 7 no llegaba, el gate leia un archivo sin
    # `windows_tracked` y devolvia AUSENTE sobre un frame que SI calificaba (fue
    # exactamente el falso AUSENTE de la corrida 2026-12-07T18:13Z). Ahora la
    # evidencia de marcas se escribe aca, junto al frame que las usa.
    P6_MARKS_SNAP="$P6_EV/in-guest/serial-marks.txt"
    mkdir -p "$P6_EV/in-guest"
    grep -a 'P6MARK' "$SER" > "$P6_MARKS_SNAP" 2>/dev/null || true
    if ! grep -aq 'P6MARK windows_tracked' "$P6_MARKS_SNAP"; then
      say "  frame $n: califico pero la marca no quedo en $P6_MARKS_SNAP; NO se congela"
      P6_BEST=""; P6_BEST_DOCK=0; P6_ACT_DOTS=""
      continue
    fi
    cp -f "$P6_BEST" "$P6_EV/dock-ventanas.ppm" 2>/dev/null || true
    { echo "FRAME=$P6_BEST"
      echo "DOTS=$DOTS"
      echo "DOCK_PEAK=${DOCKP}%"
      echo "SNAP_AT=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
      echo "--- marcas crudas del puerto serie en ese instante ---"
      grep -a 'P6MARK' "$SER" 2>/dev/null
    } > "$P6_EV/in-guest/t1-dock-verdict.txt"
    say "  frame $n: Dock con actividad de ventana (dots=$DOTS, tracked=1); marcas congeladas; fin de la serie"
    break
  fi
  if [ "$DA_OK" = SI ]; then
    say "  frame $n: dots=$DOTS pero sin marca windows_tracked; NO califica, se sigue midiendo"
  fi
  if grep -aq 'P6MARK closed' "$SER" 2>/dev/null; then
    say "  ventanas cerradas (marca): fin de la serie"
    break
  fi
done
P6_VERDICT=AUSENTE
P6_FRAME_EV=""
if [ -n "${P6_BEST:-}" ]; then
  cp -f "$P6_BEST" "$P6_EV/dock-ventanas.ppm" 2>/dev/null
  P6_FRAME_EV="$P6_EV/dock-ventanas.ppm"
  python3 "$REPO/tools/lab/ppm2png.py" "$P6_BEST" "$P6_EV/dock-ventanas.png" \
      > "$P6_EV/png.txt" 2>&1 || say "  AVISO: ppm2png fallo, ver $P6_EV/png.txt"
  python3 "$REPO/tools/lab/desktop-verdict.py" "$P6_BEST" \
      > "$P6_EV/dock-frame-verdict.txt" 2>&1
fi
# Marcas del serial: las de CALIFICACION (in-guest/serial-marks.txt) las congelo
# la serie en el frame que califico y no se pisan aca. Este volcado de cierre va
# a serial-marks-final.txt (puede tener mas marcas: activated) y solo llena
# serial-marks.txt si la serie no alcanzo a congelar nada.
mkdir -p "$P6_EV/in-guest"
grep -a 'P6MARK' "$SER" > "$P6_EV/in-guest/serial-marks-final.txt" 2>/dev/null || true
if [ ! -s "$P6_EV/in-guest/serial-marks.txt" ]; then
  cp -f "$P6_EV/in-guest/serial-marks-final.txt" "$P6_EV/in-guest/serial-marks.txt" 2>/dev/null || true
fi
cp -f "$SER" "$P6_EV/in-guest/serial-c.log" 2>/dev/null || true
# Unica fuente del criterio T1 (tools/lab/t1-dock-gate.sh): CAPTURADO exige
# DOCK_ACTIVITY=SI Y DOCK_DOTS>0 Y la marca windows_tracked. Antes bastaba
# "P6_ACT_DOTS no vacio" y la marca solo se logueaba.
GATE_RC=0
P6_INGUEST="$P6_EV/in-guest"
mkdir -p "$P6_INGUEST"
if [ -n "$P6_FRAME_EV" ]; then
  # La marca se busca en el snapshot congelado Y en el serial crudo de ESTA
  # corrida, pero ACOTADA al instante de captura del frame (--before): una
  # marca posterior al frame no prueba que el shell trackeara entonces y
  # convertiria un "AUSENTE por orden" en CAPTURADO. El criterio no se relaja.
  GATE=$(bash "$REPO/tools/lab/t1-dock-gate.sh" "$P6_FRAME_EV" \
         --before "${P6_CAP_EPOCH:-$(date +%s)}" \
         "$P6_INGUEST/serial-marks.txt" "$SER" 2>&1)
  GATE_RC=$?
  if [ "$GATE_RC" -gt 1 ]; then
    say "  T1_GATE=FAIL rc=$GATE_RC"
    printf '%s\n' "$GATE" > "$P6_INGUEST/t1-dock-verdict.txt"
    echo "DESKTOP_PROVE=ABORT t1_dock_gate_rc=$GATE_RC"
    exit 3
  fi
  printf '%s\n' "$GATE" > "$P6_INGUEST/t1-dock-verdict.txt"
  cp -f "$P6_INGUEST/t1-dock-verdict.txt" "$P6_EV/t1-dock-verdict.txt" 2>/dev/null || true
  P6_VERDICT=$(printf '%s\n' "$GATE" | sed -n 's/^T1_DOCK=\([A-Z]*\).*/\1/p' | head -1)
  P6_VERDICT=${P6_VERDICT:-ERROR}
else
  {
    echo "FRAME=ninguno"
    echo "T1_DOCK=AUSENTE"
    echo "MOTIVO=ningun frame de la serie cumplio DOCK_ACTIVITY=SI con windows_tracked"
    echo "WINDOWS_TRACKED_MARK=$P6_SAW_TRACKED"
  } > "$P6_INGUEST/t1-dock-verdict.txt"
  cp -f "$P6_INGUEST/t1-dock-verdict.txt" "$P6_EV/t1-dock-verdict.txt" 2>/dev/null || true
fi
say "  T1_DOCK=$P6_VERDICT DOCK_peak=${P6_BEST_DOCK}% dots=${P6_ACT_DOTS:-0} marcas_tracked=$P6_SAW_TRACKED frame=$(basename "${P6_BEST:-ninguno}")"
for f in "$SHOTS"/desk-p6-*.ppm; do [ -f "$f" ] && cp -f "$f" "$P6_EV/"; done
# El PNG de cada frame se regenera desde SU ppm: antes solo el mejor frame tenia
# PNG y los demas quedaban de corridas viejas (png 12:16 vs ppm 12:22).
for f in "$P6_EV"/desk-p6-*.ppm; do
  [ -f "$f" ] && python3 "$REPO/tools/lab/ppm2png.py" "$f" "${f%.ppm}.png" >/dev/null 2>&1 || true
done


# ---------------------------------------------------------------- 6. analisis
say "== 6. analisis de bandas del ultimo frame =="
# Solo frames BASE: los de la serie P6 llevan el puntero en el Dock y una
# ventana real tapando el centro, y estan pensados para el criterio de T1, no
# para el veredicto de superficie del escritorio.
LAST=$(ls -1t "$SHOTS"/desk-*.ppm 2>/dev/null | grep -v '/desk-p6-' | head -1)
{ echo "frame=$LAST"
  python3 "$REPO/docs/evidence/phase4-virgl/fb-bands.py" "$LAST"
} | tee "$EV/fb-bands.txt"

# Veredicto real: distingue escritorio dibujado por el shell de texto de fbcon.
# fb-bands solo agrupa franjas de luminancia; con la consola tambien da PASS.
say "== 6b. veredicto DESKTOP (criterios de superficie, no de pixeles) =="
DESKTOP_VERDICT=FAIL
if [ -n "$LAST" ] && [ -f "$LAST" ]; then
  if python3 "$REPO/tools/lab/desktop-verdict.py" "$LAST" \
        > "$EV/fb-desktop.txt" 2>&1; then
    DESKTOP_VERDICT=PASS
  fi
  cat "$EV/fb-desktop.txt"
else
  echo "FB_FAIL=sin frame capturado" | tee "$EV/fb-desktop.txt"
fi

# Un DESKTOP=PASS sobre un fotograma congelado no vale si la sesion cayo a
# consola: el ultimo frame queda en pantalla aunque no haya compositor vivo.
#
# T2 (2026-12-08): el prompt "orion login:" NO es evidencia de caida. Lo imprime
# serial-getty@ttyS0, que arranca en todo boot (serial-c.log:761-762) y comparte
# el puerto donde la sonda escribe sus marcas (serial-c.log:778). La version
# anterior marcaba DOWN al ver ese prompt sin marcas P5, de modo que una corrida
# sin la sonda P5 -- o con la sonda fallada -- se reportaba como "el guest volvio
# a fbcon", cosa que el serial desmentia: en la corrida DOWN de 2026-12-01 no
# habia una sola linea de parada de orion-session (P5-ESCRITORIOS-VIRTUALES §5).
# Ahora DOWN exige evidencia POSITIVA de parada; sin parada y con evidencia de
# arranque la sesion se reporta UP.
SESSION_VERDICT=UP
SESSION_START=$(grep -ac 'Started orion-session@' "$SER" 2>/dev/null || true)
SESSION_STOP=$(grep -acE 'Stopped .*orion-session|orion-session[^ ]*\.service: (Failed|Stopped)|Failed to start orion-session|Stopped target graphical' "$SER" 2>/dev/null || true)
SESSION_LOGIN=$(grep -ac 'orion login:' "$SER" 2>/dev/null || true)
say "  sesion en el serial: start=${SESSION_START:-0} stop=${SESSION_STOP:-0} getty=${SESSION_LOGIN:-0}"
if [ "${SESSION_STOP:-0}" -gt 0 ]; then
  # Parada explicita de la unidad de sesion: la caida es real.
  SESSION_VERDICT=DOWN
elif grep -aq 'P5MARK selector_open' "$SER" 2>/dev/null \
  || grep -aq 'P6MARK windows_tracked' "$SER" 2>/dev/null; then
  # Marcas que solo puede escribir una sonda con el compositor vivo.
  SESSION_VERDICT=UP_POR_MARCAS
elif [ "${SESSION_START:-0}" -gt 0 ]; then
  # Arranco la sesion y nada la detuvo: viva, aunque la sonda no haya marcado.
  SESSION_VERDICT=UP_POR_SERVICIO
else
  SESSION_VERDICT=DOWN
fi
# El frame base se captura SIN puntero encima, y el Dock se auto-oculta: no
# puede probar la deuda del §2 (Dock reflejando ventanas reales). Esa prueba es
# la serie §5c. Si 5c capturo el Dock con la marca de ventanas trackeadas, el
# escritorio queda probado aunque el frame base no muestre el Dock.
P6_DOCK_VERDICT=$(sed -n 's/^T1_DOCK=\([A-Z]*\).*/\1/p' "$P6_EV/t1-dock-verdict.txt" 2>/dev/null | head -1)
if [ "$DESKTOP_VERDICT" = FAIL ] && [ "${P6_DOCK_VERDICT:-}" = CAPTURADO ]; then
  say "  base FAIL + Dock probado en 5c -> DESKTOP=PASS_DOCK"
  {
    echo "--- re-evaluacion T1 (serie 5c) ---"
    echo "FRAME_BASE=FAIL (frame sin puntero: el Dock se auto-oculta)"
    echo "T1_DOCK=CAPTURADO DOCK_peak=${P6_BEST_DOCK}% dock_dots=${P6_ACT_DOTS:-0}"
    echo "DESKTOP=PASS_DOCK_VENTANA"
  } >> "$EV/fb-desktop.txt"
  DESKTOP_VERDICT=PASS_DOCK
fi
say "DESKTOP=$DESKTOP_VERDICT SESSION=$SESSION_VERDICT frame=$LAST"
echo "FRAME_VERDICT=DESKTOP=$DESKTOP_VERDICT SESSION=$SESSION_VERDICT" | tee "$EV/fb-desktop.txt.verdict"

# ---------------------------------------------------------------- 7. copiar evidencia
say "== 7. copiar evidencia al repo =="
cp -f "$SER" "$EV/serial-c.log" 2>/dev/null
cp -f "$LOGS/qemu-c.log" "$EV/qemu-c.log" 2>/dev/null
cp -f "$LOGS/qemu-c-cmd.txt" "$EV/qemu-c-cmd.txt" 2>/dev/null
# Solo los tres frames base de esta corrida: un glob copiaba tambien la serie
# P6/P5 y reescribia image.sha256 aunque la imagen no se hubiera reconstruido.
for f in desk-1.ppm desk-2.ppm desk-3.ppm; do
  [ -f "$SHOTS/$f" ] && cp -f "$SHOTS/$f" "$EV/"
done
# La serie P5 no se vuelca en masa: 30 PPM de 3 MB por corrida ensuciaban la
# evidencia versionada (medido 2026-12-11T00:55Z). El unico frame P5 que vale es
# `selector-abierto.ppm`, que ya se copia al cerrar la serie, y su veredicto
# apunta a la ruta del lab (`/var/tmp/orion-lab/logs/shots/...`).
if [ -f "$LAB/runtime/orion-os-test.img.sha256" ]; then
  # La sha se copia solo si corresponde a la imagen con la que se corrio.
  cp -f "$LAB/runtime/orion-os-test.img.sha256" "$EV/image.sha256" 2>/dev/null
fi

say "== 8. QEMU se deja VIVO (pid $(pgrep -f 'qemu-system-x86_64 .*orion-c' | head -1)) =="
grep -aE 'No render nodes|CREATE_DUMB|layer surface has a width|fatal error|compositing type|OpenGL' "$SER" 2>/dev/null | tail -20
say "=== DESKTOP PROVE end $(date -Is) ==="
echo "DESKTOP_PROVE=DONE desktop=$DESKTOP_VERDICT session=$SESSION_VERDICT"
