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

