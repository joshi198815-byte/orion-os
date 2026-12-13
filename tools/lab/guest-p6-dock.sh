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
# Marca de arranque: sin ella no se puede distinguir "la sonda esta esperando"
# de "el unit no corrio nunca". Medido 2026-12-11T00:44Z: 0 P6MARK a los 180 s
# con orion-session ya iniciada y /var/log/orion-p6-dock.txt ausente.
mark probe_start

export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/1000/bus"
TRACKER=org.orion.WindowTracker
IFACE=org.orion.WindowTracker
PROPS=org.freedesktop.DBus.Properties
DIAG=/home/orion/.local/state/orion/shell-diag.log

asuser()  { runuser -u orion -- env XDG_RUNTIME_DIR=/run/user/1000 \
              WAYLAND_DISPLAY="$WDISP" DISPLAY=:0 "$@" 2>&1; }
ds()      { timeout 15 runuser -u orion -- dbus-send --session --print-reply "$@" 2>&1 || true; }
owner()   { ds --dest=org.freedesktop.DBus / org.freedesktop.DBus.NameHasOwner \
              "string:$TRACKER"; }
state()   { ds --dest="$TRACKER" / "$PROPS".GetAll "string:$IFACE"; }
# Properties.Get puntual de Count: GetAll devuelve el dict entero y en TCG
# tarda; y el conteo util es el ULTIMO campo de la linea (`variant uint32 2`),
# no el segundo ("uint32") — ese bug dejaba COUNT vacio y hacia que la sonda
# marcara windows_missing con dos chips en pantalla (medido 2026-12-10 04:13Z).
count()   {
    ds --dest="$TRACKER" / "$PROPS".Get "string:$IFACE" "string:Count" \
        | awk '/uint32/ {print $NF; exit}'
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
    [ $((i % 10)) -eq 0 ] && { echo "esperando bus de sesion i=$i"; mark "wait_bus i=$i"; }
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

# --- 1b. esperar a que el tracker este DISPONIBLE -----------------------
# Medido 2026-12-12: la sonda abria kate/konsole apenas arrancaba la sesion y el
# tracker aun reportaba `available=false backend=kwin-scripting lastError=`
# (vacio). Resultado: 60 s contando un modelo que no existia y una marca
# `windows_missing` que se lee como "no hay ventanas" cuando el problema era que
# KWin todavia no tenia el script publicador. Se espera a `available=true` y, si
# nunca llega, se dice con una marca propia: son causas distintas.
TRACKER_OK=no
for _ in $(seq 1 50); do
    if grep -ahqs 'ORION_TASKBAR .*available=true' \
        "$DIAG" /home/*/.local/state/orion/*.log 2>/dev/null; then
        TRACKER_OK=si
        break
    fi
    sleep 3
done
echo "tracker_disponible=${TRACKER_OK}"
if [ "$TRACKER_OK" != si ]; then
    # Rastro de por que: la ultima linea del tracker, tal cual la escribio el shell.
    LAST_TAG=$(grep -ah 'ORION_TASKBAR' "$DIAG" /home/*/.local/state/orion/*.log 2>/dev/null \
        | tail -1)
    printf 'P7TRACK ultimo=%s\n' "${LAST_TAG:-<sin linea ORION_TASKBAR>}" >/dev/ttyS0 2>/dev/null || true
    mark tracker_unavailable
    echo "P6_DOCK=TRACKER_UNAVAILABLE"
    exit 1
fi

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
# Fuente primaria: Properties.Get Count (una sola propiedad, barata en TCG).
# Respaldo: el propio log del shell (`ORION_TASKBAR ... total=N`), que es el
# mismo numero que pinta la taskbar — si el bus falla pero el modelo tiene
# ventanas, la marca debe salir igual.
COUNT=""
for i in $(seq 1 20); do
    COUNT=$(count)
    [ -n "${COUNT:-}" ] && [ "${COUNT:-0}" -ge 1 ] && break
    sleep 3
done
if [ -z "${COUNT:-}" ] || [ "${COUNT:-0}" -lt 1 ]; then
    LCOUNT=$(grep -ah -o 'ORION_TASKBAR qml tag=[a-z]* total=[0-9]*' \
        "$DIAG" /home/*/.local/state/orion/*.log 2>/dev/null | tail -1 \
        | sed -n 's/.*total=//p')
    [ -n "${LCOUNT:-}" ] && COUNT=$LCOUNT
fi
STATE=$(state)
echo "-- GetAll tras abrir ventanas (intento $i) --"
printf '%s\n' "${STATE:-<vacio>}" | sed 's/^/  /' | head -60
echo "tracker_count=${COUNT:-<vacio>}"
# La marca solo se emite si el tracker REALMENTE reporto ventanas. Antes iba
# incondicional, asi que una corrida sin ventanas dejaba `windows_tracked` en el
# serial y el host lo leia como exito (falso positivo medido el 2026-12-10).
if [ -n "${COUNT:-}" ] && [ "${COUNT:-0}" -ge 1 ]; then
    mark windows_tracked
elif grep -ahqs 'ORION_TASKBAR .*available=false' "$DIAG" /home/*/.local/state/orion/*.log 2>/dev/null; then
    # El modelo no existe: no es "cero ventanas", es "sin tracker".
    mark tracker_unavailable
else
    mark windows_missing
fi

# El rastro del tracker se vuelca una sola vez mas abajo: antes habia un bloque
# duplicado que escribia P7TRACK dos veces y ensuciaba el conteo del host.
# El shell anuncia cada evento del tracker con qInfo (`ORION_TRACKER ...`) y eso
# cae en el journal de la sesion; el serial es la unica salida que ve el host,
# asi que se copia ahi con prefijo P7TRACK. Sin esto la evidencia pixel no se
# puede cruzar con el modelo real.
echo "-- rastro del tracker (log del shell) --"
# El orion-shell corre en la sesion del usuario y su stdout va a
# $XDG_STATE_HOME/orion/*.log (desktop/session/orion-session:17-18), no al
# journal del sistema: journalctl como root no lo ve. Se busca el archivo real.
TRACE=""
for f in "$DIAG" /home/*/.local/state/orion/*.log /root/.local/state/orion/*.log; do
    [ -f "$f" ] || continue
    HIT=$(grep -a -E 'ORION_TRACKER|ORION_TASKBAR' "$f" 2>/dev/null | tail -12)
    [ -n "$HIT" ] && TRACE="$HIT"
done
[ -z "$TRACE" ] && TRACE=$(timeout 20 journalctl -b --no-pager -o cat 2>/dev/null | grep -a -E 'ORION_TRACKER|ORION_TASKBAR' | tail -12)
if [ -n "$TRACE" ]; then
    printf '%s\n' "$TRACE" | while IFS= read -r line; do
        printf 'P7TRACK %s\n' "$line" >/dev/ttyS0 2>/dev/null || true
    done
else
    printf 'P7TRACK none\n' >/dev/ttyS0 2>/dev/null || true
fi

# KWin es quien carga el script publicador: si `loadScript` contesta OK y el JS
# revienta, el unico rastro vive en el journal del compositor. Se vuelca aparte
# (P7KWIN). Acotado con -n y timeout: en TCG un journalctl abierto tarda minutos
# y dejaba la sonda colgada antes de escribir nada (medido 2026-12-10 04:14Z).
{
    printf 'P7STATE shell_pid=%s kwin_pid=%s\n' \
        "$(pgrep -x orion-shell | head -1)" "$(pgrep -x kwin_wayland | head -1)" >/dev/ttyS0 2>/dev/null || true
    printf 'P7STATE state_dir=%s\n' \
        "$(ls /home/orion/.local/state/orion/ 2>/dev/null | tr '\n' ' ')" >/dev/ttyS0 2>/dev/null || true
    for u in plasma-kwin_wayland kwin_wayland kwin_x11; do
        timeout 25 journalctl -b --no-pager -o cat -u "$u" -n 400 2>/dev/null \
            | grep -aiE 'orion|loadScript|script|javascript|error' | tail -10 \
            | while IFS= read -r line; do
                printf 'P7KWIN %s: %s\n' "$u" "$line" >/dev/ttyS0 2>/dev/null || true
            done
    done
} || true

# Estado real del scripting: si KWin tiene o no cargado el publicador.
{
    for id in 1 2 3; do
        R=$(timeout 10 qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.isScriptLoaded "$id" 2>/dev/null || true)
        [ -n "$R" ] && printf 'P7DBUS isScriptLoaded %s=%s\n' "$id" "$R" >/dev/ttyS0 2>/dev/null || true
    done
    timeout 10 qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting 2>/dev/null | head -4 \
        | while IFS= read -r line; do
            printf 'P7DBUS api %s\n' "$line" >/dev/ttyS0 2>/dev/null || true
        done
} || true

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
