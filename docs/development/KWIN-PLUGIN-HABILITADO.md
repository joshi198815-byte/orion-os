# KWin: el publicador de ventanas tiene que quedar HABILITADO (2026-12-12)

**Síntoma medido (cierre p9):** el Dock mostraba solo los favoritos fijos y el
shell reportaba

```
ORION_TASKBAR qml tag=ready total=0 available=false backend=kwin-scripting lastError=
```

**La pista fue `lastError` vacío.** Si el transporte D-Bus hubiera fallado,
`lastError` traería el motivo (está implementado así en `kwinwindows.cpp:64-66`).
Vacío significa: el provider está sano, arrancó, y **no tiene ventanas que
publicar** — porque el script de KWin que las publica nunca se ejecutó.

## Causa raíz

El plugin `orion-windows` se **copia** a `/usr/share/kwin/scripts/` pero KWin no
lo ejecuta hasta que figura habilitado en el `kwinrc`:

```ini
[Plugins]
orion-windowsEnabled=true
```

Verificado en la imagen: el plugin y su `contents/code/main.js` estaban
instalados, y no existía ni `/etc/xdg/kwinrc` ni la clave en
`/home/orion/.config/kwinrc`. Copiar no es habilitar.

## Corrección (dos caminos, mismo contrato)

| Archivo | Qué hace ahora |
|---|---|
| `tools/graphical/install-graphical.sh` | escribe `orion-windowsEnabled=true` en `/etc/xdg/kwinrc` (aplica a usuarios nuevos) |
| `tools/lab/img-inject-p6-dock.sh` | escribe la misma clave en `/home/orion/.config/kwinrc` y `/root/.config/kwinrc` de la copia de trabajo |

En ambos el id **se lee del `metadata.json` real** (`KPlugin.Id`), no se escribe
a mano: si el id cambia, la clave dejaría de aplicar en silencio.

Idempotente: si la clave ya existe se fuerza a `true` con `sed`, si existe
`[Plugins]` se inserta debajo, y si no existe la sección se agrega.

## Prueba de que funcionó

Antes (plugin copiado, sin habilitar):

```
ORION_TASKBAR qml tag=ready total=0 available=false backend=kwin-scripting lastError=
```

Después (habilitado en `kwinrc`), en la corrida del 2026-12-12 18:53Z:

```
ORION_TASKBAR ... available=true total=6
```

`available=true` con `total=6` es el tracker publicando ventanas reales por
D-Bus con el script corriendo.

## Otro bug real medido en la misma corrida: el baseline

`tools/lab/p9-taskbar-evidence.sh` capturaba el frame base apenas entraba al paso
3, antes de que la sesión gráfica repintara: el screendump salía **720x400**
(consola de texto) y `taskbar-activity.py` moría con `IndexError` al buscar la
banda inferior. El baseline quedaba en 0 y la comparación "¿la taskbar cambió?"
era imposible. Ahora:

- espera `P6MARK tracker_pre` (la sonda ya comprobó que hay sesión);
- reintenta el screendump hasta que `BAR_HEIGHT > 0` (máximo 5 intentos);
- si nunca hay baseline gráfico, **no promueve nada** y lo dice.

## Regresión que estos tests evitan

`tests/unit/test_kwin_plugin_enabled.py` (12 casos):

- el plugin y su `main.js` existen, y el id es `orion-windows`;
- los dos scripts escriben `<id>Enabled=true` y el id sale del metadata;
- la instalación usa `/etc/xdg/kwinrc`; el laboratorio, el HOME de `orion` y root;
- el `kwinrc` se escribe **después** de montar la imagen;
- sin CRLF y con `bash -n` en verde en ambos scripts.

## Lección para el repo

Un artefacto instalado no es un artefacto activo. Cuando una capacidad depende de
un registro (`kwinrc`, un enable de systemd, una clave de gsettings), el test
tiene que verificar **el registro**, no solo la presencia del archivo. Y un
`lastError` vacío con `available=false` significa "no hay datos", no "falló el
transporte": son diagnósticos distintos y confundirlos cuesta corridas enteras.
