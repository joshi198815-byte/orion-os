# Evidencia visual en vivo (sesión interactiva)

Capturas del `orion-shell` corriendo **en vivo** (no desde el guest QEMU) con el
motor QML real. Generadas por `tools/lab/p4-real-window-capture.sh`, que ejecuta
`orion-shell --p4-probe` con `ORION_PROBE_APP` para abrir una ventana ajena.

## Entorno de esta corrida

- Host: WSL2 Ubuntu sobre WSLg (Wayland + XWayland). **No hay KWin** en esta
  sesión, así que el modelo de ventanas queda vacío y el Dock muestra el chip
  `sin KWin`: la captura prueba que el Dock se compone sobre la pantalla real,
  **no** prueba el tracking de ventanas de KWin (eso es P2/P3 y ya está cubierto
  in-guest por `docs/evidence/desktop-mvp/p4-window/`).
- Ventana ajena: `xterm` (app real del host, distinta del shell).

## Veredicto de P4 en este directorio

`08-dock-ventana-real-*` cumple la parte que faltaba de P4 **para el entorno
WSLg**: el Dock y la barra comparten frame con una ventana que no es del shell
(`grabWindow(0)` sobre el root window, ver `grabScreen()` en
`desktop/shell/orion-shell/src/main.cpp`). La prueba in-guest del Dock con la
entrada de la app activa sigue siendo la de `p4-window/` (konsole,
`VERDICT=WINDOW_RUNNING`).

## Artefactos

| Archivo | Qué muestra |
|---|---|
| `01-escritorio-orion-*` | escritorio vacío, barra superior y dock |
| `02-menu-orion-*` | menú ORION abierto (top bar + overlay) |
| `03-controles-rapidos-*` | panel de controles rápidos |
| `04-menu-sesion-*` | menú de sesión |
| `05-escritorios-*` | selector de escritorios virtuales |
| `06-escritorio-siguiente-*` | cambio al escritorio siguiente |
| `07-configuracion-*` | panel de Configuración del shell |
| `08-dock-ventana-real-escritorio.png` | superficies del shell recortadas en la misma corrida |
| `08-dock-ventana-real-pantalla.png` | **pantalla completa** con `xterm` real + barra + dock |
| `escritorio-completo.png`, `escritorio-con-menu.png` | vistas compuestas de referencia |

Los pares `*-top-bar.png` / `*-overlay.png` son los dos recortes que produce
`grabSurfaces()` para cada paso del guion de la sonda.
