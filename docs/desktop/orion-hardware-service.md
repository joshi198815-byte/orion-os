# Servicio `orion-hardware` (T7)

Un único proceso lee el hardware que la UI necesita (batería, brillo, sensores) y lo
publica en el **bus de sistema**. El shell ya no abre `/sys/class/power_supply` ni
`/sys/class/backlight` de forma directa: consulta propiedades D-Bus.

```
nombre    org.orion.Hardware1        (bus de SISTEMA)
objeto    /org/orion/Hardware1
interfaz  org.orion.Hardware1
```

## Propiedades

| Propiedad | Tipo | Significado |
|---|---|---|
| `BatteryAvailable` | `b` | Hay un nodo `power_supply` con `type=Battery` |
| `BatteryPercentage` | `i` | `capacity` del nodo, 0..100; **0 si `BatteryAvailable=false`** |
| `BatteryState` | `s` | `charging` \| `discharging` \| `full` \| `unknown` (normalizado de `status`) |
| `BatteryReason` | `s` | Motivo literal cuando no hay batería |
| `BrightnessAvailable` | `b` | Hay `/sys/class/backlight/*` con `brightness` y `max_brightness` legibles |
| `BrightnessPercent` | `i` | `brightness*100/max_brightness`; **0 si `BrightnessAvailable=false`** |
| `BrightnessReason` | `s` | Motivo literal cuando no hay backlight |
| `BacklightDevice` | `s` | Nombre del nodo usado (p.ej. `intel_backlight`) |
| `Sensors` | `as` | Lista `"nombre tipo valor"` de `sys/class/hwmon/temp*_input`; **vacía** si no hay |
| `LastError` | `s` | Último error de escritura (permisos del nodo, etc.) |

## Métodos

| Método | Firma | Comportamiento |
|---|---|---|
| `Refresh` | `()` | Relee sysfs y emite `Changed` |
| `SetBrightness` | `i -> s` | Escribe el nodo. `""` si aceptó; si no, **error D-Bus tipado** |
| `SensorNames` | `() -> as` | Nombres únicos de hwmon detectados |
| `Summary` | `() -> a{sv}` | Todo lo anterior en un mapa (una sola llamada) |

Errores de `SetBrightness`:

- `org.orion.Hardware1.Error.InvalidValue` — fuera de 0..100 (no se toca el nodo).
- `org.orion.Hardware1.Error.Unavailable` — no hay backlight (caso QEMU).
- `org.orion.Hardware1.Error.PermissionDenied` — el nodo existe pero no deja escribir.

## Permisos

- El servicio corre como `User=orion`, `Group=video` (no root). `ProtectSystem=strict`
  con `ReadWritePaths=/sys/class/backlight` es lo único escribible.
- Lectura (Properties, `Refresh`, `SensorNames`, `Summary`) abierta a usuarios locales.
- `SetBrightness` solo para el grupo `video`, el mismo al que la regla udev
  `platform/system-base/config/90-orion-backlight.rules` (T4) entrega el nodo en 0664.

## Consumo desde el shell

`desktop/shell/orion-shell/src/systemstatus.cpp`:

1. `probeHardwareService()` pregunta `BrightnessAvailable` en el bus de sistema
   (timeout 1,2 s). Si responde, **su veredicto manda**, incluso si dice `false`.
2. Si el servicio no está, `probeBattery()`/`probeBrightness()` leen sysfs como antes y
   `hardwareSource` pasa a `"sysfs"` (fallback documentado, sin inventar: sin nodos,
   `batteryReason`/`brightnessReason` explican qué falta).
3. `setBrightness()` valida 0..100 y usa `SetBrightness` del servicio; solo si el
   servicio no está escribe el nodo y, como último recurso, `brightnessctl`.
4. QML: `QuickSettings.qml` deshabilita el slider con `brightnessAvailable` y
   `OrionSliderRow.qml` muestra *"no disponible"* en vez de un porcentaje cuando el
   control está deshabilitado.

## Verificación

```bash
bash tools/build/build-hardware-service.sh     # build + 39 checks → RESULTADO=PASS
bash tools/testing/t7-verify.sh                # corrida in-guest (stage + QEMU + evidencia)
python -m pytest tests/unit/test_desktop_mvp.py -q   # 29 tests, incl. instalación en la imagen
```

Evidencia: `docs/evidence/desktop-mvp/t7-hardware/guest-t7.txt`.

## Límites de la verificación (honesto)

- **Batería**: medida en el lab (guest QEMU con `BAT*` simulado por el backend de test) y en el
  host real vía `--print`. Sin `BAT*`, `BatteryAvailable=false` con motivo literal.
- **Brillo**: la *escritura* (`SetBrightness`) está verificada sobre un
  `/sys/class/backlight` falso en `QTemporaryDir`: mismo binario, misma ruta de escritura, y el
  test comprueba el valor escrito en el nodo. **No hay medición sobre panel físico**: el guest
  usado no expone `/sys/class/backlight`, y ahí el servicio responde
  `BrightnessAvailable=false` + `Reason` (caso QEMU), que es el comportamiento esperado.
- **Instalación en imagen**: `tools/build/build-base-image.sh` compila e instala binario,
  unidad y política, y crea el wants de `multi-user.target`; eso lo fija
  `HardwareServiceInstallTest` en `tests/unit/test_desktop_mvp.py` (no depende de correr QEMU).
- Si el host de build no tiene cmake/Qt6, la unidad y la política se instalan igual y el shell
  cae al fallback sysfs documentado: no se inventa ningún valor.

