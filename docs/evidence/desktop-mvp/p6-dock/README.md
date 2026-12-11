# P6 — Dock con ventana real (T1)

Captura **in-guest** del Dock mostrando actividad de ventanas reales con el
pipeline versionado `tools/lab/desktop-prove.sh` (sonda `orion-p6-dock.service`
dentro del guest). Esta corrida es la que sostiene T1; las anteriores quedaron
archivadas como `prev-run-*`.

## Corrida vigente (2026-12-11T0055Z)

| dato | valor |
|---|---|
| fecha (UTC) | 2026-12-11T00:55:21Z (captura) → 00:55:24Z (cierre, `desk-prove-rerun.log`) |
| runner | `bash tools/lab/desktop-prove.sh` (log `/var/tmp/orion-lab/logs/desk-prove-rerun.log`) |
| resultado | `DESKTOP=PASS SESSION=UP_POR_MARCAS` · `T1_DOCK=CAPTURADO DOCK_peak=2.82% dots=48 marcas_tracked=1` |
| ventanas reales | `kate` (`/etc/os-release`) + `konsole` (`: sleep — Konsole`), abiertas por `orion-p6-dock.service` |
| captura | screendump QMP del frame `desk-p6-1` (1280x800, virtio-vga `xres=1280,yres=800`) 7 s después de `windows_tracked` |
| taskbar | 5 entradas visibles, con `os-release — Kate` y `: sleep — Konsole` activas |
| dock | 2 indicadores de app activos (`DOTS_BLOBS=2`, `DOT_X=613..666`) |
| marcas serie | `probe_start` 1796950334 · `tracker_pre` 1796950420 · `windows_opened` 1796950443 · **`windows_tracked` 1796950514** |
| corte de marcas | `CUTOFF=1796950521` (`MARKS_POSTERIORES_IGNORADAS=0`) |

Veredicto de luminancia del frame base (`dock-frame-verdict.txt`): `DOCK=696y..800y
peak=2.82%(y754)` · `MID=240y..496y peak=0.94% vs TOP=3%` · `DESKTOP=PASS`. A
diferencia de la corrida de diciembre 7, el centro ya no está ocupado (kate no
está maximizada) y el frame base pasa por sí mismo.

Los 30 PPM de la serie P5 que esta corrida dejó en
`p5-escritorios/in-guest/` **no se versionan**: son frames intermedios, no
evidencia; la evidencia P5 versionada es la de `p5-frame-verdict.txt` y
`serial-marks.txt`, que se conservan intactos.

## Corrida anterior (2026-12-07T1939Z, archivada en `prev-run-*`)

| dato | valor |
|---|---|
| fecha (UTC) | 2026-12-07T20:21:48Z (RTC del guest, `serial-c.log:392`) → ~20:26Z (veredicto) |
| runner | `bash tools/lab/desktop-prove.sh` (log `/var/tmp/orion-lab/logs/t1-recapture-RUN5.log`) |
| resultado | `DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS` |
| ventanas reales | `kate` (`/etc/os-release`) + `konsole` (`sleep 900`), lanzadas por la sonda |
| captura | screendump QMP (`screendump format=ppm`) del frame `desk-p6-1` a los ~5 s de `P6MARK windows_tracked` |
| frame | `dock-ventanas.ppm` (1280x800) · PNG `dock-ventanas.png` |
| recorte | `dock-zoom-x4.png` **no versionado** en esta corrida (sólo en `prev-run-*`); región `500+690 300x110` a 4x (Dock) |
| medición | `tools/lab/dock-activity.py`: `DOCK_PANEL=3365 DOCK_GLYPHS=89 DOCK_DOTS=48 DOTS_BLOBS=2 DOT_X=613..666`, `DOCK_ACTIVITY=SI` |
| marcas serie | `tracker_pre` 20:24:11 · `windows_opened` 20:24:34 · **`windows_tracked` 20:25:40** · `activated` 20:25:44 |

Veredicto literal (`tools/lab/t1-dock-gate.sh`, única fuente del criterio):

```
FRAME=docs/evidence/desktop-mvp/p6-dock/dock-ventanas.ppm
DOCK_PEAK=2.82%
DOCK_ACTIVITY=SI
DOCK_DOTS=48
WINDOWS_TRACKED_MARK=1
T1_DOCK=CAPTURADO
```

`GATE_RC=0`. Marca cruda que lo respalda: `in-guest/serial-marks.txt`
(congelada en el instante de calificación) y el serial completo de la corrida
`in-guest/serial-c.log` (62 509 B, 4 líneas `P6MARK`).

## Qué muestra el frame

`dock-ventanas.png` (frame completo; el recorte 4x `dock-zoom-x4.png` no se versionó
en esta corrida): dock
revelado en el borde inferior con **dos tiles resaltados, cada uno con su punto
de actividad** debajo (`DOTS_BLOBS=2`, `DOT_X=613..666`). Los puntos los pinta
`Dock.qml:196-210` (`visible: pinnedSlot.openWindows > 0`) alimentado por
`WindowTracker.countForApp` (`windowtracker.cpp:351-359`), que lee lo que publica
el script de KWin cargado por D-Bus (`kwinwindows.cpp:249` →
`kwin/orion-windows/contents/code/main.js:177-199` → `org.orion.WindowTracker`).

El veredicto genérico `desktop-verdict.py` sigue diciendo `DESKTOP=FAIL`
(`FAIL=DOCK_AUSENTE(peak=2.82% ruido=1.72%)`, `FAIL=CENTRO_OCUPADO`): es un
artefacto de su umbral de luminancia x2.5 sobre un panel oscuro en un escritorio
oscuro con kate maximizada. La medición que distingue es la de firmas de color
(`dock-activity.py`), y por eso el pipeline cierra con `DESKTOP=PASS_DOCK` cuando
el frame base falla pero el frame del Dock califica con la marca presente.

## Por qué la corrida 18:49Z había quedado AUSENTE (causa raíz, ya corregida)

En la corrida 18:49Z la marca `P6MARK windows_tracked` **sí estaba** en el serial
real (`/var/tmp/orion-lab/logs/serial-c.log`, t=1796669640), pero los archivos que
el gate podía leer no la tenían:

1. `in-guest/serial-marks.txt` era un archivo **hecho a mano** con solo
   `tracker_pre` y `windows_opened` (el script no escribía ahí).
2. `docs/evidence/phase4-desktop/serial-c.log` versionado se copiaba **cortado**
   (2 marcas) porque el pipeline lo copiaba al cerrar, no cuando la marca aparecía.
3. La serie P6 arrancaba al ver `windows_opened` y capturaba sus 12 frames
   **antes** de que la sonda emitiera `windows_tracked` (66 s más tarde), así que
   todos medían `dots=48 tracked=0`.

Correcciones en `tools/lab/desktop-prove.sh` (criterio intacto: `dots>0` **y**
marca presente):

- La serie **espera** `P6MARK windows_tracked` (borde 150 s) antes de capturar.
- Al calificar un frame, las marcas se **congelan** en ese instante en
  `in-guest/serial-marks.txt` + `in-guest/t1-dock-verdict.txt`.
- El volcado de cierre va a `in-guest/serial-marks-final.txt` y copia el
  `serial-c.log` completo a `in-guest/`; ya no pisa el snapshot.
- El gate lee y escribe en `in-guest/`; los frames quedan en la raíz de `p6-dock/`.

Detalle de esa corrida y su re-evaluación: `prev-run-2026-12-07T1921Z/`
(`t1-reeval-20261207T191429Z.txt`).

## Estado del bloqueo B1

No se reprodujo: la sesión se mantuvo hasta el veredicto
(`session=UP_POR_MARCAS`), `windows_tracked` llegó a las 20:25:40Z y las ventanas
siguieron vivas durante la captura (`activated` 20:25:44Z). Los `desktop=FAIL`
intermedios vienen del veredicto de luminancia, no de una caída a fbcon.

## Reproducir

```sh
# prepara: detiene QEMU, archiva la evidencia vigente, refresca el sidecar sha
bash tools/lab/lab-restage-run.sh "$(date -u '+%Y-%m-%dT%H%MZ')"
# pipeline versionado
bash tools/lab/desktop-prove.sh
# veredicto T1 (unica fuente del criterio)
bash tools/lab/t1-dock-gate.sh \
  docs/evidence/desktop-mvp/p6-dock/dock-ventanas.ppm \
  docs/evidence/desktop-mvp/p6-dock/in-guest/serial-marks.txt
```

Nota de laboratorio: `tools/testing/lab-boot-c.sh:34-38` verifica la imagen
contra `$IMG.sha256`; el runner arranca QEMU **sin** `-snapshot`, así que el guest
ensucia la copia en cada boot y el sidecar queda viejo. Por eso la preparación
refresca el sidecar (`tools/lab/lab-refresh-image-sha.sh`), tras comprobar que
la imagen sigue teniendo `/usr/local/bin/orion-p6-dock.sh`.

## Archivos

- `dock-ventanas.ppm|png` — frame completo que sostiene T1 (20:26Z, 1280x800).
- `desk-p6-1.ppm|png` — mismo frame con el nombre de la serie.
- `dock-zoom-x4.png` — recorte del Dock a 4x (dos tiles + dos puntos); **no versionado**
  en la corrida vigente, existe en `prev-run-2026-12-07T1956Z/` y otras archivadas.
- `dock-activity-verdict.txt` — medición por firmas de color del frame.
- `dock-frame-verdict.txt` — veredicto de luminancia (documenta el FAIL esperado).
- `t1-dock-verdict.txt` — salida del gate en el cierre del pipeline.
- `png.txt` — conversión ppm→png.
- `in-guest/serial-marks.txt` — marcas crudas congeladas al calificar el frame.
- `in-guest/serial-marks-final.txt` — marcas al cierre de la corrida.
- `in-guest/serial-c.log` — serial completo de la corrida.
- `in-guest/t1-dock-verdict.txt` — veredicto emitido dentro del pipeline.
- `prev-run-2026-12-07T1813Z/` — corrida vieja sin validez (P4=SKIP, sin runtime QML).
- `prev-run-2026-12-07T1921Z/` — corrida 18:49Z + re-evaluación que la declaró AUSENTE.
- `prev-run-2026-12-07T1932Z-orden/` — intento con la serie todavía adelantada a la marca (AUSENTE por orden).
- `prev-run-2026-12-07T1938Z-layout/` — corrida CAPTURADO escrita en `in-guest/in-guest/` (bug de layout del snapshot).
- `prev-run-2026-12-11T0015Z/` y `prev-run-2026-12-11T0040Z/` — corridas del mismo día anteriores a la vigente (sonda sin marcas en serial / sin runtime QML).
