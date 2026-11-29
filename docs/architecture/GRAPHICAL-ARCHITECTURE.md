# ORION OS — Arquitectura gráfica (Fase 4)

**Estado:** implementada, validada sin GPU real (ver informe de Fase 4)
**Fuente de verdad del código:** `desktop/`, `tools/graphical/`, `platform/system-base/config/packages-graphical.txt`

Este documento describe exactamente lo que hay en el repositorio. No anticipa
módulos futuros como si estuvieran hechos.

---

## 1. Decisiones arquitectónicas

| Decisión | Valor | Referencia |
|---|---|---|
| Protocolo gráfico | Wayland (`wayland` 1.23 en Debian 13 trixie) | ADR-0006 |
| Compatibilidad X11 | XWayland (`--xwayland` en la sesión) | ADR-0006 |
| Compositor | KWin 6.3 (`kwin_wayland`) | ADR-0006 |
| Framework de interfaz | Qt 6.8 + Qt Quick / QML | ADR-0006 |
| Shell propio | `orion-shell` (Qt 6/QML, binario C++) | `desktop/shell/orion-shell/` |
| Gestión de sesión | unidad systemd de usuario `orion-session@.service` + target `orion-graphical.target` | `desktop/session/units/` |
| Arranque por defecto | **consola** (`multi-user.target`) | `desktop/session/orion-graphical-mode` |
| Escalado de privilegios | ninguno desde la UI (sin `system(`, `popen(`, `sudo`, `pkexec` en el shell) | `tests/unit/test_desktop.py` |

No se implementó un compositor propio ni un servidor gráfico: se reutiliza KWin
tal como exige la especificación. No se agregó ningún gestor de ventanas
paralelo: el shell delega en KWin.

## 2. Capas y separación

```
[ usuario de sesión ]
        │
        ▼
orion-session (sh)                  ← desktop/session/orion-session
        │  kwin_wayland --xwayland --exit-with-session=orion-session-shell
        ▼
KWin 6.3 (Wayland + XWayland)       ← desktop/compositor/kwin/kwinrc, kwinrulesrc
        │
        ▼
orion-session-shell (sh)            ← lanza el binario del shell
        │
        ▼
orion-shell (Qt 6/QML)              ← desktop/shell/orion-shell/
   ├─ TopBar / Dock / Launcher / SessionMenu / OrionPanel
   ├─ AppLauncher   → lanza aplicaciones .desktop (sin privilegios)
   ├─ SessionManager→ logout/reboot/shutdown delegando en logind
   └─ ShellBridge   → socket local del shell para atajos de KWin (--toggle-*)
```

Sin dependencias circulares: el shell no conoce el kernel, la sesión no conoce
QML, y el compositor no conoce el brand kit.

## 3. Componentes del shell

`desktop/shell/orion-shell/`

| Archivo | Responsabilidad |
|---|---|
| `Main.qml` | raíz de la escena: fondo, panel, dock, overlays |
| `Theme.qml` | tokens visuales (singleton) tomados del Brand Kit y del Desktop Visual Final |
| `TopBar.qml` | barra superior con identidad, hora y estado de sesión |
| `Dock.qml` | acceso a aplicaciones, ventanas activas |
| `Launcher.qml` | menú de aplicaciones |
| `OrionPanel.qml` | panel de estado del asistente (solo frontera, sin ejecución autónoma) |
| `SessionMenu.qml` | cerrar sesión / reiniciar / apagar |
| `src/applauncher.*` | descubrimiento y lanzamiento de `.desktop` |
| `src/sessionmanager.*` | cierre de sesión vía logind |
| `src/shellbridge.*` | socket local para comandos de control (`--toggle-*`) |
| `src/layershell*.{h,cpp}` | integración `wlr-layer-shell` para panel/dock |
| `src/main.cpp` | entrada; rechaza ejecución como root (`getuid`/`geteuid`) |

Compilación: `CMakeLists.txt` con `find_package(Qt6 ... Quick ...)` y
`qt_add_qml_module`; instalación con `install(TARGETS orion-shell ...)`.

## 4. Identidad visual

Los tokens de `Theme.qml` provienen de:

- `desktop/ORION_OS_Brand_Kit/04_Guia/` (guía de identidad)
- `desktop/ORION_OS_Desktop_Visual_Final/ESPECIFICACION_VISUAL.md`

Paleta base: `#050A18` (midnight), `#07142E` (deepSpace), `#39A9FF`
(electricBlue), `#79E5FF` (iceCyan), `#8D73FF` (orionViolet), texto `#EDF3FF`,
muted `#91A3C4`. Acentos de marca: `#050A1B`, `#0A1230`, `#16A8FF`.

Los paquetes originales se conservan intactos en `desktop/`; nunca se editan a
mano. Lo que se instala se declara en `tools/graphical/assets.map`.

## 5. Assets instalados

`tools/graphical/assets.map` (origen en el repo `|` destino absoluto en el rootfs):

- Logos → `/usr/share/orion/assets/logos/` (SVG + PNG 800/1200/1600 px de símbolo, monocromático y logo principal)
- Fondos → `/usr/share/orion/assets/wallpapers/` (SVG oficial del Desktop Visual Final + JPG 1920x1080 del brand kit)
- Splash de arranque → `/usr/share/orion/assets/boot/ORION_OS_Boot_Splash_1920x1080.png`
- Iconos ORION (5 familias: OS, Shell, Asistente, Browser, Center) →
  `/usr/share/icons/hicolor/{32x32,48x48,64x64,128x128,256x256,512x512}/apps/*.png`
  y los SVG fuente en `/usr/share/orion/assets/icons/`

El mapa cubre el brand kit de runtime completo (50 entradas). La guía de
identidad (`04_Guia/`) y los `LEEME*` son documentación y no se instalan. Un test
obliga a que todo icono nuevo del brand kit tenga destino declarado. Tras
instalar, el script refresca la caché de `hicolor` (`gtk-update-icon-cache`, no
bloqueante) y registra `ORION_GRAPHICAL_ASSETS=<n>` como evidencia.

Si un origen no existe, la instalación falla: no se instalan assets inventados.

## 6. Dependencias gráficas

Declaradas en `platform/system-base/config/packages-graphical.txt` (lista
completa y versionada en ese archivo): KWin/Wayland, XWayland, Qt 6 base,
Qt Quick, módulos QML y cliente Qt Wayland, además de las herramientas de
compilación necesarias dentro del rootfs.

Se integran al build con `ORION_WITH_GRAPHICAL` en
`tools/build/build-base-image.sh`. Ninguna dependencia se instala a mano en el
equipo de desarrollo.

## 7. Frontera con ORIÓN AI

`OrionPanel.qml` y `ShellBridge` solo preparan la comunicación local. La
interfaz:

- no ejecuta texto libre como comando,
- no ejecuta respuestas de IA como instrucciones de sistema,
- no corre como root,
- no expone sockets sin restricción de usuario.

La ejecución autónoma queda fuera del alcance de la Fase 4 y figura como deuda
técnica.

## 8. Componentes NO implementados (documentados, no simulados)

Dock avanzado con agrupación, centro de control, centro de notificaciones,
explorador de archivos, ajustes, gestor de espacios de trabajo, tienda,
navegador ORION y Assistant Bridge completo. Ver `docs/roadmap/PHASE4-TECH-DEBT.md`.
