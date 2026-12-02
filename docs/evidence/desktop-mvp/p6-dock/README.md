# ORION OS — P4: Dock con ventanas reales (evidencia)

Fecha: 2026-12-02. Base: P5 (`563a1bf`) intacto; este trabajo no reescribe el
selector de escritorios ni el frame compuesto.

## Qué se entrega

| Pieza | Archivo |
|---|---|
| Proveedor de ventanas (dentro de KWin) | `desktop/shell/orion-shell/kwin/orion-windows/{metadata.json,contents/code/main.js}` |
| Backend D-Bus + carga del script | `desktop/shell/orion-shell/src/kwinwindows.{h,cpp}` |
| Modelo de ventanas para QML | `desktop/shell/orion-shell/src/windowtracker.{h,cpp}` |
| Integración en el Dock | `desktop/shell/orion-shell/Dock.qml` |
| Instalación en la imagen | `tools/graphical/install-graphical.sh` (+ chequeo en `verify-graphical.sh`) |
| Pruebas | `tests/cpp/test_windowtracker.cpp`, `test_kwinwindows_dbus.cpp`, `test_kwin_script_provider.cpp` |
| API documentada | `docs/desktop/kwin-window-tracking.md` |

## Verificación ejecutada (esta sesión)

```
bash tools/testing/orion-desktop-cpp-tests.sh
```

Salida completa en `tests.log`. Resultado:

```
CONFIGURE_EXIT=0  BUILD_EXIT=0
TEST_EXIT=0            (applauncher)          RESULTADO: OK (0 fallo(s))
TEST_EXIT_DESKTOPS=0   (escritorios, lógica)
TEST_EXIT_DBUS=0       (escritorios por D-Bus)
TEST_EXIT_WINDOWS=0    (modelo de ventanas)   RESULTADO=PASS fallos=0
TEST_EXIT_WINDOWS_DBUS=0 (KWin simulado)      RESULTADO=PASS fallos=0
TEST_EXIT_KWIN_SCRIPT=0  (main.js real)       RESULTADO=PASS fallos=0
RESULTADO=PASS
```

Shell compilado desde el repo (`cmake -S . -B /tmp/osh-p6 -G Ninja`, Qt 6):

```
[71/71] Linking CXX executable orion-shell   exit=0
-rwxr-xr-x 4521088 orion-shell
```

Smoke headless (offscreen, bus privado, sin compositor) — cinco superficies,
entre ellas el Dock, y el backend degradando con motivo explícito:

```
orion-shell: ventanas: no se encontro el script de KWin (share/orion/kwin/orion-windows)
orion-shell: ORION Dock  geo=800x56+0+0
orion-shell: a los 3s: 5 ventana(s) de nivel superior
```

## Qué prueba cada test

`test-kwin-script-provider` evalúa el `main.js` **real** en un `QJSEngine` con
los globals que inyecta KWin (`workspace`, `callDBus`, `readConfig`, `print`
instrumentados) y comprueba:

- `TrackerHello` + `Snapshot` inicial; exclusión de ventanas con `skipTaskbar`.
- Payload exacto por ventana: `id` (`internalId`), `appId` normalizado
  (minúsculas), `title`, `active`, `minimized`, `desktopId`/`desktopName`, `pid`.
- `windowAdded` → `WindowOpened`; `captionChanged`/`minimizedChanged` →
  `WindowUpdated`; `windowActivated` → `WindowActivated`; `windowRemoved` →
  `WindowClosed`.
- Una ventana ya seguida no se republica como alta (no hay filas duplicadas).
- Re-ejecución (lo que hace `org.kde.kwin.Script.run()` al pedir una
  activación) **no** reconecta señales ni republica el snapshot.
- Petición de activación por `readConfig("ActivateId")` → `TrackerActivated`
  `<id>|ok`, desminimiza y pone `workspace.activeWindow`; id inexistente
  responde con el motivo real.
- El script no tiene `setInterval` ni temporizadores: el Dock no sondea.

`test-kwinwindows-dbus` cubre el transporte: `loadScript` + `start`,
`activateWindow`, la cascada de activación (directa → propiedad → `Script.run`
con `kwinrc`), el snapshot y la pérdida del compositor (modelo no disponible y
motivo en `lastError`).

## Deuda de evidencia (no bloquea la entrega)

- Captura in-guest del Dock mostrando una ventana real abierta (Dolphin) con su
  punto de actividad y el ciclo entre ventanas. El pipeline de captura por QEMU
  ya existe (`desktop-visible-run.sh`); falta la corrida con evidencia.
- `frame-verify.ppm` / `serial-windows.log` / `guest-probe.txt` en este
  directorio son de una corrida anterior donde el guest no tenía runtime QML
  (`PROBE: P4=SKIP no hay runtime QML`). Se conservan como registro, no como
  prueba de P4.
