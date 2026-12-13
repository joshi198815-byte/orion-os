# Captura in-guest: qué funciona y qué no con KWin

Fecha: 2026-12-13 · Estado: **grim descartado con causa; `screendump` sirve pero
depende de la VT activa**

## 1. `grim` NO funciona con KWin (descartado, con causa)

`grim` habla el protocolo **`wlr-screencopy-unstable-v1`**, que es propio de
**wlroots** (sway, Hyprland, river…). **KWin no lo implementa**: su API es
`org.kde.KWin.ScreenShot2` por D-Bus y usa el portal
`org.freedesktop.portal.Screenshot`.

Medición: con `grim 1.4.0` instalado en el rootfs y el socket Wayland presente:

```
wayland=OK socket=/run/user/1000/wayland-0
grim intento 1 fallo
...
grim intento 19 fallo
```

Y el primer tropiezo ya había sido otro error real: `runuser` reinicia el `PATH`,
así que `grim` a secas daba `env: 'grim': No such file or directory`. Con ruta
absoluta (`/usr/bin/grim`) el binario arranca; el fallo que queda es de protocolo.

**Consecuencia**: `grim` sólo se justifica en el aislador de sway (donde sí
funciona y da `COMPUESTO=SI`). Para el guest con KWin hay que usar la API de KWin.

## 2. `screendump` sí sirve, pero sólo si la VT activa es la gráfica

Las capturas buenas de este hito (selector de escritorios con sus tarjetas, dock
con sus iconos, barra con la hora) se tomaron con **`screendump` de QMP** tras
`send-key ctrl alt f1`. Hoy el mismo comando devuelve negro puro
(`lum=0.0 color=0.0 bordes=0.0`), que corresponde a la consola de texto o a un
scanout sin compositor, **no** a un fallo del shell.

Dato que lo respalda: en `shell-stderr.log` del guest, la **misma ventana**
aparece primero `expuesta=0` y más tarde `expuesta=1` (líneas 28 y 76 de la
sesión). El compositor sí expone el escritorio; lo que falla es el momento o la VT
desde la que se captura.

## 3. Vías pendientes, en orden de coste

| Vía | Coste | Requisito |
|---|---|---|
| `screendump` con la VT gráfica confirmada | bajo | verificar `fgconsole`/VT activa antes de capturar |
| `org.kde.KWin.ScreenShot2` por D-Bus (`qdbus`/`busctl`) | medio | pasar el fd del retorno; `spectacle` no está en `resolute` (`E: Unable to locate package`) |
| Portal `org.freedesktop.portal.Screenshot` | medio | `xdg-desktop-portal-kde` + permisos |
| `grim` | — | **no aplica** a KWin (arriba) |

## 4. Herramientas que quedan

| Archivo | Estado |
|---|---|
| `tools/lab/check-composicion-sway.sh` | **útil**: mide el shell con wlroots en 15 s |
| `tools/lab/measure-frame.py` | **útil**: mide cualquier PNG/PPM sin Pillow |
| `tools/lab/guest-shot-grim.sh` | **no aplicable a KWin**; sirve de base para una sonda de porta/DBus |
| `.jarvis/scripts/install-grim-in-rootfs.sh` | deja `grim` instalado; inofensivo, útil para el aislador |

## 5. Regla que queda

Antes de invertir en un capturador, verificar que el compositor **hable el
protocolo** que ese capturador usa. `grim` es el estándar de facto en wlroots y
no existe equivalente directo en KWin; asumir lo contrario costó una corrida
completa (instalar, inyectar, arrancar y 19 intentos fallidos).
