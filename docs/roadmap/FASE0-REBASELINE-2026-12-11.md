# FASE 0 — Re-baseline medido (2026-12-11)

Cierre de FASE 0 de `PLAN-MAESTRO-2026-12-11.md`. **Todos los números de este documento
salen de corridas de esta sesión**, no del `DESKTOP-MVP-STATUS.md` (2026-12-07).

Base: `main`, HEAD `e078ec7`, árbol limpio al iniciar.

---

## T0.1 — Suite Python completa

```
python -m unittest discover tests
→ Ran 616 tests in 85.539s
→ OK (skipped=10)
→ exit 0
```

Log: `.jarvis/logs/fase0-unittest.log`. Contra el número del 2026-12-07 (294 tests) la suite
más que duplicó su tamaño; los 10 skips son los mismos declarados (runtime QML y guest).

## T0.2 — Suite C++ del shell

```
wsl bash tools/testing/orion-desktop-cpp-tests.sh
→ CHECKS=39 FALLOS=0
→ RESULTADO=PASS (dos veces: hardware service y suite del shell)
→ exit 0
```

Log: `.jarvis/logs/fase0-cpp.log`. Cubre el servicio de hardware por D-Bus real
(`org.orion.Hardware1`: `BatteryPercentage=63`, `BrightnessAvailable=false` sin backlight,
`SetBrightness(200)` rechazado con `InvalidValue`, `BrightnessReason` nombrando el nodo
ausente) y el resto de los binarios del shell.

## T0.3 — Verify rápido

Medido antes de este cierre en la misma sesión:
`python .jarvis/scripts/verify-fast.py` → `MODULOS=7 · Test Files 7 passed (7) ·
Tests 144 passed (144) · UNITTEST_EXIT=0` (log `.jarvis/logs/baseline-verify-fast.log`).

## T0.4 — Capturas a 3 resoluciones (Xvfb, sin QEMU)

```
wsl bash tools/testing/orion-shell-screenshots-res.sh
→ 1280x800: exit=0 png=30 · 1024x768: exit=0 png=30 · 1920x1080: exit=0 png=30
→ == archivos == 122
→ RESULTADO=PASS · exit 0
```

Medición independiente de la cabecera IHDR (`.jarvis/scripts/png-dims.py`, exit 0). Mide **los 90
frames**, no un representativo, y toma la lista de resoluciones del propio runner
(`--print-resolutions`), así que no hay una segunda lista que se pueda desincronizar:

```
RESOLUCIONES_DECLARADAS=1280x800 1024x768 1920x1080
OK   1280x800: 30/30 frames (pantalla=14 tira=16) a 1280x800
OK   1024x768: 30/30 frames (pantalla=14 tira=16) a 1024x768
OK   1920x1080: 30/30 frames (pantalla=14 tira=16) a 1920x1080
RESULTADO=PASS fallos=0
```

El shell exporta dos clases de superficie y el verificador las trata distinto a propósito: las
completas (`-orion-desktop`, `-orion-overlay`, `-pantalla`) deben ser exactamente WxH; las tiras
(`-orion-top-bar`, `-orion-dock`) comparten el ancho y tienen alto propio.

Tokens derivados del tamaño real del output: top bar 1280x34 / 1024x28 / 1920x46 y dock
1280x72 / 1024x57 / 1920x98. Eso cubre la deuda #14 en el costado de *render*
(Theme.applyOutput), no en framebuffer de la imagen: la prueba in-guest sigue pendiente (T1.4).

**Nota de entorno (costó una corrida fallida).** Lanzado desde PowerShell en background, el
script quedaba colgado en `stty` porque `xvfb-run` escribe en la terminal y el proceso no tenía
TTY: el `timeout 40` aparecía en estado `T` (stopped) y nunca avanzaba. Se resuelve lanzándolo
con `setsid nohup ... < /dev/null`. Sin esa redirección el fallo se ve como "el script no
termina", no como error.

**Correcciones de la revisión (mismo día).** El runner tenía cuatro formas de dar PASS sin evidencia
fresca y el verificador medía 3 de 90 frames. Todo cerrado con `tests/unit/test_screenshot_evidence_contract.py`
(6 tests, `Ran 6 tests ... OK`):

1. `COUNT -lt 3` → `-ne 30` (`EXPECTED_PER_RES`): un run que emitía 3 PNG daba PASS.
2. `RC` se imprimía pero no decidía: ahora `RC -ne 0` marca `FAIL`.
3. No se limpiaba el prefijo antes de `cp -f`: ahora `rm -f "$OUT_WIN/$RES-"*.png` previo, así una
   tanda corta no se completa con frames de una corrida anterior.
4. `.jarvis/scripts/fase0-shots.ps1` no propagaba el fallo (`$rc` sin `exit $rc`): ahora sale con el
   código del bash y con el del verificador.
5. `png-dims.py` mide cada PNG del prefijo (no solo `01-...-desktop`) y exige el total exacto (30, no
   `< 28`), con la clase de superficie validada por sufijo.

---

## T0.6 — Huecos abiertos contra los 15 componentes y contra 5.x / 7.x

Cada fila cita el archivo y la línea que la sostiene, o el comando que falta correr.
Ninguna fila es una impresión.

| Hueco | Dónde (archivo:línea) | Qué falta exactamente | Tarea del plan |
|---|---|---|---|
| 5.5 Widget ORIÓN | `desktop/shell/orion-shell/OrionPanel.qml:64` | El propio panel declara *"Asistente no conectado: la integración con los servicios de ORIÓN es una fase posterior"*. Existe el punto de invocación, no la función. | T2.5 |
| #6 Gestión de ventanas | `desktop/shell/orion-shell/TopBar.qml:74` instancia `Taskbar {}`; `CMakeLists.txt:87` la compila | **Cableada en código** (la entrada 2026-12-07 que la daba por parcial está vencida). Falta la prueba in-guest con 2 ventanas reales, no un archivo. | T1.1 |
| #9 Controles rápidos | `platform/system-base/config/packages-graphical.txt:142` (`wireplumber`), `:143` (`pulseaudio-utils`), `:155` (`brightnessctl`) | **Paquetes ya en el manifiesto**; la deuda 2026-12-07 ("faltan wpctl/pactl/brightnessctl") está cubierta en construcción. Falta la sonda in-guest que cambie volumen/brillo y lea el resultado. | T1.2 |
| #15 Fuente Inter | `platform/system-base/config/packages-graphical.txt:158`; regla en `tools/build/build-base-image.sh:425-435`; test `tests/unit/test_design_system.py:185-212` | Empaquetado y sostenido por test. Falta `fc-list` in-guest + captura con texto en Inter. | T1.3 |
| #7 Selector de escritorios | `desktop/shell/orion-shell/DesktopSwitcher.qml` + `Main.qml:410` | Implementado; falta el frame in-guest con el selector abierto (requiere QEMU + sesión gráfica). | T1.5 |
| #14 Escalado | `desktop/shell/orion-shell/Theme.qml` (`uiScale` 0.75–1.6) | Falta cobertura en framebuffer real (1024x768 y 1920x1080 desde la imagen); la prueba actual es Xvfb. | T1.4 |
| 5.1 Fondos | `desktop/ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg` | Solo existe el wallpaper principal; las 4 variantes (principal, minimalista, oscuro, alternativas) no están producidas. | T2.3 |
| 7.1–7.14 Configuración | `desktop/shell/orion-shell/SettingsPanel.qml` | No hay un test por sección (7.x) ni garantía de que ninguna use dato mock. El panel creció en `d3e0f44`/`f58dd76`/`e078ec7` sin esa matriz. | T3.2 |
| 5.3 Opciones del Dock | `desktop/shell/orion-shell/Dock.qml:80,94,102` (`Settings.dockAutohide`), `:88` (`anchors.bottom`), `:133` (`anchors.bottom` del panel) | Tamaño y espaciado: persistidos con slider real (`d3e0f44`). **Auto-hide: existe** (`Settings.dockAutohide`, con `revealed`). **Posición: no es configurable** — el dock está anclado a `anchors.bottom`/`horizontalCenter` en dos lugares, sin propiedad de posición. Falta la prueba de persistencia que reinicia el shell. | T1.6 |

---

## Gate de FASE 0

| Condición | Estado |
|---|---|
| Árbol git limpio | sí al iniciar; este documento lo deja sucio hasta el commit |
| HEAD identificado | `e078ec7` |
| T0.1 Python verde | **616 tests, OK (skipped=10), exit 0** |
| T0.2 C++ verde | **CHECKS=39 FALLOS=0, RESULTADO=PASS, exit 0** |
| T0.3 verify rápido verde | 144 tests, `UNITTEST_EXIT=0` |
| T0.4 capturas 3 resoluciones | **PASS**: 90 PNG, dimensiones verificadas por IHDR |
| Matriz de brechas cerrada | sí, tabla T0.6 de arriba |

Conclusión: **las cinco tareas de FASE 0 están cerradas con evidencia de esta sesión**
(T0.1, T0.2, T0.3, T0.4 y la matriz T0.6). FASE 1 arranca por T1.2 (sonda de controles rápidos
in-guest) o T1.3 (`fc-list` en guest), que son las dos deudas cuya parte de repo ya está
resuelta.
