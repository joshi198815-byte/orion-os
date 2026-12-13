# ORION OS — Plan maestro de ejecución

> **SUPERADO el 2026-12-13. Usar `PLAN-MAESTRO-2026-12-13.md`.**
> La revisión de ese día encontró tres defectos que lo invalidan como procedimiento:
> el gate de cierre pedía `unittest discover` cuando el repo valida con `pytest`
> (`pytest.ini:8` + `tools/testing/validate_repo.py`); el baseline declarado (616
> tests) ya no existe (la suite da 890); y no incluye la tarea que bloquea todo lo
> visual (la superficie del escritorio sin exponer en el guest). Se conserva como
> registro histórico: las tareas y el protocolo por tarea siguen siendo válidos.

**Fecha:** 2026-12-11
**Fuente rectora:** `real arquitectura/REALARQUITECTURA.MD` (1.0, 1594 líneas)
**Referencias visuales:** 4 PNG en `real arquitectura/` (Escritorio futurista ORION OS espacial,
Escritorio futurista sobre un planeta al amanecer, Identidad cósmica de ORION OS, Interfaz
futurista de ORION OS en el espacio) + `ORION_OS_Brand_Kit_1.0.zip` + `ORION_OS_Desktop_Visual_Final_1.0.zip`
**Estado:** plan propuesto. **No** se ejecuta hasta aprobación (regla 0.3 del documento maestro:
nada se declara terminado sin evidencia de esta sesión).

---

## 0. Regla de oro de este plan

1. **No repetir lo que ya funciona.** Antes de tocar cualquier componente se verifica su estado
   real con una corrida de esta sesión. El inventario de la sección 2 dice qué ya existe.
2. **Nada demo, nada básico.** Un componente cuenta como hecho solo si tiene camino real al
   sistema (sysfs / `/proc` / D-Bus / systemd / PAM / KWin) y evidencia en `docs/evidence/`.
3. **No romper.** Si una prueba que pasaba falla, se corrige la regresión antes de seguir
   (cap. 13.3 del documento maestro). Un commit por tarea verificada, mensaje con `-m`.
4. **No inventar.** Ninguna ruta, comando ni dato de este plan es supuesto: cada uno sale de un
   archivo leído o de una corrida. Lo que falta verificar está marcado `[VERIFICAR]` con el
   comando que lo resuelve, no afirmado como hecho.
5. **No cambiar la arquitectura sin evidencia** (cap. 0.1 y 3.1 del maestro).

---

## 1. Lo que YA existe en el repo (verificado hoy, no heredado)

| Área | Ruta | Contenido |
|---|---|---|
| Shell del escritorio | `desktop/shell/orion-shell/` | QML propio: `Main.qml`, `TopBar.qml`, `Dock.qml`, `Launcher.qml`, `Taskbar.qml`, `DesktopSwitcher.qml`, `NotificationCenter.qml`, `NotificationToast.qml`, `QuickSettings.qml`, `SettingsPanel.qml`, `SessionMenu.qml`, `LockScreen.qml`, primitivas `Orion*.qml` (Surface, Button, Chip, Icon, IconButton, MenuRow, SliderRow, StatusPill, TextField, ActionButton) |
| Tokens visuales | `desktop/shell/orion-shell/Theme.qml` | Paleta Desktop Visual Final 1.0 (`midnight #050A18`, `deepSpace #07142E`, `electricBlue #39A9FF`, `iceCyan #79E5FF`, `orionViolet #8D73FF`), `uiScale` acotado 0.75–1.6, `Theme.scale()`, resolución de assets vía `AssetPaths` |
| Backend C++ del shell | `desktop/shell/orion-shell/src/` | `applauncher`, `assetpaths`, `systemstatus`, `virtualdesktops`, `windowtracker` |
| Integración KWin | `desktop/compositor/kwin/` | `kwinrc`, `kwinrulesrc`, `scripts/orion-shell.js` |
| Bloqueo de pantalla | `desktop/lock/` | `orion-lock.c` + `orion-lock.pam` |
| Brand Kit 1.0 | `desktop/ORION_OS_Brand_Kit/` | `01_Logos` (principal, símbolo, monocromático), `02_Iconos` (Asistente, Browser, Center, OS, Shell), `03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg`, `04_Guia/GUIA_IDENTIDAD_ORION_OS.md` |
| Desktop Visual Final 1.0 | `desktop/ORION_OS_Desktop_Visual_Final/` | `ESPECIFICACION_VISUAL.md`, `ORION_OS_Desktop_Visual.html`, `assets/` |
| Build/lab de imagen | `tools/lab/` (`p7-build.sh`, `collect-*.sh`, `guest-p6-dock.sh`, `refresh-settings-evidence.sh`, `lab-run-gui.sh`, QMP helpers) y `tools/testing/` (boot, sesión, captura, sondas) | cadena completa de build + QEMU + captura + evidencia |
| Pruebas | `tests/unit`, `tests/integration`, `tests/system`, `tests/cpp` | suite Python + 8 binarios C++ |
| Evidencia | `docs/evidence/{desktop-mvp,live,phase4-*,security}/` | capturas in-guest, sondas, verdicts |
| Documentación de estado | `docs/roadmap/DESKTOP-MVP-STATUS.md`, `PHASE4-FINAL-REPORT.md`, `PLAN-PRODUCTO-2026-12-10.md`, `docs/architecture/*` | inventario de 15 componentes, reportes de fase |

**Conclusión del inventario:** los dos ZIP de `real arquitectura/` **ya están extraídos** en
`desktop/ORION_OS_Brand_Kit/` y `desktop/ORION_OS_Desktop_Visual_Final/`. No se re-extraen; se
comparan contra el código para detectar deriva. El shell no es maqueta: es un shell QML+Qt con
backend C++ sobre `kwin_wayland`.

---

## 2. Estado declarado (2026-12-07) y por qué hay que re-medirlo

`docs/roadmap/DESKTOP-MVP-STATUS.md:33-47` declara 15 componentes:

| # | Componente | Estado declarado | Brecha declarada |
|---|---|---|---|
| 1 | Top Bar | IMPLEMENTADO | — |
| 2 | Dock | IMPLEMENTADO | medido in-guest con 2 ventanas |
| 3 | Menú ORION | IMPLEMENTADO | — |
| 4 | Buscador de aplicaciones | IMPLEMENTADO | difuso, acentos, acciones |
| 5 | Lanzamiento de apps | IMPLEMENTADO | — |
| 6 | Gestión de ventanas | **PARCIAL** | "falta taskbar/lista completa" |
| 7 | Escritorios virtuales | IMPLEMENTADO | deuda: frame in-guest del selector abierto |
| 8 | Notificaciones | IMPLEMENTADO | toast + pila de 3 + acciones |
| 9 | Controles rápidos | **PARCIAL** | faltan `wpctl`/`pactl`/`brightnessctl` en el guest |
| 10 | Configuración | IMPLEMENTADO | regla polkit + polkitd en imagen |
| 11 | Bloqueo de pantalla | IMPLEMENTADO | — |
| 12 | Cierre de sesión | IMPLEMENTADO | — |
| 13 | Reinicio/apagado | IMPLEMENTADO | — |
| 14 | Resolución/escalado | IMPLEMENTADO | deuda: Xvfb ≠ framebuffer del guest |
| 15 | Identidad visual | IMPLEMENTADO | deuda: fuente Inter no empaquetada |

Ese documento es del **2026-12-07**; después hubo trabajo (existen `Taskbar.qml`,
`tools/testing/t7-taskbar-sim.sh`, `tools/lab/p7-taskbar-prove.sh`, `PLAN-PRODUCTO-2026-12-10.md`,
higiene de disco de diciembre). Por lo tanto **el estado no se hereda**: la FASE 0 lo vuelve a medir
y solo entonces se decide qué queda abierto. Esta es la parte de "no repetir procesos".

---

## 3. Matriz de brechas: documento maestro → repo

| Spec del maestro | ¿Existe hoy? | Acción |
|---|---|---|
| 5.1 Fondo + 4 variantes (principal, minimalista, oscuro, alternativas) | Solo `03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg` | Producir variantes desde los 4 PNG de referencia, sin deformar |
| 5.2 Barra superior fina con red/BT/audio/batería/hora/notificaciones | `TopBar.qml` | Verificar cada indicador contra backend real; cerrar los que sean mock |
| 5.3 Dock flotante configurable (posición, tamaño, auto-hide, favoritos, espaciado) | `Dock.qml` + `dock-favs` en evidencia | Auditar qué opciones de 5.3 están realmente persistidas |
| 5.4 Launcher con buscador real, atajo configurable, Escape, foco | `Launcher.qml` + `applauncher.cpp` | Verificar atajo configurable y foco |
| 5.5 Widget ORIÓN (asistente flotante configurable) | **Desconocido** | `[VERIFICAR]` con `grep -ri "orion" ai/ docs/roadmap/PLAN-PRODUCTO-2026-12-10.md` |
| 5.6/6 Gestión de ventanas completa (lista/taskbar) | `Taskbar.qml` existe; estado declarado PARCIAL | Cerrar con prueba in-guest, no con archivo |
| 7.1-7.14 Configuración con 14 secciones y API real | `SettingsPanel.qml` + polkit | Auditar sección por sección contra 7.x |
| 8 Servicios de hardware centralizados | `docs/desktop/orion-hardware-service.md` + `systemstatus.cpp` | Verificar que la API documentada es la que consume el shell |
| 9 Integración / 10 Instalador / 11 Actualizaciones / 12 Seguridad | `docs/architecture/{INSTALLER,SECURITY}-ARCHITECTURE.md`, `installer/`, `packaging/` | Fases 5-8, sin rediseñar |
| 15 Gate de calidad | suites existentes | Gate obligatorio por tarea (sección 5) |

Nada de esta matriz se resuelve "de una"; cada fila es una tarea con verificación propia.

### 3.1. Matriz cerrada contra el código (T0.6, 2026-12-11)

Verificado leyendo el árbol de hoy, no el documento del 2026-12-07. Cada fila cita archivo:línea.

| Brecha | Evidencia de código | Estado tras T0.6 |
|---|---|---|
| #6 Gestión de ventanas / taskbar | `desktop/shell/orion-shell/TopBar.qml:74` instancia `Taskbar {}`; `CMakeLists.txt:87` la incluye; `kwin/orion-windows/contents/code/main.js:159,193` consume `skipTaskbar` real de KWin | **Cableada en código.** Lo que falta es la prueba in-guest con 2 ventanas, no el componente |
| #9 Controles rápidos (`wpctl`/`pactl`/`brightnessctl`) | `platform/system-base/config/packages-graphical.txt:132-138` declara `wireplumber` (`wpctl`), `pulseaudio-utils` (`pactl`), `pipewire-pulse`; `platform/system-base/config/90-orion-backlight.rules:2` documenta la ruta de `brightnessctl` | **Dependencias resueltas en el manifiesto.** Falta sonda in-guest que mueva volumen/brillo |
| #15 Fuente Inter | `packages-graphical.txt:158` incluye `fonts-inter`; `platform/system-base/config/fontconfig/60-orion-inter.conf` promueve `Inter` con fallback a Noto Sans y DejaVu Sans | **Resuelto en configuración.** Falta `fc-match` in-guest |
| 5.3 Dock configurable (posición, tamaño, espaciado) | `src/settingsservice.h:33,73` y `src/settingsservice.cpp:373` exponen **solo** `dockAutohide`. No existe `dockPosition`, `dockSize` ni `dockSpacing` | **Brecha nueva confirmada** → T1.6 |
| 5.5 Widget ORIÓN | Los 24 `.qml` de `desktop/shell/orion-shell/` no incluyen ninguno de asistente/widget | **No existe** → T2.5 |
| #14 Escalado en framebuffer real | sin cambio: la cobertura sigue siendo Xvfb | **Abierta** → T1.4 |
| #7 Selector de escritorios abierto in-guest | sin cambio: falta el frame | **Abierta** → T1.5 |

Consecuencia para el orden de trabajo: T1.1 (taskbar) baja de "implementar" a "probar in-guest"; T1.2 y T1.3 bajan de "empaquetar" a "verificar en el guest"; T1.6 y T2.5 suben a trabajo real de código.

---

## 4. Fases y tareas

Cada tarea tiene: entregable, archivos que toca y **verificación concreta**. Ninguna se cierra sin
su verificación ejecutada en la sesión.

### FASE 0 — Re-baseline y congelación de contratos

| ID | Tarea | Verificación |
|---|---|---|
| T0.1 | Correr suite Python completa y registrar número exacto | `python -m unittest discover tests` → `Ran N tests ... OK` |
| T0.2 | Correr suite C++ del shell | `wsl bash tools/testing/orion-desktop-cpp-tests.sh` → `RESULTADO=PASS`, 0 fallos |
| T0.3 | Correr verify rápido | `python .jarvis/scripts/verify-fast.py` → `UNITTEST_EXIT=0`, tests passed |
| T0.4 | Regenerar capturas del shell a 4 resoluciones | `bash tools/testing/orion-shell-screenshots.sh` y `...-res.sh` → PNG en `docs/evidence/desktop-mvp/menu-orion/` |
| T0.5 | Actualizar `DESKTOP-MVP-STATUS.md` con los números de T0.1-T0.4, bajando de categoría lo que no se sostenga | diff del doc + tabla con evidencia de esta fecha |
| T0.6 | Inventariar deudas abiertas contra los 15 componentes y contra 5.x/7.x del maestro | lista cerrada de huecos con archivo y línea |

**Baseline medido (2026-12-11).** Informe completo: `docs/roadmap/FASE0-REBASELINE-2026-12-11.md`.

| Tarea | Medición de esta sesión | Estado |
|---|---|---|
| T0.1 | `python -m unittest discover tests` → `Ran 616 tests` · `OK (skipped=10)` · exit 0 | cerrado |
| T0.2 | `wsl bash tools/testing/orion-desktop-cpp-tests.sh` → `CHECKS=39 FALLOS=0` · `RESULTADO=PASS` · exit 0 | cerrado |
| T0.3 | `python .jarvis/scripts/verify-fast.py` → `MODULOS=7 · Tests 144 passed` · `UNITTEST_EXIT=0` | cerrado |
| T0.4 | `wsl bash tools/testing/orion-shell-screenshots-res.sh` → 30 PNG por resolución (1280x800, 1024x768, 1920x1080) · `RESULTADO=PASS` · dims verificadas con `.jarvis/scripts/png-dims.py` | cerrado |
| T0.6 | matriz de huecos con archivo:línea en el informe de FASE 0 | cerrado |

Logs: `.jarvis/logs/fase0-unittest.log`, `.jarvis/logs/fase0-cpp.log`, `.jarvis/logs/baseline-verify-fast.log`.

**Gate FASE 0:** árbol git limpio, HEAD identificado, 3 suites verdes, matriz de brechas cerrada.
Si algo está rojo, no se avanza a FASE 1 (cap. 13.3).

### FASE 1 — Cierre funcional del escritorio (brechas declaradas)

| ID | Tarea | Verificación |
|---|---|---|
| T1.1 | Gestión de ventanas completa: lista/taskbar con tracker real, no solo indicador del Dock | test unitario + prueba in-guest con 2 ventanas reales |
| T1.2 | Controles rápidos reales: `wpctl`/`pactl`/`brightnessctl` empaquetados en la imagen y ejercitados | sonda in-guest que cambie volumen/brillo y lea el resultado |
| T1.3 | Fuente Inter empaquetada (deuda #15) | `fc-list` en guest lista Inter; captura con texto en Inter |
| T1.4 | Cobertura de escalado en framebuffer real, no Xvfb (deuda #14) | captura in-guest a 1024x768 y 1920x1080 desde la imagen |
| T1.5 | Evidencia del selector de escritorios virtuales abierto (deuda #7) | frame in-guest con selector abierto |
| T1.6 | Persistencia real de opciones del Dock (5.3: posición, tamaño, auto-hide, espaciado) | test que escribe config, reinicia shell y verifica |

> **T1.6 cerrada (2026-12-11).** `tests/cpp/test_settings_service.cpp` (30 chequeos) instancia el
> mismo `SettingsService` del shell, escribe con los setters reales y relee con una **segunda
> instancia** —que es exactamente lo que hace `loadPreferences()` en un arranque nuevo—. Verifica:
> defaults sin archivo, persistencia de `dockPosition`/`dockScale`/`dockSpacing`/`dockAutohide` tras el
> reinicio, allowlist cerrada de posición (`left`/`right`/vacío se rechazan con motivo en `lastError`),
> normalización de `«  TOP »`/`« Bottom »`, recorte a los límites reales (scale 0.70–1.60,
> spacing 0.50–2.00) y que un `settings.json` editado a mano con valores imposibles se descarta al
> leer. Se aísla con `XDG_CONFIG_HOME` en un `QTemporaryDir`: no toca el HOME de quien corre el test.
> Evidencia: `wsl bash tools/testing/orion-desktop-cpp-tests.sh` → `RESULTADO=PASS`,
> `FALLOS=0`, `TEST_EXIT_SETTINGS_SERVICE=0`, exit 0.

### FASE 2 — Paridad visual con las 4 referencias

| ID | Tarea | Verificación |
|---|---|---|
| T2.1 | Diff visual: captura actual vs cada PNG de referencia; tabla de desvíos (color, densidad, radios, tipografía, sombras) | documento con captura lado a lado y lista de desvíos |
| T2.2 | Corregir desvíos en `Theme.qml` **solo** si el kit/la especificación lo respalda (regla 3 del kit) | diff de tokens + captura regenerada |
| T2.3 | Variantes de fondo de 5.1 respetando resolución (sin estirar) | 4 archivos + script que valide aspect ratio |
| T2.4 | Iconografía de 4.6: iconos del kit aplicados a los `.desktop` del sistema | `desktop/applications` + verificación de que cada entrada resuelve su icono |
| T2.5 | Widget ORIÓN (5.5) si T0.6 confirma que falta | componente + prueba de superficie |

### FASE 3 — Servicios, hardware y configuración

> **T3.2 en curso (2026-12-11):** matriz por sección cerrada para las 8 filas que existen hoy —
> lectura real, setter real y cero mock; contrato en `tests/unit/test_settings_sections.py`
> (7 tests) y auditoría en `docs/roadmap/T3.2-AUDITORIA-CONFIGURACION.md`. 7.9–7.14 todavía no
> existen en el panel: entran a `SECTION_CONTRACT` cuando se implementen.

| ID | Tarea | Verificación |
|---|---|---|
| T3.1 | Inventario de hardware (8.1) expuesto por API documentada y consumido por el shell | test de contrato + sonda in-guest |
| T3.2 | Secciones de Configuración (7.1-7.14) una por una: API real, persistencia, polkit donde corresponda | un test por sección; ninguna sección con dato mock |

### FASE 4 — Sesión, arranque y gráficos

| ID | Tarea | Verificación |
|---|---|---|
| T4.1 | Cadena `systemd → orion-session → kwin_wayland → orion-session-shell` sin regresiones | log de arranque in-guest + `lab-boot.sh` |
| T4.2 | Software rendering como camino por defecto funcional; GPU dedicada aprovechada cuando existe (1.2) | arranque sin GPU + arranque con virgl, ambos con captura |

### FASE 5 — Imagen, instalador, actualizaciones, seguridad

| ID | Tarea | Verificación |
|---|---|---|
| T5.1 | Build reproducible de imagen con commit de origen, hashes y logs (13.5) | `tools/lab/p7-build.sh` + sha + log archivado |
| T5.2 | Instalador real (ver `docs/architecture/INSTALLER-ARCHITECTURE.md`) | instalación en VM + primer arranque |
| T5.3 | Actualizaciones y seguridad según 11/12 y `SECURITY-ARCHITECTURE.md` | pruebas del área, sin inventar mecanismos |

### FASE 6 — Rendimiento y calidad

| ID | Tarea | Verificación |
|---|---|---|
| T6.1 | Medir RAM/CPU en reposo y tiempo de arranque contra 2.3 | números in-guest registrados en evidencia |
| T6.2 | Gate completo (15.1) y lista de limitaciones | `docs/roadmap/RELEASE-CANDIDATE-*.md` |

**El release (FASE 9 del maestro) no se publica solo: se deja listo para revisión humana** (línea 1338).

---

## 5. Protocolo obligatorio por tarea (no negociable)

Antes:
1. `git status` limpio y HEAD anotado.
2. Correr la prueba del área afectada y guardar el número.

Durante:
3. Cambio mínimo que resuelve la causa raíz (13.4: síntoma → evidencia → causa → corrección → prueba que impide repetir).

Después:
4. Compilar / typecheck del área.
5. Prueba unitaria + integración del área.
6. Prueba in-guest si el componente vive en la imagen.
7. Evidencia nueva en `docs/evidence/`, **nunca pisando evidencia válida con una corrida fallida**
   (lección de `settings-evidence.sh`: publicar al final, después del veredicto).
8. Actualizar el documento de estado con el número medido, no con una impresión.
9. `git commit -m "..."` local, un commit por tarea.

Gate de cierre: `python -m unittest discover tests`, `wsl bash tools/testing/orion-desktop-cpp-tests.sh`,
`python .jarvis/scripts/verify-fast.py` — los tres verdes en la misma sesión.

---

## 6. Criterios de cierre del plan

Un componente está terminado cuando: (a) tiene camino real al sistema, (b) tiene prueba automática,
(c) tiene evidencia in-guest si vive en la imagen, (d) el documento de estado lo respalda con el
número de esta fecha, (e) no rompió nada de lo que ya pasaba.

## 7. Lo que este plan NO hace

- No re-extrae los ZIP (ya están en `desktop/`).
- No rediseña el shell ni cambia la arquitectura QML+KWin existente.
- No sustituye funcionalidad existente por una versión incompleta.
- No declara nada "terminado" con solo un archivo QML o un botón.
- No convierte ORION en un escritorio Linux genérico con otro tema.
- No publica release automáticamente.

---

## 8. Insumos: qué se versiona y qué queda local

La fuente rectora `real arquitectura/REALARQUITECTURA.MD` y este plan **sí** se versionan:
son el contrato y la hoja de ruta. Los insumos binarios de diseño (los 4 PNG de referencia
visual y los 2 ZIP) quedan **fuera de git** (`.gitignore`: `real arquitectura/*.png`,
`real arquitectura/*.zip`), porque los ZIP ya están extraídos en `desktop/ORION_OS_Brand_Kit`
y `desktop/ORION_OS_Desktop_Visual_Final`, y los PNG son moodboard regenerable desde ellos.

La evidencia de capturas de `docs/evidence/desktop-mvp/menu-orion/` **no** se versiona por
lote: solo entra la que tiene veredicto de esta sesión. Una tanda sin veredicto puede ser el
frame vacío de una sesión que no levantó (lección de `settings-evidence.sh`), y pisar
evidencia válida con eso es peor que no tenerla.
