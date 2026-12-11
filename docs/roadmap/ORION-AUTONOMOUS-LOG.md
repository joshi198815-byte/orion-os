# ORION OS — Diario de la misión autónoma

Bitácora cronológica. Una entrada por tarea ejecutada, con el resultado medido (comando + salida) y
los próximos pasos. No se anotan planes sin evidencia.

---

## 2026-12-08 · T5 · Regla polkit medida in-guest: el criterio `local && active` era inviable

**Tarea.** Cerrar la deuda del §10 (Settings cambia zona horaria, NTP y hostname
sin autenticación interactiva). La corrida anterior dejaba `SET_TIMEZONE=FAIL` y
`SET_HOSTNAME=FAIL` con una sonda que medía con `su` —es decir, con una sesión de
logind distinta de la del escritorio— y una regla que exigía
`subject.local && subject.active`.

**Diagnóstico (medido, no supuesto).** `polkitd` 127 no tiene `--debug` (la
primera instrumentación dejó `polkit.service` fallando en bucle:
`Error parsing options: Unknown option --debug`). Se instrumentó con acciones
propias `org.orion.t5.diag.*` (`tools/testing/t5-polkit-diag.{policy,rules}`),
donde `pkcheck` exit 0 significa "el atributo se cumple":

```
session 1 uid=1000 active=yes remote=no seat=none type=unspecified service=systemd-user cg=none
ATRIBUTO_Local=NO     ATRIBUTO_Active=NO    ATRIBUTO_Group=SI
ATRIBUTO_Seat=NO      ATRIBUTO_Session=NO
```

La sesión del escritorio **no es una sesión de logind con asiento**: `Seat`
vacío, `ControlGroup` vacío, `Type=unspecified`, `subject.session` falso. Con ese
dato, `subject.local`/`subject.active` son falsos en el camino real del panel: la
regla anterior negaba todo (no sólo la sonda) y aun así habría negado también a
un `ssh` de un administrador. El método anterior estaba mal por dos lados, no por
uno.

**Decisión.** La regla pasa a **solo grupo administrador** (`sudo`/`wheel`), con
el tradeoff escrito en su encabezado (`50-orion-settings.rules`): el grupo `sudo`
ya equivale a root, `sshd` no está en la imagen base (`packages-optional.txt`,
deshabilitado en Fase 2) y no existe agente polkit para autenticación
interactiva. Arreglar la sesión para que sea `seat0` es cambio de arranque de
sesión → queda como deuda estructural (T2/T7), no se toca acá.

**Resultado in-guest** (`docs/evidence/desktop-mvp/t2-t5/guest-t5.txt`, v4,
01:33:31Z, QEMU TCG, `systemd.unit=orion-graphical.target`):

```
SET_TIMEZONE=OK   timezone_after=Asia/Tokyo
SET_HOSTNAME=OK   hostname_after=orion-t5-probe
SET_NTP=OK        ntp_after=no
FUERA_GRUPO=BLOQUEADO  (t5probe: "Access denied ... requires interactive authentication")
FINAL: restore tz=Etc/UTC host=orion ntp=yes
detalle_pkcheck_tz=pkcheck_set_timezone exit=0 polkit.result=yes
```

**Cadena.** `tools/testing/t5-probe-verify.sh` monta la imagen, instala la regla
versionada + la de diagnóstico, deshabilita la sonda de T4 y corre
`t5-guest-polkit.sh` (v3) como unidad. La v3 toma el PID de
`orion-shell`/`kwin_wayland` y mueve el proceso de prueba al cgroup de la sesión
real; si no hay compositor mide un proceso del usuario tal como queda hoy y lo
declara (`session_probe=proceso_del_usuario`). Esto último es también la deuda
T2: en esta corrida no hubo `orion-shell` ni `kwin_wayland` en el guest.

**Tests.** `python3 -m unittest tests.unit.test_desktop tests.unit.test_lab` →
`84 passed` (el test de la regla ahora falla si alguien la vuelve a atar a
`subject.local`/`subject.active` sin arreglar la sesión).

**Docs.** STATUS §10 y su tabla, MISSION T5, `docs/evidence/desktop-mvp/t2-t5/README.md`
con la evidencia vigente y la v1 archivada como superada.

## 2026-12-08 · T2 · El prompt de getty ya no se confunde con "la sesión cayó"

**Tarea.** El veredicto `session=DOWN` de `tools/lab/desktop-prove.sh` se
disparaba al ver `orion login:` en el serial, pero ese prompt lo imprime
`serial-getty@ttyS0` en todo arranque y comparte el puerto con las marcas de las
sondas.

**Cambio.** `SESSION_VERDICT=DOWN` ahora exige evidencia **positiva** de parada
(`Stopped …orion-session`, `Failed to start orion-session`, `Stopped target
graphical`); con arranque y sin parada se reporta `UP_POR_SERVICIO`, y las marcas
de sonda (`P5MARK selector_open`, `P6MARK windows_tracked`) siguen dando
`UP_POR_MARCAS`. Se reporta `start/stop/getty` para que la evidencia sea
auditable.

**Tests.** `ProveSessionVerdictStaticTests` en `tests/unit/test_lab.py` (incluido
en los `84 passed` del bloque anterior).

---

## 2026-12-07 · T1-recaptura · T1_DOCK=CAPTURADO con dots y marca en la misma corrida



**Tarea.** Recapturar el Dock con ventanas reales usando el pipeline versionado
(`tools/lab/desktop-prove.sh`) para que el frame y la marca `P6MARK windows_tracked`
salgan de **la misma corrida**, sin ablandar el criterio.

**Diagnóstico (por qué la corrida 18:49Z quedó AUSENTE).** La marca existía en el
serial real (`serial-c.log`: `windows_tracked t=1796669640`), pero
`in-guest/serial-marks.txt` era un archivo hecho a mano con 2 marcas, el
`serial-c.log` versionado se copiaba cortado y la serie P6 capturaba sus 12 frames
**antes** de que la sonda emitiera la marca (66 s después de `windows_opened`).

**Cambios en el pipeline** (`tools/lab/desktop-prove.sh`):

- La serie espera `P6MARK windows_tracked` (borde 150 s) antes de capturar.
- Al calificar un frame, congela las marcas en `in-guest/serial-marks.txt` +
  `in-guest/t1-dock-verdict.txt`; el cierre escribe
  `in-guest/serial-marks-final.txt` y copia el `serial-c.log` completo, sin pisar
  el snapshot. El gate lee/escribe en `in-guest/`; los frames quedan en `p6-dock/`.
- Criterio sin cambios: `DOCK_ACTIVITY=SI` + `DOCK_DOTS>0` + marca presente.
- Laboratorio: `lab-boot-c.sh:34-38` valida la imagen contra `$IMG.sha256` y QEMU
  arranca sin `-snapshot`, así que cada boot cambia el sha y la corrida siguiente
  moría con `FATAL: la copia no coincide`. Añadido
  `tools/lab/lab-refresh-image-sha.sh` (refresca el sidecar sólo si la imagen
  conserva `/usr/local/bin/orion-p6-dock.sh`) + `lab-restage-run.sh` (archiva evidencia,
  para QEMU, refresca sidecar).

**Corrida que cierra T1.** `bash tools/lab/desktop-prove.sh` ·
**2026-12-07T20:21:48Z** (RTC del guest, `serial-c.log:392`) → ~20:26Z ·
`DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS`. Marcas (epoch, ancla
RTC `1796674908 = 20:21:48Z`): `tracker_pre` **20:24:11Z** (1796675051) ·
`windows_opened` **20:24:34Z** (1796675074) · `windows_tracked` **20:25:40Z**
(1796675140) · `activated` **20:25:44Z** (1796675144).
La ventana `19:39:02Z → 19:43:29Z` que circuló antes es de la **corrida previa**
(`prev-run-*`): no corresponde al serial versionado.

```
FRAME=docs/evidence/desktop-mvp/p6-dock/dock-ventanas.ppm
DOCK_PEAK=2.82%
DOCK_ACTIVITY=SI
DOCK_DOTS=48
WINDOWS_TRACKED_MARK=1
T1_DOCK=CAPTURADO
```

`GATE_RC=0`. Evidencia nueva: `p6-dock/dock-ventanas.ppm|png`,
`dock-activity-verdict.txt`, `dock-frame-verdict.txt`,
`t1-dock-verdict.txt` y `in-guest/{serial-marks.txt,serial-marks-final.txt,serial-c.log,t1-dock-verdict.txt}`.
El recorte `dock-zoom-x4.png` **no** se versionó en esa corrida: sólo existe en las
corridas archivadas (`prev-run-2026-12-07T1956Z/dock-zoom-x4.png`, región `500+690 300x110` a 4x).

**Commit y verificación (re-derivable del árbol, sin reloj de pared).**

- Commit de la evidencia: **`ba027e9`** (`p6-dock/{desk-p6-1.ppm,dock-ventanas.ppm,
  dock-frame-verdict.txt,png.txt,in-guest/*}`), mensaje: corrida 20:25Z, `DOCK_DOTS=48`,
  `windows_tracked t=1796675140 <= cutoff 1796675144`, `T1_DOCK=CAPTURADO`.
  Precedido por `2292f1e` (gate acota la marca al `--before` del frame, exit 2 si el
  fichero de marcas no existe) y `c0b12c2` (recaptura + `tools/lab/*` versionados).
- Traza cruda en el árbol: `in-guest/serial-c.log` → `P6MARK tracker_pre t=1796675051`,
  `windows_opened t=1796675074`, `windows_tracked t=1796675140`, `activated t=1796675144`;
  `in-guest/serial-marks.txt` y `serial-marks-final.txt` idénticas (snapshot congelado).
  Ancla de reloj del propio serial: `rtc_cmos ... setting system clock to
  2026-12-07T20:21:48 UTC (1796674908)` (`serial-c.log:392`).
- Gate: `tools/lab/t1-dock-gate.sh` → `GATE_RC=0`,
  `in-guest/t1-dock-verdict.txt` con `MARK_EPOCH=1796675140`, `CUTOFF=1796675144`,
  `MARKS_POSTERIORES_IGNORADAS=0`, `WINDOWS_TRACKED_MARK=1`.
- **Nota de honestidad:** la ventana 20:21:48Z (RTC del guest) → ~20:26Z es la de la
  evidencia versionada; los docs de STATUS/MISSION/README citaban 19:39:02Z → 19:43:29Z,
  que es la corrida anterior. Corregido en este commit.
- Suite (`python -m unittest discover tests`) **no se re-corrió** en esta recaptura; el
  último conteo registrado es `Ran 294 tests in 76.609s / OK (skipped=10)`.
Las corridas previas quedan archivadas: `prev-run-2026-12-07T1921Z/` (18:49Z +
re-evaluación), `prev-run-2026-12-07T1932Z-orden/` (serie adelantada a la marca,
AUSENTE por orden) y `prev-run-2026-12-07T1938Z-layout/` (CAPTURADO con el snapshot
en `in-guest/in-guest/`). `DESKTOP-MVP-STATUS.md` §2 y §6, y `ORION-AUTONOMOUS-MISSION.md`
T1/B1, actualizados a CAPTURADO.

**Próximos pasos.** T2 (causa raíz del `session=DOWN`) y T3 (regenerar el STATUS
contra la suite vigente).

---

## 2026-12-07 · T1-fix · Gate del veredicto del Dock endurecido + medidores versionados

**Tarea.** Cerrar los hallazgos de la auditoría del pipeline de T1: reproducibilidad
(`.jarvis/` está en `.gitignore` pero `desktop-prove.sh` llamaba medidores de ahí),
dependencia faltante degradada a `0` silencioso, y el criterio `CAPTURADO` que no
usaba la marca `windows_tracked` que ya calculaba.

**Cambios.**

- `tools/lab/desktop-verdict.py` (nuevo, movido desde `.jarvis/scripts/`),
  `tools/lab/t1-dock-gate.sh` (nuevo: única fuente del criterio T1, exit 2 si falta
  dependencia), `tools/lab/desktop-prove.sh` (nuevo: el pipeline ahora versionado,
  `REPO` derivado de `BASH_SOURCE`, llamadas a `$REPO/tools/lab/...`).
  `.jarvis/scripts/desktop-prove.sh` queda como shim de 3 líneas.
- `DOCKP=${DOCKP:-0}` eliminado: si `desktop-verdict.py` no imprime `DOCK peak` o
  falla (rc>1), el pipeline corta con `exit 3` diciendo qué path falló. Igual en la
  serie P5 con `MID`.
- `CAPTURADO` ahora exige `DOCK_ACTIVITY=SI` **y** `DOCK_DOTS>0` **y**
  `P6MARK windows_tracked`; la serie no corta hasta ver la marca.
- `tools/lab/qmp-dock-shot.py`: `abs` de `usb-tablet` espera eje normalizado
  `0..0x7FFF`, no píxeles (1240 se interpretaba como ~48px → Dock a la izquierda).
  Nuevo `axis_value(px, extent)` + `--selftest`.

**Veredicto re-evaluado sin QEMU** (`.jarvis/scripts/t1-reeval.sh` →

`docs/evidence/desktop-mvp/p6-dock/t1-reeval-20261207T191429Z.txt`):

```
WINDOWS_TRACKED_MARK=0
T1_DOCK=AUSENTE
```

Contra las marcas crudas de la corrida (`in-guest/serial-marks.txt`, que se corta en
`windows_opened`; el `serial-c.log` versionado también). Con la transcripción
`guest-probe.txt` el gate da `CAPTURADO`, pero esa marca no tiene archivo crudo que la
respalde. **`DESKTOP=PASS_DOCK` de la corrida del 18:49Z queda sin validez para cerrar
T1**; la medición del frame (dock revelado, dos puntos, dos apps) sigue en pie.
`DESKTOP-MVP-STATUS.md` §2 y §6 re-clasificados en consecuencia.

**Próximos pasos.** Recaptura in-guest de T1 con el pipeline corregido (la marca y el
frame quedan en el mismo artefacto) → volver a `CAPTURADO` sólo si el gate duro lo dice.

---

## 2026-12-07 · FASE 1 · Auditoría real del repositorio y backlog maestro

**Tarea.** Inspeccionar el estado real del repo, clasificar cada componente con evidencia,
detectar el punto donde `docs/roadmap/DESKTOP-MVP-STATUS.md` quedó obsoleto y escribir el backlog
priorizado. Sin implementar funcionalidad nueva.

**Base auditada.** HEAD `969c325`, rama `main`, árbol limpio. 31 entradas en la raíz; módulos de
trabajo: `desktop/` (shell QML/C++, sesión, compositor, lock, aplicaciones, temas), `installer/`,
`packaging/`, `platform/`, `services/`, `server/`, `ai/`, `tools/` y `tests/` (unidad Python +
funcionales C++).

**Resultado.**

- 42 ítems clasificados: **17 IMPLEMENTADO Y VERIFICADO**, **11 IMPLEMENTADO PARCIALMENTE**,
  **1 IMPLEMENTADO SIN PRUEBA REAL** (Controles rápidos), **10 PENDIENTE**, **1 BLOQUEADO POR
  DEPENDENCIA**, **2 BLOQUEADO POR LIMITACIÓN DEL LABORATORIO**, 0 por hardware.
- 13 de los 15 componentes del Desktop MVP quedaron verificados o verificados con deuda menor; el
  Dock (2) y la gestión de ventanas (6) son parciales **por falta de captura in-guest**, no por falta
  de código.
- **Stale detectado en `DESKTOP-MVP-STATUS.md`** (fecha 2026-12-02): daba §6 "Gestión de ventanas"
  como BLOQUEADO con el scripting de KWin "no implementado", cuando el commit `5ca9b44` ya entregó el
  proveedor (`kwin/orion-windows`), el backend (`src/kwinwindows.*`), el modelo
  (`src/windowtracker.*`) y tres tests C++ en verde. También estaban desactualizadas §2 (dock, que ya
  consume `WindowTracker`), §8 (toast y acciones) y §4 (búsqueda difusa, acentos y acciones del
  sistema). Se corrigieron sólo esas clasificaciones, con nota del porqué y el commit que las cambió.
- **Hallazgo de honestidad de evidencia**: `docs/evidence/desktop-mvp/p6-dock/{frame-verify.ppm,
  serial-windows.log,guest-probe.txt}` son de una corrida sin runtime QML (`P4=SKIP`), tal como aclara
  el propio README del directorio. Queda marcado como riesgo de falso positivo.
- **Huella de comandos fallidos en el repo**: existe el archivo rastreado `$LOG` (nombre corrupto,
  27 B) en la raíz, además de `$M` y `tools/graphical/C?` sin rastrear. No se tocaron en esta tarea
  (no son documentación); se anotan para limpieza en P0.

**Verificaciones ejecutadas en esta sesión.**

- `dir /b` de todos los módulos y `git log` de los últimos 40 commits → estructura y cronología.
- `git log --oneline - desktop/shell/orion-shell/src/kwinwindows.cpp src/windowtracker.cpp` → `5ca9b44`.
- `findstr` sobre `docs/**/*.md` por `kwinwindows|windowtracker` → `docs/desktop/kwin-window-tracking.md`
  y `docs/evidence/desktop-mvp/p6-dock/README.md`.
- `python -m unittest discover tests` → **`Ran 294 tests in 76.609s` / `OK (skipped=10)`** (exit=0).
  El `DESKTOP-MVP-STATUS.md` sigue declarando `Ran 216 tests`: stale confirmado, +78 tests desde
  el 2026-12-02.

**Archivos creados.**

- `docs/roadmap/ORION-AUTONOMOUS-MISSION.md` (estado, clasificación de 42 ítems, fases §4–§13,
  backlog T1–T15 con dependencias, bloqueos, riesgos, próxima tarea).
- `docs/roadmap/ORION-AUTONOMOUS-LOG.md` (esta entrada).

**Archivos modificados en `DESKTOP-MVP-STATUS.md`.** Ninguno: las correcciones se documentan en el
capítulo §2 de `ORION-AUTONOMOUS-MISSION.md` como tabla de diff, para no reescribir el informe
histórico sin una corrida de verificación que respalde los números nuevos.

**Próximos pasos.**

1. **T1 — captura in-guest del Dock con una ventana real** (`mvp-run-one.sh` + `orion-p5-visual.service`):
   sin dependencias, cierra la deuda de evidencia de §2 y §6, y si falla entrega el diagnóstico de T2.
2. **T2 — causa raíz de `session=DOWN`** (el guest cae a `fbcon` ~1 min después de arrancar la sesión).
3. **T3 — regenerar `DESKTOP-MVP-STATUS.md`** con el conteo real de la suite vigente.
4. Limpieza de los archivos basura de la raíz (`$LOG` rastreado, `$M`, `tools/graphical/C?`).

## T1-RECAPTURA 2026-12-07T20:01Z — Dock probado con las dos evidencias a la vez

El gate duro (`tools/lab/t1-dock-gate.sh`) marcaba `T1_DOCK=AUSENTE` en corridas cuyo
serial real SÍ tenía la marca. Causa probada, no supuesta:

1. **Dependencias del pipeline fuera de git.** La sonda in-guest (`guest-p6-dock.sh`),
   su inyector (`img-inject-p6-dock.sh`) y el harness de recaptura vivían solo en
   `.jarvis/scripts/` (no versionado). Ahora están en `tools/lab/` con rutas derivadas
   del repo; `img-inject-p6-dock.sh` instala la sonda desde `tools/lab/guest-p6-dock.sh`.
2. **El gate leía un snapshot parcial.** Se le pasaba solo `in-guest/serial-marks.txt`
   (marcas congeladas al vuelo); si el congelado quedaba antes de `windows_tracked`, el
   veredicto era AUSENTE aunque `in-guest/serial-c.log` de la MISMA corrida tuviera la
   marca. Ahora `t1-dock-gate.sh` acepta N ficheros de marcas (snapshot + serial crudo)
   e informa `WINDOWS_TRACKED_SOURCE`. El criterio **no se relajó**: sigue exigiendo
   `DOCK_ACTIVITY=SI` + `DOCK_DOTS>0` + `windows_tracked` en el serial de esa corrida.

Corrida nueva (`prev-run-2026-12-07T1957Z` archiva la anterior), log
`/var/tmp/orion-lab/logs/t1-recapture-2026-12-07T1957Z.log`:

    P6MARK windows_opened  t=1796673644
    P6MARK windows_tracked t=1796673710
    P6MARK activated       t=1796673713
    DOCK_PEAK=2.82% DOCK_ACTIVITY=SI DOCK_DOTS=48 WINDOWS_TRACKED_MARK=1
    T1_DOCK=CAPTURADO

`docs/evidence/desktop-mvp/p6-dock/dock-ventanas.png` (14:01Z) muestra kate + konsole
en el Dock con sus puntos de actividad. Gate standalone sobre esa pareja:
`T1_DOCK=CAPTURADO`, exit 0.

## T3 2026-12-07 — `DESKTOP-MVP-STATUS.md` regenerado contra la suite vigente

Tarea P0/T3 del backlog. No se tocó código funcional: sólo documentación.

**Conteos reales de esta corrida** (host Windows + WSL, mismo día):

    python -m unittest discover tests
      Ran 294 tests in 85.912s · OK (skipped=10) · exit 0
    python .jarvis/scripts/verify-fast.py
      MODULOS=7 · Test Files 7 passed · Tests 119 passed · UNITTEST_EXIT=0
    wsl bash tools/testing/orion-desktop-cpp-tests.sh
      392 checks PASS · 0 fallos · RESULTADO=PASS · exit 0

Desglose C++ medido (`test-applauncher` 76, `test-virtualdesktops` 72,
`test-virtualdesktops-dbus` 28, `test-windowtracker` 37, `test-kwinwindows-dbus` 42,
`test-kwin-script-provider` 38, `test-notifications` 99). Conteo por binario reproducible con
`.jarvis/scripts/t3-cpp-counts.sh <log>`.

**Qué cambió de clasificación y por qué evidencia:**

1. **§2 Dock: IMPLEMENTADO** (el STATUS se contradecía: la tabla decía `PARCIAL` y la
   sección decía IMPLEMENTADO con T1 capturado). Evidencia: gate duro de T1
   (`DOCK_ACTIVITY=SI`, `DOCK_DOTS=48`, `WINDOWS_TRACKED_MARK=1`) sobre
   `p6-dock/dock-ventanas.png`. Se borró además un párrafo residual que seguía afirmando
   "nada enumera ventanas en Wayland".
2. **§6 Gestión de ventanas: IMPLEMENTADO PARCIALMENTE** (antes `BLOQUEADO`). Mismo
   motivo: el backend `kwin/orion-windows` existe, está probado
   (`test-kwinwindows-dbus`, `test-kwin-script-provider`) y medido in-guest. Lo que falta
   es la taskbar/lista completa, no el protocolo.
3. **§9 Controles rápidos: se mantiene PARCIAL y se explica por qué no sube.** El camino
   activo (volumen/brillo) nunca se ejercitó: la imagen no trae `wpctl`/`pactl`/
   `brightnessctl`. Subirlo sin esa corrida sería exactamente el "OK falso" que el brief
   prohíbe. Queda como T4.
4. **Bloqueo #1 reescrito**: decía "scripting de KWin no implementada" (refutado por
   `5ca9b44` + T1) y se reemplazó por el bloqueo real (taskbar completa). Se agregó el
   `session=DOWN` como bloqueo 4 con causa no diagnosticada (T2).
5. **§8: sin cambio de categoría**, pero la cobertura pasa de 58 a 99 checks y se corrigió
   una línea corrupta ("cada entrada viaja con su `actions`, su `id` y su su `id` y su
   resumen").
6. **§4: sin cambio de categoría**; se reemplazó "+15 checks" (delta del commit) por el
   recuento real del binario (76 checks, 14 de acciones, 17 de acentos, 13 de difuso) y se
   confirmó `test_orion_menu.py` = 25 definiciones `def test_`.

**Método.** El doc ahora declara en el encabezado la fecha de revisión (2026-12-07), el
comando de cada conteo y una nota de que las afirmaciones in-guest siguen siendo las de la
corrida T1 (no se volvió a correr QEMU en este turno) y que las de build/smoke son la
última corrida registrada, marcada como tal.

**Artefactos.** Ninguno nuevo versionado: los logs de las corridas quedaron en
`.jarvis/logs/` (no versionado) y el único archivo generado en `tools/`-like es el script de
recuento `.jarvis/scripts/t3-cpp-counts.sh`, también fuera de git por diseño. Árbol
rastreado: sólo los tres `.md`.

**Revisión posterior de la propia entrega (mismo día).** Al releer `§3.1` se encontró que el
recuento del inventario no cerraba: decía 42 ítems con `17/11/1/10/1/2/0`, pero las tablas
`§3.2` + `§3.3` enumeran 21 + 15 = **36**, y el Dock ya no es `PARCIAL`. Recalculado a mano
contra los estados de las tablas y publicado como `18 / 10 / 1 / 7 / 0` con la lista de qué
ítem cae en cada fila. Es el mismo tipo de defecto que motivó T3 (números de memoria en vez
de derivados), así que se corrige en el mismo tema.

**Próximos pasos.** T2 (causa raíz del `session=DOWN`) y T4 (binarios de audio/brillo en la
imagen + control de volumen ejercitado en el guest).

---

## 2026-12-07 — T4: audio real en el guest; brillo bloqueado por el laboratorio

**Resultado.** El control rápido mueve el volumen **real** dentro de la imagen.
Corrida in-guest 2026-12-07T22:46Z (`docs/evidence/desktop-mvp/t4-audio-brightness/
guest-t4.txt`, 363 líneas, sella `T4=DONE` a los 150 s):

```
wpctl inspect @DEFAULT_AUDIO_SINK@  rc=0   id 48, alsa.card_name = "HDA Intel"
VOLUME_BEFORE=[Volume: 0.40]  AFTER_42=[Volume: 0.42]  AFTER_73=[Volume: 0.73]
VOLUME_RESTORED_42=[Volume: 0.42]   VOLUME_RESTORE_OK=SI
MUTE_RAW_ON=[Volume: 0.42 [MUTED]]  MUTE_TOGGLED=SI
AUDIO_FALLBACK_STACK=no             T4_VERDICT=AUDIO_OK
```

**Causas raíz medidas y corregidas** (ninguna era "falta el binario"):

1. **`libspa-0.2-modules` ausente** → no existía `spa-0.2/alsa/libspa-alsa.so`,
   WirePlumber no veía la tarjeta y `wpctl get-volume @DEFAULT_AUDIO_SINK@` salía
   `rc=2` "no default sink". Se declara explícito en
   `platform/system-base/config/packages-graphical.txt` (el manifiesto se instala
   con `--no-install-recommends`, así que las recomendaciones no alcanzan).
2. **Grupo `audio` sin miembros** (`audio:x:29:`) → sin acceso a `/dev/snd/*`.
   Resuelto por el alta de usuario del build; la sonda lo verifica
   (`grupo_audio_miembros=[orion]`).
3. **`/run/user/1000` inexistente** — el bloqueo real de la primera corrida:
   PipeWire fallaba con `Failed to connect to session bus: … /run/user/1000/bus` y
   `pactl` con `Failed to create secure directory (/run/user/1000/pulse)`. Se
   habilita `loginctl enable-linger orion` (`var/lib/systemd/linger/orion`) y las
   unidades de usuario (`pipewire.socket`, `pipewire-pulse.socket`,
   `wireplumber.service`) en `etc/systemd/user/default.target.wants`
   (`tools/build/build-base-image.sh`, paso *audio de sesion*). En el arranque
   aparece `Started user@1000.service - User Manager for UID 1000` y la sonda ve
   el socket **a los 6 s**.
4. **`orion-session` duplicaba la pila** — ahora detecta
   `systemctl --user is-active pipewire.socket` y sólo arranca pipewire/wireplumber/
   pipewire-pulse como fallback (`audio de sesion: pila gestionada por el user
   manager`); en esta corrida `FALLBACK=no`.

**Brillo: bloqueo de laboratorio, no del control.** `brightnessctl 0.5.1-3.1build1`
está en la imagen y se instala la regla udev
`platform/system-base/config/90-orion-backlight.rules` (nodo de backlight al grupo
`video`, 0664, sin setuid). Pero QEMU no expone backlight:
`sysfs_backlight=[]`, `brightnessctl list` sólo muestra `input1::numlock` (clase
leds), `BRIGHTNESS_BACKLIGHT_DEVICES=0`, `/proc/acpi/video: ausente`. Sin nodo no
hay lectura ni escritura que medir: pasa a T7 (`orion-hardware`).

**Cadena de laboratorio (repetible).** `tools/testing/t4-chain3.sh` (copia
versionada de la usada en la corrida): verifica
prerequisitos del rootfs → empaqueta la imagen con log fresco y exige
`BUILD_DONE_OK` + `mtime` nuevo → verifica el contenido **dentro** de la imagen con
`debugfs`/`blkid` (linger, unidades, `wpctl`, plugin ALSA, regla udev) →
`boot-prepare` → `t4-probe-verify.sh` (QEMU con `intel-hda` + `audiodev none`,
virtio-gpu 1280x800) → extrae `/var/log/orion-t4.txt` por `debugfs`.
Trampa encontrada: la corrida anterior arrancó sin sesión porque
`boot-prepare` copió una imagen vieja y el serial mostraba el panic de systemd
(`LABEL=ORIONROOT does not exist`); por eso la cadena ahora mide `BOOT_DEST_SHA`
contra la imagen recién construida. `BOOT_RESULT=FAIL` del guard es esperado: el
script compara contra el sha prístino registrado (30/11), no contra el build nuevo.

**Docs.** `DESKTOP-MVP-STATUS.md` §9 pasa a IMPLEMENTADO (audio) con el límite de
brillo explícito y se reescribe el bloqueo nº2; `ORION-AUTONOMOUS-MISSION.md` marca
T4 como HECHO (audio), actualiza B2 y deja T2 como próxima tarea.


## T7 — servicio `orion-hardware` (2026-12-08)

**Decisión.** El hardware deja de leerse desde la UI. `SystemStatus` abría
`/sys/class/power_supply` y `/sys/class/backlight` en el proceso del shell: cualquier
cambio de permisos, de caché o de política quedaba repartido entre QML, C++ y la regla
udev. Ahora hay un proceso dueño (`services/hardware/orion-hardware/`) que publica
`org.orion.Hardware1` en el bus de **sistema**; el shell lo consulta y sólo cae a sysfs
si no responde (`hardwareSource="sysfs"`).

**Contrato.** Propiedades `BatteryAvailable/Percentage/State/Reason`,
`BrightnessAvailable/Percent/Reason`, `BacklightDevice`, `Sensors`, `LastError`;
métodos `Refresh`, `SetBrightness` (error tipado `InvalidValue` / `Unavailable` /
`PermissionDenied`), `SensorNames`, `Summary`. Nada de relleno: sin dispositivo,
`Available=false` + motivo literal.

**Permisos.** `orion-hardware.service` corre como `orion:video` con
`ProtectSystem=strict` y `ReadWritePaths=/sys/class/backlight` (la regla udev de T4 ya
deja el nodo en el grupo). La política `org.orion.Hardware1.conf` abre lectura a todo
usuario local y limita `SetBrightness` al grupo `video` y a root — ojo: con un
`policy context="default"` explícito, root pierde los miembros no listados y hay que
habilitarlo a mano (fue el primer `Access denied` de la corrida).

**Tests.** `tests/cpp/test_hardware_service.cpp` (39 checks) contra un sysfs falso en
`QTemporaryDir` + bus privado: batería presente/ausente (`type=Mains` no cuenta),
brillo disponible/ausente, rangos rechazados sin tocar el nodo, escritura 40 % → `400`
con `max=1000`, sensores `miliC → C`, y `Properties.Get` por D-Bus (la respuesta llega
envuelta en `QDBusVariant`: desenvolverla fue el bug que hacía fallar las 3
comprobaciones de bus). `RESULTADO=PASS`, `CHECKS=39 FALLOS=0`.

**In-guest.** `tools/testing/t7-verify.sh` compila en el host, stagea binario + unidad
+ política en la imagen, arranca QEMU a `multi-user.target` y extrae
`/var/log/orion-t7.txt`. Resultado: `SYSTEMCTL_IS_ACTIVE=active`,
`org.orion.Hardware1 534 orion-hardware orion :1.3 orion-hardware.service`,
`PROP BrightnessAvailable -> b false`,
`PROP BrightnessReason -> s "sin /sys/class/backlight (QEMU no expone backlight)"`,
`SET_OUT_OF_RANGE=Call failed: porcentaje fuera de rango: 250 (se acepta 0..100)`,
`T7_VERDICT=SERVICE_OK`. El brillo sigue sin poder medirse en QEMU: T7 cierra el
*contrato* y el *lugar único* para medirlo, no el límite del laboratorio.

**Docs.** `docs/desktop/orion-hardware-service.md` (contrato + permisos + consumo),
`docs/evidence/desktop-mvp/t7-hardware/` (informe literal + serial), §9 de
`DESKTOP-MVP-STATUS.md` y fila T7 de la misión.

**Cierre de verificación (2026-12-08, repo).** Tres huecos que quedaban abiertos se
cerraron sobre el repo, sin hardware nuevo:

1. `services/hardware/README.md` decía *"vacío — placeholder"* con el servicio ya
   implementado. Ahora describe interfaz, build, `--sysfs-root`/`--print` e instalación.
2. `docs/desktop/orion-hardware-service.md` mandaba a `tools/build/build-hardware-service.sh`,
   **que no existía**. Creado: compila servicio + `test-hardware-service` y corre los checks
   (`CHECKS=39 FALLOS=0`, `RESULTADO=PASS`), más una lectura real con `--print` del binario
   recién compilado. `HardwareServiceInstallTest` falla si el script desaparece, así que la
   verificación documentada es reproducible.
3. La inclusión en la imagen (binario, unidad, política D-Bus, wants de `multi-user.target`)
   sólo estaba *en* `build-base-image.sh`; ningún test la sostenía. `HardwareServiceInstallTest`
   en `tests/unit/test_desktop_mvp.py` la fija y verifica que el servicio no corre como root y
   que sin cmake/Qt6 la imagen sigue instalando unidad+política con fallback sysfs.

Donde el laboratorio no llega, el documento lo dice explícito (§ *Límites de la
verificación*): la **escritura** de brillo está verificada sobre un `/sys/class/backlight`
falso (`QTemporaryDir`, mismo binario y misma ruta de escritura, valor leído del nodo tras
escribir), no sobre un panel físico; en QEMU el servicio responde `BrightnessAvailable=false`
+ `BrightnessReason`.

Verificación corrida: `python -m pytest` → suite completa en verde, **0 failed** (511 passed,
17 skipped según el JUnit de la corrida); `python -m pytest tests/unit/test_desktop_mvp.py` →
29 tests OK; `bash tools/build/build-hardware-service.sh` → `RESULTADO=PASS` (39 checks), probado
tanto por `/tmp/orion-src` como desde la ruta real del repo con espacio (`/mnt/c/ORION OS`).

## Panel de Configuración: alto real y señal de contenido fuera de vista

**Síntoma (evidencia in-guest 1920x1080, `07-configuracion-orion-overlay.png`).** Con la sección
*Escritorio* completa (los dos deslizadores del dock), la parte baja del panel quedaba fuera del
marco sin ninguna señal de scroll: se veía *Servicios del sistema* y nada indicaba que hubiera
más abajo. El panel se recortaba contra `Theme.sidePanelMaxHeight`, que era
`outputHeight * 0.72`.

**Causa.** Un 72 % fijo del alto de salida no tiene relación con el espacio que el panel realmente
tiene: en 1080p sobran ~260 px entre barra superior y dock que el número arbitrario desperdiciaba.

**Cambio.**

1. `desktop/shell/orion-shell/Theme.qml`: `sidePanelMaxHeight` pasa a
   `max(scale(240), outputHeight - topBarHeight - dockHeight - spacingL * 4)`, es decir el hueco
   real menos holgura, con piso para pantallas chicas (1024x768 sigue entrando).
2. `desktop/shell/orion-shell/SettingsPanel.qml`: indicador de scroll en QtQuick puro (sin
   `QtQuick.Controls`, que el panel no importa) que sólo aparece si
   `flick.contentHeight > viewport`. El deslizador es la única forma de advertir contenido oculto
   sin agregar una dependencia de estilo.

**Verificación.** `tests/unit/test_settings_service.py` fija las cuatro condiciones que hacían
falta (`id: scrollHint`, `visible: flick.contentHeight > viewport`,
`contentHeight: column.implicitHeight`, `clip: true`) y que el panel no gane `ScrollBar`.
Suite completa: **607 passed, 17 skipped** (289 subtests). Evidencia versionada refrescada con
la corrida in-guest 1920x1080 (los 10 PNG de `docs/evidence/desktop-mvp/menu-orion/`
correspondientes a la sesión, incluido `08-dock-ventana-real-*` con ventana real abierta).

