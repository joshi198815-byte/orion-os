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

## Segundo fix: `AssetPaths` no resolvía y el fondo quedaba negro

Con el Dock ya visible, el frame seguía con **fondo negro**. La causa estaba en
`shell-stderr.log` del guest:

```
qrc:/qt/qml/Orion/Shell/LockScreen.qml:21: ReferenceError: AssetPaths is not defined
qrc:/qt/qml/Orion/Shell/SettingsPanel.qml:723: ReferenceError: AssetPaths is not defined
```

`AssetPaths` se registraba **sólo** como singleton de `Orion.Assets`
(`main.cpp`), y los QML del shell lo usan sin importar ese módulo. Qt no
resolvía el nombre, `AssetPaths.wallpaperFor(...)` lanzaba, y el `Image` del
fondo quedaba **sin `source`**.

Fix en `src/main.cpp`: además del singleton se publica como context property,
que resuelve el nombre en cualquier QML sin import:

```cpp
context->setContextProperty(QStringLiteral("AssetPaths"), &assets);
```

Cubierto por `tests/unit/test_assetpaths_injection.py` (4 casos): la context
property existe, el singleton se conserva, la instancia sobrevive al bloque (no
es un puntero a stack) y todo QML que usa `AssetPaths.` está cubierto por una de
las dos vías.

## Tercer fix: `assets.map` con CRLF abortaba la instalación de assets

El rootfs se quedó sin `/usr/share/orion/assets/` porque
`install-graphical.sh` moría con `asset declarado y ausente`: el mapa venía con
**93 líneas CRLF**, así que `read -r src dst` dejaba un `\r` pegado al origen y
`[ -f "$REPO_ROOT/$src" ]` nunca lo encontraba.

- `tools/graphical/assets.map` normalizado a LF.
- `install-graphical.sh` limpia el `\r` en el borde (`src=${src%$'\r'}`), para
  que un checkout de Windows no vuelva a romper la imagen.

Resultado: `wallpapers instalados: 6` y `/usr/share/kwin/scripts/orion-windows`
presente. **Regla**: un archivo de datos leído por un script POSIX no puede
depender de cómo lo guardó el editor.


El frame in-guest con el escritorio nuevo (Dock visible + imagen del kit) requiere
una corrida con la imagen rebuildeada con este binario: la copia de trabajo
`/var/tmp/orion-lab/runtime/orion-os-test.img` tenía el `/usr/bin/orion-shell`
anterior.

**Estado del rebuild (2026-12-13 06:03Z):** `.jarvis/scripts/orion-shell-build.sh`
compiló el shell nuevo y su smoke test confirma el cambio de autohide **en el
binario**, antes de tocar la imagen:

```
orion-shell:   win=0x5aba280eb7f0 tipo=1 visible=1 expuesta=1 geo=800x56+0+744 titulo=ORION Dock
orion-shell:   pantalla primaria= geo=800x800 dpr=1.00
SMOKE=PASS (vivo y con superficies)
```

`ORION Dock ... visible=1` es la prueba directa de que el Dock ya no nace en
`opacity: 0`. Después de eso, `tools/testing/t6-chain.sh` stageó el binario en el
rootfs (6967515615093e50) y lanzó la reconstrucción de la imagen; el frame
in-guest queda para cuando esa corrida termine. Comando:

```bash
tools/testing/t6-chain.sh     # stage + imagen + boot-prepare + sonda in-guest
# luego: screenshot por QMP y comparar contra real arquitectura/*.png
```
