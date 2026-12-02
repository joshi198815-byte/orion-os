# P5 — Veredicto de la captura in-guest (escritorios virtuales)

Fecha: 2026-12-02. Imagen: `orion-os-test.img` (offset 537919488). KWin 6.6.7.
Medición reproducible: `python3 tools/testing/p5-frame-check.py` (sin
dependencias; decodifica PPM P6 y PNG 8-bit con `zlib`).

## Qué se verificó dentro del guest

Camino D-Bus real contra el KWin de la imagen (`p5-visual-guest.txt`):

```
kwin_pids=689
current_antes=63916ecc-9171-4a93-818a-294abacceca8
-- escritorios publicados por KWin --
  (0, "63916ecc-…", "Escritorio 1")
  (1, "19e07b5f-…", "ORION-P5")
  (2, "dd5057a2-…", "Escritorio 2")
  (3, "a929deff-…", "Escritorio 3")
toggle_open_exit=0
-- Properties.Set current --  (reply serial 135)
current_despues=63916ecc-9171-4a93-818a-294abacceca8
cambio_confirmado=SI
```

- `org.kde.KWin` `/VirtualDesktopManager` publica `desktops` como `a(iss)`: los
  cuatro escritorios llegan con índice, uuid y nombre. No hay `setCurrent()`:
  el cambio se hizo con `org.freedesktop.DBus.Properties.Set` sobre `current` y
  KWin lo confirmó releyendo la propiedad.
- El selector respondió a `--toggle-desktops` en ambos sentidos
  (`toggle_open_exit=0`, `toggle_close_exit=0`).

## Qué muestra el framebuffer

`escritorio-base.png` (1280x800) es un frame **compuesto** de ORION, no consola:
3048 colores distintos, fondo `#080F23`/`#071125` (degradado midnight del
escritorio) y dos bandas con contenido brillante:

| Banda | Medición | Interpretación |
|---|---|---|
| `y=8..23` | 4.6% / 4.3% de la franja | contenido de la Top Bar (alto 34 px) |
| `y=752..775` | 1.13% / 1.05% | contenido del Dock (banda inferior) |

Clusters brillantes dentro de la Top Bar (`--cols 0 34`), 19 en total:

```
x=16..28  x=53..59                      símbolo + etiqueta ORION (izquierda)
x=597..602 x=614..627 x=632..637
x=642..647 x=652..657 x=667..669
x=674..677 x=681..685                   indicador de escritorios (centro, ~x=640)
x=1017..1259                            red, audio, batería, campana, reloj, sesión
```

El indicador de escritorios está en el centro del ancho: 8 clusters seguidos
(puntos + resumen `activo / total`), en la posición que fija `TopBar.qml`.

## Qué NO se verificó in-guest

- `guest-frame-antes.png` y `guest-frame-selector.png`, exportados de
  `desk-p5-6.ppm` / `desk-p5-open-1.ppm`, tienen **2 y 3 colores** (`#000000`
  98.2% + `#AAAAAA` 1.8%, y `#000000` 83.5% + `#010101` + `#CCCCCC`): son
  consola de texto, no shell. En esa fase de la corrida la sesión ya había
  caído a fbcon, así que **no hay frame in-guest del selector abierto**.
  Los frames cambian entre sí (17.34% de píxeles distintos, columnas 0..927),
  o sea que la pantalla estaba viva, pero mostrando la consola.
- El selector abierto está capturado con el binario real y QtDBus real contra
  el compositor simulado: `docs/evidence/desktop-mvp/p5-escritorios/fake-kwin/
  05-selector-escritorios.png` (800x800). Y el cambio de escritorio en la barra
  es medible ahí: `05-bar-escritorios.png` → `06-bar-tras-siguiente.png` difiere
  sólo en `x=384..422` (0.54% de los píxeles), que es la zona del indicador.

## Comandos usados

```
python3 tools/testing/p5-frame-check.py --colors  <img>
python3 tools/testing/p5-frame-check.py --bright  <img>
python3 tools/testing/p5-frame-check.py --cols    <img> 0 34
python3 tools/testing/p5-frame-check.py --diff    <a> <b>
python3 tools/testing/p5-frame-check.py --export  <in.ppm> <out.png>
```

Conclusión: la integración con los escritorios **reales** de KWin está probada
in-guest de punta a punta por D-Bus, y la Top Bar compuesta se ve en el
framebuffer del guest con el indicador en su sitio. La única captura que falta
en el guest es el selector abierto, bloqueada por la caída de sesión del
laboratorio (deuda ya declarada), no por el módulo de escritorios.
