# Ciclo de iteración: cómo dejar de pagar 13 minutos por verificación

Fecha: 2026-12-13 · Estado: **implementado el medidor rápido (sugerencia 4);
virtiofs queda documentado con el plan concreto**

## El problema medido

Cada verificación visual del escritorio costaba entre 8 y 13 minutos:

```
compilar shell (40 s) → instalar capa gráfica en rootfs (90 s) →
reconstruir imagen 3.5 GB (270–400 s) → copiar a /var/tmp (150 s) →
arrancar QEMU bajo TCG (75 s) → esperar sesión gráfica (120 s) → capturar
```

Eso hace que cualquier bug de QML se sienta enorme, y es la causa real de la
sensación de "muchas dificultades" con el stack. El stack no era el problema.

## Sugerencia 4 — IMPLEMENTADA: medir QML en segundos

`qmltestrunner` ya existía en el host de WSL y no se usaba. Ahora:

| Archivo | Qué hace |
|---|---|
| `tests/qml/tst_desktop_wallpaper.qml` | renderiza el wallpaper real, exige `status=Ready`, 16:9, y **guarda el render** en `.jarvis/render/wallpaper-render.png`; una variante ausente debe dar `Image.Error` |
| `tests/unit/test_wallpaper_render.py` | corre el QML desde el host (vía WSL) y **mide los píxeles** del render con `visual-diff.py`: luminancia > 0.02 y colorfulness > 5 |

Comando (segundos, sin QEMU):

```bash
xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml
# Totals: 11 passed, 0 failed
```

Esto separa dos afirmaciones que antes se confundían:

- **"carga"** → `status=Ready`, `sourceSize=1920x1080` (lo que decía el log in-guest);
- **"se ve"** → los píxeles del render no son negros (lo que ahora se mide).

Si el test de render pasa y el escritorio sigue negro, el problema **no** está en
QML ni en el archivo: está en la composición. Esa distinción ahorra corridas
enteras de 13 minutos.

### Tropiezos reales resueltos en el camino (para no repetirlos)

1. `grabToImage()` devuelve `QQuickItemGrabResult`, que **no expone bytes** a QML:
   `img.data.slice(...)` lanza `Cannot call method 'slice' of undefined`. Hay que
   usar `saveToFile()` y medir el PNG desde Python.
2. Un `Item` con `visible: false` **no pinta** en el grab: el buffer sale negro
   aunque la imagen esté en `Ready`. El lienzo del test debe ser visible.
3. El render tiene que ir **dentro del repo** (`.jarvis/render/`), no a `/tmp` de
   WSL: el host (que tiene Pillow) no ve el `/tmp` del guest.
4. `wsl.exe` devuelve el exit del shell contenedor, **no** el del runner: el
   contrato se juzga por `Totals: N passed, 0 failed`, no por `rc == 0`.
5. `/tmp` es de solo lectura en este host: Xvfb no puede crear
   `/tmp/.X11-unix` (`_XSERVTransmkdir: Mode of /tmp/.X11-unix should be set to
   1777`) y solo escucha por TCP con `-nolisten unix -listen tcp`. Eso deja
   `qmltestrunner` funcionando (`xvfb-run` usa su propio path) pero impide el
   grabber X11 propio (`tools/lab/x11-grab.py`, hoy sin uso).

## Sugerencia 1 — PLAN: virtiofs para iterar sin rebuild

Objetivo: editar QML en `C:\ORION OS` y verlo en el guest sin reconstruir la
imagen.

1. Arrancar el guest con el repo compartido:
   `-virtfs local,path=/mnt/c/ORION OS,mount_tag=orionrepo,security_model=none`
   y en el guest `mount -t 9p -o trans=virtio orionrepo /mnt/orion`.
2. Lanzar la sesión apuntando al repo:
   `ORION_ASSET_ROOT=/mnt/orion/desktop/ORION_OS_Desktop_Visual_Final/assets`
   y `orion-shell` desde el binario recién compilado (el mismo del host).
3. Iterar: compilar el binario (40 s) y reiniciar el shell dentro del guest.
   El rebuild de imagen queda solo para cierres.

Precondición medida: el shell **rechaza correr como root** (`orion-shell: no se
ejecuta como root`), así que el shell del guest se lanza con
`setpriv --reuid=1000` o vía `orion-session@orion.service`.

## Sugerencia 2 — HECHA: una sola fuente de fondo

El frame negro era `LayerBackground` del shell + KWin pintando su propio fondo.
Se fijó el rol `Background` con `keyboard=false` (las superficies con teclado
nunca llegan a pantalla, `layershell_qml.h:37-43`) y se verificó que
`ORION Desktop` queda `visible=1 expuesta=1`. Test:
`tests/unit/test_layershell_background.py`.

## Sugerencia 3 — alcance congelado

Escritorio ORION sobre Ubuntu. Instalador, kernel propio y paridad 1:1 con las
cuatro referencias son fases posteriores; no se mezclan con la depuración del
shell.

## Verificación de esta pasada

```
python -m pytest tests/unit -q --timeout=280
806 passed, 17 skipped, 340 subtests passed in 65.07s   (exit=0)

xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml
Totals: 11 passed, 0 failed
```
