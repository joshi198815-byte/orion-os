# T7 — servicio `orion-hardware` (evidencia in-guest)

Corrida del 2026-12-08 sobre la imagen del laboratorio (`/var/tmp/orion-lab/runtime/orion-os-test.img`,
`systemd.unit=multi-user.target`, QEMU q35/TGC). Insumos:

- `guest-t7.txt` — informe literal de la sonda (`tools/testing/t7-guest-hardware.sh`).
- `serial-t7.log` — serial completo del arranque (no versionado: `*.log` está en
  `.gitignore`; se regenera con el runner y queda en `docs/evidence/desktop-mvp/t7-hardware/`).
- Runner: `tools/testing/t7-verify.sh` (compila el servicio en el host, lo stagea en la
  imagen con la unidad y la política D-Bus, arranca QEMU y extrae la evidencia por `debugfs`).

## Qué se quería probar

1. El servicio está instalado y **activo** en el guest.
2. Sus propiedades se leen por bus (`busctl --system`), con valores reales.
3. Sin backlight (limitación de QEMU) publica `BrightnessAvailable=false` **con motivo**,
   no un porcentaje inventado.
4. `SetBrightness` rechaza valores fuera de rango y no escribe cuando no hay dispositivo.
5. La política del bus limita la escritura al grupo `video` (y a root).

## Salidas literales

```
SYSTEMCTL_IS_ACTIVE=active
SHOW ActiveState=active
SHOW SubState=running
SHOW NRestarts=0
SHOW ExecMainStartTimestamp=Tue 2026-12-08 03:42:19 UTC
WANTS_LINK=/usr/lib/systemd/system/orion-hardware.service

org.orion.Hardware1                 534 orion-hardware  orion  :1.3  orion-hardware.service  -  -

INTROSPECT .BatteryAvailable    property b         false
INTROSPECT .BatteryPercentage   property i         0
INTROSPECT .BatteryReason       property s         "sin /sys/class/power_supply (equipo sin bateria)"
INTROSPECT .BatteryState        property s         "unknown"

PROP BatteryAvailable rc=0 -> b false
PROP BatteryPercentage rc=0 -> i 0
PROP BatteryState rc=0 -> s "unknown"
PROP BatteryReason rc=0 -> s "sin /sys/class/power_supply (equipo sin bateria)"
PROP BrightnessAvailable rc=0 -> b false
PROP BrightnessPercent rc=0 -> i 0
PROP BrightnessReason rc=0 -> s "sin /sys/class/backlight (QEMU no expone backlight)"
PROP BacklightDevice rc=0 -> s ""
PROP Sensors rc=0 -> as 0
PROP LastError rc=0 -> s ""

SENSORNAMES=as 0
SUMMARY=a{sv} 8 "batteryAvailable" b false "batteryPercentage" i 0 "batteryReason" s "sin /sys/class/power_supply (equipo sin bateria)" "batteryState" s "unknown" "brightnessAvailable" b false "brightnessPercent" i 0 "brightnessReason" s "sin /sys/class/backlight (QEMU no expone backlight)" "sensors" as 0

ORION_GROUPS=orion adm sudo audio video input render
SET_AS_ORION=Call failed: sin /sys/class/backlight (QEMU no expone backlight)
SET_OUT_OF_RANGE=Call failed: porcentaje fuera de rango: 250 (se acepta 0..100)
SET_AS_ROOT=Call failed: sin /sys/class/backlight (QEMU no expone backlight)

BACKLIGHT=
T7_SERVICE_ACTIVE=SI
T7_BRIGHTNESS_AVAILABLE=b false
T7_BRIGHTNESS_REASON=s "sin /sys/class/backlight (QEMU no expone backlight)"
T7_VERDICT=SERVICE_OK
T7=DONE
```

## Lectura

- **Servicio activo y dueño del nombre**: `org.orion.Hardware1` aparece en `busctl --system list`
  servido por el ejecutable `orion-hardware` del usuario `orion`, dentro de
  `orion-hardware.service`, con `NRestarts=0`.
- **Honestidad de los datos**: no hay batería ni backlight en QEMU y el servicio lo dice con
  motivo literal en `BatteryReason`/`BrightnessReason`, con `Percentage/Percent = 0`. No hay
  100 % de relleno en ninguna propiedad.
- **Rango**: `SetBrightness 250` devuelve el texto de la validación
  (`porcentaje fuera de rango: 250 (se acepta 0..100)`) antes de mirar el nodo — se rechaza
  por valor, no por falta de dispositivo.
- **Permisos**: `orion` está en `video`, así que el bus le permite llamar a `SetBrightness`;
  falla por el dispositivo ausente, no por la política. La política también habilita root.
- **Deuda que NO cierra T7**: QEMU no expone `/sys/class/backlight`, así que la escritura real
  de brillo sigue sin poder medirse. Con un guest que tenga `acpi_video`/`amdgpu_bl0` el mismo
  `SetBrightness` escribe el nodo (probado en `test-hardware-service` contra un sysfs falso).

## Reproducir

```bash
bash tools/build/build-hardware-service.sh   # build + 39 checks → RESULTADO=PASS
bash tools/testing/t7-verify.sh --bg         # stage + QEMU + evidencia (log en /var/tmp/orion-lab/logs/t7-probe.log)
```
