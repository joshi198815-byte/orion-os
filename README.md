# ORION OS

Distribucion Linux propia sobre base Arch, con identidad ORION, en espanol y
con asistente incluido. No es un kernel propio ni un escritorio escrito desde
cero: es una capa de producto sobre `archiso`, el mismo camino que usa cualquier
distro derivada de Arch.

## Estado real (2026-12-13)

Rebuild limpio. Lo anterior (shell QML propio sobre Debian) quedo archivado en el
tag `legacy-pre-rebuild`; este repo arranca de cero por el camino probado.

- [x] **F0** Limpieza: repo de 11.126 MB a menos de 20 MB, sin artefactos QEMU.
- [x] **F1** Esqueleto `archiso` (`orion-profile/`) con BIOS+UEFI, espanol y KDE.
- [ ] **F2** Identidad aplicada (tema, wallpapers, Inter) verificada en live.
- [ ] **F3** Asistente con voz + navegador preconfigurado.
- [ ] **F4** Instalador Calamares con branding y prueba BIOS/UEFI.

Detalle y criterio de cierre de cada fase: `docs/roadmap/REBUILD-CAMINO-FACIL-2026-12-13.md`.

## Construir la ISO

Necesita un host **Arch Linux** (o contenedor `archlinux` con privilegios) con:

```bash
sudo pacman -S --needed archiso
```

Despues:

```bash
bash orion-profile/build.sh
```

Salida esperada: `BUILD=OK iso=out/orion-os-0.1.0-x86_64.iso bytes=...`.

Si el host no es Arch, el script falla temprano con `BUILD=FAIL este host no es
Arch (falta pacman)`. No hay build desde Windows.

## Que trae

- Escritorio **KDE Plasma 6** con tema oscuro, acento ORION y tipografia Inter.
- **Espanol** por defecto (`es_AR.UTF-8`, teclado `la-latin1`).
- **Firefox**, **Steam** + `gamemode`, drivers Mesa y Vulkan (AMD/Intel), NVIDIA via
  paquete aparte.
- **Asistente** `orion-asistente` en `/usr/local/bin` (voz solo si estan Vosk+Piper;
  si no, modo texto sin fingir).
- **Calamares** y `archinstall` como instaladores.
- Arranque **BIOS y UEFI**.

## Que NO es

- No es un SO con kernel propio.
- No es mas liviano que Plasma por escribir un shell nuevo: es Plasma afinado.
- No incluye navegador escrito desde cero (es Firefox configurado).
- No hay ISO publicada todavia: falta correr `build.sh` en un host Arch.
