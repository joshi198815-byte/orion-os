# PLAN MAESTRO v2 — 2026-12-13

Reemplaza a `PLAN-MAESTRO-2026-12-11.md` como procedimiento vigente.

## 1. Por qué se rehace (revisión pedida antes de ejecutar)

La revisión del plan v1 contra el estado medido del repo encontró **tres defectos
que lo invalidan como procedimiento**, no como lista de tareas:

| # | Defecto del v1 | Evidencia |
|---|---|---|
| 1 | El **gate de cierre usa el runner equivocado**: exige `python -m unittest discover tests`, pero el repo declara `testpaths = tests` en `pytest.ini` y su verificador (`tools/testing/validate_repo.py`, invocado por `run-checks.sh` y el CI) corre **pytest**. Cumplir el gate del v1 no es lo mismo que cumplir el del repo. | `pytest.ini:8`, `tools/testing/run-checks.sh`, `tools/testing/validate_repo.py` |
| 2 | El **baseline está caducado**: el v1 declara `Ran 616 tests`; la suite real hoy es `863 passed, 17 skipped, 340 subtests`. Cualquier "cerrado" comparado contra 616 es una comparación contra un número que ya no existe. | `python -m pytest -q` → 863 passed |
| 3 | **No tiene la tarea que bloquea todo lo visual.** El plan ordena FASE 2 (paridad visual) sin una tarea previa que resuelva que el escritorio no se pinta en el guest. Ejecutarlo tal cual mide desvíos de color sobre un frame negro. | `win=... expuesta=0 geo=1280x800 pantalla=Virtual-1 titulo=ORION Desktop` con `wallpaper ... status=1 size=1920x1080` |

Además, el v1 se escribió cuando cada verificación costaba ~13 min (rebuild de
imagen de 3.5 GB). Hoy existen tres aisladores que cambian el orden de trabajo:
medir primero en segundos y llevar al guest solo lo que ya se probó.

## 2. Lo que se conserva del v1 (sigue siendo correcto)

- **Protocolo por tarea**: síntoma → evidencia → causa raíz → corrección mínima →
  prueba que impide repetir. Una tarea no se cierra sin su verificación corrida.
- **Evidencia nunca pisa evidencia válida**: publicar al final, después del
  veredicto (lección de `settings-evidence.sh`).
- **Un commit por tarea**, mensaje con el número medido.
- **El release se deja listo para revisión humana**, no se publica solo.

## 3. Regla nueva: el ciclo es de segundos, el guest es el último paso

| Nivel | Herramienta | Coste | Qué responde |
|---|---|---|---|
| 1 | `python -m pytest tests/unit -q --timeout=280` | ~1 min | ¿rompí un contrato? |
| 2 | `xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml` | ~1 s | ¿el QML carga y pinta? |
| 3 | `python tools/lab/measure-frame.py <png>` | ~1 s | ¿el frame es negro? (sin Pillow) |
| 4 | `bash tools/lab/check-composicion-sway.sh` | ~15 s | ¿el shell compone en un compositor wlroots real? |
| 5 | `bash tools/lab/apply-kwinrc-and-shot.sh` | ~3 min | ¿cambia algo en KWin? (parchea la copia, no el release) |
| 6 | `bash tools/lab/rebuild-desktop-chain.sh` | ~13 min | cierre de hito: capa gráfica → imagen → captura |

**Regla**: ninguna hipótesis sube al nivel 5 o 6 sin haber pasado por el 2–4. Cada
intento en el guest cuesta 13 minutos y sólo se justifica para confirmar algo que
los niveles bajos ya no pueden responder.

## 4. Gate de cierre (corregido)

Los tres comandos que **sí** son el gate del repo, corridos en la misma sesión:

```bash
python -m pytest -q --timeout=280                    # suite completa
wsl -e bash tools/testing/orion-desktop-cpp-tests.sh # shell C++
python tools/testing/validate_repo.py                # validador del repo (8 categorías)
```

Criterio: `0 failed`; `RESULTADO=PASS` con `FALLOS=0`; `RESUMEN 8/8 categorias PASS`.
El `unittest discover` del v1 queda retirado como gate.

**Baseline medido el 2026-12-13** (contra esto se compara un cierre, no contra el
número del v1):

| Gate | Salida de referencia |
|---|---|
| `pytest -q` | `863 passed, 17 skipped, 340 subtests` |
| `orion-desktop-cpp-tests.sh` | `RESULTADO=PASS`, `FALLOS=0`, `TEST_EXIT_SETTINGS_SERVICE=0` |
| `validate_repo.py` | `RESUMEN 8/8 categorias PASS` |

## 5. Fases, reordenadas por dependencia real

### FASE 0 — Desbloqueo visual (bloquea FASE 2) — **CERRADA el 2026-12-13**

**Resultado medido** (`docs/evidence/desktop-mvp/escritorio/in-guest/escritorio.png`,
17:42Z): el escritorio se ve completo —wallpaper espacial con estrellas, barra
superior con hora, dock con 4 chips y notificación de sesión.

```
FRAME=1280x800 lum=0.0602 color=12.8 bordes=0.0172
CENTRAL lum=0.0634 color=15.0 pixeles=368640
UI=SI  FONDO=SI  COMPUESTO=SI        (frame de 244666 B)
```

Cadena de hallazgos que lo destrabaron, cada uno con su medición:

| Paso | Hallazgo | Evidencia |
|---|---|---|
| 1 | La VT **era** la correcta (`tty1`); no era un problema de conmutación | `VT_PROBE active=tty1 wayland=si kwin=tty1 shell=tty1` |
| 2 | `grim` no aplica a KWin (habla `wlr-screencopy`, de wlroots) | 19 intentos fallidos; `CAPTURA-IN-GUEST.md` |
| 3 | El medidor daba falso positivo: la barra salvaba el promedio del frame | banda central + veredicto `UI`/`FONDO` separado |
| 4 | **Causa raíz**: el `Image` pasa por `status=2 size=0x0` (Loading) y KWin compone ese buffer vacío; al llegar a `Ready` no se pedía otro frame | `wallpaper ... status=2 size=0x0` → `status=1 size=1920x1080` |
| 5 | **Fix**: `desktopWindow.requestUpdate()` + `wallpaperImage.update()` en `onStatusChanged` al quedar `Ready` | `fondo: pedir frame nuevo cuando el Image queda Ready` |

Contrato de regresión: `tests/unit/test_fondo_repintado.py` (7 casos, incluye que
no queden Items inexistentes como el `wallpaperHost` de una edición a medias) y
`tests/unit/test_medidor_fondo.py::EscritorioPublicadoTest` (la evidencia
publicada debe medir `COMPUESTO=SI` y pesar más de 150 KB).

**FASE 2 desbloqueada**: ya se puede medir paridad visual sobre algo que se pinta.

**Estado medido al 2026-12-13:** el compositor **sí expone** el escritorio; el
problema es el capturador. En `shell-stderr.log` del guest la misma ventana pasa
de `expuesta=0` a `expuesta=1` (líneas 28 y 76). Y `grim` quedó **descartado con
causa**: habla `wlr-screencopy`, que es de wlroots y KWin no implementa
(`docs/development/CAPTURA-IN-GUEST.md`). Por eso T0.1 cambia de objetivo.

| ID | Tarea | Verificación |
|---|---|---|
| T0.1 | ~~Confirmar la VT gráfica~~ **HECHO**: la sonda reportó `VT_PROBE active=tty1 wayland=si kwin=tty1 shell=tty1`. La VT era la correcta y el frame seguía sin fondo | `docs/evidence/desktop-mvp/escritorio/in-guest/vt-probe.txt` |
| T0.2 | ~~`grim`~~ **DESCARTADO**: habla `wlr-screencopy`, de wlroots; KWin no lo implementa (19 intentos fallidos) | `docs/development/CAPTURA-IN-GUEST.md` |
| T0.3 | **Medir con banda central para no confundir UI con fondo** | **HECHO**: `measure-frame.py` da `UI`/`FONDO` por separado. sway `FONDO=SI` (central color 15.0), guest `FONDO=NO` (7.0) |
| T0.4 | **Pedir frame nuevo cuando el `Image` queda Ready** (la imagen pasa por `status=2 size=0x0` y el compositor compone ese buffer vacío) | **HECHO**: `desktopWindow.requestUpdate()` + `wallpaperImage.update()` en `onStatusChanged` |
| T0.5 | Confirmar en el guest con la imagen reconstruida | **HECHO**: frame de 244666 B, `TASKBAR_CHIPS=4`, `CENTRAL color=15.0`, `FONDO=SI` |
| T0.6 | Re-baseline | **HECHO**: suite en verde (ver §2) y frame publicado con `COMPUESTO=SI` |

**FASE 0 CERRADA el 2026-12-13 17:42Z.** Evidencia:
`docs/evidence/desktop-mvp/escritorio/in-guest/escritorio.png` — wallpaper espacial,
marca "ORION OS · GUIDED BY INTELLIGENCE", barra superior con hora, dock con iconos.

```
FRAME=1280x800 lum=0.0602 color=12.8 bordes=0.0172
CENTRAL lum=0.0634 color=15.0 pixeles=368640
UI=SI  FONDO=SI  COMPUESTO=SI
```

**FASE 2 queda desbloqueada.** El gate de FASE 0 lo verifica
`tests/unit/test_medidor_fondo.py::EscritorioPublicadoTest`: si la evidencia
publicada deja de estar compuesta, el test falla.

### FASE 1 — Cierre funcional (estado real, no heredado)

Todo lo de esta fase tiene evidencia medida y no se re-abre sin una medición en
contra.

| ID | Tarea | Estado |
|---|---|---|
| T1.1 | Taskbar con tracker real (2 ventanas) | **cerrado**: `available=true total=6`, chips 3 → 6 |
| T1.2 | Audio/brillo reales | **cerrado**: `T4_VERDICT=AUDIO_OK`; brillo declarado sin HW en VM |
| T1.3 | Inter empaquetada | **cerrado** hasta el límite del host: `fc-list` → 36 caras, regla resuelve a Inter |
| T1.4 | Escalado a 1024x768 y 1920x1080 | **cerrado**: `ESCALADO=1.640`, `RESULTADO=OK` |
| T1.5 | Selector de escritorios abierto in-guest | **cerrado**: par de frames, shas distintos |
| T1.6 | Persistencia del Dock | **cerrado**: C++ con segunda instancia, `FALLOS=0` |

### FASE 2 — Paridad visual (DESBLOQUEADA el 2026-12-13)

El frame in-guest ya muestra el wallpaper, así que medir desvíos de color tiene
sentido. Base de comparación: `docs/evidence/desktop-mvp/escritorio/in-guest/escritorio.png`
(`CENTRAL lum=0.0634 color=15.0`) contra `referencia-visual/*.png`
(referencias: `colorfulness` 55–70, `bordes` 0.13–0.29).

| ID | Tarea | Verificación |
|---|---|---|
| T2.1 | Diff medido contra las 4 referencias | `tools/graphical/visual-diff.py --resolutions` → tabla `DESVIOS=` |
| T2.2 | Radios/elevación | **cerrado**: ningún `radius:` literal, `test_theme_elevation.py` |
| T2.3 | Variantes de fondo sin deformar | **cerrado**: 4 JPEG 1920x1080, `cover_box` isotrópico |
| T2.4 | Iconos del kit en los `.desktop` | **cerrado**: `test_desktop_entries.py`, 6 resoluciones |
| T2.5 | Widget ORIÓN con backend real | **cerrado**: `test_orion_widget.py` (sin "Asistente no conectado") |

### FASE 3 — Servicios y Configuración

| ID | Tarea | Estado |
|---|---|---|
| T3.1 | Inventario de hardware (8.1) | **cerrado**: CPU/RAM/GPU/discos de `/proc` y `/sys`, `INVENTORY_OK=SI` |
| T3.2 | 14 secciones del maestro | **cerrado**: `ausentes=0`, `ServiceRow(readonly=True)` para las de sólo lectura |
| T3.3 | ~~7.9–7.14 nuevas secciones~~ **corregido**: no existen como tales. Las secciones 9–14 del maestro (Usuarios, Seguridad, Aplicaciones, Actualizaciones, Sistema, Información) **ya están cubiertas** por P18–P22 + P9 | verificado en `referencia-visual/REALARQUITECTURA.MD:684-698` contra `T3.2-MAPA-SECCIONES-MAESTRO.md` |
| T3.4 | Setters reales donde el maestro los exige (§7: "cada sección debe tener una API o servicio real", "los cambios que requieran privilegios deben usar Polkit") | **parcial y declarado**: M9/M10/M11 son de sólo lectura **por decisión** — crear cuentas, cambiar el cortafuegos o instalar paquetes no son acciones del panel hoy, y un botón sin efecto sería peor que su ausencia. M12 y M5 sí tienen setter real (polkit) |

### FASE 4 — Sesión y gráficos

| ID | Tarea | Estado |
|---|---|---|
| T4.1 | Cadena `systemd → orion-session → kwin_wayland` | **cerrado**: `T2_RESULT=UP_STABLE` (19 muestras UP/180 s) |
| T4.2 | Software rendering por defecto; GPU cuando existe | **parcial**: `Backend=Software` probado y **descartado con evidencia** (el frame sigue negro); falta el camino con virgl |

### FASE 5 — Imagen e instalador

| ID | Tarea | Estado |
|---|---|---|
| T5.1 | Build reproducible con hash | **cerrado hasta el límite del host**: manifiesto de 410 archivos `REPRODUCIBLE=True`; falta reconstruir el ISO en Linux root |
| T5.2 | Instalador | **cerrado** el contrato (`--verify-installer` → `INSTALADOR=OK`); falta instalación en VM |
| T5.3 | Actualizaciones y seguridad | **parcial**: M12 con `apt-get -s`; seguridad en sólo lectura |

### FASE 6 — Rendimiento y calidad

| ID | Tarea | Estado |
|---|---|---|
| T6.1 | RAM/CPU en reposo y tiempo de arranque | **medido** en la sonda T6; falta la tabla comparada contra 2.3 |
| T6.2 | Gate completo y lista de limitaciones | **pendiente**: `RELEASE-CANDIDATE-*.md` |

## 6. Deudas declaradas que sobreviven a este plan

1. **virtio-9p**: transporte verificado, `mount` no completa contra un export
   sobre drvfs. Camino: `trans=tcp` con virtfs-proxy-helper, o exportar desde
   ext4. Detalle en `docs/development/VIRTIO-9P-SHARE.md`.
2. **ISO**: no se reconstruye en este host (falta Linux root con `debootstrap`).
3. **Brillo**: sin hardware en QEMU (`0` dispositivos en `/sys/class/backlight`);
   queda declarado, no simulado.
4. **Frame in-guest**: bloqueado por FASE 0.

## 7. Reglas de honestidad (se conservan y se amplían)

1. Un cierre sin comando y su salida no es un cierre.
2. Si una hipótesis se descarta, **se deja escrito con el número** para que nadie
   la repita (ejemplo: `Backend=Software` no arregla el fondo).
3. Un test que se saltea por falta de herramienta **no** cuenta como verde.
4. Toda decisión que cambie un default lleva al lado la medición que la respalda.
5. `docs/roadmap/DESKTOP-MVP-STATUS.md` (2026-12-07) no se hereda como estado.
