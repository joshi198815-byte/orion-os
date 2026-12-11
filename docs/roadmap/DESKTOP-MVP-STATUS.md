# ORION OS — Estado real del Desktop MVP

Inventario de los 15 componentes del escritorio propio, con la evidencia que
sostiene cada clasificación. Fecha de esta revisión: **2026-12-07** (tarea T3 del
backlog P0). Base verificada: `systemd →
orion-session → kwin_wayland → orion-session-shell → orion-shell`, seis
superficies layer-shell (`desktop`, `Top Bar`, `Dock`, `Overlay`, `Toast`,
`Lock`), sin KDE Plasma como escritorio.

Criterio de clasificación (del brief): **una función no es IMPLEMENTADO porque
exista un archivo QML o un botón.** Se exige camino real hasta el sistema
(sysfs / `/proc` / D-Bus / systemd / PAM) y evidencia en `docs/evidence/`.

**Método de esta revisión.** Los conteos de prueba no son heredados: salen de dos
corridas hechas el 2026-12-07 en esta sesión y son los que cita la sección
«Evidencia y verificación».

```
python -m unittest discover tests
  → Ran 294 tests in 85.912s · OK (skipped=10) · exit 0
python .jarvis/scripts/verify-fast.py
  → MODULOS=7 · Test Files 7 passed · Tests 119 passed · UNITTEST_EXIT=0
wsl bash tools/testing/orion-desktop-cpp-tests.sh
  → 7 binarios · 392 checks PASS · 0 fallos · RESULTADO=PASS · exit 0
```

Donde la clasificación anterior no se pudo sostener con evidencia actual, se
bajó la categoría y se dice el motivo (ver #9 y los bloqueos declarados). No se
copiaron estados por inercia: cada fila cita archivo o corrida.

| # | Componente | Estado (2026-12-07) |
|---|---|---|
| 1 | Top Bar | IMPLEMENTADO |
| 2 | Dock | IMPLEMENTADO — medido in-guest con dos ventanas reales (T1) |
| 3 | Menú ORION | IMPLEMENTADO |
| 4 | Buscador de aplicaciones | IMPLEMENTADO — incluye difuso, acentos y acciones |
| 5 | Lanzamiento de aplicaciones | IMPLEMENTADO |
| 6 | Gestión de ventanas | **IMPLEMENTADO PARCIALMENTE** — tracker real en el Dock; falta taskbar/lista completa |
| 7 | Escritorios virtuales | IMPLEMENTADO (deuda: frame in-guest del selector abierto) |
| 8 | Notificaciones | IMPLEMENTADO — toast único, pila de 3 y acciones con 99 checks |
| 9 | Controles rápidos | **PARCIAL** — el camino activo nunca se ejercitó en el guest (faltan `wpctl`/`pactl`/`brightnessctl`) |
| 10 | Configuración del sistema | IMPLEMENTADO (T5: regla polkit por grupo + `polkitd` en la imagen, medido in-guest) |
| 11 | Bloqueo de pantalla | IMPLEMENTADO |
| 12 | Cierre de sesión | IMPLEMENTADO |
| 13 | Reinicio y apagado | IMPLEMENTADO |
| 14 | Resolución adaptable y escalado | IMPLEMENTADO (deuda de cobertura: Xvfb ≠ framebuffer del guest) |
| 15 | Identidad visual y sistema de diseño | IMPLEMENTADO (deuda: fuente Inter no empaquetada) |

---

## 1. Top Bar — IMPLEMENTADO

**Qué funciona.** Barra propia como superficie `wlr-layer-shell` anclada arriba
con reserva de su alto (`anchors=13 size=1280x34 exclusive=34`, evidencia
`docs/evidence/desktop-mvp/1280x800/guest-probe.txt`). Dibuja: símbolo ORION +
botón de menú, indicador de espacio de trabajo, red (`/proc/net/route` +
`operstate`), audio (`wpctl`/`pactl`), batería (`/sys/class/power_supply/BAT*`),
campana con **contador real** del servidor de notificaciones, reloj con fecha,
botón de sesión y acceso a controles rápidos.

**Evidencia.** `desktop/shell/orion-shell/TopBar.qml`; lectura de estado en
`src/systemstatus.cpp` (`refresh()` + señales); captura
`docs/evidence/desktop-mvp/1280x800/DESKTOP-1280x800.png`.

**Qué falta.** Nada de este componente: el indicador refleja a KWin (ver #7).

## 2. Dock — IMPLEMENTADO (medición in-guest 2026-12-07; T1 CAPTURADO con el gate duro en la recaptura 20:26Z)

**Qué funciona.** Superficie layer-shell inferior con reserva propia
(`anchors=14 size=1280x72 exclusive=72`). Lista **solo favoritos fijados**
(`AppLauncher::dockEntries`, persistidos con `QSaveFile` en
`AppConfigLocation/dock.json`), lanza con clic izquierdo, quita con clic derecho,
auto-oculta al salir el puntero y muestra el error real si un `Exec` falla
(`launchFailed`). Tope de ítems según ancho (`Theme.dockMaxItems`: 6/8/10).

**Indicador de "aplicación en ejecución": resuelto y observado en imagen.**
El Dock pinta punto + barra por ítem con ventanas abiertas (`Dock.qml:196-210`),
alimentado por `WindowTracker.countForApp` (`windowtracker.cpp:351-359`) y
`isAppActive`/`isAppMinimized` (`:361-380`). La fuente es real: script de KWin
cargado por D-Bus (`kwinwindows.cpp:249`) que enumera `workspace.windowList()`
(`kwin/orion-windows/contents/code/main.js:177-199`) y publica por
`org.orion.WindowTracker`. Sin bus o sin script el tracker queda `available=false`
y el Dock no muestra un estado que no puede leer.

**Evidencia in-guest.** `docs/evidence/desktop-mvp/p6-dock/` — corrida
2026-12-07T20:21:48Z (RTC del guest) → ~20:26Z con `tools/lab/desktop-prove.sh`:
`DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS`.
Frame `dock-ventanas.png` (1280x800); el recorte 4x del Dock no se versionó en esa
corrida y sólo existe en las archivadas (`prev-run-2026-12-07T1956Z/dock-zoom-x4.png`): dock
revelado con **dos tiles resaltados y dos puntos de actividad**
(`DOCK_PANEL=3365 DOCK_GLYPHS=89 DOCK_DOTS=48 DOTS_BLOBS=2`, `DOCK_ACTIVITY=SI`)
con kate (menú Archivo/Editar/Ver) y konsole reales en pantalla.
El `DOCK_AUSENTE(peak=2.82%)` de `desktop-verdict.py` sobre ese mismo frame es un
artefacto del umbral de luminancia (panel oscuro sobre escritorio oscuro): la
medición la da `tools/lab/dock-activity.py` por firma de color.

**Corrección 2026-12-07 19:14Z — el `T1_DOCK=CAPTURADO` de esa corrida no se
sostenía.** El gate exigía solo `dots` no vacío y no usaba la marca
`P6MARK windows_tracked` que calculaba. Re-evaluado sin QEMU con
`tools/lab/t1-dock-gate.sh` (dots **y** marca) sobre el frame ya capturado dio
`WINDOWS_TRACKED_MARK=0` / `T1_DOCK=AUSENTE`, porque los archivos de marcas de esa
corrida (`in-guest/serial-marks.txt` y el `serial-c.log` versionado se cortaban en
`P6MARK windows_opened`) no contenían la marca que el serial real sí tenía.
Detalle: `t1-reeval-20261207T191429Z.txt` (hoy archivado en
`p6-dock/prev-run-2026-12-07T1921Z/`).

**Cierre 2026-12-07 20:26Z — recaptura con el pipeline corregido: T1 CAPTURADO.**
Corrida `tools/lab/desktop-prove.sh` 20:21:48Z (RTC del guest) → ~20:26Z,
`DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS`. La serie ahora
**espera** la marca antes de capturar y **congela** las marcas del serial en el
instante de calificación. Salida literal del gate:

```
FRAME=docs/evidence/desktop-mvp/p6-dock/dock-ventanas.ppm
DOCK_PEAK=2.82%
DOCK_ACTIVITY=SI
DOCK_DOTS=48
WINDOWS_TRACKED_MARK=1
T1_DOCK=CAPTURADO
```

Frame `dock-ventanas.png` (el recorte 4x `dock-zoom-x4.png` no se versionó en esta
corrida): dock revelado, dos tiles
resaltados con su punto de actividad (`DOCK_DOTS=48 DOTS_BLOBS=2`, kate +
konsole reales), y `P6MARK windows_tracked` a las 20:25:40Z en el serial crudo
(`in-guest/serial-c.log`, `in-guest/serial-marks.txt`). El
`DOCK_AUSENTE(peak=2.82%)` de `desktop-verdict.py` sobre ese mismo frame sigue
siendo un artefacto de su umbral de luminancia; la medición válida es
`tools/lab/dock-activity.py` por firma de color. Evidencia:
`docs/evidence/desktop-mvp/p6-dock/` (README con la corrida y las previas
archivadas como `prev-run-*`).

**Deuda restante (no de este ítem).** El Dock solo refleja las apps fijadas; no
es una taskbar: enumerar y cambiar a *cualquier* ventana sigue en §6.

**Qué falta.** Nada del indicador: está resuelto y medido (arriba). El Dock
sigue limitado a las apps fijadas; enumerar y cambiar a *cualquier* ventana es
§6, no este ítem.

## 3. Menú ORION — IMPLEMENTADO (entrega 2026-12-02)

**Qué funciona.** Panel de centro de aplicaciones (`Launcher.qml`) sobre
`AppLauncher`:

- **Búsqueda real** sobre los `.desktop` instalados, con ranking: coincidencia
  exacta (100) > prefijo (80) > contiene (60) > `Keywords` (40) > id (30) >
  comentario (20); +5 si la entrada es favorita.
- **Categorías** derivadas de la clave `Categories=` con conteo real por
  categoría (Desarrollo, Gráficos, Internet, Multimedia, Oficina, Sistema,
  Ajustes, Utilidades, Juegos, Educación, Otras) y chip "Todas" con el total.
- **Favoritos** (mismo almacén persistido que el dock: no hay estado paralelo).
- **Interacción**: `Ctrl+K`/`Meta+K` abre y cierra, `Esc` cierra, `↑`/`↓`
  navegan, `Enter` abre, clic abre, clic derecho fija/quita.

**Evidencia.** `desktop/shell/orion-shell/Launcher.qml`,
`src/applauncher.cpp` (`searchEntries`, `categories`, `favorites`,
`canonicalCategory`), `tests/unit/test_orion_menu.py`.

## 4. Buscador de aplicaciones — IMPLEMENTADO

Búsqueda por nombre, comentario, id y `Keywords` sobre el catálogo real, con
límite de resultados y orden por relevancia. Estado vacío **con motivo real**:
distingue "no hay `.desktop` instaladas" de "sin resultados en esta categoría".

**Búsqueda difusa (2026-12-07).** Cuando la consulta no cae en ninguno de los
niveles literales (exacto 100 > prefijo 80 > contiene 60 > `Keywords` 40 > id 30
> comentario 20), `AppLauncher::searchEntries` prueba un último nivel tolerante a
typos sobre el nombre, `Keywords`, id y comentario:

- **Palabra parecida**: distancia de Levenshtein acotada (`boundedDistance`, con
  corte por fila) contra cada token del campo. La tolerancia se toma por palabra
  y se acota con el largo **del token comparado** (`min(query, token)`: 1 error
  hasta 4 letras, 2 hasta 7, 3 después), así una palabra corta dentro de una
  consulta larga no hereda la tolerancia de la frase. Una consulta de varias
  palabras exige que cada palabra encuentre su token; los tokens de 1-2 letras
  sólo valen exactos.
- **Subsecuencia compacta**: `isLooseSubsequence` acepta letras salteadas siempre
  que ocupen un tramo de a lo más `2×largo + 3` caracteres (no coincidencias
  desperdigadas por todo el nombre). Sólo aplica a consultas de una palabra.
- **Puntaje**: 15/13/11/8 según el campo, menos 3 (o 2 en comentario) por error
  adicional, con techo `kFuzzyCeiling = 19`. El bonus de favorito se aplica
  también con techo, así que un match difuso **nunca** adelanta a uno literal
  (el nivel más bajo, comentario, es 20). La consulta debe tener 3-32 caracteres
  para entrar al difuso.

El filtro por categoría y el `limit` se aplican igual que antes: el difuso entrega
un `score` que sigue el mismo `stable_sort`, así que sólo cambia qué entradas
sobreviven, no el orden entre las que ya coincidían literalmente.

**Cobertura.** `tests/cpp/test_applauncher.cpp` (15 checks nuevos: typo de una
letra, transposición, typo en consulta multi-palabra, subsecuencia, literal >
difuso, filtro de categoría cruzado, límite de resultados, palabra corta sin
parecido, palabra corta con typo dentro de una consulta larga, y tope del bonus
de favorito) → `RESULTADO: OK (0 fallo(s))`, `TEST_EXIT=0`. Contrato estático en
`tests/unit/test_orion_menu.py::test_busqueda_difusa_solo_como_ultimo_recurso`
(el difuso cuelga del `else` final y su techo es < 20).

**Transliteración de acentos (2026-12-07).** La búsqueda ya no depende de que el
usuario escriba la tilde: "camara" encuentra "Cámara", "configuracion" encuentra
"Configuración" y "musica" encuentra "Música", en nombre, `Keywords`, id y
comentario.

- **Criterio**: `foldForSearch()` pliega mayúsculas y **acentos vocales +
  diéresis** a la letra base (á à â ä ã å→a, é è ê ë→e, í ì î ï→i,
  ó ò ô ö õ→o, ú ù û ü→u) y la **cedilla** (ç→c).
- **La ñ NO se pliega**: en español es una letra propia, no una "n con tilde".
  "munoz" no obtiene match literal contra "Muñoz"; sólo llega por el nivel
  difuso (un error de tipeo). Un diacrítico suelto (NFD) sobre una `n` sí se
  recompone como ñ.
- **Simetría**: el plegado se aplica igual a la consulta y a los campos
  comparados, así que funciona en ambos sentidos ("música" ↔ "Musica") y el
  ranking no cambia de forma: exacto 100 > prefijo 80 > contiene 60 >
  `Keywords` 40 > id 30 > comentario 20 > difuso ≤ 19, con el bonus de favorito
  acotado por techo en la rama difusa. El `score` no se toca: plegar sólo cambia
  qué entra al nivel literal, nunca cuánto vale.
- La tabla es cerrada y explícita (no una descomposición NFKD) para que el
  criterio se lea en el código y no dependa de la base Unicode del sistema.
- El difuso compara sobre el texto plegado (`fuzzyScore`), así "Cámara" y
  "camara" se miden sobre la misma clave.

**Acciones del sistema en el buscador (2026-12-07).** Escribir «reiniciar»,
«apagar», «bloquear» o «cerrar sesion» en el menú ORION ya no deja el panel sin
resultados: las acciones del sistema compiten con las apps en la misma lista.

| Búsqueda | Acción | Camino real de ejecución |
|---|---|---|
| bloquear / bloquear pantalla | `lock` | `LockManager::lock()` (helper PAM setuid) |
| cerrar sesión / logout | `logout` | `SessionManager::logout()` (logind) |
| reiniciar / reboot | `reboot` | `SessionManager::reboot()` (systemd) |
| reiniciar shell | `restart-shell` | `SessionManager::restartShell()` |
| apagar / shutdown | `poweroff` | `SessionManager::powerOff()` (systemd) |

- **Ranking único, no paralelo.** Se extrajo `literalScore()` (100 exacto / 80
  prefijo / 60 contiene / 40 `Keywords` / 30 id / 20 comentario) y `rankScore()`
  (literal + difuso con techo + bonus de favorito) del cuerpo de `searchEntries`.
  Apps y acciones pasan por las **dos** llamadas: mismo orden y misma
  normalización (`foldForSearch`). Una acción nunca lleva bonus: no se fija al
  dock, así que no se puede "favorecer" una acción.
- **Marca visual.** El resultado lleva `kind` (`"app"` / `"action"`), `action`,
  `requiresLock` e `index = -1`. En la lista, una acción se dibuja con el glifo
  `Theme.glyph.power`, el texto «ACCIÓN» y su categoría «Sistema»; sin `Exec` y
  sin clic derecho para fijar.
- **Categoría y límite iguales.** Las acciones viven en la categoría `sistema` y
  en «Todas»: `searchEntries("", "desarrollo")` no las mezcla, `("", "sistema", 2)`
  devuelve 2, y `categories()` suma `kSystemActionCount` al chip «Todas» (3 apps +
  5 acciones = 8) para que el conteo no prometa menos de lo que muestra.
- **Sin OK falso.** `runAction()` reutiliza el `lastError`/`status` real de
  `SessionManager` y `LockManager`; si el helper PAM no está instalado, el menú
  muestra ese motivo en vez de cerrarse como si hubiera bloqueado. Ese motivo
  se lee **en la propia fila** (`requiresLock` + `LockManager.available`), no
  sólo después del clic, y `lastActionError` se limpia al abrir el menú para que
  un fallo viejo no parezca consecuencia de la acción siguiente.
- **Cobertura.** `tests/cpp/test_applauncher.cpp` — hoy **76 checks, 14 de ellos
  de acciones del sistema** (medido 2026-12-07; el texto anterior decía «+15
  checks», que era el delta del commit, no el recuento del binario): reiniciar→
  reboot, apagar→poweroff, bloquear→lock con `requiresLock`, cerrar sesión con y
  sin tilde, filtro por categoría, límite, no fijable al dock, y app con match
  exacto por delante de la acción → `RESULTADO: OK (0 fallo(s))`;
  `tests/unit/test_orion_menu.py` → **25 tests** (contados hoy con
  `findstr /C:"def test_"`: 25 definiciones).

## 5. Lanzamiento de aplicaciones — IMPLEMENTADO

`AppLauncher::launchExec` sólo ejecuta `Exec` de entradas que el propio modelo
cargó (allowlist por construcción), con separación de argumentos por
`QProcess::splitCommand` y `startDetached` en el home del usuario. Todo fallo
emite `launchFailed(exec, reason)` y el dock lo muestra 6 s.

## 6. Gestión de ventanas — IMPLEMENTADO PARCIALMENTE (Dock medido in-guest 2026-12-07; falta taskbar completa)

**Estado.** Las ventanas de las aplicaciones las gestiona KWin (es el
compositor). El shell ya **sí** tiene fuente de datos de ventanas: la alternativa
que antes figuraba como "prevista" está implementada y verificada en el guest,
con la marca del tracker presente en el serial de la corrida.

**Implementación real.** `kwinwindows.cpp:249` carga un script de KWin por
`org.kde.kwin.Scripting.loadScript`; `kwin/orion-windows/contents/code/main.js`
enumera `workspace.windowList()` (`:177-199`), escucha `windowAdded/Removed/
Activated` (`:203-241`) y publica el estado por `callDBus` en
`org.orion.WindowTracker` (`:15-17`, `:60-66`). El shell normaliza `appId ||
resourceClass` (`windowtracker.cpp:25-49`) y lo consume el Dock (punto de
actividad). Filtra `skipTaskbar`/`!normalWindow` (`main.js:190-195`), así que una
ventana marcada como no-listable no cuenta.

**Verificado.** `docs/evidence/desktop-mvp/p6-dock/` (corrida
2026-12-07T20:21:48Z por RTC del guest → ~20:26Z, `tools/lab/desktop-prove.sh`): con kate y
konsole abiertas el Dock muestra dos tiles con punto de actividad
(`DOCK_DOTS=48`, `DOTS_BLOBS=2`) → `countForApp > 0` en el guest real, sin caída a
`fbcon` durante la ventana de captura (`session=UP_POR_MARCAS`), y la marca
`P6MARK windows_tracked` (20:25:40Z) está en el serial crudo de esa misma corrida
(`in-guest/serial-c.log`). Gate duro `tools/lab/t1-dock-gate.sh`:
`T1_DOCK=CAPTURADO` (`DOCK_ACTIVITY=SI`, `DOCK_DOTS=48`,
`WINDOWS_TRACKED_MARK=1`). La corrida previa (18:49Z) quedó `AUSENTE` porque los
archivos de marcas se copiaban cortados; la corrección del pipeline (esperar y
congelar la marca) y la salida literal están en el README de la evidencia.

**Acciones sobre la ventana (2026-12-10).** Clic derecho en el chip abre el menú
de ESA ventana (Activar / Minimizar / Cerrar) — no "la app": con varias ventanas
del mismo programa cada chip va a la suya. El camino completo es
`Taskbar.qml` → `WindowTracker::minimizeWindow/closeWindow` (`Q_INVOKABLE`) →
`WindowBackend::minimize/close` → `KWinWindowsBackend::actionViaScript`
(escribe `Action` + `ActivateId` en la config del script) → el script de KWin
(`kwin/orion-windows/contents/code/main.js`) aplica `window.minimized = true` o
`window.closeWindow()` y responde con la señal `TrackerAction`.
Un rechazo **no se da por hecho**: `minimize`/`close` no son virtuales puras, el
backend que no las soporta devuelve error, el tracker lo deja en `lastError` y el
chip muestra «No se pudo minimizar: <motivo>» en la barra.
Prueba: `tests/cpp/test_windowtracker.cpp` (7 checks nuevos →
`RESULTADO: OK (0 fallo(s))`, incluidos id correcto, id vacío rechazado y motivo
del rechazo en `lastError`), `tests/unit/test_taskbar.py` (8 tests) y la corrida
determinista `T7_TASKBAR_SIM=PASS chips=5 ventanas=4` con el menú ya dentro.

**Taskbar (entrega 2026-12-09).** La lista completa ya existe:
`WindowTracker.windows()` (`src/windowtracker.{h,cpp}`) publica una entrada por
ventana (id, appId, title, active, minimized, desktopId, desktopName) sin agrupar
ni filtrar fijadas; `Taskbar.qml` la consume en el centro de la Top Bar
(`centerCluster` junto al indicador de escritorios), con clic →
`activateWindow(id)`, chip en acento para la ventana activa, tooltips y recorte a
3 chips (`+N`) en salidas de menos de 900 px. Sin Timer: la fuente sigue siendo
por eventos del script de KWin. Evidencia automatizada:
`tests/cpp/test_windowtracker.cpp` (+3 checks de `windows()` →
`RESULTADO: OK (0 fallo(s))` en `tools/testing/orion-desktop-cpp-tests.sh`),
`tests/unit/test_taskbar.py` (5 tests) y el smoke QML del build
(`BUILD_EXIT=0`, `SMOKE=PASS (vivo y con superficies)`).

**Prueba determinista de los chips (2026-12-10).** La corrida QEMU real
(`tools/lab/p7-taskbar-prove.sh`, imagen `runtime/orion-os-test.img`,
`virtio-vga 1280x800`) abre kate + konsole por la sonda y graba un frame real:
el **Dock pinta las 2 ventanas** (`docs/evidence/desktop-mvp/p7-taskbar/frame-taskbar.png`),
lo que prueba de punta a punta el camino KWin → D-Bus → `WindowTracker` → QML.
La Top Bar, en cambio, salió `chips=0` en esa corrida
(`TASKBAR_CERTEZA=PARCIAL` en `veredicto.txt`): el frame se toma antes de que la
barra repinte, así que **la evidencia visual de los chips no se sostiene con un
único frame del guest**.

Por eso la prueba de los chips quedó como pipeline propio, determinista y
repetible sin compositor: `orion-shell --simulate-windows N`
(`src/main.cpp`) instala un `WindowBackend` que emite **los mismos eventos** que
el backend de D-Bus (`availabilityChanged` + `windowOpened` por ventana), y
`tools/testing/t7-taskbar-sim.sh` lo corre bajo `xvfb-run`, graba la Top Bar con
`grabWindow()` y mide chips con `tools/lab/taskbar-activity.py`.
Resultado real: **`T7_TASKBAR_SIM=PASS chips=5 ventanas=4`** con los 4 títulos
visibles y el activo en acento (`docs/evidence/desktop-mvp/p7-taskbar/sim-top-bar.png`).
Contrato cubierto por `tests/unit/test_taskbar_sim.py` (10 tests).

**Corregido de paso (regresiones reales que la suite destapó):**
`Main.qml` reconfiguraba la pantalla de bloqueo como `Overlay` al completarse,
pero el arranque la registra como `OverlayKeyboard` (rol que reclama el teclado):
sin teclado no se puede escribir la contraseña. Queda fijado en
`tests/unit/test_layer_surface.py` (`test_lock_reclama_el_teclado_al_mostrarse`)
y `tests/unit/test_desktop_mvp.py`, que además ahora exige las **6** superficies
layer-shell reales (faltaba el toast). El diagnóstico in-guest del tracker se
muda de un `Timer` en QML —que violaba el contrato de no-sondeo— al backend:
`qInfo ORION_TRACKER event=opened|closed|available|unavailable`.

## 7. Escritorios virtuales — IMPLEMENTADO (entrega 2026-12-02, P5)

**Qué funciona.** El indicador de la Top Bar es el estado real de KWin:
un punto por escritorio (`VirtualDesktops.count`), el activo resaltado, resumen
`"2 / 4"`, rueda del ratón para anterior/siguiente y clic que abre el selector
(`DesktopSwitcher.qml`, superficie overlay del shell) para elegir uno concreto.
Si el compositor no está, la barra muestra `sin KWin` con el motivo real, no un
escritorio inventado.

**Camino real verificado in-guest** (`docs/evidence/desktop-mvp/p5-escritorios/
guest-p5.txt`, KWin 6.6.7): `org.kde.KWin` en `/VirtualDesktopManager` publica
`count` (u), `current` (s, readwrite), `desktops` (`a(iss)`) y
`navigationWrappingAround` (b), con las señales `currentChanged` y
`countChanged`. **`setCurrent()` no existe** en esta versión: el cambio se hace
con `org.freedesktop.DBus.Properties.Set` sobre `current`. El shell no crea ni
borra escritorios: eso sigue siendo de KWin.

**Implementación.** `src/virtualdesktops.{h,cpp}` (política, sin QtDBus) y
`src/kwindesktops.{h,cpp}` (backend D-Bus): lectura por eventos —sin `QTimer`—,
una sola escritura D-Bus por cambio, timeout de 800 ms, detección de la
 desaparición de `org.kde.KWin` por `NameOwnerChanged` y propagación del error
real de D-Bus a `lastError`. Detalle y pruebas: `docs/roadmap/
P5-ESCRITORIOS-VIRTUALES.md`.

**Evidencia de pruebas.** `test-virtualdesktops` (política) y
`test-virtualdesktops-dbus` (28 comprobaciones contra un KWin simulado con la
firma medida) → `EXIT=0`; `python3 -m unittest tests.unit.test_virtual_desktops`
→ `Ran 22 tests, OK`; **in-guest** (`p5-in-guest-verdict.md`): cuatro
escritorios reales publicados por el KWin 6.6.7 de la imagen y cambio por
`Properties.Set current` confirmado, con la Top Bar compuesta en el framebuffer
del guest (`y=8..23`, indicador en `x=597..685`); `bash .jarvis/scripts/orion-shell-build.sh` →
`BUILD_EXIT=0`, `SMOKE=PASS`; `bash .jarvis/scripts/p5-visual-fake.sh` → captura
del selector con el binario real y un compositor con la firma medida, con
`GetAll=1 Set=1 signal_currentChanged=2 intentos_setCurrent=0` (una lectura, una
escritura, cero sondeo y cero `setCurrent`). Imágenes en
`docs/evidence/desktop-mvp/p5-escritorios/fake-kwin/`. El selector también se
abre desde fuera de QML: `orion-shell --toggle-desktops` (ShellBridge).

**Deuda.** La captura del framebuffer en el guest con el selector abierto sigue
pendiente: la corrida del pipeline terminó con el guest en fbcon
(`desktop=FAIL session=DOWN`, frames de consola) pese a que el diagnóstico del
shell muestra sus cinco superficies expuestas. La sonda visual ya está instalada
en la imagen (`orion-p5-visual.service` en `orion-graphical.target.wants`), así
que falta sólo una corrida con la sesión viva. Administrar alta/baja de
escritorios desde ORION no se expone a propósito.

## 8. Notificaciones — IMPLEMENTADO (99 checks del servidor en bus D-Bus privado, medido 2026-12-07)

Servidor D-Bus propio `org.freedesktop.Notifications` (`src/notifications.*`):
`Notify`, `CloseNotification`, `GetCapabilities`, `GetServerInformation`,
señales `NotificationClosed` y `ActionInvoked`. Verificado in-guest:

```
GetServerInformation → "ORION Shell", "ORION OS", "0.1.0", "1.2"
GetCapabilities      → ["body", "persistence", "body-markup", "actions"]
```

**Toast transitorio (2026-12-07).** Al llegar una notificación se muestra un
popup abajo a la derecha, sin abrir el centro (`NotificationToast.qml`, reusa
`OrionSurface` + `OrionIconButton` + `OrionActionButton` + `Theme`).

- **Superficie**: rol layer-shell propio `OrionLayerShell.ToastPanel`
  (anclaje `bottom+right`, `exclusive=0`, sin teclado, sin `ExportAllSignals`).
  No se usa la superficie `Overlay` porque solo existe mientras hay un panel
  abierto y su scrim cubre la pantalla; con el rol overlay el aviso no se vería
  "sin abrir nada" y bloquearía clics. La superficie del toast mide el
  rectángulo del aviso (medido en el smoke: `ORION Toast 270x33`), no 1280x800.
- **Tiempo de vida**: lo decide el servidor (`resolveTimeout`) y no hay `Timer`
  en QML, para que el cierre en pantalla y la razón que viaja por D-Bus no
  puedan discrepar. `expireTimeout = -1` → 6 s (12 s si la urgencia es crítica);
  `= 0` ("no expira sola") → el toast se retira a los 20 s pero la notificación
  queda en el centro; `> 0` se respeta con tope de 15 s.
- **Clic** sobre el cuerpo: abre el centro y, si la notificación declaró una
  acción implícita (`default`), la invoca con su clave real.
- **Cerrar (✕)**: apaga el aviso, no la notificación: sigue en el centro.

**Acciones (2026-12-07).** El modelo expone `actions` (`{key,label,isDefault}`),
`hasActions` y `hasDefaultAction`. El centro dibuja un botón por acción
etiquetada (`Flow` + `OrionActionButton`); `default` es la acción del clic sobre
el cuerpo y no se dibuja como botón; sin acciones, la fila no muestra botones.
`invokeAction(row, key)` valida la clave contra las acciones reales de esa
notificación (una clave inventada no emite nada) y publica `ActionInvoked(id,
key)` a mano con `QDBusMessage::createSignal`. Cierre según la spec: `default`
sin `resident` descarta con razón 2; con `resident=true` la notificación sigue.

**Razones de cierre**: expirada = 1, descartada por el usuario = 2,
`CloseNotification` = 3 (constantes `CloseReason`).

**Cobertura.** `tests/cpp/test_notifications.cpp` (bus D-Bus privado con
`dbus-run-session`, `QTimer` reales; incluye la pila de toasts: dos avisos
visibles a la vez, expiracion independiente, descarte independiente y el cap de
3) → `RESULTADO: OK (0 fallo(s))`, `TEST_EXIT_NOTIFICATIONS=0` (suite C++
completa: 393 checks `PASS`). Contrato estatico en
`tests/unit/test_notifications.py` (superficie, tiempo, acciones, razones, pila y
cap) → `Ran 28 tests … OK`; `tests/unit` completo → 302 tests OK.
`bash .jarvis/scripts/orion-shell-build.sh` → `BUILD_EXIT=0`,
`SMOKE=PASS` con las 6 superficies (`ORION Toast` incluida).

**Qué falta.** No hay sonido ni imagenes (`image-path` ignorado).

**Pila de toasts (2026-12-07).** El toast ya no muestra solo la ultima: el
servidor mantiene una pila (`NotificationServer::m_toasts`, expuesta a QML como
`toasts` / `toastCount`) y `NotificationToast.qml` dibuja un `OrionSurface` por
entrada con un `Repeater`, del mas nuevo (arriba) al mas viejo.

- **Criterio de apilado:** cap duro `kMaxVisibleToasts = 3` avisos visibles. El
  cuarto y siguientes **no hacen cola**: se omite solo el aviso, la notificacion
  ya esta en el centro y conserva su propia vida, asi que un aviso "en espera"
  podria aparecer cuando la notificacion ya expiro. El contador del centro sigue
  siendo el total real de vivas (`count`), independiente de la pila.
- **Vida y salida por aviso:** ninguna entrada de la pila tiene timer propio; la
  vida sigue siendo la de la fila del modelo (`armExpiry`). `removeRow` retira
  solo el aviso de ese id (`dropToast(id)`), asi que expirar uno no toca a los
  demas y no queda ningun temporizador duplicado. Un `replacesId` refresca su
  entrada en el lugar en vez de duplicarla.
- **Acciones y descarte:** cada entrada viaja con sus `actions`, su `id` y su
  resumen original: los botones invocan sobre ESE id y el cierre apaga solo ese
  aviso (`hideToast(id)`); la notificacion sigue en el centro.
- **Superficie:** el QWindow layer-shell reacomoda su tamanio en
  `onWidthChanged`/`onHeightChanged` del toast (`root.syncToast()`); antes se
  fijaba una sola vez al crear la ventana y el segundo aviso habria quedado
  fuera de la superficie.
- **Compatibilidad:** `toastVisible` / `toastId` / `toastSummary` / … siguen
  existiendo y describen el toast de arriba.

## 9. Controles rápidos — IMPLEMENTADO en audio, brillo bloqueado por el laboratorio

**Medido in-guest el 2026-12-07 (T4 del backlog).** La imagen de trabajo lleva la
pila de audio completa y el control cambia el volumen real. Evidencia:
`docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt` (§7, corrida
2026-12-07T22:46Z) y la corrida previa sin linger, archivada como
`guest-t4-audio-ok.txt`.

```
socket de PipeWire de la sesion a los 6s      (FALLBACK=no, pila del user manager)
wpctl inspect @DEFAULT_AUDIO_SINK@ rc=0       id 48, alsa.card_name = "HDA Intel"
VOLUME_BEFORE=[Volume: 0.40]
VOLUME_AFTER_42=[Volume: 0.42]
VOLUME_AFTER_73=[Volume: 0.73]
VOLUME_RESTORED_42=[Volume: 0.42]             VOLUME_RESTORE_OK=SI
MUTE_RAW_ON=[Volume: 0.42 [MUTED]]            MUTE_RAW_OFF=[Volume: 0.42]
T4_VERDICT=AUDIO_OK
```

Los tres argv ejercitados son exactamente los del shell
(`SystemStatus::setVolume` → `wpctl set-volume @DEFAULT_AUDIO_SINK@ <n>%`,
`toggleMute` → `wpctl set-mute … toggle`, `probeAudio` → `wpctl get-volume`).

**Qué se cambió para llegar ahí** (`platform/system-base/config/packages-graphical.txt`,
`tools/build/build-base-image.sh`, `desktop/session/orion-session`):

| Causa medida | Corrección |
|---|---|
| Sin `libspa-0.2-modules` no existe `spa-0.2/alsa/libspa-alsa.so`: WirePlumber no ve la tarjeta y no publica sink | paquete declarado explícito en el manifiesto |
| `/run/user/1000` no existía: PipeWire fallaba con `Failed to connect to session bus` y `pactl` con `Failed to create secure directory (/run/user/1000/pulse)` | `loginctl enable-linger orion` (fichero `var/lib/systemd/linger/orion`) + `pipewire.socket`/`pipewire-pulse.socket`/`wireplumber.service` en `etc/systemd/user/default.target.wants` |
| Grupo `audio` sin miembros y sin plugin: sin acceso a `/dev/snd/*` | `orion` queda en `audio` (lo hace el alta de usuario) y el manifiesto trae el plugin |
| La sesión no arrancaba la pila si el user manager no la tenía | `orion-session` detecta `systemctl --user is-active pipewire.socket` y sólo lanza la pila como fallback (en esta corrida: `pila gestionada por el user manager`, `FALLBACK=no`) |

**Qué funciona.** Wi-Fi (`nmcli`), volumen/mute (`wpctl`/`pactl`), brillo
(`brightnessctl` + lectura de `/sys/class/backlight`), resumen de batería. Toda
acción devuelve el error real a `SystemStatus.lastError` y el control se
deshabilita con el motivo cuando el backend no existe.

**Brillo — bloqueado por el laboratorio, no por el control.** `brightnessctl`
está en la imagen (`pkg brightnessctl 0.5.1-3.1build1`, `/usr/bin/brightnessctl`)
y la regla udev `90-orion-backlight.rules` deja escribible el nodo para el grupo
`video`, pero **QEMU no expone ningún dispositivo de backlight**:

```
sysfs_backlight=[]            brightnessctl list → sólo 'input1::numlock' (clase leds)
BRIGHTNESS_BACKLIGHT_DEVICES=0
brightnessctl set 40% → rc=1 "Can't modify brightness: Permission denied"
/proc/acpi/video: ausente
```

Sin `/sys/class/backlight/*` no hay lectura ni escritura que medir; el veredicto
`T4_VERDICT` cubre audio. Cerrar brillo exige un guest con `acpi_video`/`amdgpu_bl0`
o un `leds` de teclado real.

**T7 — la lectura directa de sysfs ya no existe (entrega 2026-12-08).** Batería,
brillo y sensores salen de un único proceso, `orion-hardware`
(`services/hardware/orion-hardware/`), publicado en el bus de sistema como
`org.orion.Hardware1` (`/org/orion/Hardware1`). El shell
(`src/systemstatus.cpp`) consulta propiedades D-Bus y sólo cae a sysfs si el
servicio no responde (`hardwareSource="sysfs"`); sin nodos tampoco inventa: publica
`batteryReason`/`brightnessReason` y `OrionSliderRow.qml` muestra *"no disponible"*
en vez de un porcentaje. In-guest el servicio queda `active` y el brillo responde:

```
SYSTEMCTL_IS_ACTIVE=active
PROP BrightnessAvailable rc=0 -> b false
PROP BrightnessReason    rc=0 -> s "sin /sys/class/backlight (QEMU no expone backlight)"
PROP BatteryAvailable    rc=0 -> b false
PROP BatteryReason       rc=0 -> s "sin /sys/class/power_supply (equipo sin bateria)"
SET_AS_ORION=Call failed: sin /sys/class/backlight (QEMU no expone backlight)
T7_VERDICT=SERVICE_OK
```

El límite de brillo **no se movió**: sigue siendo del laboratorio (QEMU no expone
`/sys/class/backlight`), pero ahora hay un solo lugar donde medirlo y el motivo es
literal en el bus. Evidencia: `docs/evidence/desktop-mvp/t7-hardware/guest-t7.txt`;
diseño en `docs/desktop/orion-hardware-service.md`.

## 10. Configuración del sistema — IMPLEMENTADO (entrega 2026-12-07)

**Qué funciona.** Panel propio (`SettingsPanel.qml`) abierto desde los controles
rápidos, sobre `src/settingsservice.{h,cpp}` (`Settings` en el contexto QML):

| Dato | Fuente real | Escritura |
|---|---|---|
| Nombre del equipo | `QSysInfo::machineHostName()` + `/etc/hostname` | `hostnamectl set-hostname` |
| Zona horaria | `timedatectl show -p Timezone` → enlace de `/etc/localtime` → `/etc/timezone` | `timedatectl set-timezone` |
| Sincronización NTP | `timedatectl show -p NTP` (fallback: `NTP service:`) | `timedatectl set-ntp` |
| Catálogo de zonas | `/usr/share/zoneinfo/zone.tab` | — (sólo lectura) |
| Reloj 24 h, animaciones, autoocultado del dock | preferencias del shell | `settings.json` con `QSaveFile` |

**Reglas que cumple.** Los comandos se lanzan con lista de argumentos, nunca por
`sh -c` (un nombre con `;` no puede inyectar); el nombre se valida RFC 1123 antes
de tocar el sistema; la zona se comprueba contra `/usr/share/zoneinfo` antes de
pedir el cambio. Si el sistema rechaza la operación, `lastError` lleva el stderr
real del comando y el panel lo muestra en rojo: no hay estado optimista.
`capabilities` declara qué puede hacer este host cuando falta un binario.

**Consumo real (no sólo guardado).** La Top Bar formatea el reloj con
`Settings.time24h` (`HH:mm` / `h:mm AP`) y el Dock deja de ocultarse cuando
`Settings.dockAutohide` está apagado.

**Evidencia.** `tests/unit/test_settings_service.py` (21 comprobaciones del
contrato: propiedades, invocables, fuentes del sistema, ausencia de `sh -c`,
propagación de stderr, panel empaquetado, consumo en barra y dock);
captura `docs/evidence/desktop-mvp/settings/*-configuracion.png` del modo
`orion-shell --screenshot`.

**Evidencia in-guest (refrescada 2026-12-11T00:12Z).**
`docs/evidence/desktop-mvp/settings/in-guest/verdict.txt` dice
`SETTINGS_VERDICT=PANEL_ABIERTO` / `SETTINGS_COLLECT=OK` sobre
`frame-settings.png` (640x480) capturado con
`tools/lab/refresh-settings-evidence.sh` y el shell del repo
(`SET_SHELL_BIN=/var/tmp/orion-shell-build/orion-shell`). El serial del guest
(`guest-settings.txt`, `serial-settings.txt`) registra
`PANEL_STATE=syncOverlay wanted=true visible=false settings=true` →
`OVERLAY_VISIBLE=1 PANEL_OPEN=1`, y los valores pintados
(`hostnamectl`/`timedatectl`/`zone.tab`) coinciden con lo leído en el guest.
Reemplaza la evidencia del 2026-12-09, que probaba un panel anterior a
`6fcb2d4`. Detalle del intento fallido y de la guarda que impide pisar
evidencia válida en `docs/roadmap/SETTINGS-EVIDENCE-2026-12-10.md`.

Guarda ejecutable: `tests/unit/test_evidence_in_guest.py` (11 comprobaciones).
Falla la suite si la evidencia versionada vuelve a ser un frame de consola
(`frame-settings.png`/`dock-ventanas.png` por debajo de 25 KB), si
`verdict.txt` no dice `PANEL_ABIERTO` o arrastra `NO_SESSION`, o si el
veredicto del Dock no trae `DESKTOP=PASS` con la banda `DOCK=` dentro del
frame. La guarda cubre el mismo agujero que el `NO_SESSION` de este documento:
una corrida sin sesión ya no puede reemplazar la evidencia buena sin que los
tests lo digan.

**Deuda (resuelta en T5, 2026-12-08).** Las escrituras privilegiadas dependían de
polkit y de una sesión que lo autorizara. Medido in-guest
(`docs/evidence/desktop-mvp/t2-t5/guest-t5.txt`): la sesión del escritorio **no
es `local`/`active`** para polkit (sesión 1 del user manager con `Seat` vacío,
`ControlGroup` vacío, `Type=unspecified`; `ATRIBUTO_Local=NO`,
`ATRIBUTO_Active=NO`, `ATRIBUTO_Session=NO`), así que la regla
`platform/system-base/config/polkit/50-orion-settings.rules` concede por **grupo
administrador** (`sudo`/`wheel`) y `polkitd` se empaqueta en la imagen
(`packages-graphical.txt` + `build-base-image.sh`). Verificado: `SET_TIMEZONE=OK`,
`SET_HOSTNAME=OK`, `SET_NTP=OK` sin agente, y `FUERA_GRUPO=BLOQUEADO` para quien
no está en el grupo. Queda como deuda estructural (T2/T7) que la sesión del
escritorio no sea una sesión de logind con asiento `seat0`.

## 11. Bloqueo de pantalla — IMPLEMENTADO

`LockScreen.qml` + `LockManager` + helper PAM setuid `/usr/bin/orion-lock`
(instalado `4755 root:root`), servicio `/etc/pam.d/orion-lock`. El helper
autentica **sólo** al usuario real (`getpwuid(getuid())`, contraseña por stdin,
sin usuario por argumento). Con contraseña incorrecta PAM rechaza y se muestran
los intentos fallidos. Sin helper, la UI declara que no hay autenticación
disponible y ofrece cerrar sesión.

## 12. Cierre de sesión — IMPLEMENTADO

`SessionManager::logout()` delega en systemd/logind con una allowlist de verbos
fijos (`systemctl`), nunca con texto del usuario. El error real se muestra en el
menú de sesión.

## 13. Reinicio y apagado — IMPLEMENTADO

`SessionManager::reboot()` / `powerOff()` por la misma allowlist. Errores reales
expuestos en la UI.

## 14. Resolución adaptable y escalado — IMPLEMENTADO (deuda de cobertura)

`Theme.qml` deriva **toda** la geometría de `outputWidth/outputHeight` con
`uiScale` (acotada 0.75–1.6) y `scale()`. `Main.qml` reaplica los tokens y
reconfigura las cinco superficies en cada cambio de modo. Medido in-guest:

| Output | Top Bar | Dock | Escala |
|---|---|---|---|
| 1280x800 | 34 px | 72 px (56+2×8) | 1.00 |
| 1024x768 | 28 px | 57 px | 0.80 |
| 1920x1080 | 46 px | 98 px (76+2×11) | 1.35 |
| 640x480 | 28 px | 56 px (44+2×6) | 0.75 (piso) |

El 640×480 no era una limitación del shell: con `-device virtio-vga` el firmware
fija el modo VGA y el guest no ve más que ese modo; con
`virtio-gpu-pci,edid=on,xres=1280,yres=800` el kernel publica 1280x800
(`docs/roadmap/LAB-CONFIG-REFERENCIA.md`).

**Evidencia nueva (2026-12-02).** El binario acepta `--screenshot <dir>`: dibuja
el escritorio con el backend software de Qt y guarda un PNG por superficie
(`grabWindow()`), sin compositor ni GPU. Con Xvfb como output real se midió la
geometría a tres resoluciones, y el layout la siguió:

```
1280x800 : desktop 1280x800 · top-bar 1280x34 · dock 1280x72
1024x768 : desktop 1024x768 · top-bar 1024x28 · dock 1024x57
1920x1080: desktop 1920x1080 · top-bar 1920x46 · dock 1920x98
```

PNG en `docs/evidence/desktop-mvp/menu-orion/` (prefijo `<res>-`).

**Deuda restante.** El escalado fraccional de Qt (`QT_SCALE_FACTOR`) no se
ejercita; y las capturas de Xvfb no sustituyen a la del framebuffer del guest.

## 15. Identidad visual y sistema de diseño — IMPLEMENTADO (entrega 2026-12-02)

**Tokens** (`Theme.qml`): paleta de marca y de escritorio (midnight, deepSpace,
electricBlue, iceCyan, orionViolet, text, muted, danger, superficies, hover,
active, divider), tipografía (`fontFamily` = Inter → Noto Sans → DejaVu Sans,
escala Xs…Xl derivada de `uiScale`) y **iconografía semántica única**
(`Theme.glyph.apps/menu/search/network/audio/muted/battery/charging/bell/power/
orion/favorite/close/chevron/check/brightness/workspace`).

**Componentes compartidos** (tipos del módulo `Orion.Shell`, registrados por
nombre de archivo, sin import circular):

| Componente | Rol |
|---|---|
| `OrionSurface.qml` | fondo/radio/borde único de todo panel flotante |
| `OrionIcon.qml` | icono real del `.desktop` con fallback a glifo |
| `OrionIconButton.qml` | botón-icono con hover, badge y clic secundario |
| `OrionStatusPill.qml` | indicador de estado atenuado cuando no hay backend |
| `OrionTextField.qml` | campo de texto con foco azul |
| `OrionMenuRow.qml` | fila de menú con motivo cuando está deshabilitada |
| `OrionSliderRow.qml` | control continuo (volumen/brillo) con detalle |
| `OrionChip.qml` | chip de categoría/filtro |

**Aplicación.** Los nueve archivos de panel usan estos tipos; se eliminaron las
cinco copias locales (`IconButton`, `StatusPill`, `DockButton`, `SliderRow`,
`MenuAction`). `tests/unit/test_design_system.py` falla si reaparecen copias, si
un panel vuelve a escribir un glifo de estado a mano o si un componente fija
píxeles absolutos.

**Tipografía y controles (T6, 2026-12-08).** La deuda anterior decía que «la
fuente Inter no está empaquetada en la imagen». **Era inexacto**: el paquete
`fonts-inter` ya estaba en `packages-graphical.txt:158` y ya estaba instalado en
el rootfs del laboratorio (18 OTF en `/usr/share/fonts/opentype/inter`, familia
real `Inter`). Lo que faltaba era otra cosa, medida en el host: **fontconfig
nunca promovía Inter**. Sin regla `fc-match sans-serif` devolvía
`NotoSans-Regular.ttf`, así que cualquier control que no fijara familia caía a
Noto y el `Theme.fontFamily` del shell era el único lugar donde Inter se pedía.
Se agregó `platform/system-base/config/fontconfig/60-orion-inter.conf` (alias
`binding="strong"` de `sans-serif`/`sans`/`system-ui` → Inter, con caída
declarada a Noto Sans) y `tools/build/build-base-image.sh` la instala en
`/etc/fonts/conf.d/` del rootfs.

`Theme.fontFamily = "Inter, Noto Sans, DejaVu Sans, sans-serif"` **funciona y no
se tocó**: una sonda Qt 6.10 (`QFont::families()` → 4 elementos) confirma que Qt
parte la lista por comas y resuelve la primera familia disponible; no es una
lista CSS ignorada.

Sobre los controles: el shell instanciaba 4 controles de `QtQuick.Controls` y
**dos de los cuatro no pintaban nada** — los 2 `Button` de la pantalla de
bloqueo y el `Slider` de `OrionSliderRow` (ni `handle` ni `background`), de modo
que su aspecto lo decidía el estilo resuelto por entorno. Se agregó
`OrionButton.qml` (background/contentItem con tokens, mismo look que
`OrionActionButton`) y `OrionSliderRow` ahora pinta pista y tirador con
`Theme.accent`/`divider`. Además `main.cpp` fija
`QT_QUICK_CONTROLS_STYLE=Basic` antes de crear la aplicación: no se empaquetó un
estilo propio porque los cuatro controles ya son ORION, y fijar el estilo evita
que el aspecto dependa de si el host trae `plasma-integration`. Evidencia:
`docs/evidence/desktop-mvp/t6-fuente/`.

---

## Bloqueos declarados (con causa)

1. **Taskbar / lista completa de ventanas** — **resuelto en código el 2026-12-09**:
   `WindowTracker.windows()` expone una entrada por ventana y `Taskbar.qml` la
   pinta en el centro de la Top Bar, con activación por id
   (`activateWindow`), chip en acento para la ventana activa y recorte `+N` en
   salidas angostas. Verificado con `test_windowtracker.cpp` (3 checks nuevos),
   `test_taskbar.py` (5 tests) y el smoke QML del build. Queda como deuda menor:
   minimizar/cerrar desde el chip y la captura in-guest de los chips con
   ventanas reales (el Dock ya tiene la suya de T1).
2. **Brillo real en el laboratorio** — el control y los binarios están
   (`brightnessctl` + regla udev `90-orion-backlight.rules`, que pasa el nodo al
   grupo `video`), pero QEMU no expone `/sys/class/backlight/*`: no hay nodo que
   mover (`BRIGHTNESS_BACKLIGHT_DEVICES=0`, ver §9 y
   `docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt` §6). El audio ya
   no es bloqueo: se midió `0.40 → 0.42 → 0.73 → 0.42` in-guest.
3. **Greeter/login gráfico** — la imagen no tiene display-manager: la sesión
   entra por `orion-graphical.target` y `orion.desktop` es la única sesión
   Wayland ofrecida.
4. **Vuelta a `fbcon` ~1 min después de arrancar la sesión** — la corrida de T1
   quedó `session=UP_POR_MARCAS` hasta el veredicto, pero el `session=DOWN`
   previo no tiene causa raíz documentada (T2 del backlog). Condiciona cualquier
   verificación in-guest larga.

## Evidencia y verificación

Números de la corrida de hoy (**2026-12-07**), no heredados del 2026-12-02:

- `python -m unittest discover tests` → **`Ran 294 tests in 85.912s`**,
  `OK (skipped=10)`, exit 0 (host Windows). El valor previo `Ran 216 tests` era
  de 2026-12-02. `tests/unit/test_lab.py` simula arranques de QEMU con `sleep` y
  se lleva ~50 s: con un timeout por módulo menor aparece como "timeout" aunque
  termine bien; `suite-by-module.py` sirve para aislar uno con holgura.
- `python .jarvis/scripts/verify-fast.py` → `MODULOS=7`,
  `Test Files 7 passed (7)`, `Tests 119 passed (119)`, `UNITTEST_EXIT=0`
  (el texto previo decía 113 tests).
- `wsl bash tools/testing/orion-desktop-cpp-tests.sh` → **392 checks PASS,
  0 fallos, `RESULTADO=PASS`**, todos los `TEST_EXIT_*=0`:

| Binario | Checks |
|---|---|
| `test-applauncher` | 76 |
| `test-virtualdesktops` | 72 |
| `test-virtualdesktops-dbus` | 28 |
| `test-windowtracker` | 37 |
| `test-kwinwindows-dbus` | 42 |
| `test-kwin-script-provider` | 38 |
| `test-notifications` | 99 |

  Contraste con lo que decía este documento: `test_applauncher` figuraba con
  **31** comprobaciones (hoy 76) y `test_notifications` con **58** (hoy 99).
  Desglose del lanzador medido hoy: catálogo 2, categorías 7, búsqueda y ranking 7,
  difuso 13, acentos 17, favoritos 9, persistencia 2, difuso+favoritos 2,
  allowlist 3, acciones del sistema 14.
- `python tools/testing/validate_repo.py` → 7/7 categorías.
- `bash .jarvis/scripts/orion-shell-build.sh` → `BUILD_EXIT=0`,
  `SMOKE=PASS (vivo y con superficies)` con 5 superficies y ninguna advertencia
  QML (última corrida registrada: no re-ejecutada en esta revisión).
- `bash tools/testing/orion-shell-screenshots.sh` y
  `...-screenshots-res.sh` → PNG a 800×800, 1280×800, 1024×768 y 1920×1080 en
  `docs/evidence/desktop-mvp/menu-orion/`.
- Capturas y sondas in-guest: `docs/evidence/desktop-mvp/{1280x800,1024x768,
  dock-favs,dock-favs-1280,edid-test,geo-1280,p6-dock}/` (esta última es la de
  T1 con la ventana real).

**Nota de método.** Esta regeneración no volvió a correr QEMU: las afirmaciones
in-guest son las de la corrida 2026-12-07T20:21:48Z documentada en
`docs/evidence/desktop-mvp/p6-dock/`, y las de build/smoke son la última corrida
registrada, marcada como tal.

---

## Re-medición 2026-12-11 (FASE 0 del plan maestro)

La tabla de arriba es del 2026-12-07 y se conserva como historia. Esto es lo
medido hoy, en esta sesión, con los logs en `.jarvis/logs/`.

```
python .jarvis/scripts/verify-fast.py
  → MODULOS=7 · Test Files 7 passed (7) · Tests 144 passed (144) · UNITTEST_EXIT=0
python -m unittest discover -s tests -t . -v
  → Ran 608 tests in 102.604s · OK (skipped=10) · T01_EXIT=0
wsl bash tools/testing/orion-desktop-cpp-tests.sh
  → 7 binarios, TEST_EXIT_*=0 en todos, RESULTADO=PASS fallos=0 · T02_EXIT=0
wsl bash tools/testing/orion-shell-screenshots.sh + ...-res.sh
  → BUILD_SCRIPT_EXIT=0 · capturas 1280x800, 1024x768 y 1920x1080 · T04_EXIT=0
```

**Correcciones a la tabla, sostenidas por código de hoy (no por inercia):**

- **#6 Gestión de ventanas** — la nota «falta taskbar/lista completa» ya no
  aplica: `Taskbar.qml` existe (`CMakeLists.txt:87`) y está instanciada en
  `TopBar.qml:74`, consumiendo `skipTaskbar` real de KWin
  (`kwin/orion-windows/contents/code/main.js:159,193`). Sigue sin la prueba
  in-guest con dos ventanas, así que **no** se sube a IMPLEMENTADO: pasa a
  «cableada, pendiente de evidencia in-guest».
- **#9 Controles rápidos** — las dependencias que faltaban ya están declaradas:
  `wireplumber` (`wpctl`), `pulseaudio-utils` (`pactl`) y `pipewire-pulse` en
  `platform/system-base/config/packages-graphical.txt:132-138`, y la ruta de
  `brightnessctl` documentada en `config/90-orion-backlight.rules:2`. Lo que
  falta no es empaquetar sino la sonda in-guest que mueva volumen y brillo.
- **#15 Inter** — `fonts-inter` está en `packages-graphical.txt:158` y
  `config/fontconfig/60-orion-inter.conf` promueve `Inter` con fallback a Noto
  Sans y DejaVu Sans. Falta el `fc-match` in-guest.
- **Brecha nueva, 5.3 del maestro (Dock configurable)** — `settingsservice`
  expone **solo** `dockAutohide` (`src/settingsservice.h:33,73`,
  `src/settingsservice.cpp:373`). No existen posición, tamaño ni espaciado.
  El Dock no cumple 5.3 todavía.
- **Brecha nueva, 5.5 del maestro (Widget ORIÓN)** — no hay ningún `.qml` de
  asistente entre los 24 de `desktop/shell/orion-shell/`. No existe.
- **#14 y #7** — sin cambio: la cobertura de escalado sigue siendo Xvfb y falta
  el frame in-guest del selector de escritorios.

Criterio mantenido: nada sube de categoría por tener archivo; solo por prueba y
evidencia. Las filas #6, #9 y #15 se quedan donde están hasta la sonda in-guest.

### Cierre parcial de la brecha 5.3 (Dock configurable) — 2026-12-11, esta sesión

La brecha descrita arriba quedó cerrada en código, no en evidencia in-guest:

- `src/settingsservice.{h,cpp}`: `dockScale` (70–160 %) y `dockSpacing` (50–200 %)
  como `Q_PROPERTY` + `Q_INVOKABLE setDockScale/setDockSpacing`, recortadas con
  `qBound` y persistidas en `settings.json` (claves `dockScale`, `dockSpacing`).
  El setter devuelve el valor realmente aplicado para que la UI no muestre uno
  que el backend rechazó.
- `Dock.qml:45-47`: `barHeight`, `itemSize` e `itemSpacing` se derivan una sola
  vez de `Theme.*` × factor; las superficies layer-shell, el contenido, los
  separadores y la zona de revelado usan esos valores. Ya no queda ningún
  `height: Theme.dockHeight` fijo en el dock.
- `SettingsPanel.qml:282-302`: dos `OrionSliderRow` cableados a los setters.
- `OrionSliderRow.qml`: **bug real corregido** — el panel fijaba `from`/`to`/
  `stepSize` y la fila no las declaraba (propiedad inexistente en QML, el
  deslizador quedaba 0..100). Ahora son `property real` y se enlazan al `Slider`.

Verificación de esta sesión:

```
python -m unittest tests.unit.test_settings_service -v        → 26 passed (exit=0)
python -m unittest tests.unit.test_{design_system,desktop_mvp,dock_favorites,overlay_surface,layer_surface}
                                                              → 75 passed (exit=0)
wsl bash tools/lab/build-shell-wsl.sh                         → RC=0, orion-shell enlazado (84/84)
```

Pendiente para subir de categoría: frame in-guest con el dock a 70 % y a 160 %
en la imagen reconstruida; hasta entonces esto es «implementado y probado por
test», no «con evidencia in-guest».
