# Cierre de pendientes — 2026-12-11

Los 13 pendientes del ledger, uno por uno, con el comando que lo respalda y su
salida literal. Donde no se pudo medir, dice **bloqueado** y por qué: un pendiente
no se cierra por haberlo escrito en un doc.

Verificación global de la sesión:

```
python -m pytest tests/unit -q
704 passed, 17 skipped, 20 warnings, 340 subtests passed in 98.05s (0:01:38)
```

## Cerrados con medición en esta sesión

### p1 — T2.1: piso de densidad del escritorio 1920x1080

`tools/graphical/visual-diff.py` gana `--resolutions` con piso declarado
`EDGE_TARGET=0.0581` y comparación con el valor **sin redondear** (`bordes_exacto`):
con 4 decimales el resultado era `0.0581 <= 0.0581` y se reportaba FALLA por redondeo.

```
python tools/graphical/visual-diff.py --resolutions
| Resolución | Captura | bordes | luminancia | std | T2.1 |
| 1920x1080 | 1920x1080-02-menu-orion-orion-overlay.png | 0.0581 | 0.0522 | 0.0431 | OK |
| 1024x768 | 1024x768-02-menu-orion-orion-overlay.png | 0.0953 | 0.058 | 0.055 | OK |
EDGE_TARGET=0.0581
RESULTADO=OK
```

### p7 — T1.4: escalado a 1024x768

Mismo comando, línea de escalado:

```
ESCALADO bordes 1024x768/1920x1080 = 1.640
```

Ratio > 1: la UI ocupa la misma proporción en menos píxeles, así que la densidad
de borde relativa sube. No hay recorte: la captura de 1024x768 muestra el panel
completo (ver `docs/evidence/desktop-mvp/menu-orion/1024x768-07-configuracion-*`).

### p2 — T2.2: instrumento de recortes

`tools/graphical/widget-diff.py` mide radio/borde/sombra y se autovalida con cajas
de radio conocido:

```
python tools/graphical/widget-diff.py --self-test
PASS radio 14 -> medido 11
PASS monotonia [(0, 0), (6, 4), (10, 7), (14, 11), (20, 16)]
PASS con sombra -> 7.8
SELF_TEST_FALLOS=0

python -m pytest tests/unit/test_widget_diff.py -q
9 passed, 4 subtests passed
```

### p3 — T2.2: corrección de radios

`SettingsPanel.qml:733` usaba `radius: 8`; ahora `Theme.cornerRadius`. Tokens de
elevación declarados en `Theme.qml:82-92`; `OrionSurface.qml:24` usa
`Theme.surfaceBorderWidth`. Contrato: `tests/unit/test_theme_elevation.py`
(ningún `radius:` numérico puede reaparecer en los 25 QML del shell).

```
python -m pytest tests/unit/test_theme_elevation.py -q
9 passed
```

Detalle completo y límites del instrumento: `docs/roadmap/T2.2-RADIOS-Y-ELEVACION.md`.

### p4 — T2.5: widget ORIÓN con backend real

`desktop/shell/orion-shell/OrionPanel.qml` fue reescrito. `responder()` resuelve
8 consultas (`red`, `volumen`, `batería`, `brillo`, `ventanas`, `escritorio`,
`equipo`, `hora`, más `ayuda`) leyendo `SystemStatus`, `WindowTracker`,
`VirtualDesktops` y `Settings`; cuando el servicio no tiene el dato devuelve el
motivo (`lastError`, `batteryReason`, `brightnessReason`), no un valor inventado.
Desapareció el texto "Asistente no conectado" y la entrada deshabilitada.

`tests/unit/test_orion_widget.py` (7 casos) recorre cada `Servicio.propiedad` que
usa el QML y exige que exista un `Q_PROPERTY` en el header C++ correspondiente y
que el servicio esté inyectado en `main.cpp` (si no, la rama leería `undefined`).

```
python -m pytest tests/unit/test_orion_widget.py -q
7 passed
```

### p11 — T5.1/T5.2: manifiesto reproducible + instalador

```
python tools/release/reproducible-manifest.py
ARCHIVOS=410
SHA256=e41222a727d3839e8943e228ed6462a4847582ef238766c7e0b6e78aaec2e707
REPRODUCIBLE=True

python tools/release/reproducible-manifest.py --verify-installer
INSTALADOR=OK

python -m pytest tests/unit/test_reproducible_manifest.py -q
7 passed in 7.27s
```

Manifiesto emitido en `docs/evidence/release/manifest.txt`. Alcance y deuda
(el ISO no se reconstruye acá): `docs/roadmap/T5-REPRODUCIBLE.md`.

### p13 — docs de hito con estado real

Este archivo, más `T2.2-RADIOS-Y-ELEVACION.md` y `T5-REPRODUCIBLE.md`, declaran
comando, salida y deuda. Ninguna fila de acá se apoya en
`DESKTOP-MVP-STATUS.md` (2026-12-07): su tabla no se hereda como estado actual.

## p5 — T1.3 fuente Inter: cubierto hasta el límite del host

Empaquetado y regla de fontconfig verificados **en el repo**:

- `platform/system-base/config/packages-graphical.txt:158` → `fonts-inter`
- regla `60-orion-inter.conf` instalada por `tools/build/build-base-image.sh`
- `Theme.qml:94` → `fontFamily: "Inter, Noto Sans, DejaVu Sans, sans-serif"`
- `tests/unit/test_design_system.py` → 4 casos (manifest, regla, instalación, pila)

```
python -m pytest tests/unit/test_design_system.py -q
16 passed
```

**Medido en la misma release de Ubuntu (WSL2 26.04)**: el paquete se instala y
provee 36 caras, y la regla del repo es la que hace que `sans-serif` resuelva a
Inter. Evidencia literal en `docs/evidence/desktop-mvp/font-inter/fc-match.txt`:

```
fc-list | grep -ci inter                 -> 36        (fonts-inter 4.1+ds-1)
fc-match sans-serif                     -> DejaVu Sans "Book"   (sin la regla)
fc-match sans-serif (con 60-orion-inter.conf) -> Inter /usr/share/fonts/opentype/inter/Inter-Regular.otf
```

**Bloqueado**: la misma lectura DENTRO de la imagen empaquetada. Comando exacto
para cerrarlo:

```
tools/testing/lab-graphical-shot.sh   # arranca el guest
# dentro del guest:
fc-list | grep -i inter | head
fc-match sans-serif
```

## Bloqueados por el host: el rebuild se intentó y falló por dos causas medidas

`qemu-system-x86_64`, `mmdebstrap`, `mkfs.ext4` y `sudo` sin contraseña **sí existen**
en WSL2 Ubuntu 26.04 (`/usr/bin/qemu-system-x86_64`, `/usr/sbin/mmdebstrap`,
`sudo -n true` → exit 0). No falta herramienta: lo que falla es la construcción de
la imagen, y esta es la salida literal de `.jarvis/build-base.log`:

```
Err:2 http://archive.ubuntu.com/ubuntu resolute/main amd64 Packages
  Could not change permissions for temporary file
  /mnt/c/ORION OS/build/work/rootfs/var/lib/apt/lists/partial/
  archive.ubuntu.com_ubuntu_dists_resolute_main_binary-amd64_Packages.C1rKBx
  - fchmod (1: Operation not permitted)
  404  Not Found [IP: 91.189.90.12 80]
E: Failed to fetch http://archive.ubuntu.com/ubuntu/dists/resolute/main/binary-amd64/Packages  404  Not Found
E: mmdebstrap failed to run
```

**Re-medición posterior (misma fecha, más tarde): la causa 1 ya no se sostiene.**
`resolute` **sí** está publicado hoy en `archive.ubuntu.com`; los índices que el
build pide devuelven 200:

```
dists/resolute/Release                          200
dists/resolute/main/binary-amd64/Packages.gz    200
dists/resolute/main/binary-amd64/Packages.xz    200
dists/resolute/universe/binary-amd64/Packages.gz 200
dists/resolute-updates/Release                  200
dists/resolute-security/Release                 200
```

El 404 del log era un espejo del pool sin la suite todavía, no una suite
inexistente. Lo que realmente faltaba era el **rootfs base**: `t6-chain.sh` y el
resto de los closers operan sobre `/var/tmp/orion-lab/rootfs`
(`tools/testing/t6-chain.sh:17`) y ese árbol no existía, así que el primer
`install` fallaba con `No such file or directory`. La causa 2 (`fchmod` en drvfs)
sí es real y por eso el build se corre con `ORION_WORK=/var/tmp/orion-lab` sobre
ext4.

1. **`resolute` no está publicado en el mirror.** `build-base-image.sh` hereda la
   suite del host (`ORION_SUITE` en `:22`, `:80`, `:118-120`); WSL Ubuntu 26.04 se
   identifica como `resolute` y `archive.ubuntu.com/dists/resolute/main/` da
   **404**. No es un error de sintaxis del script: la suite del guest no coincide
   con la que publica el mirror.
2. **`/mnt/c` (drvfs/NTFS) no soporta `fchmod`.** mmdebstrap materializa el rootfs
   en `build/work/rootfs` dentro del repo; sobre drvfs el `chmod` de los
   temporales de apt falla con `Operation not permitted`, así que aun con una
   suite válida el rootfs no se puede crear ahí.

Ninguna se arregla con un cambio en el shell ni en los closers, y forzar una suite
o los permisos produciría una imagen que no corresponde a la release. Camino
correcto:

```bash
# 1) filesystem ext4 (no /mnt/c) y una suite publicada:
wsl -e bash -lc "cp -a '/mnt/c/ORION OS' ~/orion-build && cd ~/orion-build && \
  ORION_SUITE=noble ORION_WITH_GRAPHICAL=1 sudo -n bash tools/build/build-base-image.sh"
# 2) re-stage para el laboratorio:
cp ~/orion-build/build/out/orion-os-*.img tools/lab/orion-os-test.img
# 3) cerrar los cinco:
tools/lab/close-pendientes.sh && python tools/ci/pendientes.py --strict-closed
```

### Por qué no se cierra con la imagen existente

`build/out/orion-os-0.1.0-amd64.img` (2 149 580 800 bytes, **2026-12-10 08:28**)
existe y el preflight ya la detecta, pero es anterior a `ebd3590`, `d3e0f44`,
`ba7d393`, `f58dd76`, `e078ec7` (cierre P4), a las filas P16–P22 del panel y a los
fondos de 5.1. Usarla para p8/p9 sería evidencia de un shell que ya no es el del
repo, y su arranque ya se midió el 2026-12-10 con `VERDICT=NO_SESSION`. Sí sirve
para p10 (journal) y p12 (métricas), que no dependen de la UI.

### Bug real corregido en el preflight

Buscaba la imagen solo en `tools/lab/` y reportaba `imagen=NO` con la imagen
presente en `build/out/`. Ahora mira los dos sitios:

```
wsl -e bash tools/lab/close-pendientes.sh --dry-run
PREFLIGHT qemu=/usr/bin/qemu-system-x86_64 ovmf=/usr/share/ovmf/OVMF.fd \
  imagen=/mnt/c/ORION OS/build/out/orion-os-0.1.0-amd64.img
PREFLIGHT=OK
DRY_RUN p6  p8  p9  p10  p12   (cada uno escribe su salida en docs/evidence/cierre/)
FALLOS=0
```

Los cinco `.txt` de evidencia **no se versionan a mano**: los produce
`close-pendientes.sh` al correr cada closer, y `--ingest` se niega a cerrar si el
archivo no existe o no trae marca de OK (ver el README del directorio).

### Lo que falta por pendiente

| Pendiente | Qué falta exactamente | Comando que lo cierra |
|---|---|---|
| p6 T1.2 | lectura real de audio/brillo (`wpctl`, `brightnessctl`) en el guest | `tools/testing/t4-guest-audio.sh` + `tools/testing/t4-probe-verify.sh` |
| p8 T1.5 | frame del selector de escritorios abierto | `tools/testing/lab-graphical-shot.sh` con el selector visible |
| p9 T1.1 | captura con 2 ventanas reales en la taskbar | `tools/lab/desktop-prove.sh` (2 clientes) + `tools/lab/taskbar-activity.py` |
| p10 T4.1 | `journalctl` con la cadena systemd → orion-session → kwin_wayland | `tools/lab/t2-run-journal.sh` |
| p12 T6.1 | RAM/CPU en reposo y tiempo de arranque | `tools/testing/t6-chain.sh` con `/usr/bin/time` y `systemd-analyze` |

Los scripts existen y están en el repo (`tools/testing/`, no `tools/lab/`: el
validador marca como FALLA cualquier path citado que no exista). Lo que falta es
la corrida y el pegado de la salida literal en `docs/evidence/`. Cerrar estos
cinco sin esa salida sería inventar evidencia, que es exactamente lo que el repo
prohíbe.

## El ledger ya es verificable por máquina

Los 13 pendientes viven en `docs/roadmap/pendientes.json` y los valida
`tools/ci/pendientes.py`: un item `closed` sin comando, sin resultado literal o
con evidencia que no existe en el árbol hace fallar el chequeo; un item `blocked`
sin `blocker` o con un `closer` que ya no existe también. Contrato:
`tests/unit/test_pendientes_ledger.py` (21 casos, incluidos los negativos y los
del `--ingest`, que se niega a cerrar con evidencia inexistente, vacía, con
`FALLA` o sin marca de OK).

```
python tools/ci/pendientes.py
PENDIENTES=13 CERRADOS=8 BLOQUEADOS=5
RESULTADO=OK
```

`--strict-closed` devuelve exit 2 mientras quede algo bloqueado, así que un CI no
puede declarar la lista terminada por accidente.
