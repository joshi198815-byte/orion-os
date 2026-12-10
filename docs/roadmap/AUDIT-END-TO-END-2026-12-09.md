# ORION OS — Auditoría end-to-end (2026-12-09)

Alcance: qué del producto está sostenido por evidencia medida y qué falta para que
la distribución sea usable "de verdad" (instalable, arrancable y operable), no solo
presente en el repo.

## 1. Medido en esta sesión (no heredado)

| Comando | Resultado |
|---|---|
| `python -m unittest discover -s tests` | `Ran 342 tests in 105.897s` · `OK (skipped=10)` |
| `wsl bash tools/testing/orion-desktop-cpp-tests.sh` | `RESULTADO: OK (0 fallo(s))` + `RESULTADO=PASS` (hardware service, 39 checks) |
| `git log -1` | `4923d95 fix(t12): sshd declarado cumple SSH-01, --serial real y evidencia al dia` |
| artefactos | `build/out/orion-os-0.1.0-amd64.img`, `build/out-graphical/orion-os-0.1.0-amd64.img`; **no hay `.iso`** |
| `.github/workflows/ci.yml` | `validate_repo.py` + `unittest discover` + guard de artefactos. **No compila C++ ni arranca QEMU** |

## 1.b T2 cerrado en esta sesión (2026-12-09, corrida in-guest real)

`T2` era el criterio de salida pendiente: *journal y `session=UP` durante toda la
ventana*. Se midió con `tools/lab/t2-run-journal.sh` (ventana 180 s, muestra 10 s)
sobre la copia de trabajo del lab. Resultado: **`T2_SESSION=UP_STABLE`**, 19/19
muestras `verdict=UP` (`unit=active/running kwin=1 shell=1`).

Dos causas raíz encontradas y corregidas en código, no en la imagen a mano:

| Síntoma medido | Causa | Arreglo |
|---|---|---|
| `orion-session@orion.service=failed` a los 20 s | `/usr/bin/orion-session: line 296: orion-session-shell: command not found` (exit 127): la imagen traía el lanzador pero no el wrapper del shell ni el fallback | `tools/build/build-base-image.sh` falla el build si falta cualquiera de los tres; `tools/lab/t2-run-journal.sh` stagea todo `desktop/session/*` |
| `kwin_wayland_drm: Pageflip timed out! ... virtio_gpu` → sesión caía al backend `--virtual` (framebuffer negro) | virtio-gpu bajo TCG no completa flips atómicos | `desktop/session/orion-session` exporta `KWIN_DRM_NO_AMS=1` cuando el driver DRM es virtio (`Atomic Mode Setting requested off via environment variable. Using legacy mode`) |

Consecuencia verificable: el escritorio **se compone y se ve**. Captura del
framebuffer en `docs/evidence/desktop-mvp/t2-sesion/frame-virtio-vga.png` (1280×800)
y `frame-bochs.png`, con top bar, Dock y las seis superficies layer-shell del shell
(`shell-stderr.log`: `tras cargar QML: 6 ventana(s) de nivel superior`;
`anchors=13 size=1024x28` top bar · `anchors=14 size=1024x57` dock · `exclusive=57`).

Nota de laboratorio: `virtio-gpu-pci` compone pero su `screendump` sale negro, y
`-vga std` no expone render node (sin backend DRM). `virtio-vga,edid=on` es la
única combinación que compone **y** deja scanout legible;
`tools/testing/lab-boot-c.sh` quedó con ese EDID.

Regresiones cubiertas: `tests/unit/test_t2_session_wiring.py` (9 tests, sin QEMU)
fija los invariantes — sin lectura de `ORION_PIPEWIRE_PID` sin default, `NO_AMS`
presente, los tres lanzadores instalados por el build, staging completo en el lab,
y la sonda recogiendo `shell-stderr.log` (sin él, un shell en bucle de error se
veía igual que uno sano).


Evidencia in-guest vigente más reciente (no re-ejecutada hoy):

- Seguridad: `docs/evidence/security/t12-baseline/guest-t12.txt` →
  `T12_TOTAL=12 T12_PASS=10 T12_FAIL=0 T12_SKIP=2` · `T12_RESULT=PASS`.
- Audio: `docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt` →
  `VOLUME_BEFORE=0.40 → 0.42 → 0.73 → RESTORED 0.42` · `T4_VERDICT=AUDIO_OK`.
- Hardware: `docs/evidence/desktop-mvp/t7-hardware/guest-t7.txt` → `T7_VERDICT=SERVICE_OK`.
- Dock/ventanas: `docs/evidence/desktop-mvp/p6-dock/in-guest/t1-dock-verdict.txt`.
- Escritorios virtuales: `docs/evidence/desktop-mvp/p5-escritorios/guest-p5.txt`.

## 1.c P4 cerrado en esta sesión (2026-12-09, corrida in-guest real)

`P4` pedía el Dock con una **ventana real** abierta. Las capturas anteriores
(`p6-dock/prev-run-*`) eran `P4=SKIP` porque la corrida no tenía runtime QML.
Se midió con `tools/lab/p4-window-evidence.sh` sobre `orion-os-test.img`
(virtio-vga + `KWIN_DRM_NO_AMS=1`, la única GPU que compone y deja scanout
legible):

| Artefacto | Resultado |
|---|---|
| `docs/evidence/desktop-mvp/p4-window/guest-p4-window.txt` | `APP=konsole` · `STATE=RUNNING` · `VERDICT=WINDOW_RUNNING` |
| `docs/evidence/desktop-mvp/p4-window/serial-p4-probe.txt` | `P4_PROBE VERDICT=WINDOW_RUNNING` en el serial del guest |
| `docs/evidence/desktop-mvp/p4-window/frame-p4-window.png` | frame 640x480 con barra (reloj 15:58), dock con la entrada de la app **activa** y notificación de sesión |

Causa raíz del agujero de evidencia (no de la imagen): el runner capturaba el
framebuffer pero **nunca sacaba del guest** el texto que prueba que la app corrió.
Nuevo `tools/lab/collect-p4-evidence.sh` monta el rootfs del lab, copia
`p4-window.txt`/`p4-app.log` y escribe `verdict.txt`; el runner lo invoca al
final, así que una corrida no puede volver a cerrarse solo con un PNG.

## 1.d Configuración in-guest (2026-12-09): canal de control probado, panel NO visible

`tools/lab/settings-evidence.sh` (nuevo) arranca el guest con la sonda
`orion-settings-probe.service`, que **abre Configuración por el canal real**
(`orion-shell --toggle-settings` → socket `$XDG_RUNTIME_DIR/orion-shell`) y
registra las fuentes que el panel muestra. Evidencia y veredicto crudo:

| Medición | Resultado |
|---|---|
| fuentes del sistema (guest) | `HOSTNAME_STATIC=orion` · `TIMEZONE=Etc/UTC` · `LOCALTIME=/usr/share/zoneinfo/Etc/UTC` · `NTP=yes` · `ZONETAB=418` · `BACKLIGHT=` (vacío: QEMU no expone backlight) |
| `orion-shell --toggle-settings` (corrida 1) | `TOGGLE_RC=0` · `SHELL=RUNNING pid=918` |
| `orion-shell --toggle-settings` (corrida 2) | `el shell no esta en ejecucion` · `TOGGLE_RC=1` |
| frame del framebuffer | `settings/in-guest/frame-settings.png`: sesión real, barra, dock, konsole y notificación — **sin el panel de Configuración** |

Dos defectos reales, medidos:

1. **El canal de control pierde comandos según el momento.** El socket
   `$XDG_RUNTIME_DIR/orion-shell` lo publica el shell al arrancar; una invocación
   previa falla con exit 1 y, del lado de la UI, abrir Configuración "no hace
   nada". La sonda ya reintenta (15 × 2 s) para no medir esa carrera, pero el
   producto necesita que el comando espere el socket o falle con un mensaje
   visible, no silencioso.
2. **El panel de Configuración no se pintaba.** CORREGIDO. `syncOverlay()` medía
   `wanted=true visible=false settings=true` con el comando ya entregado. El
   diferencial estaba en el rol layer-shell: barra (`anchors=13`), dock
   (`anchors=14`) y toast (`anchors=10`) —las tres superficies que sí se
   componen— usan anclajes explícitos y `keyboard=0`; el overlay anunciaba el rol
   con anclajes `0` y `keyboard=1`, y KWin no lo componía. Arreglo en
   `src/layershell_qml.{h,cpp}` + `Main.qml`:
   - rol `Overlay` se ancla a los cuatro bordes (`kAnchorsFull`) y **no** reclama
     teclado;
   - el grab de teclado se muda a un rol propio, `OverlayKeyboard`, usado solo por
     la pantalla de bloqueo (que sí lo necesita);
   - `syncOverlay()` reconfigura antes de `show()` y deja rastro en
     `shell-stderr.log` (`syncOverlay wanted=… visible=… settings=…`), porque sin
     ese log un panel invisible y un panel abierto se veían igual desde fuera.

   Verificado in-guest: `TOGGLE_OK=1`, `SOCKET=/run/user/1000/orion-shell` y
   `frame-settings.png` (29.905 B) con el panel **dibujado** —«Configuración»,
   «orion · linux 7.0.0-14-generic · NTP activo», «Nombre del equipo: orion»,
   «Hora y zona horaria: Etc/UTC», «418 zonas en el catálogo», «Sincronizar hora
   por NTP: activo en timedatectl», «Reloj en formato 24 h: 18:45»— sobre la
   barra y el dock reales. Los valores coinciden con los que la sonda leyó del
   sistema (`HOSTNAME_STATIC=orion`, `TIMEZONE=Etc/UTC`, `NTP=yes`,
   `ZONETAB=418`): el panel muestra datos reales, no placeholders.

   Regresiones cubiertas: `tests/unit/test_overlay_surface.py` (6 tests, sin
   QEMU) → `Ran 6 tests`, `OK`.

Lo que queda probado con esto: el backend de Configuración lee las fuentes
reales del guest (arriba), el shell vive, el dock y la barra componen, y la
sonda/colector dejan la evidencia en el repo (`SETTINGS_COLLECT=OK`).

**El panel en pantalla también quedó probado** (corrida in-guest
`2026-12-09T22:04:39Z`, `docs/evidence/desktop-mvp/settings/in-guest/`):
`SETTINGS_VERDICT=PANEL_ABIERTO` con `frame-settings.png` (29.905 B) mostrando
«Configuración», «orion · linux 7.0.0-14-generic · NTP activo», «Nombre del
equipo: orion», «Hora y zona horaria: Etc/UTC», «418 zonas en el catálogo»,
«Sincronizar hora por NTP: activo en timedatectl» y «Reloj en formato 24 h:
18:45». El defecto 2 (overlay layer-shell con anclajes `0` y `keyboard=1` que
KWin no componía) quedó cerrado por `fix(shell): panel de Configuración visible
en overlay layer-shell`, no por la sonda.

### Estado del canal de control (corregido en esta pasada)

`desktop/shell/orion-shell/src/shellbridge.{h,cpp}`:

- `sendCommand()` reintenta `connectToServer` hasta ~3 s (6 × 500 ms con
  `abort()` intermedio) en lugar de una única espera de 500 ms: la corrida 2
  medía `TOGGLE_RC=1` con el shell vivo solo por la carrera de arranque.
- `handleConnection()` responde `ok` / `unknown` y `handleWord()` devuelve si
  aceptó la palabra. El cliente exige el `ok` para devolver éxito, así que
  enviar un comando a un shell de versión anterior ya no se ve igual que un
  comando aplicado.
- Verificado: `cmake --build` → `[100%] Built target orion-shell` (exit 0) y
  `python -m unittest tests.unit.test_t2_session_wiring` → `Ran 13 tests`, `OK`.

El defecto 2 (`SettingsPanel` sin pintar) quedó **cerrado y medido** en la misma
corrida: `SETTINGS_VERDICT=PANEL_ABIERTO` con el panel dibujado sobre la barra y
el dock reales (`docs/evidence/desktop-mvp/settings/in-guest/verdict.txt`).

## 2. Lo que YA es real (camino hasta el sistema + evidencia)

Cadena de arranque `systemd → orion-graphical.target → orion-session →
kwin_wayland → orion-session-shell → orion-shell` con seis superficies
layer-shell; launcher con búsqueda difusa/categorías/favoritos; notificaciones
con acciones (D-Bus); escritorios virtuales por D-Bus de KWin; audio PipeWire con
linger; configuración con regla polkit; `orion-hardware` en el bus de sistema;
baseline de seguridad in-guest; instalador particionando y hardening
(verificado E2E en Fase 3, 2026-11-29).

## 3. Lo que falta para "funcionar real", en orden de impacto

1. **T2 — sesión que no se cae.** Hoy el guest vuelve a `fbcon` ~1 min después de
   arrancar la sesión (`session=DOWN`) aunque el shell reporte sus superficies.
   Sin journal del guest con la causa (OOM, logind, kwin) no hay escritorio
   sostenido. Es el bloqueo nº1 real.
2. **Re-validación E2E sobre la imagen 0.1.0 actual.** El último `e2e-install.sh`
   registrado es del 2026-11-29 (`build/logs/e2e-install-20261129T140541Z.log`),
   anterior a T4/T5/T6/T7/T12. La imagen que se entrega hoy **no** tiene un
   instalación+segundo arranque verificado posterior a esos cambios.

2.b **Encadenado del artefacto gráfico (corregido 2026-12-09).**
   `tools/build/build.sh` solo construía rootfs + imagen: el shell y los
   lanzadores de sesión los ponía `tools/graphical/install-graphical.sh`
   (compila dentro del chroot → `/usr/bin/orion-shell`, instala
   `orion-session-shell` y las unidades), script que nadie invocaba. Reconstruir
   la imagen tal cual dejaba al guest sin `orion-session-shell` (exit 127, causa
   de T2). Ahora el orquestador acepta `--with-graphical`, exporta
   `ORION_WITH_GRAPHICAL=1` para el rootfs y corre el instalador gráfico entre el
   rootfs y el empaquetado, con un aviso explícito cuando no se pide:

   ```
   tools/build/build.sh --with-graphical    # rootfs + capa gráfica + imagen
   ```

   Verificado: `bash -n` → `SYNTAX_OK`; `--help` lista el flag;
   `--image-only --with-graphical` aborta con exit=1
   (`--with-graphical necesita construir el rootfs`). Queda pendiente el build
   completo (~30 min) + arranque para confirmar que la imagen resultante trae
   `/usr/bin/orion-shell` y sesión `UP` sobreviviendo la ventana.
3. **T8 — ISO instalable.** Solo hay `.img` en `build/out*`; no existe `.iso`.
   Falta arranque desde ISO en QEMU + `e2e-install.sh` completo.
4. **Login gráfico (B3).** No hay display-manager: la sesión entra por
   `orion-graphical.target`. Es decisión de producto (greeter propio o declarar
   el modelo target como definitivo).
5. **Brillo real (B2/deuda hardware).** `orion-hardware` está medido con sysfs
   falso; QEMU no expone `/sys/class/backlight`, así que `SetBrightness` sobre
   panel físico sigue sin verificar (→ T15).
6. **T9 rollback del instalador · T10 `orion-network-ui` · T11 actualizaciones
   firmadas · T13 perfil servidor · T14 asistente AI con permisos · T15 matriz de
   hardware/XWayland.** Ninguna iniciada.
7. **Producto incompleto por especificación** (`PHASE4-TECH-DEBT.md`): explorador
   de archivos, centro de control completo, gestor de ventanas con lista/taskbar
   (hoy solo tracker en el Dock), tienda, navegador, HiDPI por monitor, GPU
   NVIDIA/AMD/Intel sin evidencia.

## 4. Riesgos que invalidan auditorías futuras

- Verificación in-guest manual (~4-5 min por corrida) y fuera de CI: una
  regresión de sesión/gráficos se detecta tarde.
- `docs/roadmap/DESKTOP-MVP-STATUS.md` drifteó 4 veces en 5 días; se regenera a mano.
- Artefactos falsos-positivos en `docs/evidence/desktop-mvp/p6-dock/prev-run-*`
  (`P4=SKIP`): no usarlos como prueba de runtime QML.
- `services/`, `server/`, `ai/`: directorios placeholder con README, sin código.
- CI no compila C++ (Qt) ni arranca QEMU; verde en CI ≠ imagen sana.

## 5. Criterio de salida para declarar "ORION OS real"

`T2` cerrado con journal y `session=UP` durante toda la ventana · `e2e-install.sh`
verde sobre la imagen vigente con segundo arranque · ISO que arranca e instala ·
decisión escrita sobre display-manager (**hecho: `ADR-0007-display-manager.md`** + guard
`DM_ABSENT` en `tools/build/build-base-image.sh`) · `T12` re-corrido tras cada build
(**hecho: `fae0613`**).
