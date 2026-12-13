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
