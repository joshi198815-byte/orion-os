#!/usr/bin/env bash
# T4 — sonda in-guest de audio y brillo REALES.
# Se instala como /usr/local/bin/orion-t4.sh y la ejecuta orion-t4.service dentro
# de orion-graphical.target. Informe en /var/log/orion-t4.txt, sella T4=DONE.
#
# Cada control se ejercita con el MISMO argv que usa el shell
# (desktop/shell/orion-shell/src/systemstatus.cpp):
#   volumen: wpctl set-volume @DEFAULT_AUDIO_SINK@ <n>%
#   mute   : wpctl set-mute   @DEFAULT_AUDIO_SINK@ toggle
#   brillo : brightnessctl set <n>%
# y se verifica con `wpctl get-volume @DEFAULT_AUDIO_SINK@`, que es exactamente lo
# que SystemStatus::probeAudio parsea para pintar el slider.
set -uo pipefail
OUT=/var/log/orion-t4.txt
: >"$OUT"
exec > >(tee -a "$OUT") 2>&1

U=orion
XRD="/run/user/$(id -u "$U" 2>/dev/null || echo 1000)"
ENVV=(env -u DISPLAY XDG_RUNTIME_DIR="$XRD" DBUS_SESSION_BUS_ADDRESS="unix:path=$XRD/bus")
LAST_OUT=""
LAST_RC=1

sec() { printf '\n### %s\n' "$*"; }
# as_orion <timeout> <etiqueta> <cmd...>  -> stdout limpio (LAST_OUT) + rc (LAST_RC)
as_orion() {
    local t="$1" label="$2"; shift 2
    local out err rc
    out=$(timeout "$t" runuser -u "$U" -- "${ENVV[@]}" "$@" 2>/tmp/t4.err); rc=$?
    err=$(tr -d '\r' </tmp/t4.err | head -3)
    printf '%s\n  $ %s\n  rc=%d\n' "$label" "$*" "$rc"
    [ -n "$out" ] && printf '%s\n' "$out" | sed 's/^/  | /'
    [ -n "$err" ] && printf '%s\n' "$err" | sed 's/^/  ! /'
    LAST_OUT=$out; LAST_RC=$rc
    return "$rc"
}

echo "ORION T4 — audio y brillo reales"
echo "fecha=$(date -Is) host=$(hostname) kernel=$(uname -r)"

# ---------------------------------------------------------------- 0. entorno
sec "0. binarios y paquetes"
for b in wpctl pw-cli pactl pipewire pipewire-pulse wireplumber brightnessctl orion-shell; do
    p=$(command -v "$b" 2>/dev/null) && printf 'OK   %-16s %s\n' "$b" "$p" \
        || printf 'MISS %-16s\n' "$b"
done
for p in pipewire-bin pipewire-pulse wireplumber pulseaudio-utils brightnessctl; do
    printf 'pkg  %-18s %s\n' "$p" "$(dpkg-query -W -f='${Version}' "$p" 2>/dev/null || echo AUSENTE)"
done
printf 'pkg  %-18s %s\n' pulseaudio \
    "$(dpkg-query -W -f='${Status}' pulseaudio 2>/dev/null | grep -q 'install ok installed' \
        && echo INSTALADO || echo 'no instalado (servidor = PipeWire)')"
echo "tarjeta_alsa:"
cat /proc/asound/cards 2>/dev/null | sed 's/^/  | /' || echo "  | sin /proc/asound/cards"

sec "0a2. permisos y plugin ALSA (por que no hay sinks)"
SESS_LOGS="/home/$U/.local/state/orion"
echo "grupos_orion=$(id -nG "$U" 2>/dev/null)"
echo "grupo_audio_miembros=[$(getent group audio | cut -d: -f4)]"
echo "nodos_dev_snd:"
ls -l /dev/snd 2>/dev/null | sed 's/^/  | /' || echo "  | sin /dev/snd"
echo "plugin_spa_alsa:"
ls -l /usr/lib/x86_64-linux-gnu/spa-0.2/alsa 2>/dev/null | sed 's/^/  | /' || echo "  | AUSENTE spa-0.2/alsa (falta libspa-0.2-modules)"
echo "pkg  libspa-0.2-modules $(dpkg-query -W -f='${Version}' libspa-0.2-modules 2>/dev/null || echo AUSENTE)"
echo "--- wireplumber.log: alsa/snd/permiso"
grep -aiE 'alsa|/dev/snd|permission|no such' "$SESS_LOGS/wireplumber.log" 2>/dev/null | tail -n 10 | sed 's/^/  | /'
echo "--- pipewire.log ($(stat -c %s "$SESS_LOGS/pipewire.log" 2>/dev/null || echo 0) B)"
tail -n 8 "$SESS_LOGS/pipewire.log" 2>/dev/null | sed 's/^/  | /'

sec "0b. esperar la sesion grafica y su pila de audio (max 120s)"
ready=0
for i in $(seq 1 40); do
    [ -S "$XRD/pipewire-0" ] && { ready=1; echo "  socket de PipeWire de la sesion a los $((i * 3))s"; break; }
    [ $((i % 5)) -eq 0 ] && echo "  t=$((i * 3))s aun sin socket de PipeWire"
    sleep 3
done
FALLBACK=no
if [ "$ready" != 1 ]; then
    FALLBACK=si
    echo "  la sesion no levanto PipeWire: la sonda arranca la pila como $U"
    for b in pipewire wireplumber pipewire-pulse; do
        command -v "$b" >/dev/null 2>&1 || { echo "  MISS $b"; continue; }
        setsid runuser -u "$U" -- "${ENVV[@]}" "$b" >/dev/null 2>&1 &
        echo "  lanzado $b"
        sleep 2
    done
    for i in $(seq 1 20); do
        [ -S "$XRD/pipewire-0" ] && { echo "  socket de PipeWire a los $((i * 2))s"; break; }
        sleep 2
    done
fi
echo "FALLBACK=$FALLBACK"
echo "ps relevante:"
ps -eo user,pid,args 2>/dev/null | grep -E 'orion-shell|kwin_wayland|pipewire|wireplumber|orion-session' \
    | grep -v grep | cut -c1-110 | sed 's/^/  /'
echo "bus=$([ -S "$XRD/bus" ] && echo si || echo no) pipewire_socket=$([ -S "$XRD/pipewire-0" ] && echo si || echo no) pulse_socket=$([ -S "$XRD/pulse/native" ] && echo si || echo no)"

sec "0c. nodos que publica PipeWire"
as_orion 25 "wpctl status" wpctl status
as_orion 20 "pactl list short sinks" pactl list short sinks
as_orion 20 "pactl list short modules" pactl list short modules

sec "0d. logs de la pila (antes de tocar volumen)"
U_HOME=$(getent passwd "$U" | cut -d: -f6)
LOGU="${U_HOME}/.local/state/orion"
echo "dir_logs_sesion=$LOGU [$([ -d "$LOGU" ] && ls -1 "$LOGU" | tr '\n' ' ' || echo ausente)]"
for f in "$LOGU/pipewire.log" "$LOGU/wireplumber.log" "$LOGU/pipewire-pulse.log"; do
    echo "--- $f ($([ -f "$f" ] && stat -c %s "$f" || echo ausente) B)"
    [ -f "$f" ] && tail -n 10 "$f" | cut -c1-160 | sed 's/^/  | /'
done
echo "--- marcas de audio en session.log"
grep -a 'audio de sesion\|pipewire' "$LOGU/session.log" 2>/dev/null | tail -n 6 | sed 's/^/  | /'

# --------------------------------------------- 1. fijar sink por defecto si falta
sec "1. sink por defecto"
as_orion 15 "wpctl inspect @DEFAULT_AUDIO_SINK@" wpctl inspect @DEFAULT_AUDIO_SINK@
DEFAULT_OK=no
[ "$LAST_RC" -eq 0 ] && DEFAULT_OK=si
if [ "$DEFAULT_OK" = no ]; then
    echo "  @DEFAULT_AUDIO_SINK@ sin resolver: se toma el primer sink publicado"
    SINK_ID=$(timeout 15 runuser -u "$U" -- "${ENVV[@]}" pactl list short sinks 2>/dev/null \
              | awk 'NR==1{print $1}')
    SINK_NAME=$(timeout 15 runuser -u "$U" -- "${ENVV[@]}" pactl list short sinks 2>/dev/null \
              | awk 'NR==1{print $2}')
    echo "  sink_id=[$SINK_ID] sink_name=[$SINK_NAME]"
    if [ -n "$SINK_ID" ]; then
        as_orion 15 "wpctl set-default $SINK_ID" wpctl set-default "$SINK_ID"
        sleep 2
        as_orion 15 "wpctl inspect @DEFAULT_AUDIO_SINK@ (tras set-default)" \
            wpctl inspect @DEFAULT_AUDIO_SINK@
        [ "$LAST_RC" -eq 0 ] && DEFAULT_OK=si
    fi
fi
echo "DEFAULT_SINK_OK=$DEFAULT_OK"

# ------------------------------------------------------- 2. audio: sink antes
sec "2. sink por defecto ANTES"
as_orion 15 "wpctl get-volume @DEFAULT_AUDIO_SINK@" wpctl get-volume @DEFAULT_AUDIO_SINK@
BEFORE=""; [ "$LAST_RC" -eq 0 ] && BEFORE="$LAST_OUT"
echo "antes_raw=[$BEFORE]"

# --------------------------------------------------- 3. cambio de volumen real
sec "3. cambio de volumen por el camino del control (SystemStatus::setVolume)"
# El guest puede venir ya en 42% (default de la imagen). Fijar 42 sobre 42 no
# cambia nada y el chequeo reportaba VOLUME_CHANGED=NO sin que el control
# estuviera roto: se elige un objetivo distinto del valor observado.
TARGET=42
case "$BEFORE" in *0.42*) TARGET=63 ;; esac
as_orion 15 "SET $TARGET%" wpctl set-volume @DEFAULT_AUDIO_SINK@ $TARGET%
as_orion 15 "get-volume tras $TARGET%" wpctl get-volume @DEFAULT_AUDIO_SINK@
AFTER42="$LAST_OUT"
as_orion 15 "SET 73%" wpctl set-volume @DEFAULT_AUDIO_SINK@ 73%
as_orion 15 "get-volume tras 73%" wpctl get-volume @DEFAULT_AUDIO_SINK@
AFTER73="$LAST_OUT"
as_orion 15 "SET $TARGET% (restaurar)" wpctl set-volume @DEFAULT_AUDIO_SINK@ $TARGET%
as_orion 15 "get-volume tras restaurar" wpctl get-volume @DEFAULT_AUDIO_SINK@
AFTERREST="$LAST_OUT"

# ------------------------------------------------------------- 4. mute real
sec "4. mute por el camino del control (SystemStatus::toggleMute)"
as_orion 15 "MUTE toggle" wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle
as_orion 15 "get-volume tras mutear" wpctl get-volume @DEFAULT_AUDIO_SINK@
MUTED="$LAST_OUT"
as_orion 15 "MUTE toggle (volver)" wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle
as_orion 15 "get-volume tras desmutear" wpctl get-volume @DEFAULT_AUDIO_SINK@
UNMUTED="$LAST_OUT"

# ------------------------------------------------------- 5. pactl (2do backend)
sec "5. pactl — backend alternativo de SystemStatus::probeAudio"
as_orion 20 "pactl get-sink-volume @DEFAULT_SINK@" pactl get-sink-volume @DEFAULT_SINK@
as_orion 20 "pactl get-sink-mute @DEFAULT_SINK@" pactl get-sink-mute @DEFAULT_SINK@
as_orion 20 "pactl info" pactl info

# ------------------------------------------------------------- 6. brillo real
sec "6. brillo: brightnessctl"
echo "sysfs_backlight=[$(ls /sys/class/backlight 2>/dev/null | tr '\n' ' ')]"
as_orion 10 "brightnessctl --version" brightnessctl --version
as_orion 10 "brightnessctl list" brightnessctl list
BC_LIST_RC=$LAST_RC
as_orion 10 "brightnessctl set 40% (camino de SystemStatus::setBrightness)" brightnessctl set 40%
echo "BRIGHTNESS_PRESENT=$([ -x /usr/bin/brightnessctl ] && echo SI || echo NO)"
echo "BRIGHTNESS_BACKLIGHT_DEVICES=$(ls /sys/class/backlight 2>/dev/null | wc -l)"
echo "BRIGHTNESS_LIST_RC=$BC_LIST_RC (1 = sin dispositivo de backlight en el guest)"
RULES=/etc/udev/rules.d/90-orion-backlight.rules
echo "BRIGHTNESS_UDEV_RULE=$([ -f "$RULES" ] && echo "$RULES ($(grep -c 'SUBSYSTEM==' "$RULES") reglas)" || echo AUSENTE)"
for d in /sys/class/backlight/* /sys/class/leds/*kbd_backlight; do
    [ -e "$d/brightness" ] && echo "  nodo $d/brightness $(stat -c '%U:%G %a' "$d/brightness" 2>/dev/null)"
done
echo "/proc/acpi/video: $([ -d /proc/acpi/video ] && ls /proc/acpi/video | tr '\n' ' ' || echo ausente)"

# ------------------------------------------------------------------ veredicto
sec "7. veredicto"
vol_changed=NO
[ -n "$BEFORE" ] && [ -n "$AFTER42" ] && [ "$BEFORE" != "$AFTER42" ] && vol_changed=SI
vol_second=NO
[ -n "$AFTER73" ] && [ "$AFTER73" != "$AFTER42" ] && vol_second=SI
vol_restore=NO
[ -n "$AFTERREST" ] && [ "$AFTERREST" = "$AFTER42" ] && vol_restore=SI
mute_changed=NO
case "$MUTED" in *MUTED*) [ "$MUTED" != "$UNMUTED" ] && mute_changed=SI ;; esac
echo "VOLUME_BEFORE=[$BEFORE]"
echo "VOLUME_AFTER_42=[$AFTER42]"
echo "VOLUME_AFTER_73=[$AFTER73]"
echo "VOLUME_RESTORED_42=[$AFTERREST]"
echo "VOLUME_CHANGED=$vol_changed"
echo "VOLUME_42_TO_73_CHANGED=$vol_second"
echo "VOLUME_RESTORE_OK=$vol_restore"
echo "MUTE_RAW_ON=[$MUTED]"
echo "MUTE_RAW_OFF=[$UNMUTED]"
echo "MUTE_TOGGLED=$mute_changed"
echo "AUDIO_FALLBACK_STACK=$FALLBACK"
# El brillo NO se puede medir en QEMU: no emula /sys/class/backlight (0
# dispositivos), asi que el veredicto del AUDIO no depende de el y la falta de
# hardware queda declarada aparte en BRIGHTNESS_VERDICT.
bright_dev="$(ls /sys/class/backlight 2>/dev/null | wc -l)"
if [ "$bright_dev" -gt 0 ]; then BRIGHT=HW_PRESENTE; else BRIGHT=NO_HW_EN_VM; fi
echo "BRIGHTNESS_VERDICT=$BRIGHT"
verdict=REVISAR
[ "$vol_changed" = SI ] && [ "$mute_changed" = SI ] && verdict=AUDIO_OK
echo "T4_VERDICT=$verdict"
echo "T4=DONE"
