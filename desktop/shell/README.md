# shell

ORION Shell y sus módulos (topbar, dock, launcher, files, control-center, notificaciones).

## Estado en Fase 4

Implementado: `orion-shell` en Qt 6 / QML (Wayland), con gestión de sesión delegada en
systemd/logind y gestión de ventanas delegada en KWin.

| Archivo | Responsabilidad |
| --- | --- |
| `orion-shell/CMakeLists.txt` | build Qt 6 (`Core Gui Qml Quick WaylandClient`), LayerShellQt opcional, `install(TARGETS orion-shell)` |
| `orion-shell/Main.qml` | raíz: escritorio, paneles y overlay (launcher / ORIÓN / sesión) |
| `orion-shell/Theme.qml` | tokens visuales del Brand Kit y del Desktop Visual Final |
| `orion-shell/TopBar.qml` | barra superior: identidad, espacios, estado y reloj |
| `orion-shell/Dock.qml` | dock inferior con aplicaciones reales de los `.desktop` |
| `orion-shell/Launcher.qml` | búsqueda de aplicaciones instaladas |
| `orion-shell/OrionPanel.qml` | superficie ORIÓN (frontera, sin ejecución autónoma) |
| `orion-shell/SessionMenu.qml` | cerrar sesión / reiniciar shell / reiniciar / apagar |
| `orion-shell/src/applauncher.*` | descubrimiento y lanzamiento de `.desktop` (allowlist) |
| `orion-shell/src/sessionmanager.*` | cierre de sesión vía logind, verbos en allowlist |
| `orion-shell/src/shellbridge.*` | socket local de control (`--toggle-launcher`, `--toggle-session`, `--toggle-orion`) |
| `orion-shell/src/layershell*.{h,cpp}` | integración `wlr-layer-shell` (degrada a ventana anclada) |
| `orion-shell/src/main.cpp` | entrada; rechaza ejecución como root y exige sesión Wayland |

## Pendiente

Módulos no implementados (documentados, no simulados): gestor de archivos, centro de control,
centro de notificaciones, gestión de espacios de trabajo, tienda, navegador y Assistant Bridge
completo. Ver `docs/roadmap/PHASE4-TECH-DEBT.md`.

## Verificación

- `tests/unit/test_desktop.py` — estructura, tokens, seguridad y ausencia de privilegios.
- `tools/graphical/install-graphical.sh` — compila e instala el shell dentro del rootfs.
- `tools/graphical/verify-graphical.sh` — comprueba `/usr/bin/orion-shell` en el rootfs.
