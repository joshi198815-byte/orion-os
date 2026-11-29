# ADR-0006 — Stack gráfico de ORION OS

- **Estado:** aceptado
- **Fecha:** Fase 4
- **Ámbito:** sesión gráfica, shell, compositor, dependencias

## Contexto

La Fase 4 requiere una primera sesión gráfica funcional con shell propio. La
especificación fija Wayland como protocolo principal, Qt 6/QML como framework de
interfaz y KWin como compositor candidato, con XWayland cuando sea viable, y
prohíbe construir un compositor o servidor gráfico propio.

## Decisión

1. **Wayland** como protocolo, con **XWayland** activado por defecto
   (`kwin_wayland --xwayland`, desactivable con `ORION_NO_XWAYLAND=1`).
2. **KWin 6.3** (`kwin-wayland`) como compositor. No se integró ningún gestor
   de ventanas paralelo: el shell usa las capacidades del compositor.
3. **Qt 6.8 + Qt Quick/QML** para el shell, con C++ para los puentes
   (`AppLauncher`, `SessionManager`, `ShellBridge`, `wlr-layer-shell`).
4. **systemd** como mecanismo de sesión: `orion-session@.service` (usuario real,
   `User=%i`) dentro de `orion-graphical.target`. El arranque por defecto sigue
   siendo consola (`multi-user.target`); el modo gráfico se activa con
   `orion-graphical-mode enable`.
5. **Dependencias reproducibles**: lista cerrada en
   `platform/system-base/config/packages-graphical.txt`, instalada dentro del
   rootfs por `tools/graphical/install-graphical.sh` e integrada al build con
   `ORION_WITH_GRAPHICAL`. Nada se instala a mano en el equipo de desarrollo.
6. **Assets**: brand kit y Desktop Visual Final se consumen desde
   `tools/graphical/assets.map`; los paquetes originales no se modifican.

## Alternativas descartadas

| Alternativa | Motivo del descarte |
|---|---|
| Compositor propio | fuera de alcance y prohibido por la especificación |
| GNOME Shell / Mutter | no permite shell propio con identidad ORION |
| Wayfire / Sway | cambiaría la decisión arquitectónica de compositor sin justificación |
| GTK/libadwaita | la especificación fija Qt 6/QML |
| Instalar paquetes en el host de desarrollo | rompe la reproducibilidad del build |

## Consecuencias

- El shell depende de KWin 6.3 para gestión de ventanas, foco y layer-shell.
- Sin GPU/aceleración en el entorno de validación, la sesión real queda BLOCKED
  hasta probar en hardware o QEMU con aceleración (ver informe de Fase 4).
- Qt 6.8 y KWin 6.3 quedan fijados como referencia para la próxima fase; un
  cambio de versión requiere revisar `packages-graphical.txt` y volver a
  verificar con `tools/graphical/verify-graphical.sh`.
