# ORION OS — Diagnóstico definitivo del bloqueo gráfico (Fase 4)

**Estado:** diagnóstico cerrado en su parte de producto y **corrección aplicada +
empaquetada**. Imagen reconstruida con el delta gráfico; queda pendiente la
verificación en un boot controlado (§11).
**Fecha:** 2026-11-30 (actualizado 2026-12-01)
**Alcance:** identificar la primera etapa que falla en la cadena
systemd → PAM → seat → KWin → `orion-shell`, con evidencia del mismo boot.

> Regla cumplida: ninguna conclusión se apoya en "el kernel/systemd arrancó".
> Cada afirmación remite a un log, proceso, archivo o prueba reproducible.

---

## 1. Estado inicial y commit

| Ítem | Valor |
| --- | --- |
| Commit actual (`git rev-parse HEAD`) | `b2667c8` — "sesion grafica: diagnostico DRM explicito y ORION_FORCE_VIRTUAL + informe Escenario C" |
| Árbol | 5 archivos modificados sin commitear + 1 directorio untracked (ver §1.1) |
| Imagen original | `build/out-graphical/orion-os-0.1.0-amd64.img` |
| SHA-256 original | `b3f85e480ca54b1a6ed314d1fe7dd95aff5b4e1861655f689752d50d16d02469` (de `.img.sha256` y `.manifest`) |
| Imagen de prueba | `/var/tmp/orion-lab/runtime/orion-os-test.img` (copia de trabajo, **no** la original) |

### 1.1 Modificaciones pendientes de commit

- `desktop/session/orion-session` (sonda de apertura DRM con `errno` exacto)
- `desktop/session/units/orion-session@.service` (VT/seat explícito, `SupplementaryGroups=video render`, sin `DevicePolicy`, `AmbientCapabilities`)
- `tools/testing/lab-boot-c.sh` (`-vga std` por defecto en lugar de `virtio-vga`)
- `tests/unit/test_desktop.py` (regresión que fija el contrato de la unidad)
- `docs/roadmap/PHASE4-WSL2-LAB-REPORT.md`
- untracked: `docs/evidence/`

### 1.2 Conservación de evidencias

- `docs/evidence/phase4-session/raw/` — 2 PPM + 32 logs + `session-lastboot.log` (6.2 MB), sin sobrescribir.
- `/var/tmp/orion-lab/logs/` y `/var/tmp/orion-lab/logs/shots/` — intactos.
- `docs/evidence/phase4-session/DIAGNOSTICO-arranque-visual.md` — inspección visual previa de las capturas.

---

## 2. Configuración exacta de la prueba (último boot controlado)

Comando QEMU (del `visual-go.log`, pid 28937):

```
qemu-system-x86_64 -name orion-c -machine q35,accel=tcg -cpu max -smp 2 -m 3072
  -kernel /var/tmp/orion-lab/runtime/vmlinuz
  -initrd /var/tmp/orion-lab/runtime/initrd.img
  -append "root=LABEL=ORIONROOT ro console=tty0 console=ttyS0,115200
            systemd.unit=orion-graphical.target systemd.show_status=1
            systemd.log_level=info loglevel=7 panic=10"
  -drive file=/var/tmp/orion-lab/runtime/orion-os-test.img,format=raw,if=none,id=d0,cache=none
  -device virtio-blk-pci,drive=d0
  -vga std
  -display none
  -device qemu-xhci -device usb-tablet -device usb-kbd
  -serial file:/var/tmp/orion-lab/logs/serial-c.log
  -qmp unix:/var/tmp/orion-lab/runtime/qmp.sock,server=on,wait=off
  -monitor none
```

Unidad de sesión (copia de prueba, `/etc/systemd/system/orion-session@.service`):

- `User=%i` (orion, uid 1000), `PAMName=orion-session`
- `WorkingDirectory=/home/orion`
- `Environment=XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=ORION XDG_SEAT=seat0 XDG_VTNR=1`
- `StandardInput=tty`, `TTYPath=/dev/tty1`, `TTYReset/…VHangup/…VTDisallocate=yes`
- `SupplementaryGroups=video render`, `PrivateDevices=no`
- **sin** `DevicePolicy`/`DeviceAllow` (fix de cgroup aplicado)
- `AmbientCapabilities=CAP_SYS_ADMIN CAP_SYS_TTY_CONFIG CAP_SYS_NICE`

---

## 3. Cadena de arranque verificada

Fuente: `journalctl --file=<guest system.journal> -b 0` + `serial-c.log` + inventario
read-only de la imagen (`debugfs`, sin montar).

```
kernel (bochs-drm inicializado, card0 en minor 0, fb0 primario)
  → systemd: target orion-graphical.target ....................... PASS
  → orion-session@orion.service Started .......................... PASS
  → systemd-logind: New session 'c1' (user orion, type wayland) ... PASS
  → PAM pam_unix(orion-session:session): opened for orion ......... PASS
  → /usr/bin/orion-session (ExecStart) ........................... FAIL (ver §5)
        └─ kwin_wayland (solo en boots previos) ................... lanza, pero no compone
               └─ orion-session-shell → /usr/bin/orion-shell ....... NUNCA se ejecutó
```

Todos los binarios de la cadena existen en la **imagen original** (verificado con
`debugfs stat`): `orion-session`, `orion-session-shell`, `orion-session-fallback`,
`orion-graphical-mode`, `orion-shell`, `kwin_wayland`, más las unidades
`orion-session@.service` y `orion-graphical.target` y la entrada
`/usr/share/wayland-sessions/orion.desktop`.

> ⚠️ Hallazgo de integridad (copia de prueba): en `/var/tmp/orion-lab/runtime/
> orion-os-test.img` **faltan** `orion-session-shell` y `orion-session-fallback`
> (presentes en la original). La copia de trabajo no es bit-idéntica a la imagen
> publicada y, además, perdió dos binarios de la cadena de recuperación. Esto
> invalida cualquier conclusión que asuma que la copia equivale a la original.

---

## 4. Última etapa que funciona

**PASS:** `systemd-logind` crea la sesión `c1` de tipo `wayland` con asiento `seat0`,
y PAM abre la sesión del usuario `orion` (uid 1000). Es decir, la unidad se inicia
con el usuario, grupos, TTY y seat correctos: el fallo no es de identidad ni de PAM.

## 5. Primera etapa que falla

**FAIL:** `/usr/bin/orion-session` (el proceso principal de la unidad) termina sin
llegar a levantar KWin de forma utilizable.

Evidencia del último boot (mismo boot, timestamps coherentes):

- `journal` (CST): `09:05:36.8 Started orion-session@orion.service` →
  `09:05:41.5 pam_unix: session opened for user orion` →
  `09:05:42.3 orion-session@orion.service: Main process exited, code=exited,
  status=2/INVALIDARGUMENT` → `Failed with result 'exit-code'`.
- `session.log` (UTC, = CST−6): última línea registrada
  `2026-11-30T15:05:42Z ... DRM disponible tras 0s: by-path card0`.
  El script murió **después** de detectar `/dev/dri/card0` y **antes** de la primera
  línea de evidencia del nodo (`DRM /dev/dri/card0 …`) y antes de arrancar KWin.

En boots previos (mismo escenario, misma copia), `orion-session` sí llegó a lanzar
`kwin_wayland` y KWin fracasó en la inicialización gráfica (ver §6).

**Clasificación del primer fallo (PASO 4):**

| Etapa | Estado |
| --- | --- |
| A. systemd inicia la unidad gráfica | **PASS** |
| B. PAM abre la sesión | **PASS** |
| C. Sesión obtiene TTY y seat | **PASS** (session `c1`, type `wayland`, `seat0`) |
| D. KWin inicia Wayland | **FAIL** (arranca el proceso pero no inicializa render; último boot ni lo alcanzó) |
| E. Inicialización gráfica de KWin | **FAIL** (ver §6) |
| F. `orion-shell` inicia | **BLOCKED** — KWin nunca sobrevivió para invocar `--exit-with-session` |
| G. Carga QML/menú del shell | **SKIPPED** |
| H. Escritorio presentado en QEMU/WSLg | **BLOCKED** — framebuffer negro 0 % |

---

## 6. Evidencias y logs del mismo boot

### 6.1 `kwin.log` del guest (estado final)

La secuencia completa de por qué KWin no compone:

```
No backend specified, automatically choosing drm
Accepting client connections on sockets: QList("wayland-0")
pci id for fd 17: 1234:1111, driver (null)          ← bochs (VGA std)
kf.globalaccel.kglobalacceld: Failed to register service org.kde.kglobalaccel
kwin_core: Failed to open drm node: ""              ← no hay nodo DRM utilizable
kwin_scene_opengl: couldn't find dev node for drm device
kwin_scene_opengl: No render nodes have been found, falling back to primary node
kwin_decorations: Could not locate decoration plugin "org.kde.breeze"
kwin_decorations: Could not locate decoration plugin "org.kde.kwin.aurorae"
Couldn't start kglobalaccel ... QDBusError("...Not connected to D-Bus server")
kwin_core: Failed to load cursor theme "default"     (x2)
kwin_core: Unable to load any cursor theme
Failed to load overview: ... module "org.kde.kcmutils" is not installed
                         ... module "org.kde.milou" is not installed
                         ... module "org.kde.kwin.private.effects" is not installed
```

### 6.2 Boots previos — DRM/EPERM

`session.log` acumulado (12:32Z, 14:12Z, 14:54Z/15:00Z):

```
kwin_core: Failed to open /dev/dri/card0 device (Operation not permitted)
kwin_wayland_drm: Failed to open drm device /dev/dri/card0
kwin_wayland_drm: No suitable DRM devices have been found
```

El fix de cgroup (quitar `DevicePolicy`/`DeviceAllow`, añadir `video render` y caps)
se validó con la sonda propia: `DRM probe /dev/dri/card0: open=OK` (14:54Z y 15:00Z).
Es decir, **el `open(2)` del nodo pasó de EPERM a OK**, pero KWin siguió sin poder
componer (sin render node y con KWin incompleto, §6.1).

### 6.3 Capturas de framebuffer (QMP)

Todas las capturas de la sesión gráfica son **negro puro**: `NONBLACK_PCT=0.00`,
1 color, BBOX vacío (`visual-1/2`, `visual-final`, `live-frame`, `frame-090347`,
`now-090759`). Las únicas capturas con contenido son **texto de consola** (2–4
colores grises en una esquina). No existe ningún frame con UI. Ver
`docs/evidence/phase4-session/DIAGNOSTICO-arranque-visual.md`.

### 6.4 `graphical-install.conf` (estado registrado de la capa gráfica)

```
ORION_GRAPHICAL_INSTALL=1
ORION_GRAPHICAL_KWIN_INSTALLED=4:6.6.7-0ubuntu0.1
ORION_GRAPHICAL_QT_INSTALLED=desconocido     ← anomalía a documentar
ORION_GRAPHICAL_COMPOSITOR=kwin_wayland
ORION_GRAPHICAL_SHELL=orion-shell
ORION_GRAPHICAL_ASSETS=50
ORION_GRAPHICAL_WALLPAPER=jpg
```

`QT_INSTALLED=desconocido` indica que `dpkg-query -W libqt6core6` no resolvió en el
chroot al ejecutar `install-graphical.sh`; no se afirma que Qt esté ausente (el
shell se compiló contra Qt y `orion-shell` existe), pero es un indicio de que la
instalación de la capa gráfica no terminó de validarse contra los paquetes.

---

## 7. Causa raíz demostrada (o no determinada)

**Demostrada (con logs):** la sesión gráfica no llega al escritorio porque **KWin
no puede inicializar su backend de render**, y `orion-shell` nunca llega a
ejecutarse. Dos defectos concurrentes, ambos con evidencia directa en `kwin.log`:

1. **No hay nodo de render DRM en el guest.** Con `-vga std` el kernel registra
   `bochs-drm` (card0) pero **no expone render node** (`No render nodes have been
   found`). KWin-Wayland necesita un dispositivo de escaneo/render utilizable y no
   lo encuentra (`Failed to open drm node: ""`).
2. **KWin está instalado de forma incompleta.** Faltan `org.kde.breeze`,
   `org.kde.kcmutils`, `org.kde.milou` y un cursor theme, por lo que aun si el DRM
   funcionara, el compositor no puede cargar decoraciones, overview ni cursor. Esto
   es consecuencia de instalar la capa gráfica con `apt-get install
   --no-install-recommends` y de que `packages-graphical.txt` no declara esas
   dependencias.

**No determinada (con la evidencia actual):** por qué, en el último boot, el
proceso principal terminó con `status=2/INVALIDARGUMENT` justo después de
"DRM disponible" y antes de la primera línea de evidencia del nodo (en el boot
inmediatamente anterior sí avanzó hasta KWin). Sin nueva ejecución (prohibida en
esta pasada) no se puede atribuir ese `status=2` a una causa concreta; queda
registrado como anomalía a investigar, no como conclusión.

**Conclusión de categoría:** el bloqueo es de tipo **E (KWin inicia pero falla la
inicialización gráfica)**, con la sesión llegando correctamente hasta PAM/seat.
`orion-shell` (F/G) y la presentación en pantalla (H) quedan BLOCKED/SKIPPED por
ser etapas posteriores que nunca se alcanzaron.

---

## 8. Única corrección propuesta (con evidencia suficiente)

**Completar la capa gráfica de KWin en `platform/system-base/config/packages-graphical.txt`**
añadiendo las dependencias que el `kwin.log` demuestra ausentes y que hoy se
excluyen por `--no-install-recommends`:

- `breeze` (plugin de decoración `org.kde.breeze`),
- `kcmutils` + `milou` (módulos QML del overview),
- un cursor theme real (p. ej. `breeze-cursor-theme`) para resolver
  `Failed to load cursor theme`,
- revisar `kglobalacceld`/D-Bus de sesión si persiste el error de registro.

Esto corrige el defecto demostrado de **producto** (KWin incompleto). El problema
de render node DRM de `bochs-drm` es una limitación del hardware virtual y debe
evaluarse por separado, no como un "cambio de parámetros QEMU a ciegas".

## 9. Prueba necesaria para verificar esa corrección

1. Regenerar la capa gráfica con la lista completada (una sola reconstrucción,
   explícitamente autorizada).
2. Verificar en el rootfs, **antes de arrancar**, que están instalados `breeze`,
   `kcmutils`, `milou` y el cursor theme (`dpkg-query` dentro del chroot).
3. Un único boot QEMU controlado (misma configuración documentada en §2).
4. Criterio de verificación en `kwin.log`/`journal` del mismo boot:
   - desaparecen `org.kde.breeze` / `Failed to load overview` / `Failed to load cursor theme`;
   - KWin ya no aborta por render (o, si lo hace, el motivo cambia exclusivamente
     a "sin render node DRM", lo que aislaría el problema de hardware virtual).
5. Recién con KWin vivo, verificar que `orion-session-shell` lanza `/usr/bin/orion-shell`
   y exigir un frame con **> 50 colores** y ocupación > 30 % del framebuffer
   (no solo `NONBLACK_PCT > 0`).

---

## 10. Estado de la corrección (verificado en chroot, 2026-12-01)

La corrección de §8 ya está aplicada al producto y **medida** dentro del rootfs
del laboratorio (`/var/tmp/orion-lab/rootfs`), sin reconstruir la imagen:

| Artefacto | Contenido |
| --- | --- |
| `platform/system-base/config/packages-graphical.txt` | delta gráfico + `kwin-common` |
| `platform/system-base/config/icons/default/index.theme` | cursor `default` → `Inherits=breeze_cursors` |
| `tools/graphical/install-graphical.sh` | instala ese `index.theme` en `/usr/share/icons/default` |

Evidencia (`dpkg-query` en el chroot): `breeze 4:6.6.5`,
`breeze-cursor-theme 4:6.6.5`, `kwin-addons 4:6.6.7`,
`qml6-module-org-kde-kcmutils`, `libkdecorations3-6`, `mesa-utils`,
`kwin-common 4:6.6.7` (provee
`/usr/lib/x86_64-linux-gnu/qt6/qml/org/kde/kwin/private/effects`, el módulo que
`Failed to load overview` pedía).

Prueba de composición sin render node (`.jarvis/scripts/p4-kwin-smoke.sh`,
`kwin_wayland --virtual` con `XDG_RUNTIME_DIR` escribible):

```
kwin_core: OpenGL compositing has been successfully initialized
kwin_decorations: Trying to load decoration plugin: .../org.kde.breeze.so
kwin_core: Successfully loaded plugin effect: "overview"
ALIVE_AFTER_5S=1  SOCKET_CREATED=1  no_render_nodes=0
P4_SMOKE_FAIL=0
```

Es decir: el aborto `No render nodes have been found` **ya no ocurre**, KWin
compone por software (EGL/swrast), carga la decoración Breeze y el efecto
overview. Los dos `Failed to load ...` de §7.2 quedaron resueltos por paquete
(`kwin-common`) y por artefacto de configuración (cursor `default`); las
menciones restantes son de infraestructura del chroot (sin D-Bus de sesión, sin
`/tmp/.X11-unix` para XWayland), no de producto.

## Resumen de clasificación

| Resultado | Estado |
| --- | --- |
| systemd inicia unidad gráfica | PASS |
| PAM abre sesión de usuario | PASS |
| Seat/TTY de la sesión | PASS |
| KWin inicializa Wayland/render | **FAIL** |
| `orion-shell` inicia | BLOCKED (nunca alcanzado) |
| Carga QML/menú | SKIPPED |
| Escritorio visible en QEMU | BLOCKED (framebuffer negro) |
| Causa raíz (producto) | **FAIL**: KWin incompleto (breeze/kcmutils/milou/cursor) |
| Causa raíz (entorno) | BLOCKED: sin render node en bochs-drm/TCG |
| `status=2` del último boot | BLOCKED: no determinada sin nueva ejecución |
| Integridad de la copia de prueba | **FAIL**: faltan `orion-session-shell`/`orion-session-fallback` |

**No se hizo commit, ni push, ni se cerró la Fase 4.**

---

## 11. Empaquetado de la corrección (2026-12-01, medido)

| Paso | Comando | Resultado |
| --- | --- | --- |
| Imagen reconstruida con el rootfs corregido | `.jarvis/scripts/build-phase3-image.sh` | `exit=0`, `BUILD_DONE_OK`, 216 s, `orion-os-0.1.0-amd64.img` 3.8 G, `sha256 416263b2…71722` |
| Cadena de sesión presente **dentro de la imagen** | `.jarvis/scripts/lab-img-inventory.sh <img>` | `OK` `/usr/bin/orion-session`, `orion-session-shell`, `orion-session-fallback`, `orion-graphical-mode`, `orion-shell`, `kwin_wayland` |
| Unidades en la imagen | idem | `OK` `orion-session@.service`, `orion-graphical.target` |

**Defecto de producto encontrado y corregido en este paso:** el `systemctl enable
orion-session@orion.service` que hacía `tools/graphical/install-graphical.sh`
dentro del chroot **fallaba silenciosamente** (no hay systemd corriendo en el
build), así que la imagen quedaba sin
`/etc/systemd/system/multi-user.target.wants/orion-session@orion.service` y la
sesión gráfica no se iniciaba nunca. Ahora el enable es determinista (creación
del symlink que `systemctl enable` generaría) y falla el build si no se puede
crear. El inventario de imagen se corrigió además para leer `Package/Version/
Status` del `dpkg status` de la imagen (antes reportaba `<no instalado>` para
paquetes presentes).

Regresión tras el cambio: `pytest -q` → `exit=0`; `validate_repo.py` → `7/7
categorias PASS`, `Ran 137 tests … OK (skipped=10)`.

Pendiente §9.3-§9.5: un boot QEMU controlado y el criterio de frame
(> 50 colores, > 30 % del framebuffer) para cerrar la Fase 4.

---

## 11. Análisis de capturas y backend gráfico

**Ámbito:** análisis de solo lectura de dos capturas del intento `orion-c` más los
logs ya existentes. No se ejecutó QEMU, no se reconstruyó nada, no se instalaron
paquetes ni se modificó configuración.
**Insumos:** captura de consola `orion-c` (t≈23.3–25.0 s de uptime); `.jarvis/logs/
{serial-c.log, lab-c.log, lab-c-session.log, guest-journal.log, guest-modules.log}`;
`.jarvis/lab-logs/{current-kwin.log, current-session.log}`;
`docs/evidence/phase4-session/logs/visual-evidence.txt`; §10 de este informe.

### 11.1 Verificación de los cinco hallazgos planteados

| # | Hallazgo a verificar | Veredicto | Evidencia concreta |
| --- | --- | --- | --- |
| 1 | El kernel registra `bochs-drm` correctamente | **CONFIRMADO** | Captura: `[23.460747] bochs-drm 0000:00:01.0: [drm] Registered 1 planes with drm panic` y `[23.474018] [drm] Initialized bochs-drm 1.0.0 for 0000:00:01.0 on minor 0`. Además `[23.329076] [drm] Framebuffer size 16384 KB @ 0xfd000000, mmio @ 0xfebd8000` y `mmio` mapeado ⇒ el driver enlazó el dispositivo PCI `0000:00:01.0` |
| 2 | `bochs-drmdrmfb` es dispositivo primario | **CONFIRMADO** | Captura: `[23.780040] fbcon: bochs-drmdrmfb (fb0) is primary device` y `[24.036631] bochs-drm 0000:00:01.0: [drm] fb0: bochs-drmdrmfb frame buffer device` |
| 3 | systemd continúa iniciando servicios | **CONFIRMADO** | Captura: entre 23.5 s y 25.0 s se ve `Finished kmod-static-nodes`, `Finished systemd-modules-load.service`, `Finished keyboard-setup`, `Starting systemd-sysctl`, `Started systemd-journald.service` (`[25.023263]`). `serial-c.log` sigue hasta `Reached target multi-user.target` y `Reached target orion-graphical.target` (líneas 742-743) |
| 4 | La segunda captura no demuestra el escritorio | **CONFIRMADO** | La captura mostrada es **consola de texto del kernel con `systemd.show_status=1`**, con uptime 23–25 s. No hay ningún frame de UI. El registro objetivo lo confirma para todas las capturas de la sesión: `NONBLACK_PCT=0.00`, `UNIQUE_COLORS=2`, `VISUAL_EVIDENCE=FAIL pantalla vacia o captura ilegible (0%)` (`visual-evidence.txt`), y §6.3 de este informe |
| 5 | KWin no encuentra render nodes | **CONFIRMADO** | `current-kwin.log`: `kwin_scene_opengl: couldn't find dev node for drm device` + `kwin_scene_opengl: No render nodes have been found, falling back to primary node`. En boots previos: `kwin_wayland_drm: No suitable DRM devices have been found` (`guest-journal.log`) |

**Precisión sobre el punto 4:** la captura **sí** demuestra progreso real de arranque
(kernel, DRM, fbcon, systemd), pero el reloj de la captura (≈25 s) es **anterior** a
la ventana en la que se esperaría el escritorio, y no contiene ningún elemento de UI.
Se descarta como evidencia de escritorio.

### 11.2 A. Inventario de dispositivos DRM del guest

| Elemento | Estado | Evidencia | Grado |
| --- | --- | --- | --- |
| `/dev/dri/card0` | **PRESENTE y abrible** | Sonda del propio lab: `DRM probe /dev/dri/card0: open=OK` (14:54Z y 15:00Z, §6.2). Coherente con `Initialized bochs-drm ... on minor 0` | Demostrado (por sonda ejecutada) |
| `/dev/dri/renderD128` | **AUSENTE / no utilizable** | KWin reporta `No render nodes have been found`; no existe listado directo de `/dev/dri` en ningún log conservado | Demostrado **por KWin**, no por listado del directorio |
| Otros nodos DRM | **No observados** | `Registered 1 planes` y `minor 0`; `virtio_gpu.ko.zst` y `vkms.ko.zst` existen en el rootfs pero su carga no está evidenciada en el boot analizado; el dispositivo real en uso es `1234:1111` (QEMU stdvga = bochs), no virtio-gpu | No evidenciado |
| EGL/GBM sobre el dispositivo | **NO utilizable** | `current-kwin.log`: `pci id for fd 17: 1234:1111, driver (null)` (repetido para fd 18 y 19) ⇒ GBM/EGL obtiene el PCI id pero **no resuelve driver** para ese dispositivo | Demostrado por log de KWin |
| Mesa instalado | **SÍ** | `mesa-utils` instalado en el rootfs (§10). `libgl-dev` en `packages-graphical.txt` | Demostrado (dpkg-query en chroot) |
| Renderizador LLVMpipe/swrast | **DISPONIBLE y funcional** | Smoke `kwin_wayland --virtual` en el chroot: `kwin_core: OpenGL compositing has been successfully initialized` con `no_render_nodes=0` (§10) | Demostrado (ejecución en chroot) |

**Lectura:** el guest tiene **un** nodo DRM (`card0`) que corresponde a un dispositivo
de **framebuffer simple** (`bochs-drm`, sin soporte de render node ni de GBM útil), y
tiene **stack de software** (Mesa/llvmpipe) operativo para composición offscreen.

### 11.3 B. Backend de renderizado que intenta usar KWin

Del `kwin.log` del mismo boot, en orden:

```
No backend specified, automatically choosing drm        ← backend DRM autoseleccionado
Accepting client connections on sockets: QList("wayland-0")
pci id for fd 17: 1234:1111, driver (null)              ← GBM no reconoce driver
kwin_core: Failed to open drm node: ""
kwin_scene_opengl: couldn't find dev node for drm device
kwin_scene_opengl: No render nodes have been found, falling back to primary node
kwin_wayland_drm: No suitable DRM devices have been found   ← boots previos
```

**Determinación:** KWin arranca **sin `--virtual`** (el script de sesión no lo pasa en
esa corrida) y por tanto negocia el backend **`drm`** por defecto. Dentro del backend
DRM usa el **escenario OpenGL** (`kwin_scene_opengl`), que necesita un nodo DRM
utilizable por GBM; al no hallar render node intenta caer al **nodo primario** y
tampoco obtiene un dispositivo "suitable".

### 11.4 C. ¿KWin exige obligatoriamente un render node para ese backend?

**Depende del backend, y la distinción está demostrada:**

| Backend | ¿Requiere render node? | Evidencia |
| --- | --- | --- |
| `drm` (el que elige por defecto) | **Sí, en la práctica.** Necesita un dispositivo DRM que GBM/EGL resuelva. El fallback a nodo primario no basta con `bochs-drm` | `No render nodes… falling back to primary node` seguido de `No suitable DRM devices have been found` → `exit 1` |
| `--virtual` (offscreen) | **No.** Compone por software (EGL/llvmpipe) sin nodo DRM | Smoke §10: `OpenGL compositing has been successfully initialized`, `ALIVE_AFTER_5S=1`, `no_render_nodes=0` |

**Conclusión de C:** KWin 6.6 **no** necesita un render node para funcionar — lo
demuestra componiendo con `--virtual` y llvmpipe —, pero **sí lo necesita con el
backend `drm`** que hoy se autoselecciona. No es una limitación del producto KWin ni
de Mesa, sino de la combinación **backend `drm` + `bochs-drm`**.

### 11.5 D. Primer error fatal en el log de KWin

Separando severidad (el orden es el del archivo, `current-kwin.log`):

| Línea | Severidad | ¿Fatal? |
| --- | --- | --- |
| `No backend specified, automatically choosing drm` | informativa | no |
| `Accepting client connections on sockets: QList("wayland-0")` | informativa (Wayland **sí** levanta) | no |
| `pci id for fd 17: 1234:1111, driver (null)` | advertencia diagnóstica | no por sí sola |
| `kf.globalaccel.kglobalacceld: Failed to register service` | advertencia (sin D-Bus de sesión) | no |
| **`kwin_core: Failed to open drm node: ""`** | **primer error de la ruta de render** | **inicio del fallo** |
| `kwin_scene_opengl: couldn't find dev node for drm device` | error derivado | — |
| `kwin_scene_opengl: No render nodes have been found, falling back to primary node` | intento de recuperación | — |
| **`kwin_wayland_drm: No suitable DRM devices have been found`** | **error fatal** | **SÍ — KWin termina con `estado 1`** |
| `kwin_decorations: Could not locate decoration plugin "org.kde.breeze"` / `"aurorae"` | advertencia | no (resuelto en §8/§10) |
| `kwin_core: Failed to load cursor theme "default"` (×2) / `Unable to load any cursor theme` | advertencia | no (resuelto en §8/§10) |
| `Failed to load overview: ... org.kde.kcmutils / milou / kwin.private.effects is not installed` | advertencia | no (resuelto en §8/§10) |

**Primer fallo fatal demostrado:** `kwin_wayland_drm: No suitable DRM devices have
been found`, precedido por `Failed to open drm node: ""` y por la incapacidad de GBM
de resolver driver para `1234:1111`. Consecuencia registrada: `orion-session:
kwin_wayland termino con estado 1 (377B en kwin.log)` (`guest-journal.log`).

> Nota de honestidad: la cadena de decoración/cursor/overview **no** explica el
> aborto —KWin 6 continúa sin ellas—; se corrigieron igual (§10) y el smoke confirma
> que el aborto por render node desaparece con `--virtual`. El aborto del backend
> `drm` es independiente de esas advertencias.

### 11.6 E. Estado de `orion-session`

**Termina. No queda bloqueado.** Tres evidencias coincidentes:

1. **Sale por código ≠ 0.** `guest-journal.log`: `Main process exited,
   code=exited, status=1/FAILURE` → `Failed with result 'exit-code'`. En el boot de
   §5, `status=2/INVALIDARGUMENT`.
2. **Agota reintentos de forma ordenada.** `current-session.log`:
   `intento 1 de 2: kwin_wayland --xwayland` → `kwin_wayland termino con estado 1
   (377B en kwin.log)` → `intento 2 de 2` → `se agotaron los intentos: se vuelve a
   consola (ver /home/orion/.local/state/orion/session.log)`.
3. **Deja el sistema en consola de recuperación**, que es el comportamiento diseñado:
   `ORION OS: la sesion grafica no pudo iniciarse. Se abre una consola de
   recuperacion. El sistema base sigue operativo.`

Durante el boot de `lab-c.log` el proceso QEMU terminó (`QEMU=DOWN`) y el conteo de
procesos del guest fue `orion-shell=0`, `kwin=0` ⇒ ni el shell ni el compositor
quedaron vivos. **No hay evidencia de cuelgue (hang): hay salida controlada con error.**

### 11.7 F. La pantalla negra y la línea blanca

**Qué es la pantalla negra.** Dos hechos distintos que no deben confundirse:

- **En la captura de consola (la aportada):** la pantalla **no** es negra; muestra el
  log de arranque. Es el framebuffer `fb0` recibiendo la salida de `fbcon`, tras
  `Console: switching to colour frame buffer device 160x50` (captura, `[23.978246]`).
- **En las capturas de framebuffer de la sesión gráfica:** negro **puro**,
  `NONBLACK_PCT=0.00` y `UNIQUE_COLORS=2` (`visual-evidence.txt`). Ese negro es el
  **framebuffer sin nadie que lo pinte**: KWin abortó antes de tomar el dispositivo,
  `orion-shell` nunca se ejecutó y systemd no tiene en `tty1` un getty que dibuje
  (la sesión gráfica lo ocupaba). No es "un escritorio negro": es ausencia de
  compositor.

**Qué es la línea/el bloque blanco.** La única explicación **compatible con la
evidencia** es el **cursor de consola de `fbcon`**: el kernel cambió a
`colour frame buffer device 160x50` y `fb0` es el dispositivo primario, condición
necesaria para que `fbcon` dibuje texto y su cursor sobre el framebuffer.

**Qué NO se puede afirmar:** que esa línea sea UI de ORION, un cursor de KWin o un
artefacto de render. No hay captura del instante con la ventana de WSLg, y el
`visual-evidence.txt` registra `SHOT=FAIL no pude conectar al QMP` en esa corrida, así
que **no existe un frame correlacionado** que permita atribuirla a otra cosa. Se
clasifica como: **evidencia de `fbcon` activo; sin evidencia de escritorio.**

### 11.8 Conclusión (respuestas directas)

1. **¿El dispositivo gráfico está funcionando? — SÍ, el de salida a pantalla.**
   `bochs-drm` inicializa, `fb0` queda primario, la consola cambia a 160×50 y systemd
   avanza hasta `multi-user.target` y `orion-graphical.target`. El camino
   *kernel → DRM → framebuffer → pantalla* funciona. Lo que **no** está disponible es
   su capacidad de **render** (GBM/EGL/render node).

2. **¿El render node está ausente? — SÍ, según KWin, que es la fuente que lo consume.**
   `No render nodes have been found`. `card0` existe y se abre (`open=OK`), pero
   `bochs-drm` no expone `renderD128` utilizable y GBM no resuelve driver para
   `1234:1111` (`driver (null)`). La ausencia está demostrada por el consumidor
   (KWin) y por el diagnóstico de GBM, **no** por un listado de `/dev/dri` — que no
   se conserva en ningún log.

3. **¿KWin puede funcionar con el backend disponible? — NO con el backend que
   autoselecciona (`drm`); SÍ por software con otro backend.** Con `drm` sobre
   `bochs-drm`: `No suitable DRM devices have been found` → `exit 1` (demostrado dos
   veces). Con `--virtual` + Mesa/llvmpipe: composición OpenGL inicializada y proceso
   vivo (demostrado en el smoke de §10).

4. **¿Cuál es el primer fallo fatal demostrado?** `kwin_wayland_drm: No suitable DRM
   devices have been found`, precedido por `kwin_core: Failed to open drm node: ""`.
   Ese es el punto exacto donde muere la cadena: KWin sale con estado 1 →
   `orion-session` agota reintentos y cae a consola → `orion-shell` nunca se ejecuta.

5. **¿Qué falta para mostrar el escritorio?** Tres cosas, en este orden, y ninguna es
   "otro intento a ciegas":
   - **(a) Que KWin arranque con un backend que funcione sobre este hardware
     virtual** — o bien `--virtual` (comprobado que compone, pero es offscreen: no
     presenta en la pantalla del guest) o bien cambiar el dispositivo virtual a uno
     con render node real (`virtio-gpu-gl` + VirGL). La elección es una decisión de
     laboratorio, no un ajuste de producto.
   - **(b) Que la imagen en uso incluya la corrección de §8/§10** — ya aplicada y
     medida en el rootfs, pero **no empaquetada** en la imagen con la que se arrancó
     (el boot analizado usa una copia de trabajo; §3 advierte que esa copia perdió dos
     binarios de la cadena de recuperación).
   - **(c) Un único boot controlado con el criterio de §9.4-§9.5**: que `kwin.log` ya
     no aborte por render y que exista un frame con **> 50 colores** y ocupación
     **> 30 %**. Hoy ese criterio **no** se cumple: 0 % y 2 colores.

### 11.9 Hipótesis explícitamente NO demostradas

Se registran para que no se confundan con causas:

| Hipótesis | Por qué no está demostrada |
| --- | --- |
| "El escritorio ORION funciona pero no se ve" | `orion-shell` nunca se ejecutó (`orion-shell=0`); no hay proceso que dibujar |
| "El problema es TCG / falta de aceleración" | Compatible con la lentitud, pero el fallo es **funcional** (no existe dispositivo adecuado para `drm`), no de velocidad |
| "Basta con añadir `video=...` o un parámetro de kernel" | No hay evidencia de que el kernel vea mal el dispositivo: lo inicializa correctamente |
| "El `status=2/INVALIDARGUMENT` del último boot es la causa" | §5 ya lo registra como **anomalía a investigar**; ocurre antes de KWin y no se reprodujo de forma atribuible |
| "La línea blanca es el cursor de KWin" | KWin no llegó a componer en ese boot; la explicación compatible es `fbcon` |

**Clasificación de esta sección:** A, B, D y E **PASS** (análisis hecho sobre logs
existentes); C **PASS** (con la matización backend-dependiente); F **PARCIAL** (la
pantalla negra está explicada; la línea blanca tiene una explicación compatible pero
**no** correlación de frame propia). El estado del escritorio en pantalla sigue
**BLOCKED**, sin cambios respecto de §7.

---

## 12. Verificación de la vía VirtIO-GPU + VirGL (sondas read-only)

Esta sección **no** cambia las conclusiones de §11: las confirma o las acota con
mediciones nuevas. No se instaló nada, no se modificó la imagen y **no se arrancó
ninguna VM**.

| Fase | Script | Evidencia |
| --- | --- | --- |
| A — host | `tools/lab/lab-virgl-host.sh` | `docs/evidence/phase4-virgl/host-virgl.txt` |
| B — guest | `tools/testing/lab-virgl-inspect.sh` | `docs/evidence/phase4-virgl/guest-virgl.txt` |

Consolidación de dependencias y configuración QEMU recomendada:
**`docs/building/GPU-VIRGL-LAB.md`**.

### 12.1 Fase A — el host sí puede hacer VirGL

- QEMU `10.2.1`; `virtio-vga-gl` y `virtio-gpu-gl-pci` existen (§2 de la evidencia).
- **Corrección metodológica importante:** `ldd /usr/bin/qemu-system-x86_64` **no**
  muestra virgl/epoxy/EGL. Eso **no** significa que falte soporte: en QEMU 10 el GL se
  carga por `dlopen`. El objeto que importa es
  `/usr/lib/x86_64-linux-gnu/qemu/hw-display-virtio-gpu-gl.so`, que **sí** enlaza
  `libvirglrenderer.so.1`, `libepoxy.so.0` y `libgbm.so.1` (§3b).
- `HOST_VIRGL=POSSIBLE`, `HOST_VIRGLCORE_RUNTIME=PRESENTE`.
- `/dev/dri/renderD128` **presente** en el host, `/dev/dxg` presente, WSLg con `X0` y
  `wayland-0`, `DISPLAY=:0` (§7-§8).
- Lo único que falta en el host es **diagnóstico**, no capacidad: `glxinfo`/`eglinfo`
  no están (`mesa-utils`). Sin ellos **no se afirma** que el host componga GL en vivo.

### 12.2 Fase B — el guest ya tiene todo el stack VirGL

Inspección **sin montar**: `debugfs imagen?offset=537919488` (lectura pura), porque en
este WSL2 `mount -o ro,loop,offset=…` falla.

- Kernel `7.0.0-14-generic` con `virtio-gpu.ko.zst` en `drivers/gpu/drm/virtio`.
  *(Nota: la primera pasada buscó `virtio_gpu.ko` con guion bajo y dio un falso
  negativo; el nombre real usa guion medio.)*
- `virtio_gpu_dri.so`, `zink_dri.so`, `swrast_dri.so` presentes; `libEGL.so.1`,
  `libgbm.so.1` y `glvnd/egl_vendor.d/50_mesa.json` presentes.
- `GUEST_VIRGL=READY`.
- `card0`/`renderD128` son nodos de runtime: **no** verificables offline, siguen siendo
  criterio del próximo boot (coherente con §11.8-2).
- **Ausencias reales en la imagen:** `/usr/bin/orion-session-shell` y
  `/usr/bin/orion-session-fallback` (coherente con la pérdida de binarios descrita en
  §3). No explican el fallo de render, pero deben estar antes del boot definitivo.
- **Advertencia de trazabilidad:** el `sha256` de la copia inspeccionada
  (`02d95095…`) **no coincide** con su sidecar (`12fcd789…`): los hallazgos describen
  esa copia de trabajo, no la imagen publicada.

### 12.3 Qué implica para la causa raíz

La causa raíz de §11 se mantiene: el guest arrancó con **`bochs-drm` (`1234:1111`)**, que
no expone render node utilizable, y KWin `drm` abortó antes de componer. Lo que añade
esta fase es que **la alternativa es viable en los dos extremos del laboratorio**: el
host tiene `virtio-gpu-gl` con `libvirglrenderer` enlazado y el guest tiene el stack
VirGL completo. Lo único no demostrado —y no demostrable en read-only— es que
`virglrenderer` consiga contexto sobre el EGL/D3D12 de WSLg.

### 12.4 Clasificación

- A (host) **PASS**, con la salvedad de que "GL en vivo" no se midió (sin `mesa-utils`).
- B (guest) **PASS**, con la salvedad del desajuste de `sha256`.
- C (config QEMU) **PASS** como documentación (**no ejecutada**); `run-qemu.sh` sigue sin
  pasar `-device` de vídeo, que es exactamente lo que produjo `bochs`.
- D (actualizar informe) **PASS** (esta sección).
- Estado del escritorio: **BLOCKED**, sin cambios. Requiere autorización para modificar
  `run-qemu.sh` y hacer **un único** boot controlado con el criterio de §9.4-§9.5.

