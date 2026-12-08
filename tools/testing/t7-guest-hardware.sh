#!/usr/bin/env bash
# ORION OS — sonda in-guest de T7: comprueba que orion-hardware corre en el bus
# de SISTEMA y que publica valores reales (o Available=false con motivo).
# Se ejecuta como oneshot desde orion-t7.service (staged por t7-verify.sh) y
# escribe /var/log/orion-t7.txt. Salida literal: es evidencia, no resumen.
set -uo pipefail

OUT=/var/log/orion-t7.txt
SVC=org.orion.Hardware1
PATH_=/org/orion/Hardware1
IFACE=org.orion.Hardware1

: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }
sec() { printf '\n== %s ==\n' "$*" | tee -a "$OUT"; }

sec "0. identidad del guest"
say "DATE=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
say "KERNEL=$(uname -r)"
say "SERVICE_PRESENT=$([ -x /usr/bin/orion-hardware ] && echo SI || echo NO)"
say "UNIT_PRESENT=$([ -f /usr/lib/systemd/system/orion-hardware.service ] && echo SI || echo NO)"
say "DBUS_POLICY_PRESENT=$([ -f /usr/share/dbus-1/system.d/org.orion.Hardware1.conf ] && echo SI || echo NO)"

sec "1. espera del servicio (max 90 s)"
STATE=unknown
for _ in $(seq 1 45); do
    STATE=$(systemctl is-active orion-hardware.service 2>&1)
    [ "$STATE" = "active" ] && break
    sleep 2
done
say "SYSTEMCTL_IS_ACTIVE=$STATE"
systemctl show -p ActiveState -p SubState -p ExecMainStartTimestamp \
    -p NRestarts orion-hardware.service 2>&1 | sed 's/^/SHOW /' | tee -a "$OUT"
say "WANTS_LINK=$(readlink -f /etc/systemd/system/multi-user.target.wants/orion-hardware.service 2>/dev/null)"

sec "2. lectura directa del binario (misma logica, sin bus)"
/usr/bin/orion-hardware --print 2>&1 | sed 's/^/PRINT /' | tee -a "$OUT"

sec "3. el nombre esta en el bus de sistema"
busctl --system list 2>&1 | grep -E "orion|NAME" | tee -a "$OUT"

sec "4. introspeccion de la interfaz"
busctl --system introspect "$SVC" "$PATH_" "$IFACE" 2>&1 | sed 's/^/INTROSPECT /' | tee -a "$OUT"

sec "5. propiedades por busctl (lectura literal)"
for p in BatteryAvailable BatteryPercentage BatteryState BatteryReason \
         BrightnessAvailable BrightnessPercent BrightnessReason BacklightDevice \
         Sensors LastError; do
    v=$(busctl --system get-property "$SVC" "$PATH_" "$IFACE" "$p" 2>&1)
    rc=$?
    say "PROP $p rc=$rc -> $v"
done

sec "6. metodos de solo lectura"
say "SENSORNAMES=$(busctl --system call "$SVC" "$PATH_" "$IFACE" SensorNames 2>&1)"
say "SUMMARY=$(busctl --system call "$SVC" "$PATH_" "$IFACE" Summary 2>&1)"

sec "7. SetBrightness como el usuario de sesion (grupo video) y como root"
# Sin backlight el servicio debe rechazar con Error.Unavailable. Si hubiera
# backlight, esto escribiria el nodo: mismo camino que usa el shell.
if id orion >/dev/null 2>&1; then
    say "ORION_GROUPS=$(id -Gn orion 2>&1)"
    say "SET_AS_ORION=$(runuser -u orion -- busctl --system call "$SVC" "$PATH_" \
        "$IFACE" SetBrightness i 50 2>&1)"
    # Fuera de rango: el servicio debe rechazarlo con Error.InvalidValue ANTES de
    # mirar el nodo, asi que el error no puede ser Unavailable.
    say "SET_OUT_OF_RANGE=$(runuser -u orion -- busctl --system call "$SVC" "$PATH_" \
        "$IFACE" SetBrightness i 250 2>&1)"
fi
say "SET_AS_ROOT=$(busctl --system call "$SVC" "$PATH_" "$IFACE" SetBrightness i 50 2>&1)"

sec "8. estado de sysfs que el servicio observa"
say "POWER_SUPPLY=$(ls /sys/class/power_supply 2>/dev/null | tr '\n' ' ')"
say "BACKLIGHT=$(ls /sys/class/backlight 2>/dev/null | tr '\n' ' ')"
say "HWMON=$(ls /sys/class/hwmon 2>/dev/null | tr '\n' ' ')"

sec "9. veredicto"
AVAIL_B=$(busctl --system get-property "$SVC" "$PATH_" "$IFACE" BrightnessAvailable 2>/dev/null)
REASON_B=$(busctl --system get-property "$SVC" "$PATH_" "$IFACE" BrightnessReason 2>/dev/null)
if [ "$STATE" = "active" ]; then
    say "T7_SERVICE_ACTIVE=SI"
else
    say "T7_SERVICE_ACTIVE=NO"
fi
say "T7_BRIGHTNESS_AVAILABLE=$AVAIL_B"
say "T7_BRIGHTNESS_REASON=$REASON_B"
# El veredicto exige servicio activo + propiedades respondidas por bus. Que el
# brillo sea Available=false NO es un fallo: es el limite de QEMU, y el servicio
# debe declararlo con motivo.
if [ "$STATE" = "active" ] && [ -n "$AVAIL_B" ]; then
    say "T7_VERDICT=SERVICE_OK"
else
    say "T7_VERDICT=SERVICE_FAIL"
fi
say "T7=DONE"
sync
