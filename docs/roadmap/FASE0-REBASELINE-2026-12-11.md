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

## T0.4 — Capturas a 4 resoluciones

**Pendiente.** Requiere runtime QML en Xvfb; la corrida in-guest de `menu-orion/` ya tiene los
10 PNG de 1920x1080 con veredicto (`08-dock-ventana-real-*`, commit `ebd3590`), pero la serie
de 4 resoluciones (`orion-shell-screenshots.sh -res.sh`) no se corrió hoy. No se marca como
hecho.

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
| T0.4 capturas 4 resoluciones | **pendiente** (no se declara hecho) |
| Matriz de brechas cerrada | sí, tabla T0.6 de arriba |

Conclusión: T0.1, T0.2, T0.3 y T0.6 cerrados con evidencia de esta sesión. T0.4 queda abierto y
declarado. FASE 1 puede arrancar por T1.2 (sonda de controles rápidos in-guest) o T1.3
(`fc-list` en guest), que son las dos deudas cuya parte de repo ya está resuelta.
