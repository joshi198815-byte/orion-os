# El escritorio se compone: el shell está bien, KWin es el que no lo manda a pantalla

Fecha: 2026-12-13 · Estado: **diagnóstico cerrado con evidencia visual**

## El hallazgo

Se corría QEMU+KWin (~13 min por intento) y el escritorio salía **negro**
(`lum=0.0006`, `colorfulness=2.2`) mientras el log del shell decía
`wallpaper source=... status=1 size=1920x1080`. No se podía distinguir si el
problema era el shell o el compositor.

Corriendo **el mismo binario con los mismos assets** bajo un compositor wlroots
(sway headless, que implementa `wlr-layer-shell` igual que KWin), en **15 s**:

```
orion-shell: win=... visible=1 expuesta=1 geo=1280x800 titulo=ORION Desktop
orion-shell: win=... visible=1 expuesta=1 geo=1280x34  titulo=ORION Top Bar
orion-shell: win=... visible=1 expuesta=1 geo=1280x72  titulo=ORION Dock
qml: wallpaper source=.../ORION_OS_Wallpaper_1920x1080.jpg status=1
GRIM=OK 229922 B
FRAME=1280x800 lum=0.0574 color=12.7 bordes=0.0132
COMPUESTO=SI
```

Y el frame muestra el escritorio completo: wallpaper espacial, "ORION OS ·
GUIDED BY INTELLIGENCE", barra superior con la hora y el Dock con sus iconos.

Un frame sin composición pesa ~5 KB y mide `lum≈0.0006`; este pesa **225 KB**.

## Conclusión

| Capa | Estado |
|---|---|
| QML del shell (fondo, barra, dock) | **correcto** — se compone en wlroots |
| Assets (wallpaper 1920x1080) | **correctos** — `status=1`, se pinta |
| Rol `Background` (keyboard=false) | **correcto** — `expuesta=1` |
| KWin en el guest | **es el que no lleva `LayerBackground` al scanout** |

`docs/roadmap/ESCRITORIO-DOCK-Y-FONDO.md` ya corregía el Dock, el default de
fondo, `AssetPaths` y el CRLF del mapa. Este documento cierra **la última pieza**:
el negro no viene del shell.

## Segunda medición: `Backend=Software` NO era la causa (descartado con evidencia)

Hipótesis probada: el scene graph GL de KWin (LLVMpipe bajo QEMU) no entrega la
capa `Background` al scanout. Se aplicó `Backend=Software` a la copia de
laboratorio con `tools/lab/apply-kwinrc-and-shot.sh` (~3 min, sin rebuild) y se
capturó:

```
KWINRC:   Backend aplicado: Backend=Software
DSHOT:    intento 4: 5629 B chips=1 barra=40px
DSHOT_RESULTADO=OK
```

El frame resultante **sigue negro**: Dock con sus 3 iconos, sin wallpaper y sin
barra superior. O sea, el renderer **no** era la causa.

**Consecuencia aplicada**: el `kwinrc` del repo vuelve a `Backend=OpenGL`. Cambiar
un default sin mejora medida sólo agrega riesgo; la prueba queda documentada junto
a la clave para que nadie la repita.

### Lo que queda vivo (dos hipótesis, ninguna es el renderer)

1. KWin no lleva la capa `background` de wlr-layer-shell al scanout.
2. `ORION Desktop` se mapea antes de que KWin cree el output y se descarta.

Para las dos, el aislador descarta el shell en 15 s:

```bash
bash tools/lab/check-composicion-sway.sh   # COMPUESTO=SI => el shell no es
```

### Herramienta nueva de esta vuelta

`tools/lab/apply-kwinrc-and-shot.sh` — aplica el `kwinrc` del repo a la **copia**
de laboratorio (nunca a `build/out`), desmonta siempre, normaliza CRLF y refresca
el sidecar sha antes de arrancar. Permite probar cambios de compositor en ~3 min
en vez de 13.


Decidir y aplicar **una** de estas dos, en `kwinrc`/KWin:

1. Que KWin no pinte fondo propio y deje pasar la capa `Background`
   (`[Desktops] Background=` vacío o el plugin de fondo desactivado), o
2. Aceptar que KWin pinta el fondo y que el shell no dibuje `LayerBackground`
   (el wallpaper se configura en KWin y el shell sólo pinta barra + dock).

Mientras las dos fuentes de fondo estén activas, el resultado en KWin será negro
aunque todo lo demás esté bien.

## Herramientas dejadas (segundos, sin QEMU)

| Archivo | Qué hace |
|---|---|
| `tools/lab/check-composicion-sway.sh` | sway headless + grim: arranca el shell, captura el output y emite `COMPUESTO=SI/NO` |
| `tools/lab/measure-frame.py` | mide un PNG/PPM **sin Pillow** (luminancia, color, bordes) reusando el decoder de `png-to-p6.py`; `--check` con frames sintéticos |
| `tools/lab/check-desktop-paint.sh` | aislador X11 (documentado; en este host `/tmp` es de solo lectura y Xvfb solo escucha por TCP) |
| `tests/unit/test_composicion_sway.py` | contrato de 9 casos: corre el aislador por WSL y exige `COMPUESTO=SI`, las tres superficies `expuesta=1` y el frame > 100 KB |

### Tropiezos reales que quedaron resueltos (para no repetirlos)

1. **sway, el shell y grim deben correr bajo el mismo UID.** Mezclar root con
   `65534` deja el socket wayland inaccesible: el shell recibe
   `Failed to create wl_display (Permission denied)` y grim `failed to create
   display`. Se usa `setpriv --reuid` para los tres.
2. **`XDG_RUNTIME_DIR` propio y compartido** (`/var/tmp/orion-sway-rt`): si sway
   corre como root publica en `/run/user/0`, inaccesible para el resto.
3. **grim necesita `WAYLAND_DISPLAY` además del runtime dir.**
4. **Pillow no está en WSL.** El medidor bueno del repo (`visual-diff.py`) es de
   Python con PIL; por eso se agregó `measure-frame.py` sin dependencias. Sin
   esto el frame se generaba y el veredicto nunca se imprimía.
5. **`/tmp` es de solo lectura aquí**: Xvfb no puede crear `/tmp/.X11-unix`
   (`_XSERVTransmkdir: Mode of /tmp/.X11-unix should be set to 1777`) y solo
   escucha con `-nolisten unix -listen tcp`.

## Verificación de esta pasada

```
python -m pytest tests/unit -q --timeout=280
815 passed, 17 skipped, 340 subtests passed in 63.84s   (exit=0)

python -m pytest tests/unit/test_composicion_sway.py -q
9 passed in 15.86s
```
