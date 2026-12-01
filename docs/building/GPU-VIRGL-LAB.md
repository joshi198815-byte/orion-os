# GPU / VirGL en el laboratorio QEMU — dependencias y configuración recomendada

**Estado:** sólo lectura. En esta fase **no se instaló nada**, **no se modificó la
imagen** y **no se arrancó ninguna VM**. Todo lo que sigue proviene de dos sondas
read-only ejecutadas en el host WSL:

| Sonda | Script | Evidencia |
| --- | --- | --- |
| Fase A (host) | `tools/lab/lab-virgl-host.sh` | `docs/evidence/phase4-virgl/host-virgl.txt` |
| Fase B (guest) | `tools/testing/lab-virgl-inspect.sh` | `docs/evidence/phase4-virgl/guest-virgl.txt` |

Reproducir:

```bat
.jarvis\scripts\wsl-run.cmd tools/lab/lab-virgl-host.sh
.jarvis\scripts\wsl-run.cmd tools/testing/lab-virgl-inspect.sh
```

La Fase B **no monta** la imagen: usa `debugfs imagen?offset=537919488` (lectura pura).
Motivo: en este WSL2 `mount -o ro,loop,offset=…` falla con
`cannot mount /dev/loop0 read-only`.

---

## 1. Host (WSL2 Ubuntu 26.04.1, kernel 6.18.58.1-microsoft-standard-WSL2)

| Pieza | Estado | Evidencia en `host-virgl.txt` |
| --- | --- | --- |
| QEMU | `10.2.1 (Debian 1:10.2.1+ds-1ubuntu3.3)` | §1 |
| Device `virtio-vga-gl` / `virtio-gpu-gl-pci` | existe | §2, 55-56 propiedades |
| Enlazado del **binario** `qemu-system-x86_64` | **sin GL** (esperado) | §3: `none` virgl/epoxy/EGL |
| Módulo `qemu/hw-display-virtio-gpu-gl.so` | **enlaza `libvirglrenderer.so.1`, `libepoxy.so.0`, `libgbm.so.1`** | §3b |
| Módulos `ui-gtk.so`, `ui-egl-headless.so`, `ui-opengl.so` | enlazan `libepoxy` (y `gbm`) | §3b |
| Runtime `libvirglrenderer.so.1` | PRESENTE | §4, `ldconfig -p` |
| `libvirglrenderer-dev` (`pkg-config`) | no instalado | §4 |
| Drivers DRI del host | incluyen `virtio_gpu_dri.so`, `zink_dri.so`, `d3d12_dri.so`, `swrast_dri.so` | §5 |
| `/dev/dri/renderD128` | **PRESENTE** | §7 |
| `/dev/dxg` (D3D12 de WSL) | PRESENTE | §7 |
| WSLg | `/mnt/wslg`, `X0`, `wayland-0` presentes | §7 |
| `DISPLAY` / `WAYLAND_DISPLAY` | `:0` / `wayland-0` | §8 |
| `glxinfo` / `eglinfo` | **AUSENTES** (`mesa-utils`) | §5 |
| Backends de display | `gtk`, `sdl`, `egl-headless` disponibles | §6 |

**Conclusión Fase A:** `HOST_VIRGL=POSSIBLE`. En QEMU 10 el binario principal no
enlaza GL (se carga por `dlopen`), así que `ldd qemu-system-x86_64` **no** es prueba
de nada: la prueba es el módulo `hw-display-virtio-gpu-gl.so`, que sí enlaza
`libvirglrenderer`. Con `renderD128` y `/dev/dxg` presentes, virglrenderer tiene con
qué crear contexto (EGL/D3D12 de WSLg).

**Límite de esta fase:** sin `glxinfo`/`eglinfo` **no se puede afirmar** que el host
componga GL en vivo; sólo que las piezas de enlace están.

---

## 2. Guest (imagen `orion-os-test.img`, inspección offline)

| Pieza | Estado | Evidencia en `guest-virgl.txt` |
| --- | --- | --- |
| Kernel en la imagen | `7.0.0-14-generic` | §1 |
| `virtio-gpu.ko.zst` en `drivers/gpu/drm/virtio` | PRESENTE | §1 |
| `drm/bochs` | sin carpeta (ya no hay módulo bochs) | §1 |
| `drm/vkms` | PRESENTE | §1 |
| `virtio_gpu_dri.so` (Mesa VirGL guest) | PRESENTE | §2 |
| `zink_dri.so` (Vulkan-on-GL) | PRESENTE | §2 |
| `libEGL.so.1`, `libgbm.so.1` | PRESENTES | §4 |
| `libGLESv2.so.2` | **AUSENTE** (runtime GLES de Mesa) | §4 |
| `glvnd/egl_vendor.d/50_mesa.json` | PRESENTE | §5 |
| `/usr/bin/kwin_wayland`, `orion-session`, `orion-shell` | PRESENTES | §6 |
| `/usr/bin/orion-session-shell` | **AUSENTE** | §6 |
| `/usr/bin/orion-session-fallback` | **AUSENTE** | §6 |
| Entradas `kwin_wayland_{drm,virtual}.so` en `qt6/plugins` | **no listadas** | §5 |

**Conclusión Fase B:** `GUEST_VIRGL=READY` (kernel + DRM virtio-gpu + DRI VirGL +
zink + EGL + GBM). `card0`/`renderD128` son nodos de runtime y **no** se pueden
verificar offline: son criterio del próximo boot.

**Advertencia sobre la copia:** el `sha256` de la imagen inspeccionada
(`02d95095…`) **no coincide** con el sidecar (`12fcd789…`). Los hallazgos describen
**esta copia de trabajo**, no la imagen publicada.

---

## 3. Dependencias faltantes consolidadas (NO instaladas)

Consolidación de las dos fases. Nada de esta lista se instaló.

### 3.1 Host

| Falta | Impacto | Necesidad |
| --- | --- | --- |
| `mesa-utils` (`glxinfo`, `eglinfo`) | no se puede medir GL/EGL del host en vivo | **sólo diagnóstico**; no bloquea el boot |
| `libvirglrenderer-dev` | no hay `pkg-config virglrenderer` | **no** es necesario: el runtime `libvirglrenderer.so.1` ya está y es lo que `dlopen`-ea el módulo GL |

### 3.2 Guest (imagen)

| Falta | Por qué importa | Dónde se exige |
| --- | --- | --- |
| `/usr/bin/orion-session-shell` | es el runner de la cadena de sesión que `orion-session` invoca | `tools/graphical/install-graphical.sh`, `tools/graphical/verify-graphical.sh`, `tests/unit/test_desktop.py` |
| `/usr/bin/orion-session-fallback` | consola de recuperación cuando la sesión gráfica falla | ídem |
| `libGLESv2.so.2` (runtime Mesa GLES) | el backend VirGL de KWin enlaza GLES; sin runtime queda swrast | **corregido en el layer**: `platform/system-base/config/packages-graphical.txt` declara ahora `libgl1`, `libegl1`, `libgles2`, `libglx-mesa0`, `libegl-mesa0`, `libgl1-mesa-dri` y `mesa-vulkan-drivers` |
| plugins `kwin_wayland_{drm,virtual}.so` no listados en `qt6/plugins` | si de verdad faltan, KWin no puede elegir backend | **a confirmar**: `kwin_wayland` existe y en el boot previo llegó a ejecutarse, así que es probable que la ruta del listado no sea la real (`plugins/kf6/kwin/...`) |

Ninguna de estas ausencias explica por sí sola el fallo de render; la causa raíz
demostrada sigue siendo que el guest arrancó con **`bochs-drm` (1234:1111)**, que no
expone render node utilizable (ver `PHASE4-ROOT-CAUSE-REPORT.md` §11).

---

## 4. Configuración QEMU recomendada (documentada, **NO ejecutada**)

### 4.1 Qué hace hoy el laboratorio

`tools/build/run-qemu.sh` **no** pasa `-vga` ni `-device` de vídeo: QEMU usa su
default (`stdvga`/`bochs`). Eso coincide exactamente con la evidencia del informe:
dispositivo PCI `1234:1111`, `bochs-drm`, `fb0` primario **sin render node**.

### 4.2 Opción A — GL real con VirtIO-GPU (recomendada)

```sh
qemu-system-x86_64 \
  -enable-kvm 2>/dev/null || true \
  -m 4096 -smp 4 \
  -device virtio-vga-gl \
  -display gtk,gl=on \
  -drive file=<rootfs>.img,if=virtio,format=raw \
  ...
```

- `virtio-vga-gl` es el alias PCI de `virtio-gpu-gl-pci` (probado existente en Fase A §2).
- `virtio-vga-gl` **no acepta** `gl=<bool>`: el preflight (`preflight-virgl.txt`,
  `FAIL DEVICE_GL`) confirma que QEMU 10.2.1 no expone esa propiedad en el
  dispositivo. El contexto GL lo crea el **backend de display** (`-display
  gtk,gl=on` / `egl-headless`), que carga `libvirglrenderer` vía el módulo
  `hw-display-virtio-gpu-gl.so`.
- Si no hay ventana del host o se quiere desacoplar la UI, `-display egl-headless` +
  `-vnc :1` (backend `egl-headless` disponible, Fase A §6).
- Con 3D habilitado, `virtio_gpu` del kernel (presente en la imagen, Fase B §1) debe
  crear **`/dev/dri/renderD128`**, que es justo lo que KWin reporta ausente hoy.

### 4.3 Opción B — VirtIO-GPU sin GL (fallback intermedio)

`-device virtio-gpu-pci -display gtk` (sin `gl=on`). Da DRM `virtio_gpu` y `card0`,
pero **sin** contexto 3D ⇒ sigue sin render node utilizable para KWin. Sólo sirve para
separar "¿es el dispositivo?" de "¿es virglrenderer?".

### 4.4 Opción C — sin cambiar hardware virtual

Mantener `bochs` y forzar `kwin_wayland --virtual`. Ya demostrado que compone por
software, pero es **offscreen**: no presenta en la pantalla del guest. No resuelve el
objetivo.

### 4.5 Riesgo específico de este host

virglrenderer tendrá que crear contexto sobre EGL/D3D12 de WSLg (no hay GPU passthrough;
`d3d12_dri.so` presente). Es el punto más probable de fallo y **sólo se sabrá con un
boot**. No hay forma read-only de demostrarlo.

---

## 5. Criterio de éxito del próximo boot (ya definido en el informe, §9.4-§9.5)

1. `kwin.log` sin `No suitable DRM devices have been found` ni `No render nodes have
   been found`.
2. `/dev/dri/renderD128` existe dentro del guest.
3. Frame capturado con **> 50 colores** y ocupación **> 30 %**
   (hoy: `UNIQUE_COLORS=2`, `NONBLACK_PCT=0.00`).
4. `orion-shell` con PID vivo.

---

## 6. Lo que esta fase NO hizo

- No instaló paquetes (ni en el host ni en la imagen).
- No modificó la imagen ni `run-qemu.sh`.
- No arrancó QEMU: la configuración de §4 es una **recomendación documentada**, no una
  ejecución.

Cambiar `run-qemu.sh` y lanzar el boot controlado requiere autorización expresa
(decisión de laboratorio, informe §11.8-5).
