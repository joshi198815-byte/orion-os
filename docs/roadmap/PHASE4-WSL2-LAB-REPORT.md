# ORION OS — Informe del laboratorio WSL2 (Fase 4, entorno gráfico)

**Fase:** 4 — Entorno gráfico ORION
**Ámbito:** preparación y verificación del laboratorio capaz de arrancar la imagen
en QEMU con aceleración TCG y WSLg (pasos 1-6 del plan de laboratorio)
**Estado:** PARCIAL — andamiaje del laboratorio COMPLETADO y verificado por pruebas;
la **sesión gráfica real en QEMU sigue BLOCKED** en este host.
**Fecha:** ejecución del plan de laboratorio de la Fase 4

> Este informe **no** declara que ORION OS arranque con interfaz gráfica. Declara qué
> se pudo ejecutar, qué se midió y qué queda sin ejecutar. Lo no ejecutado no se
> reporta como PASS.

---

## A. Resultado por paso

| Paso | Contenido | Estado |
| --- | --- | --- |
| 1 | Línea base read-only (revisión, imagen, espacio) | COMPLETADO (lecturas) |
| 2 | Sonda de entorno WSL2/WSLg/QEMU/TCG | COMPLETADO (`tools/lab/lab-env.sh`) |
| 3 | Build gráfico en rutas separadas | NO EJECUTADO — sin imagen `.img` en `build/out` |
| 4 | Runner + monitor del laboratorio | COMPLETADO (`tools/lab/lab-run-gui.sh`, `tools/lab/lab-monitor.py`) |
| 5 | Prueba de arranque gráfico con hitos y evidencias | BLOCKED (ver §E) |
| 6 | Este informe | COMPLETADO |

## B. Componentes del laboratorio

- `tools/lab/lab-env.sh` — sonda **read-only** del host: distro, kernel, QEMU,
  aceleradores aceptados por QEMU, backends de display, firmware OVMF, `DISPLAY`
  y socket de `WSLg`, espacio libre. Sale distinto de cero si falta algo
  imprescindible. No instala ni modifica nada.
- `tools/lab/lab-install-qemu-gui.sh` — instala **en el host WSL** el paquete
  `qemu-system-gui`, que aporta los módulos de UI ausentes en el paquete base de
  Ubuntu 26.04. Deja log en `/var/tmp/orion-lab-apt.log` y revalida
  `qemu-system-x86_64 -display help`. No toca el guest ni Windows.
- `tools/lab/lab-run-gui.sh` — runner del arranque gráfico. Contrato:
  - acelerador **solo `tcg`**; `--accel kvm` y `ORION_LAB_ACCEL=kvm` se rechazan
    con código 2 (documentado en la cabecera del script).
  - display `gtk`/`sdl` sobre WSLg, con `-vga virtio` y `-serial file:`.
  - imagen montada con `snapshot=on`: el guest no escribe el archivo, no se crean
    discos ni se borra nada.
  - códigos de salida significativos 0/2/3/4/5/6/7/8 y traza persistida.
  - registra la sesión en `session.json` (`pid`, `session_id`, `accel`, `image_sha256`,
    `qemu_version`, `started_at_utc`, rutas de logs) y actualiza `latest.session`,
    que es lo que consume el monitor.
- `tools/lab/lab-monitor.py` — diagnóstico **de solo lectura** de una sesión:
  `--list`, `--session`, `--json`, `--tail`. Distingue niveles de evidencia
  independientes (`qemu_started`, `graphics_window`, `kernel_booted`,
  `base_system`, `compositor`, `orion_shell`) y nunca marca `orion_working`
  a partir de que QEMU siga vivo. No escribe en la sesión (hay prueba que lo
  verifica byte a byte).

## C. Hallazgos del host que cambiaron el plan

1. **QEMU sin UI, resuelto por provisioning.** El `qemu-system-x86` de Ubuntu 26.04
   no trae `gtk` ni `sdl`; solo `none` y `curses`. Sin `qemu-system-gui` no hay
   ventana posible, así que el backend gráfico se resolvió como paso explícito de
   provisioning (`lab-install-qemu-gui.sh`) y no como suposición del runner.
   **Estado medido en este host** (`qemu-system-x86_64 -display help`):
   `none, gtk, sdl, egl-headless, curses, dbus` → el backend ya está instalado y
   el runner tiene con qué abrir ventana; lo que falta es la imagen (§E).
2. **Nombres de paquete del perfil gráfico.** Dos entradas de
   `platform/system-base/config/packages-graphical.txt` no existen en Ubuntu 26.04
   (venían escritas para Debian 13); se corrigieron por los equivalentes reales
   del archivo antes de intentar el build, para no fallar a mitad de un proceso
   de ~30 minutos.
3. **`fsutil` requiere administrador** en Windows: la medición de espacio del
   disco del host se hace desde WSL, no con la herramienta de Windows.

## D. Verificación ejecutada

- `python tools/testing/validate_repo.py` → **RESUMEN 7/7 categorias PASS**,
  incluyendo la ejecución de la suite completa: **Ran 134 tests in 79.251s,
  OK (skipped=10)**, exit 0 (remedido al cerrar este informe).
- `python -m pytest -q` (pytest.ini: `-q --tb=short`) → exit 0 sobre `tests/`
  (134 casos, 10 `skipped` que requieren hardware o claves reales).
- `tests/unit/test_lab.py` (nuevo) cubre el contrato del runner y del monitor sin
  VM real: códigos de salida, rechazo de KVM, validación de `--smp`/`--mem`/`--display`,
  ausencia de QEMU/imagen/firmware, `--help`, sesión `session.json` bien formada,
  corrupción de `session.json` (→ `UNKNOWN`, sin evidencia inventada), niveles de
  evidencia con `serial.log` sintético, `latest.session` roto o apuntando a una
  sesión borrada, y no-modificación de la sesión.

Lo anterior valida **el instrumento**, no el arranque de ORION OS.

### D.1 Arranque gráfico real (Escenario C) sobre la copia de trabajo

Ejecutado en QEMU+TCG con `virtio-vga`, entrando directo a `orion-graphical.target`
(`tools/testing/lab-boot-c.sh`). La cascada de causas raíz se cerró una por una con
evidencia del guest (journal, `debugfs`, `session.log`, QMP):

| Síntoma medido | Causa raíz | Fix en el repo |
|---|---|---|
| `status=200/CHDIR` antes de `ExecStart` | unidad de sistema con `WorkingDirectory=%h` = `/root` (0700), `User=orion` no puede `chdir` | `orion-session@.service`: `WorkingDirectory=/home/%i` |
| `kwin_wayland_drm: No suitable DRM devices` con `/dev/dri/card0` presente | `orion` fuera de `video`/`render` | `build-base-image.sh`: grupos del usuario |
| mismo mensaje con grupos correctos | enumeración udev de KWin no resuelve el nodo en virtio-gpu | `orion-session`: `KWIN_DRM_DEVICES=/dev/dri/card0` + `PrivateDevices=no` |
| `DRM_IOCTL_MODE_CREATE_DUMB failed: Permission denied` | el nodo se abre y el compositor crea su escena, pero el kernel niega los buffers GEM: el backend DRM no es viable en virtualización con GPU paravirtualizada | fallback al backend `--virtual` con motivo explícito en `session.log`, y `ORION_FORCE_VIRTUAL=1` para omitir el intento DRM en laboratorio/CI |
| evidencia perdida al matar QEMU | copia con `cache=writeback` (página sucia en el host) + corrupción ext4 derivada | `lab-boot-c.sh`: `cache=none` (default), reparación con `e2fsck` |

Nota: la sonda `orion-drm-probe.service` de una corrida anterior aparecia como
`FAILED` en la consola serie (`Syntax error: ")" unexpected`). La causa era del
instrumento, no del sistema: `.jarvis/scripts/lab-seat-probe.sh` arrancaba un
cuerpo bash con `/bin/sh` (dash). Ahora usa `/bin/bash`, y
`.jarvis/scripts/lab-stage-drm-probe2.sh` retira esa unidad de la copia de
trabajo para no ensuciar la evidencia de los arranques siguientes.

Estado alcanzado en el guest: `orion-session@orion.service` arranca, KWin crea el
socket `wayland-0` y su escena OpenGL a 1024x768, y el fallo se produce al pedir
buffers de memoria — punto exacto donde el backend DRM queda descartado y la
sesión continúa por el backend virtual. **Lo que sigue UNVERIFIED es la captura
visual del shell**: la sesión con backend virtual no se cerró con captura de
framebuffer en esta pasada.


## E. BLOCKED / UNVERIFIED

- **Sesión gráfica real:** no ejecutada. No hay imagen construida en `build/out`
  (paso 3 no ejecutado en este host), por lo que el runner no tiene qué arrancar.
- **Ventana WSLg, cambio de ventana, compositor y shell:** sin verificar. El
  monitor los deja explícitamente en `UNVERIFIED` en lugar de inferirlos.
- **Aceleración:** el laboratorio es TCG puro; el rendimiento no representa al de
  un equipo con GPU y no sirve para juzgar fluidez.
- Una prueba con mocks **no** se reporta como sesión gráfica real.

## F. Cómo se ejecuta (cuando el host tenga lo que falta)

```bash
# 1. sonda del host (no modifica nada)
wsl -d Ubuntu-26.04 -- bash tools/lab/lab-env.sh

# 2. backend gráfico de QEMU en el host WSL (una sola vez)
wsl -d Ubuntu-26.04 -- bash tools/lab/lab-install-qemu-gui.sh

# 3. imagen: build gráfico en ruta separada
ORION_WITH_GRAPHICAL=1 ORION_OUT=build/out-graphical tools/build/build.sh

# 4. arranque y diagnóstico
wsl -d Ubuntu-26.04 -- bash tools/lab/lab-run-gui.sh --image build/out-graphical/orion-os-0.1.0-amd64.img
wsl -d Ubuntu-26.04 -- python3 tools/lab/lab-monitor.py --json
```

## G. Criterios de aceptación de la sesión gráfica (paso 5)

La sesión se considera verificada sólo si el monitor muestra:

1. `qemu_started` = VERIFIED (pid vivo, con uptime).
2. `kernel_booted` = VERIFIED (`Linux version` / `EFI stub` en `serial.log`).
3. `base_system` = VERIFIED (systemd y prompt/login).
4. `compositor` = VERIFIED (rastro de `kwin_wayland` / `orion-session`).
5. `orion_shell` = VERIFIED (rastro de `orion-shell`).
6. `graphics_window` = VERIFIED por **inspección visual o captura**, no por log
   (el monitor no puede ver la ventana de WSLg).
7. Sin `qemu_errors` ni `graphics_errors` en la sesión.

Mientras falte cualquiera de ellos, el estado del arranque gráfico es BLOCKED.

## H. Deuda técnica

- `lab-env.sh` y `lab-install-qemu-gui.sh` requieren ejecutarse en el host WSL; en
  un host sin WSL no aplican (el runner sale con código 3, por diseño).
- El monitor depende de los patrones de `COMPOSITOR_PATTERNS`/`SHELL_PATTERNS`:
  si el arranque real usa otro nombre de binario o unidad, hay que ampliarlos.
- No hay recolección automática de capturas: la evidencia visual del nivel
  `graphics_window` es manual por ahora.
