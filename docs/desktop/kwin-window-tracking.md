# ORION OS — Seguimiento de ventanas del Dock (KWin 6.6.7)

Estado: P2/P3/P4 implementados y probados. Evidencia in-guest en
`docs/evidence/desktop-mvp/p6-dock/`.

## 1. API real de KWin medida (P1)

En Wayland ningún cliente puede enumerar las ventanas de otro proceso: el único
que las conoce es el compositor. Por eso el estado del Dock sale de KWin.

| Necesidad | API real (KWin 6.6.7) | Notas |
|---|---|---|
| Cargar un script | `org.kde.KWin.Scripting.loadScript(path, pluginName)` → `int` id | El id se conserva para poder descargarlo |
| Arrancar los scripts | `org.kde.KWin.Scripting.start()` | Idempotente; los scripts cargados corren |
| Descargar | `org.kde.KWin.Scripting.unloadScript(pluginName)` | Usa el nombre de plugin, no el id |
| Listar ventanas | `workspace.windowList()` (KWin 6) / `workspace.clientList()` (KWin 5) | Se prueban ambas |
| Alta de ventana | señal `workspace.windowAdded` / `clientAdded` | Evento, no sondeo |
| Cierre | señal `workspace.windowRemoved` / `clientRemoved` | |
| Activación | señal `workspace.windowActivated` / `clientActivated` | |
| Cambios de una ventana | `captionChanged`, `minimizedChanged`, `activeChanged`, `desktopsChanged`, `desktopFileNameChanged`, `skipTaskbarChanged` | Se conectan por separado: si falta una, el resto sigue |
| Datos de la ventana | `internalId`, `desktopFileName`, `resourceClass`, `caption`, `minimized`, `active`, `desktops[].id/name`, `pid`, `normalWindow`, `skipTaskbar` | Se leen con fallback por versión |
| KWin → shell | `callDBus(service, path, iface, method, arg)` desde el script | JSON como texto |
| shell → KWin | `org.kde.kwin.Script.run()` + `readConfig("ActivateId")` | Canal de activación cuando KWin no expone `activateWindow` |
| Activar (directo) | `org.kde.KWin /KWin activateWindow(<uuid>)` | No existe en todas las builds; se prueba primero |
| Activar (propiedad) | `Properties.Set` sobre `activeWindow` | Segunda vía |
| Config del script | `kwriteconfig6 --file kwinrc --group Script-orion-windows --key ActivateId` | Tercera vía |

Puntos duros verificados:

- `callDBus` desde el script llega al bus de sesión; el shell debe **registrar**
  el servicio antes de cargar el script, o los eventos se pierden.
- Los scripts de KWin no tienen temporizadores propios: todo lo que se publica
  nace de una señal del compositor.
- El uuid de ventana (`internalId`) es estable durante la vida de la ventana y
  es lo único que viaja como identificador.

## 2. Proveedor de ventanas (P2)

`desktop/shell/orion-shell/kwin/orion-windows/` (metadata.json +
contents/code/main.js). Publica por ventana:

```json
{"id":"<uuid>","appId":"org.kde.dolphin","title":"...","active":false,
 "minimized":false,"desktopId":"<uuid>","desktopName":"Escritorio 1","pid":1234}
```

Métodos llamados en `org.orion.WindowTracker`:
`TrackerHello`, `TrackerError`, `Snapshot`, `WindowOpened`, `WindowUpdated`,
`WindowClosed`, `WindowActivated`, `TrackerActivated`.

Eventos: alta, modificación (señales por ventana), activación, cierre, y un
`Snapshot` inicial al cargar. Cero `QTimer` y cero sondeo (`events` del modelo
lo audita).

## 3. Backend C++ (P3)

- `src/windowtracker.{h,cpp}` — `WindowInfo`, `WindowTracker`
  (`QAbstractListModel`), normalización de app_id, emparejado con `.desktop`,
  agrupación `unpinnedApps`, activación y ciclo entre ventanas de una app.
- `src/kwinwindows.{h,cpp}` — `KWinWindowsBackend`: registra
  `org.orion.WindowTracker`, carga el script, mantiene el estado y activa
  ventanas con tres estrategias en cascada (directa → propiedad → script),
  recordando la que funciona.
- El payload D-Bus es **dato**: se parsea con `QJsonDocument`, solo se aceptan
  campos conocidos y un id/appId hostil queda como texto.

## 4. Dock (P4)

`Dock.qml` consume `WindowTracker`: `unpinnedApps` para las apps en ejecución,
`countForApp` / `isAppActive` / `isAppMinimized` para los puntos de estado de
las entradas fijadas y `activateApp` al hacer clic (si ya está activa, cicla a
la ventana siguiente). Con KWin ausente, `available=false` y `lastError` lleva
el motivo real; el dock sigue funcionando como lanzador.

## 5. Pruebas

```
bash tools/testing/orion-desktop-cpp-tests.sh
```

- `test-windowtracker` — lógica pura del modelo (sin bus).
- `test-kwinwindows-dbus` — KWin simulado en un bus privado: `loadScript` +
  `start`, `activateWindow`, `Script.run`, snapshot y eventos.
- Los cuatro tests (applauncher, escritorios puros, escritorios D-Bus,
  ventanas puros y ventanas D-Bus) terminan en `RESULTADO=PASS`.
