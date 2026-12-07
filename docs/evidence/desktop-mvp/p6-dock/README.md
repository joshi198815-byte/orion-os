# P6 — Dock con ventana real (T1)

Captura **in-guest** del Dock mostrando actividad de ventanas reales con el
pipeline existente (`desktop-visible-run.sh` → `desktop-prove.sh`, sonda
`orion-p6-dock.service` / `orion-p5-visual.service` dentro del guest). No hay
pipeline nuevo: es el mismo `desktop-visible-run.sh` que corre la suite.

## Corrida que sostiene esta evidencia

| dato | valor |
|---|---|
| fecha (UTC) | 2026-12-07 18:49:38 (QEMU) → 18:53:06 (veredicto) |
| runner | `bash .jarvis/scripts/desktop-visible-run.sh` |
| resultado | `RUN=PASS` · `DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS` |
| ventanas reales | `kate` (menú Archivo/Editar/Ver…, `/etc/os-release`) + `konsole` |
| captura | screendump QMP `screendump format=ppm` sobre `qmp.sock` a los 66 s de `P6MARK windows_tracked` |
| frame | `dock-window-activity.ppm` (1280x800), PNG `dock-window-activity.png` |
| recorte | `dock-zoom-x4.png` (región `500+690 300x110` a 4x) |
| medición | `tools/lab/dock-activity.py` sobre el frame → `DOCK_PANEL=3365 DOCK_GLYPHS=89 DOCK_DOTS=48 DOTS_BLOBS=2`, `DOCK_ACTIVITY=SI` |
| marcas serie | `P6MARK tracker_pre` → `windows_opened` → `windows_tracked` → `activated` |

## Qué muestra el frame

`dock-window-activity.png` (frame completo) y `dock-zoom-x4.png` (Dock a 4x):

- Dock revelado en el borde inferior con sus ítems fijados.
- **Dos tiles resaltados, cada uno con su punto de actividad** debajo
  (`DOTS_BLOBS=2`, `DOT_X=613..666`): son los ítems que el `WindowTracker` del
  shell reporta con ventanas abiertas (`Dock.qml:196-210`,
  `visible: pinnedSlot.openWindows > 0`, alimentado por
  `WindowTracker.countForApp` en `windowtracker.cpp:351-359`).
- La ventana de kate está en pantalla y activa, así que el punto no es
  decoración: hay dos aplicaciones reales con ventana.

De dónde sale el dato: el shell carga un script de KWin por D-Bus
(`kwinwindows.cpp:249`, `org.kde.kwin.Scripting.loadScript`); el JS enumera
`workspace.windowList()` (`kwin/orion-windows/contents/code/main.js:177-199`) y
publica el estado en `org.orion.WindowTracker`, que es lo que lee el Dock. Sin
bus o sin script el tracker queda `available=false` y no pinta puntos.

## Cómo se midió (dos veredictos, no uno)

El veredicto genérico `desktop-verdict.py` mide estructura por luminancia y exige
x2.5 sobre el ruido. **Sobre este mismo frame** sigue diciendo:

```
FAIL=DOCK_AUSENTE(peak=2.82% ruido=1.72%: sin iconos en el 13% inferior)
FAIL=CENTRO_OCUPADO(centro=32.24% > 50% del TopBar=14.55%: patron de consola)
```

Es un artefacto del umbral: el panel del Dock es oscuro (`#081828`) contra un
escritorio también oscuro, y la ventana de kate maximizada se lee como "patrón de
consola". El número `peak=2.82%` sale idéntico con y sin Dock.

Por eso el cierre de T1 usa `tools/lab/dock-activity.py`, que cuenta píxeles por
*firma de color y geometría*:

| región | color medido |
|---|---|
| fondo del escritorio | `(7,16,34)` / `(8,18,38)` |
| panel y borde del Dock | `(21,56,91)` |
| glifo del tile | `(89,177,211)` |
| punto de actividad | glifo en la banda `y >= h-36`, blobs por columna |

Umbrales: `DOCK_PANEL >= 300`, `DOCK_GLYPHS >= 40`, `DOCK_DOTS >= 6`.
Cuando la sonda P6 da `CAPTURADO`, `desktop-prove.sh:338-346` re-evalúa
`desktop-verdict` y emite `DESKTOP=PASS_DOCK` (base FAIL + Dock probado en 5c),
que es el `RUN=PASS` de arriba.

Firmas calibradas con `tools/lab/ppm-sample.py` sobre frames reales. El revelado
del Dock se provoca con eventos de entrada reales por QMP
(`pointer_to_dock` en `desktop-prove.sh`; `tools/lab/qmp-dock-shot.py` para la
captura manual, `input-send-event abs` + `screendump`).

## Estado del bloqueo B1 en esta corrida

B1 (guest caía a `fbcon` con `desktop=FAIL session=DOWN`) **no se reprodujo**: la
sesión se mantuvo desde `P5MARK selector_open` hasta el veredicto
(`session=UP_POR_MARCAS`), `P6MARK windows_tracked` llegó y las ventanas
siguieron vivas mientras se capturaba (`activated` t=1796669644). El
`desktop=FAIL` intermedio de las corridas previas venía del veredicto de
luminancia descrito arriba, no de una caída a fbcon: esta corrida lo separa
midiendo con firmas de color.

## Reproducir

```sh
bash .jarvis/scripts/desktop-visible-run.sh
tail -25 /var/tmp/orion-lab/logs/desktop-visible-run.log      # RUN=PASS
grep -a P6MARK /var/tmp/orion-lab/logs/serial-c.log | tail -4
python3 tools/lab/dock-activity.py docs/evidence/desktop-mvp/p6-dock/dock-window-activity.ppm
```

## Archivos

- `dock-window-activity.ppm|png` — frame completo de esta corrida (18:52Z).
- `dock-window-activity-1.ppm|png` — primer frame de la misma serie (18:51Z).
- `dock-zoom-x4.png` — recorte del Dock a 4x, generado del ppm anterior.
- `guest-probe.txt` — marcas `P6MARK` + medición de este frame.
- `in-guest/` — salidas crudas de la sonda dentro del guest
  (`t1-dock-verdict.txt`, `dock-frame-verdict.txt`, `serial-marks.txt`).
- `prev-run-2026-12-07T1813Z/` — corrida anterior, sin validez para T1. Ahí
  quedó archivado el `guest-probe.txt` viejo (P4=SKIP, sin runtime QML).
