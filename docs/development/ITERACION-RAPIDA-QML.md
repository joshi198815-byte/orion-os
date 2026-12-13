# Iteración rápida: medir QML sin arrancar el guest (2026-12-13)

Cada verificación visual in-guest cuesta ~13 min (build del shell → imagen de
3.5 GB → copia a `/var/tmp` → arranque bajo TCG → sesión gráfica). Con ese ciclo,
un bug de QML se investiga a ciegas. Dos aisladores lo bajan a segundos.

## 1. Resolución de assets sin QEMU — `tools/lab/check-assets-resolution.sh`

Corre el binario real como usuario sin privilegios (el shell rechaza root) con
`ORION_ASSET_ROOT` apuntando al rootfs instalado y lee el rastro que el propio
shell emite:

```
orion-shell: assets source=ORION_ASSET_ROOT root=…/usr/share/orion/assets \
             wallpaper=…/wallpapers/ORION_OS_Wallpaper_Base.svg resolved=1
```

Sirve para descartar en 2 s "¿la ruta del fondo resuelve?".

## 2. ¿El QML pinta? — `tests/qml/tst_desktop_wallpaper.qml`

`qmltestrunner` ya corre en este host bajo Xvfb. El caso renderiza el wallpaper
real, lo guarda en `.jarvis/render/wallpaper-render.png` y
`tests/unit/test_wallpaper_render.py` mide ese PNG con
`tools/graphical/visual-diff.py` desde el host (que sí tiene Pillow).

**Esto parte el problema en dos**, que era la confusión de fondo: *carga* y
*se ve* son afirmaciones distintas. Resultado medido:

```
render: lum≈0.10  colorfulness≈40   → PINTADO=SI
```

Conclusión: **el QML y el archivo están bien**. Si el escritorio del guest sigue
negro, el problema es de composición (alguien pinta encima de la capa
`Background`), no del wallpaper ni del QML. Antes de esto se gastaban corridas
enteras discutiendo esa disyuntiva.

## Corregido de paso: `TypeError` reales en el panel

El log de X11 mostró `TypeError: Cannot read property 'length' of undefined` en
`SettingsPanel.qml`. Causa: `updatesState`, `applicationsState`, `hardwareState`
son `QVariantMap` **vacíos** hasta que corre `refreshSections()`, así que
`.length` era sobre `undefined`. Blindado con `(x || [])` / `(x || "")` en 7
lecturas: si el servicio no publicó nada, la fila no se muestra, y no hay QML
roto en el arranque.

```
grep -c TypeError  (build del shell)  → 0   (antes: 8)
```

## Verificación

```
python -m pytest tests/unit -q --timeout=280
806 passed, 17 skipped, 340 subtests (65.07 s)
xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml
Totals: 11 passed, 0 failed
```

## Nota sobre X11 en este host

`Xvfb` no puede crear `/tmp/.X11-unix` (`/tmp` es de solo lectura:
`_XSERVTransmkdir: Mode of /tmp/.X11-unix should be set to 1777`). Por eso el
aislador escucha en TCP con `-nolisten unix -listen tcp -ac`. `grabToImage` +
`saveToFile` es la vía soportada para medir render; `QQuickItemGrabResult` no
expone los bytes a QML (`Cannot call method 'slice' of undefined`).
