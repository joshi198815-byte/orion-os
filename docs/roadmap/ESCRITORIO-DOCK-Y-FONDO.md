# Escritorio: Dock visible y fondo real al arrancar (2026-12-13)

Lo que el usuario reportó al correr ORION OS: se veía la barra superior sobre un
fondo oscuro plano, **sin Dock y sin la imagen del Brand Kit**. Dos defaults, no
un bug de composición.

## 1. El Dock arrancaba oculto

`desktop/shell/orion-shell/src/settingsservice.h` tenía `m_dockAutohide = true`,
y con eso `Dock.qml:58` deja el panel en `opacity: 0` hasta que el puntero toca
el borde inferior. Un escritorio recién abierto se veía **sin Dock**: exactamente
lo de la captura.

Ahora el default es `false`:

```cpp
// El Dock arranca VISIBLE. Con `true`, Dock.qml:58 lo deja en opacity 0
// hasta que el puntero toca el borde inferior...
bool m_dockAutohide = false;
```

El autoocultado **sigue existiendo** y se activa desde Configuración (P6). Lo que
cambió es el estado con el que arranca la sesión, que es lo que el usuario ve.

Cubierto por `tests/cpp/test_settings_service.cpp`: default `false`,
`setDockAutohide(true)` aplica, persistencia en JSON y supervivencia al reinicio.

```
cmake --build build/test-cpp --target test-settings-service && ./build/test-cpp/test-settings-service
RUN=0   FALLOS=0
```

## 2. El fondo por defecto era el SVG plano

`m_wallpaper` arrancaba en `ORION_OS_Wallpaper_Base`, que es un SVG casi plano
(degradado): de ahí el "fondo vacío". Ahora:

```cpp
QString m_wallpaper = QStringLiteral("ORION_OS_Wallpaper_1920x1080");
```

La imagen oficial 1920x1080 del Brand Kit se instala por
`tools/graphical/assets.map` en `/usr/share/orion/assets/wallpapers/`, y
verifiqué que **está en la imagen** (`ls` del directorio instalado: 6 archivos,
entre ellos `ORION_OS_Wallpaper_1920x1080.jpg` y las 4 variantes).

Si el archivo no estuviera, `AssetPaths::wallpaperFor` cae al SVG base: el
escritorio nunca queda negro por un nombre faltante.

## Intento que revertí (y por qué)

Copié el 1920x1080 a `desktop/ORION_OS_Desktop_Visual_Final/assets/` para que
estuviera "junto a las variantes". **Se revirtió**: `tests/unit/test_desktop.py`
exige que el origen del destino instalado sea
`desktop/ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg`, y
tener dos orígenes para el mismo destino rompe el invariante del mapa. También
rompía `make-wallpapers.py --check` (pasaba a esperar 5 archivos en `assets/`).

Regla que queda: **un origen por destino instalado**; el Brand Kit se instala por
el mapa y el generador sólo produce los 4 recortes de las referencias.

## Verificación de la corrida

```
python tools/graphical/make-wallpapers.py --check   -> VARIANTES=4 FALLOS=0
python -m pytest tests/unit -q --timeout=120        -> 789 passed, 17 skipped, 340 subtests
./build/test-cpp/test-settings-service              -> FALLOS=0
```

## Lo que esto NO cubre todavía

El frame in-guest con el escritorio nuevo (Dock visible + imagen del kit) requiere
una corrida con la imagen rebuildeada con este binario: la copia de trabajo
`/var/tmp/orion-lab/runtime/orion-os-test.img` tiene el `/usr/bin/orion-shell`
anterior. Comando para cerrarlo:

```bash
tools/testing/t6-chain.sh     # reinstala el binario en el rootfs y reconstruye
# luego: screenshot por QMP y comparar contra real arquitectura/*.png
```
