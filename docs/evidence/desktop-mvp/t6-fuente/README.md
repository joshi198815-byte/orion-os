# T6 — Tipografía Inter y estilo de `QtQuick.Controls` (evidencia)

Fecha: 2026-12-08 · Imagen `orion-os-0.1.0-amd64.img` sha256 `fd43d17cab6e92c0…`
(`BUILD_DONE_OK`, 204 s) · Kernel del guest 7.0.0-14-generic.

## Qué se midió y qué se corrigió

La deuda declarada en `DESKTOP-MVP-STATUS.md` §15 decía «la fuente Inter no está
empaquetada en la imagen». **La medición la contradice**: el paquete
`fonts-inter` ya estaba en `platform/system-base/config/packages-graphical.txt:158`
y ya estaba instalado en el rootfs (in-guest: `install ok installed 4.1+ds-1`,
36 archivos en `/usr/share/fonts/opentype/inter`).

El problema real era otro: **fontconfig nunca promovía Inter**. Medido antes del
cambio, en un directorio de config hermético con las mismas reglas del rootfs:

```
sans-serif  -> NotoSans-Regular.ttf: "Noto Sans" "Regular"
Inter       -> Inter-Regular.otf: "Inter" "Regular"
```

Es decir: pedir `Inter` por nombre funcionaba, pero ninguna regla la hacía
familia por defecto, así que todo control que no fijara familia (y el propio
`font.family` del shell si la familia no estaba resuelta) caía a Noto Sans.

## Cambios

| Archivo | Cambio |
|---|---|
| `platform/system-base/config/fontconfig/60-orion-inter.conf` (nuevo) | `alias binding="strong"`: `sans-serif`, `sans`, `system-ui` → `Inter`; caída declarada `Inter → Noto Sans → DejaVu Sans` |
| `tools/build/build-base-image.sh` | paso «tipografia»: instala la regla en `$ROOTFS/etc/fonts/conf.d/` y avisa si falta `fonts-inter` |
| `desktop/shell/orion-shell/src/main.cpp` | `QT_QUICK_CONTROLS_STYLE=Basic` antes de `QGuiApplication` (no pisa una elección del entorno) |
| `desktop/shell/orion-shell/OrionButton.qml` (nuevo) | `Button` con `background`/`contentItem` de tokens |
| `desktop/shell/orion-shell/LockScreen.qml` | los 2 `Button` → `OrionButton` |
| `desktop/shell/orion-shell/OrionSliderRow.qml` | `background` + `handle` con `Theme.accent`/`divider` |
| `tests/unit/test_design_system.py` | 7 tests nuevos (16 en total) |

`Theme.fontFamily = "Inter, Noto Sans, DejaVu Sans, sans-serif"` **no se tocó**:
una sonda Qt 6.10 (`QFont::families().size()` → 4) confirma que Qt parte la lista
por comas y resuelve la primera familia disponible; no es una cadena CSS
ignorada. Cambiarla habría sido churn sin efecto.

## Por qué `Basic` y no un estilo ORION propio

Los cuatro controles de `QtQuick.Controls` que instancia el shell (2 `Button`,
1 `Slider`, 1 `TextField`) ya se pintan con tokens. Un estilo propio
(`QT_QUICK_CONTROLS_STYLE=Orion` + ~20 QML) no habría cambiado un píxel y sí
habría duplicado el sistema de diseño. Antes de T6, dos de esos cuatro
**no pintaban nada** (los `Button` de bloqueo y el `Slider`), así que su aspecto
lo decidía el estilo resuelto por entorno — eso es lo que se cerró, pintándolos
y fijando el estilo para que además sea determinista.

## Evidencia in-guest (`guest-t6.txt`, 157 líneas)

```
== 1. paquete fonts-inter ==
DPKG=install ok installed 4.1+ds-1
FONT_FILES=36
FONT_DIR=/usr/share/fonts/opentype/inter

== 2. regla fontconfig de ORION ==
RULE=PRESENTE /etc/fonts/conf.d/60-orion-inter.conf
RULE_LINES=54
RULE_MD5=587b67bca5e31cecdf8d101c2183f31c

== 3. fc-match ==
sans-serif -> Inter-Regular.otf: "Inter" "Regular"
sans -> Inter-Regular.otf: "Inter" "Regular"
Inter -> Inter-Regular.otf: "Inter" "Regular"
Inter:weight=bold -> Inter-Bold.otf: "Inter" "Bold"
Noto Sans -> NotoSans-Regular.ttf: "Noto Sans" "Regular"
FC_MATCH_SANS family=Inter style=Regular file=/usr/share/fonts/opentype/inter/Inter-Regular.otf
FC_MATCH_INTER family=Inter style=Regular file=/usr/share/fonts/opentype/inter/Inter-Regular.otf
FC_LIST_INTER=36

== 5. journal ==
JOURNAL_LINES=834
FONT_MISSING_HITS=0
FONT_MISSING_ALT_HITS=0
QML_WARN_HITS=0
--- lineas con 'font' ---
Dec 08 02:04:16 orion systemd[1]: Starting console-setup.service - Set console font and keymap...
Dec 08 02:04:17 orion systemd[1]: Finished console-setup.service - Set console font and keymap.

== 8. veredicto ==
VERDICT_SANS_FAMILY=Inter
VERDICT_INTER_FILE=/usr/share/fonts/opentype/inter/Inter-Regular.otf
T6_VERDICT=OK
```

La sesión gráfica arrancó y el shell cargó el QML nuevo (6 superficies, sin
errores de import):

```
Dec 08 02:05:05 orion systemd[1]: Started orion-session@orion.service - ORION OS graphical session (Wayland + KWin).
orion-shell: tras cargar QML: 6 ventana(s) de nivel superior
orion-shell:   win=… titulo=ORION Top Bar   geo=800x28+0+0
orion-shell:   win=… titulo=ORION Dock      geo=800x56+0+0
```

`OrionButton` existe sólo en el binario (`qmldir` embebido en recursos), así que
si esta corrida hubiera usado el shell viejo el import habría fallado con
«OrionButton is not a type»; no hay tal error en el informe.

## Capturas

`shots/` son los PNG que el modo `--screenshot` del guest escribió en
`/var/log/orion-t6-shots/`: **27 archivos de 0 bytes**. En esa corrida el shell
corrió sin compositor (`is not a wayland window. Not creating zwlr_layer_surface`)
y `grabWindow()` no tuvo superficie que capturar. **No son evidencia visual** y
se conservan como constancia del intento fallido.

`host-render/` son capturas reales obtenidas con el binario del mismo commit,
backend software y **fontconfig apuntando a las fuentes del rootfs** (misma
regla `60-orion-inter.conf`):

```
runuser -u nobody -- env FONTCONFIG_FILE=/tmp/t6-fontconfig/fonts.conf \
  QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  QT_QUICK_CONTROLS_STYLE=Basic ./orion-shell --screenshot /tmp/t6-shots-b
EXIT=0
orion-shell: captura …/01-escritorio-orion-top-bar.png 800x28 guardada=1
```

Archivos: barra superior, dock, menú ORION, controles rápidos (es donde se ve el
`Slider` repintado), menú de sesión y panel de configuración.

## Reproducir

```bash
bash .jarvis/scripts/t6-fontconfig-hermetic.sh   # antes/después, sin QEMU
bash tools/testing/t6-chain.sh                   # si hay que rehacer la imagen
bash tools/testing/t6-probe-verify.sh            # corrida in-guest
python -m unittest tests.unit.test_design_system # contrato (16 tests)
```

## Deuda que queda

- Los 36 OTF de `fonts-inter` 4.1 no traen glifo de emoji: `fc-match emoji`
  devuelve Inter (la imagen no incluye `fonts-noto-color-emoji`). No es un
  defecto de la regla —`DejaVu Sans` e `emoji` tampoco existen en el rootfs—,
  pero deja el escritorio sin cobertura de emoji.
- El peso elegido para `Theme.glyph.*` es Regular; con Inter disponible se puede
  subir a Medium en la barra sin tocar métricas (no se hizo acá para no mover
  layout en la misma tarea).
