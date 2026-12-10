#!/bin/bash
# ORION OS - T1: evidencia VISUAL in-guest del Dock con ventanas REALES.
#
# Corre dentro del guest como /usr/local/bin/orion-p6-dock.sh, lanzado por
# orion-p6-dock.service (WantedBy=orion-graphical.target), igual que la sonda P5.
# No inventa estado: cada hito se anuncia por el puerto serie (P6MARK) y el host
# fotografia el framebuffer cuando la marca aparece.
#
# 1. espera la sesion grafica y el servicio org.orion.WindowTracker del shell
# 2. lee el estado del tracker por el bus de sesion
# 3. abre DOS ventanas reales instaladas en la imagen (kate + konsole)
# 4. confirma por el bus que el tracker las publica
# 5. alterna la ventana activa con org.kde.kwin.Scripting (script propio)
# 6. sostiene el estado para que el host capture y cierra
#
# Transporte: dbus-send como el usuario orion, el MISMO camino que la sonda P5
# (busctl como root no llego al bus de sesion en la corrida 18:01: el bucle de
# espera agoto 90 intentos sin error visible y la sonda murio sin marcas).
# Escribe /var/log/orion-p6-dock.txt y sella "P6_DOCK=DONE".
set -uo pipefail
OUT=/var/log/orion-p6-dock.txt
exec >"$OUT" 2>&1

SERMARK=/dev/ttyS0
mark() { printf 'P6MARK %s t=%s\n' "$1" "$(date +%s)" >"$SERMARK" 2>/dev/null || true; }

export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/1000/bus"
TRACKER=org.orion.WindowTracker
IFACE=org.orion.WindowTracker
PROPS=org.freedesktop.DBus.Properties
DIAG=/home/orion/.local/state/orion/shell-diag.log

asuser()  { runuser -u orion -- env XDG_RUNTIME_DIR=/run/user/1000 \
              WAYLAND_DISPLAY="$WDISP" DISPLAY=:0 "$@" 2>&1; }
ds()      { runuser -u orion -- dbus-send --session --print-reply "$@" 2>&1; }
owner()   { ds --dest=org.freedesktop.DBus / org.freedesktop.DBus.NameHasOwner \
              "string:$TRACKER"; }
state()   { ds --dest="$TRACKER" / "$PROPS".GetAll "string:$IFACE"; }
# GetAll devuelve variant/array/dict entries; el conteo util es el mayor entero
# de una linea "uint32 N" (count) o del array de ventanas.
count()   {
    state | awk '/uint32/ {print $2}' | sort -rn | head -1
}

echo "== P6 DOCK $(date -Is) =="

# El display Wayland real se lee del entorno del compositor: asumir wayland-0
# hace que kate/konsole arranquen y mueran sin ventana (y el frame saldria sin
# ventanas, con el dock sin puntos de actividad).
WDISP=""
for i in $(seq 1 30); do
    KPID=$(pgrep -x kwin_wayland | head -1)
    if [ -n "${KPID:-}" ]; then
        WDISP=$(tr '\0' '\n' <"/proc/$KPID/environ" 2>/dev/null \
                | sed -n 's/^WAYLAND_DISPLAY=//p' | head -1)
        [ -n "$WDISP" ] && break
    fi
    sleep 2
done
WDISP=${WDISP:-wayland-0}
echo "wayland_display=$WDISP"

# --- 1. sesion ------------------------------------------------------------
KWIN_OK=0
for i in $(seq 1 90); do
    if [ -S /run/user/1000/bus ] && asuser dbus-send --session --print-reply \
         --dest=org.freedesktop.DBus / org.freedesktop.DBus.ListNames >/dev/null 2>&1; then
        KWIN_OK=1
        echo "bus_sesion=OK i=$i"
        break
    fi
    [ $((i % 10)) -eq 0 ] && echo "esperando bus de sesion i=$i"
    sleep 2
done
[ "$KWIN_OK" -eq 1 ] || echo "bus_sesion=FALLA"
echo "shell_pid=$(pgrep -x orion-shell | head -1) kwin_pid=$(pgrep -x kwin_wayland | head -1)"

# El shell registra org.orion.WindowTracker y carga el script de KWin; el
# Snapshot inicial llega por callDBus despues.
OWNER=no
for i in $(seq 1 60); do
    OUT_OWNER=$(owner)
    if printf '%s' "$OUT_OWNER" | grep -q 'boolean true'; then OWNER=si; break; fi
    [ $((i % 10)) -eq 0 ] && echo "esperando $TRACKER i=$i -> $(printf '%s' "$OUT_OWNER" | head -1)"
    sleep 2
done
echo "tracker_owner=$OWNER"
sleep 6
echo "-- GetAll / (antes de abrir ventanas) --"
state | sed 's/^/  /' | head -40
echo "count_antes=$(count)"
mark tracker_pre

# --- 2. dos ventanas reales ----------------------------------------------
# kate y konsole son las apps graficas KDE instaladas en la imagen (dolphin NO
# esta: verificado con ls usr/bin/dolphin -> ausente).
echo "-- lanzando kate --"
asuser setsid -f kate /etc/os-release >/dev/null 2>&1
sleep 10
echo "-- lanzando konsole --"
asuser setsid -f konsole -e sleep 900 >/dev/null 2>&1
sleep 12
echo "pids: kate=$(pgrep -x kate | tr '\n' ' ') konsole=$(pgrep -x konsole | tr '\n' ' ')"
mark windows_opened

# --- 3. confirmacion por el bus de sesion --------------------------------
for i in $(seq 1 20); do
    STATE=$(state)
    COUNT=$(printf '%s\n' "$STATE" | awk '/uint32/ {print $2}' | sort -rn | head -1)
    [ -n "${COUNT:-}" ] && [ "${COUNT:-0}" -ge 1 ] && break
    sleep 3
done
echo "-- GetAll tras abrir ventanas (intento $i) --"
printf '%s\n' "${STATE:-<vacio>}" | sed 's/^/  /' | head -60
echo "tracker_count=${COUNT:-<vacio>}"
mark windows_tracked
# El shell anuncia cada evento del tracker con qInfo (`ORION_TRACKER ...`) y eso
# cae en el journal de la sesion; el serial es la unica salida que ve el host,
# asi que se copia ahi con prefijo P7TRACK. Sin esto la evidencia pixel no se
# puede cruzar con el modelo real.
echo "-- rastro del tracker (log del shell) --"
# El orion-shell corre en la sesion del usuario y su stdout va a
# $XDG_STATE_HOME/orion/*.log (desktop/session/orion-session:17-18), no al
# journal del sistema: journalctl como root no lo ve. Se busca el archivo real.
TRACE=""
for f in /home/*/.local/state/orion/*.log /root/.local/state/orion/*.log; do
    [ -f "$f" ] || continue
    HIT=$(grep -a 'ORION_TRACKER' "$f" 2>/dev/null | tail -12)
    [ -n "$HIT" ] && TRACE="$HIT"
done
[ -z "$TRACE" ] && TRACE=$(journalctl -b --no-pager -o cat 2>/dev/null | grep -a 'ORION_TRACKER' | tail -12)
if [ -n "$TRACE" ]; then
    printf '%s\n' "$TRACE" | while IFS= read -r line; do
        printf 'P7TRACK %s\n' "$line" >/dev/ttyS0 2>/dev/null || true
    done
else
    printf 'P7TRACK none\n' >/dev/ttyS0 2>/dev/null || true
fi

# --- 4. ciclo de activacion entre las dos ventanas -----------------------
# API publica de scripting de KWin 6 (loadScript + start), la que documenta
# docs/roadmap/DESKTOP-MVP-STATUS.md §6.
JS=/tmp/orion-p6-activate.js
cat >"$JS" <<'JSEOF'
function p6cycle(tag) {
    var list = [];
    try { list = workspace.stackingOrder; } catch (e) { list = []; }
    var wins = [];
    for (var i = 0; i < list.length; ++i) {
        if (list[i] && list[i].normalWindow) wins.push(list[i]);
    }
    print("P6_JS " + tag + " n=" + wins.length);
    if (wins.length < 2) return;
    var cur = workspace.activeWindow;
    var idx = wins.indexOf(cur);
    var next = wins[(idx + 1) % wins.length];
    workspace.activeWindow = next;
    print("P6_JS " + tag + " from=" + (cur ? cur.resourceClass : "null")
          + " to=" + (next ? next.resourceClass : "null"));
}
p6cycle("A");
p6cycle("B");
JSEOF
chmod 0644 "$JS"
echo "-- ciclo de activacion (org.kde.kwin.Scripting) --"
LOAD=$(ds --dest=org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript "string:$JS")
echo "loadScript: $(printf '%s' "$LOAD" | tr '\n' ' ')"
SID=$(printf '%s\n' "$LOAD" | awk '/int32/ {print $2; exit}')
if [ -n "${SID:-}" ]; then
    echo "start: $(ds --dest=org.kde.KWin "/Script/$SID" org.kde.kwin.Script.start | tr '\n' ' ')"
    sleep 3
    echo "-- rastro del script (journal) --"
    journalctl -b --no-pager -o cat 2>/dev/null | grep -a 'P6_JS' | tail -10
    mark activated
else
    echo "activacion=NO (KWin no devolvio id de script)"
    mark activate_failed
fi

# --- 5. sostener para la captura del host -------------------------------
echo "-- GetAll tras el ciclo --"
state | sed 's/^/  /' | head -60
sleep "${ORION_P6_HOLD:-240}"
mark closing
pkill -x kate >/dev/null 2>&1
pkill -x konsole >/dev/null 2>&1
echo "-- GetAll tras cerrar las ventanas --"
state | sed 's/^/  /' | head -40
mark closed
echo "P6_DOCK=DONE"
mark done
