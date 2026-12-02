# ORION OS — Desktop MVP: informe de entrega

Fecha: 2026-12-01 · Alcance: P0-P4 del brief de continuación.
Base funcional ya verificada (no se re-investigó): `systemd → orion-session →
kwin_wayland → orion-session-shell → orion-shell`, con Top Bar y Dock como
superficies layer-shell propias y sin KDE Plasma como escritorio.

## P0 — Base funcional congelada

- `docs/roadmap/LAB-CONFIG-REFERENCIA.md`: cadena, configuración congelada y
  explicación medida de por qué `-vga std` (bochs-drm) produce `--virtual` y
  pantalla negra (`UNIQUE_COLORS_SAMPLED=3`, `#010101`).
- `.jarvis/scripts/lab-config-freeze.sh`: respaldo de imagen (sha256), binarios
  instalados (`orion-shell`, `orion-session`, `orion-session-shell`,
  `orion-lock`), QML y scripts de arranque en
  `docs/evidence/desktop-mvp/backup/`.
- KWin y la cadena de sesión no se modificaron salvo un cambio aditivo y
  justificado por evidencia (bus de sesión, ver P2).

## P1 — Resolución y escalado

**Causa del 640×480**: con `virtio-vga` el conector no publica más que el modo
mínimo cuando el dispositivo entra en modo VGA compatible; el guest veía
`/sys/class/drm/card0-Virtual-1/modes: 640x480`. Con `virtio-gpu-pci` y EDID
explícito el kernel publica el modo pedido:

```
# corrida docs/evidence/desktop-mvp/edid-test
modes por conector:
  /sys/class/drm/card0-Virtual-1/modes: 1280x800
render node: /dev/dri/renderD128
orion layerv1: anchors=13 size=1280x34 resolved=13 exclusive=34
orion layerv1: anchors=14 size=1280x72 resolved=14 exclusive=72
orion layerv1: anchors=0  size=1280x800 resolved=15 exclusive=-1
FB=1280x800
```

**Implementación** (`desktop/shell/orion-shell/Theme.qml`): todos los tokens de
geometría se derivan de `outputWidth/outputHeight` mediante `uiScale`
(acotada 0.75-1.6) y `scale()`. `Main.qml` llama `Theme.applyOutput()` al cargar
y en cada cambio de tamaño. Verificado con dos salidas reales:

| Output | Top Bar | Dock | Escala |
|---|---|---|---|
| 1280x800 | 34 px | 72 px (56+2×8) | 1.00 |
| 1024x768 | 34 px | 72 px | 0.96 |
| 640x480 | 28 px | 56 px (44+2×6) | 0.75 (piso) |

Sin tamaños rígidos: `tests/unit/test_desktop_mvp.py::QmlNoHardcodedGeometryTest`
falla si un panel vuelve a fijar anchos absolutos.

## P2 — Interfaz propia

- **Estado del sistema real** (`src/systemstatus.*`): ruta por defecto desde
  `/proc/net/route`, `operstate` desde sysfs, IP con `ip -4 -o addr`, audio con
  `wpctl`/`pactl`, batería en `/sys/class/power_supply/BAT*`, brillo en
  `/sys/class/backlight`. Los indicadores de la barra muestran el valor real y,
  cuando no hay backend, el tooltip dice exactamente que falta.
- **Controles rápidos** (`QuickSettings.qml`): Wi-Fi (nmcli), volumen/mute,
  brillo; cada control deshabilitado con motivo cuando el backend no existe.
- **Notificaciones**: servidor D-Bus propio `org.freedesktop.Notifications`
  (`src/notifications.*`) con `Notify`, `CloseNotification`, `GetCapabilities`,
  `GetServerInformation`, señales `NotificationClosed` y `ActionInvoked`.
  Verificado in-guest:
  ```
  GetServerInformation → "ORION Shell", "ORION OS", "0.1.0", "1.2"
  GetCapabilities      → ["body", "persistence", "body-markup"]
  ```
  El shell emite al arrancar una notificación por el mismo camino (queda en la
  captura) y la campana muestra el contador real.
- **Launcher**: búsqueda sobre los `.desktop` reales, navegación con ↑/↓,
  Enter lanza la fila seleccionada, Esc cierra.
- **Dock**: apps reales, cantidad según ancho (`Theme.dockMaxItems`), y muestra
  el error real si `AppLauncher::launchFailed` dispara.
- **Bus de sesión**: `orion-session` ahora garantiza
  `$XDG_RUNTIME_DIR/bus` (user manager o `dbus-daemon`). Sin él, el servidor de
  notificaciones y `kglobalaccel` no podían registrarse (evidencia: mensaje
  `Failed to connect to socket /run/user/1000/bus` y el error de kglobalaccel en
  `kwin.log`). Es aditivo: si ya hay bus, no hace nada.

## P3 — Gestión de sesión

- **Bloqueo real** (`LockScreen.qml` + `LockManager` + `desktop/lock/orion-lock.c`):
  el helper PAM se instala `4755 root:root` y autentica **solo** al usuario real
  (`getpwuid(getuid())`, sin usuario por argv). Con contraseña incorrecta PAM
  rechaza (`pam_authenticate: Authentication failure`); sin helper, la UI
  declara "Bloqueo sin autenticación disponible" y ofrece cerrar sesión.
- **Menú de sesión**: bloquear, cerrar sesión, reiniciar shell, reiniciar
  sistema, apagar; los errores reales de `systemd`/logind se muestran.
- **`orion.desktop`** sigue siendo la única sesión Wayland ofrecida; el greeter
  queda como deuda planificada (no se simula un login que no existe).

## P4 — Validación

| Paso | Comando | Resultado |
|---|---|---|
| Compilar | `bash .jarvis/scripts/orion-shell-build.sh` | `BUILD_EXIT=0`, `SMOKE=PASS (vivo y con superficies)` |
| Tests | `python -m unittest discover tests` | ver abajo |
| In-guest 1280x800 | `desktop-mvp-verify.sh 1280x800` | `FB=1280x800`, 5 superficies |
| In-guest 1024x768 | `desktop-mvp-verify.sh 1024x768` | ver evidencia |
| Capturas | `docs/evidence/desktop-mvp/*/DESKTOP-*.png` | PNG del framebuffer del guest |

Evidencia por corrida: `guest-probe.txt`, `serial-verify.log`, `frame-verify.ppm`,
`frame-bands.txt` y `DESKTOP-<res>.png`.

## Deudas declaradas (no simuladas)

1. Greeter/login gráfico multiusuario: no existe; la sesión entra por
   `orion-graphical.target`.
2. Audio y brillo no tienen backend en la imagen de laboratorio
   (`wpctl`/`pactl`/`brightnessctl` ausentes): los controles aparecen
   deshabilitados con el motivo, no fingen funcionar.
3. Espacios de trabajo y ventanas siguen siendo de KWin; el shell no los
   duplica.
4. ORIÓN (asistente) sigue sin backend y lo declara.
