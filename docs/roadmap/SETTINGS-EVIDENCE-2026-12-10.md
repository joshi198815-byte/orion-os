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
