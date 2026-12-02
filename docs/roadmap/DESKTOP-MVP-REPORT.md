# ORION OS — Desktop MVP: entregas

Bitácora de entregas verificadas. El estado componente por componente vive en
`docs/roadmap/DESKTOP-MVP-STATUS.md`.

---

# Entrega 2026-12-02 — P2 Identidad visual + P3 Menú ORION

Alcance: sistema de diseño compartido aplicado a todo el escritorio y Menú ORION
funcional (categorías, favoritos, búsqueda con ranking). Además se cerró la deuda
de cobertura de resolución con capturas a 1024×768, 1280×800 y 1920×1080.

## Qué se implementó

### Sistema de diseño (P2)

- `Theme.qml` ahora publica también **medidas semánticas** (`rowHeight`,
  `titleSize`, `spacingXl`) y la **iconografía semántica** `Theme.glyph.*`
  (apps, menu, search, network, audio, muted, battery, charging, bell, power,
  orion, favorite, favoriteOff, close, chevron, check, brightness, workspace).
  Los glifos se escriben una sola vez.
- Ocho componentes compartidos, tipos del módulo `Orion.Shell` (registrados por
  nombre de archivo para no crear un import circular): `OrionSurface`,
  `OrionIcon`, `OrionIconButton`, `OrionStatusPill`, `OrionTextField`,
  `OrionMenuRow`, `OrionSliderRow`, `OrionChip`.
- Se eliminaron las cinco copias locales que cada panel mantenía
  (`IconButton` y `StatusPill` en TopBar, `DockButton` en Dock, `SliderRow` en
  QuickSettings, `MenuAction` en SessionMenu).
- `OrionPanel.qml` ya no fija `width: 340`: usa `Theme.sidePanelWidth`.
- La barra superior se adapta: por debajo de 900 px de ancho oculta los
  indicadores secundarios y acorta el reloj en vez de comprimirlo.

### Menú ORION (P3)

- `AppLauncher` clasifica cada `.desktop` en una categoría XDG canónica
  (`Categories=`), expone `categories()` con conteos reales, `favorites()` y
  `togglePin()`, y `count` como propiedad.
- `searchEntries(query, category, limit)` con ranking: exacto 100, prefijo 80,
  contiene 60, `Keywords` 40, id 30, comentario 20, +5 si es favorito.
- `Launcher.qml` es el menú completo: marca, campo de búsqueda, chips de
  categoría con conteo, fila de favoritos, lista con icono real + categoría +
  estrella, estado vacío con motivo real y ayuda de teclado. `Ctrl+K`/`Meta+K`
  abre y cierra, `Esc` cierra, `↑`/`↓` navegan, `Enter`/clic abren, clic derecho
  fija o quita del dock (mismo almacén persistido: no hay estado paralelo).

### Evidencia sin QEMU

- Nuevo modo `orion-shell --screenshot <dir>`: dibuja con el backend software y
  guarda un PNG por superficie vía `grabWindow()`. Permite verificar la interfaz
  en CI y en el guest.

## Archivos

Nuevos:

```
desktop/shell/orion-shell/OrionSurface.qml
desktop/shell/orion-shell/OrionIcon.qml
desktop/shell/orion-shell/OrionIconButton.qml
desktop/shell/orion-shell/OrionStatusPill.qml
desktop/shell/orion-shell/OrionTextField.qml
desktop/shell/orion-shell/OrionMenuRow.qml
desktop/shell/orion-shell/OrionSliderRow.qml
desktop/shell/orion-shell/OrionChip.qml
tests/unit/test_design_system.py
tests/unit/test_orion_menu.py
tests/cpp/test_applauncher.cpp
tests/cpp/CMakeLists.txt
.jarvis/scripts/orion-desktop-cpp-tests.sh
.jarvis/scripts/orion-shell-screenshots.sh
.jarvis/scripts/orion-shell-screenshots-res.sh
.jarvis/scripts/suite-by-module.py
docs/roadmap/DESKTOP-MVP-STATUS.md
```

Modificados:

```
desktop/shell/orion-shell/Theme.qml            (medidas + iconografía)
desktop/shell/orion-shell/CMakeLists.txt       (8 QML nuevos)
desktop/shell/orion-shell/Main.qml             (sin cambios funcionales)
desktop/shell/orion-shell/TopBar.qml           (componentes + adaptabilidad)
desktop/shell/orion-shell/Dock.qml             (OrionSurface + OrionIconButton)
desktop/shell/orion-shell/Launcher.qml         (Menú ORION completo)
desktop/shell/orion-shell/SessionMenu.qml      (OrionSurface + OrionMenuRow)
desktop/shell/orion-shell/QuickSettings.qml    (OrionSurface + OrionSliderRow)
desktop/shell/orion-shell/NotificationCenter.qml
desktop/shell/orion-shell/LockScreen.qml       (OrionTextField)
desktop/shell/orion-shell/OrionPanel.qml       (geometría derivada)
desktop/shell/orion-shell/src/applauncher.h    (categorías/favoritos/count)
desktop/shell/orion-shell/src/applauncher.cpp  (ranking, categorías, favoritos)
desktop/shell/orion-shell/src/main.cpp         (modo --screenshot)
tests/unit/test_desktop_mvp.py                 (cobertura de geometría ampliada)
tests/unit/test_dock_favorites.py              (clic derecho en el componente)
.jarvis/scripts/verify-fast.py                 (2 módulos nuevos)
```

## Qué funciona realmente

- El binario compila y arranca el árbol QML completo: `BUILD_EXIT=0`,
  `SMOKE=PASS (vivo y con superficies)`, 5 superficies de nivel superior, sin
  errores de QML (sólo faltan los assets en WSL, esperado).
- Backend del menú verificado funcionalmente: 31 comprobaciones PASS sobre
  `.desktop` de prueba (exclusión de `NoDisplay`/`Type!=Application`, categorías
  con conteo, prefix/keywords/comentario en la búsqueda, filtro por categoría,
  fijado, `togglePin`, persistencia en `dock.json` releída por otra instancia,
  rechazo de `Exec` no autorizado con `launchFailed`).
- Geometría adaptativa medida a tres resoluciones nuevas:

  | Output | Top Bar | Dock |
  |---|---|---|
  | 1024×768 | 28 px | 57 px |
  | 1280×800 | 34 px | 72 px |
  | 1920×1080 | 46 px | 98 px |

## Pruebas

| Comando | Resultado |
|---|---|
| `python -m unittest discover tests` | `Ran 216 tests`, `OK (skipped=10)` |
| `python .jarvis/scripts/verify-fast.py` | `Tests 113 passed (113)`, `0 failed` |
| `bash .jarvis/scripts/orion-shell-build.sh` | `CONFIGURE_EXIT=0`, `BUILD_EXIT=0`, `SMOKE=PASS` |
| `bash tools/testing/orion-desktop-cpp-tests.sh` | `TEST_EXIT=0`, `RESULTADO=PASS` (31 checks) |
| `python tools/testing/validate_repo.py` | `RESUMEN 7/7 categorías PASS` |
| `bash tools/testing/orion-shell-screenshots-res.sh` | 15 PNG por resolución en 3 resoluciones |

## Capturas y evidencias

`docs/evidence/desktop-mvp/menu-orion/`:

- `01-escritorio-*`, `02-menu-orion-*`, `03-controles-rapidos-*`,
  `04-menu-sesion-*` a 800×800.
- prefijados `1024x768-`, `1280x800-`, `1920x1080-` con las mismas vistas.
- `captura.log` con el tamaño de cada superficie guardada.

Son capturas del árbol de escena real de Qt (mismo QML, mismo layout), sin
compositor ni GPU. No sustituyen a la captura del framebuffer del guest.

## Problemas pendientes

1. Indicador de aplicaciones en ejecución y lista de ventanas: sigue bloqueado
   (Wayland no expone superficies ajenas; la alternativa es scripting de KWin por
   D-Bus, sin implementar).
2. Escritorios virtuales: pendiente de leer `org.kde.KWin` /
   `VirtualDesktopManager`.
3. Configuración del sistema: sin aplicación propia.
4. Notificaciones: falta popup transitorio y botones de acción
   (`ActionInvoked` se emite, no hay UI que lo consuma).
5. Controles de audio/brillo: deshabilitados en el laboratorio por falta de
   `wpctl`/`pactl`/`brightnessctl` en la imagen.
6. Escalado fraccional de Qt sin ejercitar.
7. Hoja de estilo de `QtQuick.Controls` (botones y deslizadores nativos) todavía
   con el look de la plataforma.

## Commit

`feat(shell): sistema de diseno compartido y menu ORION con categorias y favoritos`

---

# Entrega 2026-12-01 — P0..P4 del Desktop MVP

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
y en cada cambio de tamaño.

## P2 — Interfaz propia

- **Estado del sistema real** (`src/systemstatus.*`): ruta por defecto desde
  `/proc/net/route`, `operstate` desde sysfs, IP con `ip -4 -o addr`, audio con
  `wpctl`/`pactl`, batería en `/sys/class/power_supply/BAT*`, brillo en
  `/sys/class/backlight`.
- **Controles rápidos** (`QuickSettings.qml`): Wi-Fi (nmcli), volumen/mute,
  brillo; cada control deshabilitado con motivo cuando el backend no existe.
- **Notificaciones**: servidor D-Bus propio `org.freedesktop.Notifications`
  (`src/notifications.*`). Verificado in-guest:

  ```
  GetServerInformation → "ORION Shell", "ORION OS", "0.1.0", "1.2"
  GetCapabilities      → ["body", "persistence", "body-markup"]
  ```

- **Launcher**: búsqueda sobre los `.desktop` reales.
- **Dock**: apps reales, cantidad según ancho (`Theme.dockMaxItems`), error real
  si `AppLauncher::launchFailed` dispara.
- **Bus de sesión**: `orion-session` garantiza `$XDG_RUNTIME_DIR/bus`.

## P3 — Gestión de sesión

- **Bloqueo real** (`LockScreen.qml` + `LockManager` + `desktop/lock/orion-lock.c`):
  helper PAM `4755 root:root`, autentica **solo** al usuario real
  (`getpwuid(getuid())`, sin usuario por argv).
- **Menú de sesión**: bloquear, cerrar sesión, reiniciar shell, reiniciar
  sistema, apagar; los errores reales de `systemd`/logind se muestran.
- **`orion.desktop`** sigue siendo la única sesión Wayland ofrecida; el greeter
  queda como deuda planificada (no se simula un login que no existe).

## P4 — Validación

| Paso | Comando | Resultado |
|---|---|---|
| Compilar | `bash .jarvis/scripts/orion-shell-build.sh` | `BUILD_EXIT=0`, `SMOKE=PASS (vivo y con superficies)` |
| Tests | `python -m unittest discover tests` | 188 tests OK |
| In-guest 1280x800 | `desktop-mvp-verify.sh 1280x800` | `FB=1280x800`, 5 superficies |
| Capturas | `docs/evidence/desktop-mvp/*/DESKTOP-*.png` | PNG del framebuffer del guest |

## Commits (locales, sin push)

```
15b7a4c chore(repo): normalizar fin de linea con .gitattributes
0dbd9e9 fix(shell): geometria layer-shell derivada del output y bus de sesion
bcbdd92 feat(shell): dock de favoritos, estado real del sistema, notificaciones D-Bus y bloqueo con PAM
6114802 test: contrato del Desktop MVP y cinco superficies layer-shell
e55ea6c docs: evidencia del Desktop MVP y configuracion de referencia del laboratorio
```
