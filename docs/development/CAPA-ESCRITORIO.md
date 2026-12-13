# Capa del escritorio: `Background` → `Bottom` y el `expuesta=0` de KWin

Fecha: 2026-12-13 · Estado: **decisión aplicada; falta que KWin exponga la capa**

## Decisión (sugerencia 2: una sola fuente de fondo)

**El shell es la única fuente del wallpaper.** El rol de escritorio dejó de
configurarse en la capa `Background` —la que el compositor usa para su propio
relleno— y pasó a `LayerBottom` (`desktop/shell/orion-shell/src/layershell.cpp`).

Motivo: ORION no corre plasmashell, así que KWin pinta en `Background` su color de
limpieza y tapa el wallpaper del shell.

## Lo que mejoró, medido en el guest

Con `LayerBottom` el frame in-guest **recupera la barra superior completa**: iconos
de red/volumen, indicador `1 / 4`, hora `Sun 13 Dec 14:15` y el botón de apagado.
Con `LayerBackground` la barra no aparecía.

Es decir: la capa cambió el resultado y el escritorio se compone parcialmente
(barra + dock sobre 1280x800), pero **el wallpaper sigue sin verse**.

## La causa restante, con dos líneas del propio shell

```
qml: orion-shell: wallpaper source=file:///usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_1920x1080.jpg status=1 size=1920x1080
orion-shell:       win=... visible=1 expuesta=0 geo=1280x800+0+0 pantalla=Virtual-1 titulo=ORION Desktop
```

- `status=1` = `Image.Ready`, con `sourceSize=1920x1080`: **el archivo carga bien**.
- `pantalla=Virtual-1 geo=1280x800`: la ventana **está en el output correcto**.
- **`expuesta=0`**: la superficie no queda expuesta por KWin.

En sway, el mismo binario con los mismos assets da
`expuesta=1` y el escritorio compuesto (`COMPUESTO=SI`, 229 KB). La diferencia es
sólo `isExposed()`.

Un `QQuickWindow` que no está expuesta **no renderiza su contenido**: eso explica
que el `Image` esté en Ready y aun así no se pinte nada. No es un problema del QML
ni del wallpaper; es de la superficie.

## Hallazgo que cambia el diagnóstico: la ventana SE EXPONE, pero tarde

Leyendo `shell-stderr.log` de la imagen con numeración de líneas, **la misma
ventana** (`0x592ae775cd40`) aparece dos veces:

```
línea 28:  win=0x592ae775cd40 tipo=1 visible=1 expuesta=0 geo=1280x800+0+0 pantalla=Virtual-1 titulo=ORION Desktop
línea 76:  win=0x592ae775cd40 tipo=1 visible=1 expuesta=1 geo=1280x800+0+0 pantalla=Virtual-1 titulo=ORION Desktop
```

No son dos superficies: es la misma que pasa de `expuesta=0` a `expuesta=1` a
medida que la sesión avanza. Es decir, **KWin sí la expone**; los frames negros se
tomaron durante la ventana previa.

Eso reencuadra el problema: no era "KWin no compone la capa" sino **un error de
medición**. El capturador aceptaba el frame en cuanto veía `TASKBAR_CHIPS>=1`, que
se cumple con el Dock pintado y el escritorio todavía sin exponer.

### Corrección aplicada al capturador

`tools/lab/desktop-shot.sh` ahora reintenta hasta que el frame está **compuesto**
según `measure-frame.py` (`lum>0.02` y `color>5`), con 20 intentos en vez de
aceptar el primero con Dock:

```
intento N: 131072 B chips=1 lum=0.0574 color=12.7   -> COMPUESTO=SI  (corta)
```

Antes el criterio era `chips>=1`, que se cumplía con el escritorio aún `expuesta=0`.

## Estado de la capa (decisión vigente)

`LayerBottom` se mantiene como default (`layershell.cpp`), y la capa es
configurable por `ORION_DESKTOP_LAYER=bottom|top|background` para que una sola
imagen permita medir las tres variantes:
`tools/lab/try-desktop-layer.sh <capa>` inyecta el drop-in y reporta si el Desktop
quedó `expuesta=1` leído del log, no del ojo.

## Diagnóstico cerrado con números (2026-12-13, T0.1/T0.2)

La sonda reportó la VT activa desde dentro del guest:

```
VT_PROBE active=tty1 wayland=si kwin=tty1 shell=tty1
```

Es decir: **la VT era la correcta** y KWin estaba en ella. Se capturó igual y el
frame salió con barra superior y dock perfectos, pero **sin wallpaper**.

El medidor, corregido para mirar la banda central (20%..80%, que excluye barra y
dock), da la diferencia exacta:

| Frame | central lum | central color | UI | FONDO | COMPUESTO |
|---|---|---|---|---|---|
| sway (mismo binario, mismos assets) | 0.0634 | 15.0 | SI | **SI** | SI |
| guest (KWin) | 0.0356 | 7.0 | SI | **NO** | **NO** |

Conclusión medida: **el shell pinta la UI (barra, dock) en KWin, pero la capa
`LayerBottom` con el wallpaper no llega al scanout**. En wlroots sí llega.

Antes de esta corrección el medidor decía `COMPUESTO=SI` en el guest con
`color=7.2`, porque el promedio del frame completo se salvaba con la barra. Era un
falso positivo: cualquier frame con dock "pasaba". Los umbrales quedan calibrados
con estos dos frames y escritos junto al código (`tools/lab/measure-frame.py`).

### Lo que queda para FASE 0 (una sola cosa)

Saber por qué KWin no compone `LayerBottom` y sí `LayerTop`/`Overlay`. Vías
medibles, en orden de coste:

1. Probar `ORION_DESKTOP_LAYER=top` (la variable ya existe): si con `top` el
   wallpaper aparece, es que KWin ignora `Bottom` para layer-shell en este setup.
2. Si `top` tampoco: mover el wallpaper a un `Window` normal (no layer-shell) y
   dejarlo detrás con `lower()`, que es lo que hace un escritorio sin compositor
   especializado.

El runner `tools/lab/try-desktop-layer.sh <capa>` ya hace la prueba 1 completa:
inyecta el drop-in, arranca, captura y reporta `expuesta=` leído del log.

## Siguiente paso, ya acotado (no es adivinar)

Medir por qué KWin no expone la capa `Bottom` en este setup. Dos candidatos
concretos, en orden:

1. KWin considera la superficie oculta porque el compositor cubre el output con
   su relleno; se prueba con **un cliente layer-shell mínimo** que pida
   `LayerBottom` y reporte `isExposed()` desde el guest. Si ese cliente también da
   `expuesta=0`, el problema está en la configuración del compositor, no en el
   shell.
2. La superficie se crea antes de que el output esté listo y KWin no la
   re-expone; se prueba creando el escritorio con `Qt.callLater` tras
   `screenAdded` (ya hay un `callLater` que reconfigura y no alcanzó).

Herramienta para descartar el shell en 15 s en cualquiera de los dos casos:

```bash
bash tools/lab/check-composicion-sway.sh      # COMPUESTO=SI => el shell no es
```

## Estado de las cuatro sugerencias

| # | Sugerencia | Estado |
|---|---|---|
| 1 | virtio-9p para iterar sin rebuild | **parcial**: transporte verificado y staging de 8.2 MB; el `mount` no completa contra un export sobre drvfs. Limite documentado en `VIRTIO-9P-SHARE.md` |
| 2 | Una sola fuente de fondo | **decidida y aplicada**: `LayerBottom`; la barra pasó a verse. Falta la exposición (arriba) |
| 3 | Congelar alcance en "escritorio sobre Ubuntu" | **documentada** |
| 4 | Medir QML en segundos en vez de por corridas | **hecha**: `qmltestrunner` + render medido + `measure-frame.py` sin Pillow |

## Verificación de esta pasada

```
python -m pytest tests/unit -q --timeout=280
863 passed, 17 skipped, 340 subtests (289.60s)   (exit=0)

bash tools/lab/check-composicion-sway.sh
ORION Desktop ... expuesta=1  geo=1280x800  pantalla=HEADLESS-1
FRAME=1280x800 lum=0.0574 color=12.7   COMPUESTO=SI
```

Contrato nuevo: `tests/unit/test_layershell_layer.py` (5 casos) fija que el
escritorio use `LayerBottom`, que los paneles sigan en `LayerTop` y que la
decisión quede documentada junto al código.
