# Auditoría end-to-end ORION OS vs MoonOS — 2026-12-15 (datos medidos)

Todo lo de abajo sale de comandos corridos hoy en este workspace, no de docs previos.
Scripts: `.jarvis/scripts/audit-*.ps1`; salidas crudas: `.jarvis/tmp/audit-*.txt`.

## 1. Evidencia y comandos

| Qué | Comando | Resultado |
|---|---|---|
| Tests | `python -m pytest -q --junitxml=.../junit.xml` | `tests=484 failures=0 errors=0 skipped=19 time=12.4s`, exit 0 |
| Último CI | `gh run list -R joshi198815-byte/orion-os` | run 49602785929 `success` 14m20s (2026-12-15T17:28Z) |
| Escritorio BIOS | `gh run view 49602785929 --log` | `ESCRITORIO=OK intento=5`, 4211 colores, `COBERTURA=93.03%` |
| Escritorio UEFI | idem | `ESCRITORIO=OK intento=10`, 4206 colores, `COBERTURA=93.02%` |
| Sonda in-guest | idem | `SONDA_IDENTIDAD=OK checks=25` / `SONDA_OK=25` |
| Releases ORION | `gh release list -R joshi198815-byte/orion-os` | **vacío** |
| MoonOS repo | `GET api.github.com/repos/Himplacencio/mi-p-gina` | `pushed_at=2026-12-15T17:52Z`, stars=2, forks=0, open_issues=7, license=null |
| MoonOS commits | `GET .../commits?since=<70d>` | 500 commits; 12 hoy; pico 92 el 12/12 |
| MoonOS releases | `GET .../releases` | 5; última `moonos-2026.12.15-437` (hoy 03:41Z); 124 descargas en las últimas 10 |
| MoonOS workflows | `GET .../actions/workflows` | 28 activos |

## 2. Estado real de ORION OS (15/12/2026)

- Repo privado `joshi198815-byte/orion-os`, 289 commits, HEAD `973f72f` hoy 11:28 -0600.
- Es un perfil `archiso` (`orion-profile/`) + 4 tests/CI Python. **366 archivos versionados**:
  `orion-profile` 130, `referencia-visual` 59, `branding` 56, `docs` 49, `tools` 36, `tests` 28.
- Código real (conteo): .py 44 arch / 7068 líneas, .sh 22 / 1171, .qml 5 / 776, .js 1 / 99,
  .desktop 19, .service 1. El resto son assets.
- Producto propio instalable: **9 binarios** en `usr/local/bin` (`orion-asistente`, `orion-bienvenida`,
  `orion-energia`, `orion-escritorio`, `orion-identidad`, `orion-instalar`, `orion-lanzar`,
  `orion-live-setup`, `orion-wallpaper`), 3 plasmoids QML (`org.orion.asistente|espacios|menu`) y
  `usr/share/orion/escritorio/layout.js`.
- Arranque gráfico verificado en el CI real (KVM): BIOS y UEFI OK, ambos >93% de cobertura de
  píxeles; la sonda del guest pasa 25/25 checks. Esto es lo más fuerte que hay hoy.
- **ISO local desactualizada**: `out/orion-os-0.2.0-x86_64.iso`, 3.40 GB, mtime 14/12 09:37
  (HEAD es del 15/12 11:28). El CI construye su propia ISO en cada push, pero no la publica.
- **Sin releases y sin distribución**: no hay ISO descargable, ni repo pacman propio, ni
  actualizador. `gh release list` vacío; el CI solo sube artifacts.
- Voz: `orion-asistente` solo enciende la voz si existen `vosk` + `piper` + `~/.local/share/piper/es_AR.onnx`
  (`orion-profile/airootfs/usr/local/bin/orion-asistente:48-73`), y ninguno de los tres se empaqueta
  (son AUR; `packages.x86_64:138` lo dice explícitamente) → **el asistente real del live es texto**.

## 3. MoonOS: ¿es actual y se usa?

- **Actual: sí.** Repo `Himplacencio/mi-p-gina` (público) pusheado hoy 17:52Z; 12 commits hoy;
  500 commits en 70 días (58–92/día); 28 workflows activos; release diaria con ISO partida en
  2 files (1900 MB + 1643 MB) + sha256 + `Unir-MoonOS.bat`.
- **Uso: bajo y sin métricas de producto.** stars=2, forks=0, watchers=1, 7 issues abiertos;
  descargas 124 en las últimas 10 releases (≈7–12 por release, pico 24 el 12/12); API de tráfico 401.
  **Sin licencia** (`license=null`). Commits con autor "Claude" (desarrollo asistido por IA).
- Conclusión: es un producto **vivo y mantenido a diario**, en Beta, de un solo autor, sin base de
  usuarios medible. Sirve como **referencia técnica/visual y de automatización**, no como prueba de
  tracción de mercado.
- Tamaño: 1957 entradas en el tree, 1789 blobs. `moonos/profile` 1271, `moonos/marketing` 243,
  `moonos/test-results` 189 (incluye resultados de instalación Calamares versionados). 35 binarios
  propios en `usr/local/bin` (luna/eclipse/cenit/gravity/moonos-drivers/moonos-tienda/...

## 4. Basura concreta en ORION (medido)

1. **Assets triplicados**: 61 grupos de archivos con el **mismo MD5** (`.jarvis/tmp/orion-dupes.txt`).
   `referencia-visual/` (59 archivos versionados, 10.37 MB) es copia de `branding/` (56 versionados)
   y de `orion-profile/airootfs/usr/share/...`. Ej.: `ORION_OS_Logo_Principal.svg` existe en
   `branding/Brand_Kit/01_Logos/` y en `referencia-visual/ORION_OS_Brand_Kit/01_Logos/`.
   Además nombres con espacios y acentos (`referencia-visual/Escritorio futurista ORION OS espacial.png`).
2. **`tools/preview/`: 30 archivos (136.5 KB), 26 sin ninguna referencia en tests**; nombres de
   parche descartable: `estado-parche2.sh`, `rebuild-definitivo.sh`, `ver-ahora.sh`,
   `parchear-diag2.sh`, `estado-build.sh`, `estado-final.sh`. En total `tools/` tiene 41 archivos,
   solo 9 referenciados por tests.
3. **`docs/roadmap` con reportes caducos**: 46 .md (3.89 MB con evidence). Pesos muertos:
   `DESKTOP-MVP-STATUS.md` 51 KB (del 07/12, ya declarado no heredable),
   `PHASE4-ROOT-CAUSE-REPORT.md` 36 KB, `ORION-AUTONOMOUS-LOG.md` 30 KB,
   `ORION-AUTONOMOUS-MISSION.md` 29 KB, `AUDIT-END-TO-END-2026-12-09.md`, `PHASE3-...`,
   `PHASE4-...` (4 reportes más). 6 archivos de `docs/evidence/` versionados (~3.5 MB de PNG).
4. **ISO local obsoleta** `out/orion-os-0.2.0-x86_64.iso`: 3.40 GB de disco para una imagen de 2 días
   de antigüedad; el CI ya no la usa.
5. **`.jarvis/`: 420 MB** (no versionado) — incluye una copia completa del repo MoonOS en
   `.jarvis/tmp/moonos/` y checkpoints; higiene de disco, no del repo.
6. 67 `.pyc`/`__pycache__` locales y `.pytest_cache` (no versionados; solo limpieza).
7. `orion-profile/airootfs/usr/share/orion/partes/` trae `panel-asistente.png` duplicado del nivel
   superior y copias por-carpeta de los mismos logos/paneles.

Nada de esto está en el ISO/CI rojo: es deuda de repo y de disco.

## 5. Qué falta en ORION vs MoonOS

Diferencia de paquetes (diff directo de lists): **103 paquetes que MoonOS tiene y ORION no**
(`.jarvis/tmp/solo-moonos.txt`). Lo que importa por función:

| Bloque | MoonOS tiene | ORION (medido) |
|---|---|---|
| Instalador | Calamares (en repo propio, AUR compilado) | `archinstall` (CLI). `orion-instalar` existe pero sin instalador gráfico |
| Drivers automáticos | `moonos-drivers` + `nvidia-open-dkms` + `dkms` + detección GPU | nada (solo `linux-firmware`, `amd-ucode`, `intel-ucode`) |
| Base de escritorio | `kscreen`, `powerdevil`, `polkit-kde-agent`, `xdg-desktop-portal-kde`, `bluedevil`+`bluez`, `kwallet-pam`, `kdeplasma-addons`, `breeze`, `kde-gtk-config` | **0 de los 9** (grep sin coincidencias en `packages.x86_64`) → pantallas, energía, dialogos nativos y polkit sin backend KDE |
| Gaming | `lutris`, `mangohud`, `gamescope`, `lib32-*`, `nvidia-utils`, `nvidia-settings`, `vk-nouveau`, `intel-media-driver`, kernel `linux-zen` | `steam`, `gamemode`, `vulkan-radeon/intel`, kernel `linux` |
| IA/voz local | `llama-cpp`, `ggml-vulkan`, piper+vosk empaquetados, MoonAI (workflows + tests) | voz condicionada a AUR no empaquetado; asistente cae a texto. Sin LLM local |
| Copias/sistema | `snapper` + `snap-pac` + `grub-btrfs`, `moonos-copias`, `moonos-reparar-actualizacion` | `btrfs-progs`/`grub` existe, pero sin snapshots ni script de copias |
| Red/seguridad | `ufw` + `moonos-firewall` | nada |
| Actualizaciones | repo propio + `moonos-actualizar` + workflow de paquetes AUR | nada |
| Flatpak | `flatpak` preinstalado | nada (`discover` está, sin backend Flatpak) |
| Apps propias | 35 binarios (Cenit navegador, tienda, gravity, luna/eclipse, hola, clima, brillo, turbo...) | 9 binarios (asistente, bienvenida, energía, escritorio, identidad, instalar, lanzar, live-setup, wallpaper) |
| Secure Boot/instalado | GRUB firmado y kernel EAC (en pruebas), `calamares` own repo | no hay; instalado con archinstall y sin Secure Boot |

Lo que ORION tiene y MoonOS no en cambio: tema/identidad visual propia (wallpapers/íconos/SDDM),
plasmoids QML propios (menu/asistente/espacios), `orion-escritorio` con `layout.js` por scripting,
sonda de identidad in-guest (25 checks) y `medir-captura.py` que exige cobertura ≥20% (MoonOS también
mide, pero con menos contrato).

## 6. Deuda propia ya declarada (sigue abierta)

- Identidad en sistema instalado: `docs/roadmap/PENDIENTE-IDENTIDAD-INSTALADO-2026-12-15.md`.
- Configuración T3.2: secciones 7.1–7.14 (`docs/roadmap/T3.2-MAPA-SECCIONES-MAESTRO.md`).
- Fuente Inter no empaquetada y ficha in-guest del selector de escritorios (memoria del proyecto).

## 7. Prioridades para "terminar" (en este orden)

1. Repositorios/ISO: publicar el artifact del CI como release (hoy `gh release list` = vacío).
2. `packages.x86_64`: agregar `kscreen`, `powerdevil`, `polkit-kde-agent`, `xdg-desktop-portal-kde`,
   `bluedevil`, `bluez`, `kwallet-pam`, `kdeplasma-addons`, `breeze`, `kde-gtk-config`, `flatpak`
   (arregla dialogs/energía/pantallas; 10 paquetes oficiales, sin AUR).
3. Voz real: empaquetar vosk+piper+modelo `es_AR.onnx` (o degradar la promesa del README).
4. Distribución: repo pacman propio (calamares / paquetes AUR) + actualizador; o aceptar archinstall
   como instalador oficial y decirlo en README.
5. Limpieza: consolidar `branding/` + `referencia-visual/` (61 grupos duplicados), archivar
   `tools/preview/` (26/30 sin referencias), borrar ISO local y `.jarvis/tmp/moonos` (420 MB).
6. Copias del sistema y firewall (snapper/ufw) si se busca paridad de producto.
