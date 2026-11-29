# ORION OS — Sesión gráfica: arranque, cierre y recuperación

Implementación real: `desktop/session/`. Documento de arquitectura:
`docs/architecture/GRAPHICAL-ARCHITECTURE.md`.

---

## 1. Modos de arranque

| Modo | Cómo |
|---|---|
| Consola (por defecto) | `multi-user.target` |
| Gráfico | `orion-graphical.target` |
| Entrada de sesión | `/usr/share/wayland-sessions/orion.desktop` |

`orion-graphical-mode` solo cambia el target por defecto:

```
orion-graphical-mode enable    # systemctl set-default orion-graphical.target
orion-graphical-mode disable   # systemctl set-default multi-user.target
orion-graphical-mode status
```

El sistema **siempre** puede volver a consola: el target gráfico nunca se
instala como default desde el instalador.

## 2. Cadena de arranque gráfico

1. `orion-graphical.target` (unidad `desktop/session/units/orion-graphical.target`)
   requiere `systemd-user-sessions.service` y `Wants=systemd-logind.service`,
   con `ConditionPathExists` sobre `kwin_wayland` y `orion-session`.
2. `orion-session@.service` ejecuta `/usr/bin/orion-session` como `User=%i`
   (usuario real de sesión, nunca root).
3. `orion-session` (POSIX sh):
   - rechaza ejecución como root (`id -u`),
   - exporta entorno Wayland (`XDG_SESSION_TYPE=wayland`,
     `QT_QPA_PLATFORM=wayland`, `MOZ_ENABLE_WAYLAND=1`, etc.),
   - lanza `kwin_wayland --xwayland --exit-with-session=/usr/bin/orion-session-shell`
     (XWayland se desactiva con `ORION_NO_XWAYLAND=1`),
   - registra todo en `$XDG_STATE_HOME/orion/session.log`
     (default `~/.local/state/orion/session.log`),
   - reintenta hasta `ORION_MAX_ATTEMPTS` (2) veces.
4. `orion-session-shell` verifica que exista el binario
   (`ORION_SHELL_BIN`, default el instalado) y lanza `orion-shell`; si falta,
   sale con código 2 sin dejar una sesión vacía.
5. `orion-shell` rechaza correr como root y exige sesión Wayland.

## 3. Cierre de sesión

Desde `SessionMenu.qml` → `SessionManager` → logind (`logout`, `reboot`,
`poweroff`). Si KWin termina con estado 0, la sesión finaliza limpiamente y
`orion-session` sale con 0.

## 4. Recuperación ante fallo gráfico

1. Si el compositor o el shell fallan, `orion-session` reintenta
   (`ORION_MAX_ATTEMPTS`).
2. Agotados los intentos ejecuta `orion-session-fallback`, que deja el motivo
   en el log y devuelve control a consola.
3. El arranque base no depende del gráfico: si la unidad falla,
   `graphical.target` no se alcanza y el sistema queda en `multi-user.target`
   con una consola disponible.
4. Recuperación manual: `Ctrl+Alt+F2` (TTY) o `orion-graphical-mode disable`
   desde consola/root.

## 5. Variables de entorno relevantes

| Variable | Efecto |
|---|---|
| `ORION_MAX_ATTEMPTS` | reintentos de la sesión (default 2) |
| `ORION_NO_XWAYLAND=1` | arranca KWin sin XWayland |
| `ORION_SHELL_BIN` | binario del shell a lanzar (pruebas) |
| `ORION_SESSION_LOG_DIR` | override indirecto vía `XDG_STATE_HOME` |

## 6. Requisitos de usuario y permisos

- La sesión corre como usuario real; nunca root.
- Las operaciones privilegiadas (apagar, reiniciar, cambiar de sesión) pasan por
  logind/Polkit, no por el shell directamente.
- El socket de control del shell (`ShellBridge`) es local y del usuario de sesión.
