# Evidencia in-guest de Configuración: refresco fallido y guarda nueva (2026-12-10)

## Qué se intentó

La evidencia versionada del panel de Configuración
(`docs/evidence/desktop-mvp/settings/in-guest/`) se colectó el **2026-12-09T22:04Z**,
*antes* de `6fcb2d4` (2026-12-10T08:08Z, «el panel no nombra nmcli ni decide
disponibilidad»). Es decir: probaba un panel que ya no es el del repo.

Se re-stageó la imagen del lab desde `build/out/orion-os-0.1.0-amd64.img`
(mtime 2026-12-10 08:28, posterior a `6fcb2d4`) y se corrió el pipeline completo
con `tools/lab/refresh-settings-evidence.sh` (nuevo): copia de imagen →
`settings-evidence.sh` (inyecta `orion-settings-probe.service`, arranca QEMU
virtio-vga, captura por QMP, colecta).

## Resultado real: no hay sesión

```
23:03:11Z SETTINGS: INJECT=OK
23:03:34Z SETTINGS:    arranque OK (pid 11430)
23:07:15Z SETTINGS:    AVISO: sin marca SETTINGS_PROBE tras 220s
23:07:20Z SETTINGS:    toma 1: 921615 bytes
   SETTINGS-COLLECT: VERDICT=NO_SESSION
   SETTINGS_COLLECT=FAILED
```

`SETTINGS_RUN=OK` convive con `SETTINGS_COLLECT=FAILED`: el runner no debe leerse
por su última línea. El guest arranca pero **no llega a la sesión gráfica** en
este host dentro de los 220 s, así que no hay panel que capturar (la toma sale
640x480 / 18 KB: framebuffer de consola, no escritorio).

Conclusión: la evidencia in-guest del panel **sigue siendo la del 2026-12-09** y
lo que falta no es documentación, es que la imagen arranque sesión en el lab.

## Bug encontrado (y corregido): la corrida fallida pisaba la evidencia buena

`settings-evidence.sh` escribía `frame-settings.png` directo en
`docs/evidence/.../in-guest/`, y `collect-settings-evidence.sh` copiaba
`guest-settings.txt`, `serial-settings.txt` y `verdict.txt` **antes** de saber el
veredicto. Medido: el `NO_SESSION` reemplazó el PNG y los textos válidos del
2026-12-09 por una captura de consola. Se revirtió con `git checkout -- docs/evidence/desktop-mvp/settings/in-guest`.

Guarda nueva, verificada:

- `settings-evidence.sh`: la captura va a `$WORK/shots/frame-settings.png` y solo
  se promueve a `in-guest/` si el serial tiene la marca `SETTINGS_PROBE`.
- `collect-settings-evidence.sh`: escribe en `$RT/settings-last-run` y solo copia
  a `in-guest/` si `VERDICT=PANEL_ABIERTO`; si no, informa `NO se toca …` y sale 1.

Verificación de la guarda (corrida con el `NO_SESSION` real):

```
SETTINGS-COLLECT: VERDICT=NO_SESSION
SETTINGS-COLLECT: NO se toca /mnt/c/ORION OS/docs/evidence/desktop-mvp/settings/in-guest
SETTINGS_COLLECT=FAILED
$ git status --short docs/evidence/desktop-mvp/settings     # sin cambios
```

## Cómo re-correr cuando el guest arranque sesión

```
wsl -d Ubuntu-26.04 -- bash -lc "bash '/mnt/c/ORION OS/tools/lab/refresh-settings-evidence.sh'"
```

Solo se considera refrescada si imprime `SETTINGS_COLLECT=OK` (no `SETTINGS_RUN=OK`).

## Corrida válida: 2026-12-11T00:12Z (`SETTINGS_COLLECT=OK`)

Cuatro corridas después de la de arriba, la evidencia quedó refrescada **con el
panel en pantalla**. Los defectos que la bloqueaban, todos medidos:

1. **La marca de la sonda no llegaba al serial.** El kernel arranca con
   `console=tty0 console=ttyS0` y `/dev/console` resuelve solo al primero, así
   que `printf … >/dev/console` no aparecía en `serial-c.log` →
   `VERDICT=UNKNOWN`. Ahora la sonda escribe en `/dev/console` **y**
   `/dev/ttyS0` (`mark()` en `tools/lab/settings-evidence.sh`).
2. **La imagen del lab no traía la capa gráfica completa**: faltaban
   `/usr/share/orion/assets/**` y `/usr/share/orion/kwin/orion-windows`, así que
   el shell no pintaba fondo ni publicaba ventanas (`Cannot open
   …ORION_OS_Wallpaper_Base.svg`, `no se encontro el script de KWin`) y la
   captura salía en negro de 10 KB. `inject()` ahora stagea el publicador de
   ventanas y los assets de `tools/graphical/assets.map` (51 archivos).
3. **El `orion-shell` de la imagen no tenía el camino de comando de control**:
   `--toggle-settings` caía al arranque del GUI, colgaba la sonda y nunca emitía
   veredicto. La corrida buena usa `SET_SHELL_BIN=<build del repo>`.
4. **`settings` es un toggle y la sonda lo entregaba dos veces** (primer intento
   con ack perdido). El panel se abría y se cerraba solo: el log mostraba
   `syncOverlay … settings=true` seguido de `settings=false` a los 3 s, y la
   captura salía sin panel **con `VERDICT=PANEL_ABIERTO`**. Se agregó el comando
   idempotente `settings-open` / `--open-settings` (señal `setSettingsOpen`) y
   la sonda usa ese.
5. **El veredicto contaba líneas de ventana** (`grep -ciE 'settings|configuracion'`
   daba siempre 6) e imprimía `PANEL_ABIERTO` incondicionalmente. Ahora exige
   `syncOverlay … settings=true` **y** `OVERLAY_VISIBLE=1` en el log del shell;
   si no, `VERDICT=PANEL_NO_VISIBLE`.

Evidencia promovida (`docs/evidence/desktop-mvp/settings/in-guest/`):

```
TOGGLE_TRY=4 RC=0        TOGGLE_OK=1
PANEL_STATE=syncOverlay wanted=true visible=false settings=true
OVERLAY_VISIBLE=1        PANEL_OPEN=1
SETTINGS_VERDICT=PANEL_ABIERTO      SETTINGS_COLLECT=OK
```

`frame-settings.png` (50 KB, 640x480) muestra el panel **Configuración** abierto
sobre el escritorio: `orion · linux 7.0.0-14-generic · NTP activo`, Nombre del
equipo `orion`, Hora y zona `Etc/UTC`, `418 zonas en el catálogo`, la fila NTP
activa según `timedatectl` y el Reloj en 24 h — los mismos valores que
`guest-settings.txt` leyó de `hostnamectl`/`timedatectl`/`zone.tab`.

Cómo re-correr (la imagen necesita el shell del repo):

```
bash tools/lab/build-shell-wsl.sh
SET_SHELL_BIN=/var/tmp/orion-shell-build/orion-shell \
  bash tools/lab/refresh-settings-evidence.sh
```
