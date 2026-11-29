# shell

ORION Shell y sus modulos (topbar, dock, launcher, files, control-center, notificaciones).

**Estado:** Fase 4 — implementado el shell base en `orion-shell/` (Qt 6 / QML).

Contenido actual:

- `orion-shell/` — aplicacion Qt 6 (`CMakeLists.txt` + `src/` en C++) y 7 componentes QML:
  `Main.qml`, `Theme.qml`, `TopBar.qml`, `Dock.qml`, `Launcher.qml`, `OrionPanel.qml`, `SessionMenu.qml`.
- Tokens visuales y assets: ver `docs/architecture/GRAPHICAL-ARCHITECTURE.md`.

No implementado todavia: notificaciones, centro de control, explorador de archivos,
gestor de espacios propio y Assistant Bridge. Ver `docs/roadmap/PHASE4-TECH-DEBT.md`.
Arquitectura y limites de seguridad: `docs/architecture/GRAPHICAL-ARCHITECTURE.md`.
