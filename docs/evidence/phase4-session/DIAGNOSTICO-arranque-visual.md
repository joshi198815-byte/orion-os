# Diagnóstico del arranque visual (Fase 4, escenario B — sesión gráfica)

Fecha: 2026-11-30 · Lab: WSL2 + QEMU (TCG, `virtio-vga`/`bochs-drm`) · Imagen de
trabajo: `/var/tmp/orion-lab/runtime/orion-os-test.img` (el original
`build/out-graphical` NO se tocó).

Estado: **no cerrado para evidencia**. Ningún cambio de producto en este paso;
sólo inspección y conservación de artefactos.

## 1. Punto de partida

`NONBLACK_PCT > 0` no prueba que el escritorio se dibuje. Este paso inspecciona
el contenido real de cada captura en lugar de confiar en el porcentaje.

Herramienta nueva (sin dependencias): `.jarvis/scripts/png-ascii.py`.
Convierte PNG/PPM en mapa ASCII downsampleado más métricas que el % solo no da:

- `BBOX` del contenido no negro (dónde está el dibujo),
- `BANDAS ar/me/ab` (reparto vertical: barra suelta vs. pantalla llena),
- `FILAS/COLUMNAS_CON_CONTENIDO` (extensión real del dibujo),
- histograma de colores dominantes y aviso explícito si hay `<= 2` colores
  (sin antialiasing no hay texto/UI: frame plano).

Uso: `python .jarvis/scripts/png-ascii.py <img.png|ppm> [-c cols] [-r rows]`.

## 2. Resultado de la inspección

| Captura | Tamaño | NONBLACK | Colores | BBOX | Lectura |
|---|---|---|---|---|---|
| `visual-1.png/.ppm` | 1280x800 | **0.00 %** | **1** | vacío | negro absoluto |
| `visual-2.png/.ppm` | 1280x800 | **0.00 %** | **1** | vacío | negro absoluto |
| `visual-final.png/.ppm` | 1280x800 | **0.00 %** | **1** | vacío | negro absoluto |
| `live-frame.png` | 1280x800 | **0.00 %** | **1** | vacío | negro absoluto |
| `frame-090347.ppm`, `now-090759.ppm` | 1280x800 | **0.00 %** | **1** | vacío | negro absoluto |
| `c-evidence-1.ppm` | 1280x800 | 1.80 % | **2** (`#000000`, `#A8A8A8`) | (1,3)-(638,381) | texto de consola en la mitad izquierda, bandas 12325/6155/**0** |
| `c-evidence-2.ppm` | 1280x800 | 1.81 % | 3 | (0,3)-(638,399) | ídem + 16 px de `#C8C8C8` (cursor) |
| `c1-boot.ppm` | 640x480 | 7.63 % | 3 | (0,3)-(638,479) | texto de consola VGA, bandas repartidas |
| `frame-085356.ppm` | 720x400 | 9.84 % | **2** | (0,2)-(718,398) | texto de consola 720x400 |

Cross-check con el medidor preexistente
(`python .jarvis/scripts/png-stats.py compact` → `NONBLACK_PCT / COLORS`):
`visual-1/2`, `visual-final` y `live-frame` dan `0.0 % / COLORS=1`; `c1-boot`
da `6.8 % / COLORS=4`. **Dos medidores independientes coinciden.**

## 3. Qué demuestra esto

1. **No hay un solo frame con UI.** Todas las capturas con contenido tienen
   2–4 colores en escala de grises y ocupan una esquina/columna: es **texto de
   consola (fbcon)**, no el shell ORION ni KWin. Un escritorio real tendría
   decenas/cientos de colores (fondos, antialiasing, iconos).
2. El porcentaje que en su momento dio `> 0` era **texto de consola**, no
   composición gráfica: `NONBLACK_PCT` es un detector de "frame no vacío", no de
   "sesión gráfica funcionando".
3. Los frames del arranque gráfico (12:32) son **negro puro**: KWin no llegó a
   dibujar, y al abortar la sesión el VT quedó sin contenido (la consola de
   rescate no se repintó en el framebuffer que mira QEMU).

## 4. Causa raíz (según `session.log`/`kwin.log` del guest)

Del último arranque (`docs/evidence/phase4-session/raw/session-lastboot.log`):

```
orion-session: DRM /dev/dri/card0 crw-rw---- root:video (e2:0) driver=bochs-drm
orion-session: intento 1 de 2: kwin_wayland --xwayland
kwin: No backend specified, automatically choosing drm
kwin: kwin_core: Failed to open /dev/dri/card0 device (Operation not permitted)
kwin: kwin_wayland_drm: No suitable DRM devices have been found
orion-session: kwin_wayland termino con estado 1
orion-session: intento 2 de 2: kwin_wayland --xwayland   → mismo EACCES
orion-session: el backend DRM fue rechazado por KWin; se intenta el backend virtual
SESSION_RESULT=fallback_a_consola
```

Cadena: KWin abre el nodo DRM y recibe **EACCES** (no ENOENT) → descarta el
backend DRM; el intento 2 repite exactamente lo mismo (el fallback se anuncia
*después* de los dos intentos, que ya son `drm`); se cae a consola y el
framebuffer queda negro. Es decir:

- el script de sesión **no separa los dos backends en los dos intentos** (ambos
  van a `drm`), así que el "backend virtual" que reporta la evidencia se probó
  tarde o no se probó;
- `EACCES` sobre `/dev/dri/card0` con `root:video` no es un problema de
  permisos de archivo del usuario `orion` (está en `video`): apunta a **DRM
  master ya tomado** (por el propio fbcon/qemu) o a falta de `CAP_SYS_ADMIN`
  para `CREATE_DUMB` en este stack TCG — el mismo muro ya documentado en
  §D.1 del informe de laboratorio.

## 5. Artefactos conservados (no se borró nada)

- `docs/evidence/phase4-session/*.png` — 8 capturas.
- `docs/evidence/phase4-session/raw/` — PPM originales de las dos capturas
  representativas (`visual-1.ppm` negro, `c-evidence-1.ppm` con texto), los 32
  logs del laboratorio (`session-*.log`, `kwin-*.log`, `serial-*.log`,
  `qemu*.log`, …) y `session-lastboot.log`. Total 6.2 MB.
- `/var/tmp/orion-lab/logs/shots/` — el resto de los PPM sigue intacto en WSL.

## 6. Siguiente paso propuesto (NO ejecutado)

1. Hacer que `desktop/session/orion-session` pruebe **un backend distinto por
   intento** (`--drm` y luego `--virtual`) y que registre el `errno` exacto.
2. Verificar si otro proceso retiene DRM master en el guest al momento del
   arranque (`/proc/*/fd` sobre `card0`) antes de tocar permisos.
3. Sólo si eso falla, evaluar `QEMU -device virtio-gpu-gl` + `VIRGL` o mover la
   evidencia visual a un entorno con aceleración (el TCG es el sospechoso).
4. Recién entonces repetir `lab-visual-evidence.sh` y exigir un frame con
   **> 50 colores** y ocupación > 30 % del framebuffer, no sólo `% > 0`.

Sin cambios de producto, sin commit y sin cierre de Fase 4: este documento es
el diagnóstico que quedó pendiente de revisión.
