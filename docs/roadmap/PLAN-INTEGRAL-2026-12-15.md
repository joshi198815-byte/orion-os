# Plan integral ORION OS — cerrar el producto real integrando lo que MoonOS ya tiene (2026-12-15)

Base: auditoría medida hoy (`docs/roadmap/AUDITORIA-REAL-2026-12-15.md`, commit `f6395f2`).
Objetivo: ORION como distribución instalable, usable y publicable — nada demo. Cada fase tiene un
criterio de aceptación medible (comando + salida esperada) y **un solo push** para no quemar CI.

---

## 0. Política de trabajo (lo primero, porque es lo que se estaba perdiendo tiempo)

1. **No pushear por paso.** Los cambios se acumulan en local en la rama `integracion`
   (la auditoría ya está commiteada en `main` local, ahead 1). **Un commit por fase**, al cerrar la
   fase, y **un solo push por fase** cuando `python -m pytest -q` local esté en 484+/0 fallos.
2. **El push es la verificación, no el espacio de trabajo.** Cada push que toque
   `orion-profile/**`, `tests/**`, `tools/ci/**` o el workflow dispara `.github/workflows/iso-vm-test.yml`
   (~14–18 min, y ~12 min extra de `mkarchiso` si cambia el hash del perfil, según
   `.github/workflows/iso-vm-test.yml:14-62`). Con la política de fases son **~6–8 pushes en total**
   en vez de 20+, y los cambios que no tocan esos paths (docs, limpieza de `branding/`,
   `referencia-visual/`, `tools/preview/`) **no disparan CI**.
3. **Validación local antes de cada push** (sin red, 15 s):
   `bash -n` sobre todo `.sh` tocado (vía `wsl -e bash -lc`), `python -m pytest -q`,
   y el script nuevo `.jarvis/scripts/verificar-paquetes-arch.py` que cruza cada paquete de
   `orion-profile/packages.x86_64` contra la API de Arch (`archlinux.org/packages/search/json`)
   → ningún paquete inexistente rompe el build de 12 min.
4. **`workflow_dispatch` manual solo cuando haga falta medir el guest** (sonda/captura), no como
   test de cada edit. `concurrency` ya está configurado (`iso-vm-test.yml:26-28`).
5. **Nada se declara terminado sin evidencia de la corrida**: `ESCRITORIO=OK` + `SONDA_IDENTIDAD=OK`
   + `tests=… failures=0` del run de esa fase.

---

## 1. Fases (orden y contenido)

### FASE 0 — Limpieza y orden (sin CI, ~0 min de runner) — HECHA 2026-12-15
Tocar solo paths que NO disparan el workflow: `branding/`, `referencia-visual/`, `tools/`,
`docs/`, `README.md`, `.jarvis/`.
- Hecho: `real arquitectura/` -> `referencia-visual/` (sin espacios ni acentos), 12 docs con la ruta
  actualizada, `.gitignore` con la ruta nueva. De 62 archivos, **10 eran unicos**
  (`.jarvis/tmp/f0-ra-unicos.txt`): quedan los 4 PNG de referencia, `REALARQUITECTURA.MD` y
  `ORION_OS_Desktop_Visual_Final/`. Se borraron 52 duplicados exactos de `branding/` y los 2 zips
  (`.jarvis/scripts/f0-verificar-zips.ps1`: 51+4 entradas, **0 entradas sin extracto identico**).
- Hecho: `tools/preview/` **no se borra completo** — el primer intento rompio 13 tests
  (`tests/test_preview_contrato.py` usa `preview.sh`/`preview-aprobar.py`/`preview-referencia.sh`,
  `tests/test_identidad_visual.py` usa `verificar-replicas.py`). Se borraron **19 de 30** scripts
  muertos (`.jarvis/scripts/f0-preview-limpio.ps1`) y quedan 11 que son la cadena que los tests corren.
- Hecho: borrados `out/orion-os-0.2.0-x86_64.iso` (3.4 GB) y `.jarvis/tmp/moonos`.
- README ya declaraba las limitaciones reales (voz solo con Vosk+Piper, instalador archinstall, falta
  instalar de verdad en la VM): no se cambio.
- Criterio cumplido: `python -m pytest` -> `tests=484 failures=0 errors=0 skipped=19`; el diff solo toca
  paths fuera del filtro del workflow, asi que el push de la fase no dispara CI.

### FASE 1 — Base de escritorio KDE que falta (1 build de CI)
Archivo: `orion-profile/packages.x86_64` (un solo commit, todos juntos, un solo `mkarchiso`).
- Ya medido que ORION NO tiene y MoonOS sí (`docs/roadmap/AUDITORIA-REAL-2026-12-15.md` §5):
  `kscreen`, `powerdevil`, `polkit-kde-agent`, `xdg-desktop-portal-kde`, `bluedevil`, `bluez`,
  `bluez-utils`, `kwallet-pam`, `kdeplasma-addons`, `breeze`, `kde-gtk-config`, `kscreen`,
  `pipewire-jack`, `xdg-user-dirs`, `kwrite`, `spectacle`, `ckbcomp`.
- Sistema/red: `ufw`, `noto-fonts-emoji`, `ttf-dejavu`, `ttf-liberation`, `firefox-i18n-es-mx`,
  `firefox-i18n-es-es`, `firefox-ublock-origin`, `curl`, `wget`, `htop`, `fastfetch`, `inxi`,
  `pciutils`, `usbutils`, `pacman-contrib`, `archlinux-keyring`, `reflector`, `playerctl`,
  `power-profiles-daemon`, `avahi`, `nss-mdns`, `qemu-guest-agent`, `spice-vdagent`.
- Gaming/multimedia (paridad mínima real): `lutris`, `mangohud`, `lib32-mangohud`, `gamescope`,
  `lib32-gamemode`, `lib32-mesa`, `lib32-vulkan-radeon`, `lib32-vulkan-intel`, `vulkan-icd-loader`,
  `intel-media-driver`, `ffmpeg`, `haruna`, `poppler`.
- **No AUR** en este paso: nada de `calamares`, `flatpak` sí es oficial, `linux-zen` es decisión
  aparte (cambia mkinitcpio; dejarlo para FASE 5).
- Tests nuevos (contrato): `tests/test_paridad_paquetes.py` — fija por nombre cada paquete agregado en
  `packages.x86_64` y verifica que la lista no tenga paquetes AUR.
- Sonda: `tools/ci/diagnosticar-arranque.py` — agregar chequeos `kscreen`, `powerdevil`,
  `polkit-kde-agent`, `bluedevil`, `ufw`, `flatpak` (si se agrega) para que `SONDA_IDENTIDAD=OK`
  diga también que están en la imagen.
- Criterio: 1 push → CI verde con `ESCRITORIO=OK` BIOS y UEFI (>20% cobertura, hoy >93%),
  `SONDA_IDENTIDAD=OK checks=25+N`.

### FASE 2 — Voz offline real (1 build de CI)
Referencia viva medida: `moonos/luna-recursos.sh` (descarga `libvosk.so` de la rueda de PyPI,
modelo español ~40 MB, binario Piper y 3 voces de HuggingFace `rhasspy/piper-voices`, con sha256).
- Nuevo `tools/ci/descargar-voz.sh <airootfs>`: baja y valida con sha256 a
  `$airootfs/usr/lib/orion-luna` (libvosk) y `$airootfs/usr/share/orion/luna` (modelo + voces Piper).
  Se invoca desde `orion-profile/preparar.sh` (hoy: enlaces systemd + chequeo de capa, `preparar.sh:1-118`)
  o desde `tools/ci/construir-iso.sh`; debe ser idempotente y fallar el build si no baja
  (hoy el asistente cae a texto en silencio: `orion-asistente:48-73`).
- `orion-asistente`: agregar `ORION_PIPER_MODEL`/rutas del perfil a la búsqueda
  (hoy solo mira `~/.local/share/piper/es_AR.onnx`, línea 51).
- Sonda: chequeo `CHK_ok=voz` (modelo + libvosk + piper presentes) y `orion-asistente --estado`
  devolviendo `voz`.
- Criterio: 1 push → sonda in-guest con `voz`, test de contrato de rutas.

### FASE 3 — Instalación a disco real verificada (2–3 builds; es la fase grande)
Hoy: CI solo arranca el **live**; `orion-instalar` existe pero es `archinstall` no probado;
`docs/roadmap/PENDIENTE-IDENTIDAD-INSTALADO-2026-12-15.md` está abierto.
- 3a. Workflow `.github/workflows/instalacion-vm-test.yml` (o job en el mismo, con `if:` manual):
  disco `qcow2` 30 GB como segundo disco + `orion-instalar` desatendido en el live →
  apagar → arrancar **desde el disco instalado** → `medir-captura.py` → sonda de identidad del
  instalado (hostname, locale, teclado, autologin, plasmoids, ufw). Confirmar también
  arranque UEFI/OVMF y BIOS, como los test-results de Calamares que MoonOS versiona.
- 3b. Grabar la evidencia como MoonOS (`moonos/test-results/instalacion-uefi|bios`) →
  `docs/evidence/instalado/`.
- 3c. Fallback: si `archinstall` no acepta perfil no interactivo, script propio
  `orion-instalar --auto` con `pacstrap`/`genfstab`/`arch-chroot` (ya están en el live por
  `arch-install-scripts`).
- Criterio: `INSTALADO=OK` + escritorio medido en el sistema instalado + sonda OK +
  `tests/` con contrato del flujo.

### FASE 4 — Distribución real: release, repo y actualizador (1–2 builds)
Hoy `gh release list -R joshi198815-byte/orion-os` = vacío; el CI solo sube artifacts.
- `iso-vm-test.yml`: agregar job de release condicionado a tag `v*` (no automático por push) o
  `workflow_dispatch` con input `publicar=version`, con `actions/upload-artifact` + `gh release create`:
  ISO (partida `.part0/.part1` + sha256 + `Unir-ORION.bat`, mismo patrón medido en MoonOS por el
  límite de 2 GiB/assets) y `VERSION` (hoy 0.2.0).
- Repo pacman propio (rama `repo` o `gh-pages`, workflow `orion-repo.yml`): paquetes propios
  compilados en contenedor `archlinux:latest` (al menos `orion-base` con `/usr/local/bin/orion-*`
  y `orion-luna` con voces), publicado por HTTPS.
- `orion-actualizar` (script + botón en Bienvenida) que usa el repo.
- Criterio: `gh release list` no vacío y `sha256sum -c` pasa al descargar el asset del release.

### FASE 5 — Paridad de funciones que MoonOS ya tiene (1–2 builds)
Cada ítem con test de contrato y chequeo in-guest:
- `orion-drivers`: detección GPU (`lspci` de `pciutils`) y instalación en el **instalado**
  (`nvidia-open-dkms`+`dkms`, o mesa/vulkan); el live no toca drivers.
- `orion-firewall`: `ufw` activado con `ufw enable` + reglas (paridad `moonos-firewall`).
- Snapshots: `snapper` + `snap-pac` + `grub-btrfs` + script `orion-copias` y hook postinstalación
  (paridad `moonos-copias`).
- Tienda: `flatpak` + Flathub + `discover` (ya está) o `orion-tienda` con catálogo Flathub.
- Gaming: `linux-zen` como kernel (mkinitcpio + grub regenerados en `orion-identidad`/preparar),
  `orion-gamemode` (gamemode+mangohud+gamescope env).
- Criterio: cada paquete/función en `packages.x86_64` y en `SONDA_IDENTIDAD`; `pytest` con los
  contratos nuevos.

### FASE 6 — Deudas propias ya declaradas (1 build)
- T3.2 Configuración secciones 7.1–7.14 (`docs/roadmap/T3.2-MAPA-SECCIONES-MAESTRO.md`).
- Selector de escritorios: ficha in-guest (#7).
- Fuente Inter empaquetada (#15).
- Identidad en el sistema instalado (cierre junto a FASE 3).
- Criterio: cada sección con test del servicio (`python -m unittest tests.unit.test_settings_service`
  es el verify actual para QML de settings) + evidencia in-guest.

### FASE 7 — Cierre y publicación
- Matriz de evidencia final en `docs/roadmap/` (lo medido del último run: BIOS, UEFI, sonda,
  instalado, release, descargas).
- README definitivo (sin promesas que el ISO no cumpla).
- Tag `v1.0.0` y release.

---

## 2. Archivos por fase (para no buscar dos veces)

| Fase | Toca | Dispara CI |
|---|---|---|
| 0 | `branding/`, `referencia-visual/` (borrar), `tools/preview/` (archivar), `docs/`, `README.md` | NO |
| 1 | `orion-profile/packages.x86_64`, `tests/test_paridad_paquetes.py`, `tools/ci/diagnosticar-arranque.py` | SÍ (1) |
| 2 | `tools/ci/descargar-voz.sh`, `orion-profile/preparar.sh`, `orion-profile/airootfs/usr/local/bin/orion-asistente`, `tools/ci/diagnosticar-arranque.py`, `tests/` | SÍ (1) |
| 3 | `.github/workflows/instalacion-vm-test.yml`, `orion-profile/airootfs/usr/local/bin/orion-instalar`, `docs/evidence/instalado/` | SÍ (2–3) |
| 4 | `.github/workflows/iso-vm-test.yml`, `.github/workflows/orion-repo.yml`, `VERSION`, `orion-profile/airootfs/usr/local/bin/orion-actualizar` | SÍ (1–2) |
| 5 | `orion-profile/packages.x86_64`, `orion-profile/airootfs/usr/local/bin/orion-*`, `preparar.sh`, `tools/ci/diagnosticar-arranque.py` | SÍ (1–2) |
| 6 | `orion-profile/airootfs/usr/share/plasma/plasmoids/**`, `tests/` | SÍ (1) |

## 3. Riesgos medidos y cómo se neutralizan

- **Paquete inexistente o AUR rompe `mkarchiso` a los 12 min** → `verificar-paquetes-arch.py` antes del
  push (API de Arch; en el repo ya hay precedente de `kdialog` saliendo de `kde-cli-tools`,
  `packages.x86_64:143-150`).
- **El build se cachea por hash de `orion-profile/**` + `tools/ci/construir-iso.sh`** →
  agrupar todos los cambios de perfil de una fase en un solo commit (FASE 1 ya junta todo).
- **`archinstall` interactivo no sirve en CI** → decidir en FASE 3a entre archinstall desatendido
  o `pacstrap` propio; presupuestar 2–3 iteraciones de CI para eso.
- **`calamares` es AUR** (no está en repos oficiales, `packages.x86_64:72-76`) → si se quiere el
  instalador gráfico como MoonOS, se compila en contenedor y va al repo propio de FASE 4; no entra
  por `packages.x86_64`.
- **Voz pesa ~150–200 MB en la ISO** (modelo + voces) → medir `ls -la out/` tras FASE 2 y decidir si
  una sola voz alcanza (menos peso).
- **Cada push son ~15 min de CI** → la política de §0 es el control de costo.

## 4. Resumen de presupuesto

- 8 fases, **~6–8 pushes** (≈2–2.5 h de CI total), pytest local 15 s por iteración.
- Orden elegido a propósito: primero lo que arregla el escritorio de uso diario (FASE 1) y la voz
  prometida (FASE 2), después la franja que habilita vender/distribuir (FASE 3–4), después paridad
  de funciones (FASE 5) y pulido (FASE 6–7).
