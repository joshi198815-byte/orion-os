# ORION OS

Distribucion Linux propia sobre base Arch, con identidad ORION, en espanol y
con asistente incluido. No es un kernel propio ni un escritorio escrito desde
cero: es una capa de producto sobre `archiso`, el mismo camino que usa cualquier
distro derivada de Arch.

## Estado real (2026-12-16)

Rebuild limpio. Lo anterior (shell QML propio sobre Debian) quedo archivado en el
tag `legacy-pre-rebuild`; este repo arranca de cero por el camino probado.

- [x] **F0** Limpieza: repo de 11.126 MB a menos de 20 MB, sin artefactos QEMU.
- [x] **F1** Esqueleto `archiso` (`orion-profile/`) con BIOS+UEFI, espanol y KDE.
- [x] **F2** Identidad aplicada (tema, wallpapers, Inter) y **verificada en el live**:
      el escritorio se dibuja y se comprueba en CI con captura (`ESCRITORIO=OK`).
- [x] **F3** Asistente con voz real offline (vosk + modelo es + Piper + 2 voces) y
      navegador preconfigurado. Sin las piezas de voz el build se corta (`VOZ=FAIL`).
- [x] **F4** Instalador `orion-instalar` (archinstall, TUI) y **prueba BIOS y UEFI**
      en CI: arranque por syslinux y por OVMF, los dos con `ESCRITORIO=OK`.
- [x] **F5** Paridad con MoonOS (2026-12-15): 67 paquetes oficiales que faltaban
      (escritorio KDE: kscreen/powerdevil/polkit-kde-agent/xdg-desktop-portal-kde/bluedevil;
      snapshots: snapper/snap-pac/grub-btrfs; drivers: dkms/nvidia-open-dkms; ufw/flatpak/gaming),
      `orion-instalar --auto` (instalacion desatendida, GPT BIOS+UEFI, pacstrap) con
      verificador en QEMU, `orion-actualizar`, `orion-drivers`, `orion-firewall`,
      `orion-copias`, release de la ISO partida (<2 GiB) y `/etc/orion/version`.
- [x] **F6** Panel de Configuracion (`org.orion.configuracion`, 6 filas sobre los
      binarios reales del sistema) y fix del bit `+x` de piper en el `airootfs.sfs`.
- [x] **F7** Instalacion a disco verificada en CI (BIOS y UEFI/OVMF):
      `orion-instalar --auto` instala con `pacstrap`, GRUB y la identidad ORION; el
      disco instalado arranca solo hasta el escritorio (`INSTALACION=OK firmware=uefi
      paquetes=154 cobertura=93.18%`, run 49791341622; `INSTALACION=OK firmware=bios
      paquetes=154 cobertura=93.20%`, run 49800533030; evidencia en
      `docs/evidence/instalado/`). Version `1.0.0` y
      [release `v1.0.0`](https://github.com/joshi198815-byte/orion-os/releases/tag/v1.0.0)
      publicada (3 partes + `SHA256SUMS` + unir scripts).
- [ ] Escritorio fino (queda al final): tarjeta del asistente duplicada en la captura
      y menu inline; ver `.jarvis/progress.md`.
- [ ] Kernel `linux-zen` no adoptado: el live y el instalado usan `linux`.

## Construir la ISO

Necesita un host **Arch Linux** (o contenedor `archlinux` con privilegios) con:

```bash
sudo pacman -S --needed archiso
```

Despues:

```bash
bash orion-profile/build.sh
```

Salida esperada: `BUILD=OK iso=out/orion-os-1.0.0-x86_64.iso bytes=...`.

Si el host no es Arch, el script falla temprano con `BUILD=FAIL este host no es
Arch (falta pacman)`. No hay build desde Windows.

ISO publicada: [release `v1.0.0`](https://github.com/joshi198815-byte/orion-os/releases/tag/v1.0.0)
(3 trozos < 2 GiB; se unen con `Unir-ORION.bat` o `Unir-ORION.sh` y se verifica
con `SHA256SUMS`; sha256 del ISO: `366ad752b66d96d1180505ff10a73c95e1f6d5b50689ac66990d7356a146d9be`).

En Windows/otro SO tambien funciona:

```bash
docker run --rm --privileged -v "$PWD":/work -w /work \
  -e REPO=/work -e WORK=/tmp/orion-build -e OUT=/work/out \
  archlinux:latest \
  bash -c 'pacman -Sy --noconfirm --needed archiso >/dev/null && bash /work/tools/ci/construir-iso.sh'
```

## Verificar el escritorio (CI)

`.github/workflows/iso-vm-test.yml` construye la ISO, la arranca en QEMU con KVM
y **mide la captura**; no basta que el job pase:

- `tools/ci/medir-captura.py` exige resolucion >=1024x700, >24 colores y
  COBERTURA >=20% de pixeles no negros (asi no pasan ni el menu de arranque ni el
  splash de Plasma).
- Paso **BIOS** (`FIRMWARE=bios`) y paso **UEFI** (`ORION_FIRMWARE=uefi`, OVMF);
  los dos tienen que imprimir `ESCRITORIO=OK`.
- **Sonda de identidad** dentro del live (`diagnosticar-arranque.py --sonda`):
  entra por consola serie y comprueba EN EL GUEST lo que los tests solo pueden
  ver en el repo: `os-release` propio, binarios `orion-*`, `archinstall`,
  `orion-asistente`, `aplay` y `espeak-ng` (la voz), teclado `latam`, 3+
  plasmoids `org.orion`, icono de instalar, zona `America/Argentina` y la marca
  `ORION OS` en el menu de arranque del propio ISO montado.
  Tiene que imprimir `SONDA_IDENTIDAD=OK` (medido: `SONDA_OK=25`, run 49555911538).
  El umbral se deriva de la lista de chequeos (`chequeos_esperados() - 1`), no es
  un numero fijo: con 16 chequeos, un `>= 9` dejaba aprobar la mitad sin correr.
- **Tests de contrato** antes de construir: `unittest discover -s tests`.
- Si falla, el diagnostico entra al guest por **consola serie** (`-serial
  unix:...,server,wait=on`) y trae el journal de plasmashell y el appletsrc final.

```bash
gh workflow run iso-vm-test.yml --ref main
```

Evidencia archivada: `docs/evidence/escritorio-real/`, `docs/evidence/uefi/` y
`docs/evidence/instalado/` (disco instalado en UEFI y BIOS).

## Que trae

- Escritorio **KDE Plasma 6** con tema oscuro (`ORION Glass`), acento cian y
  tipografia Inter; iconos Papirus-Dark.
- **Espanol** por defecto (`es_AR.UTF-8`), teclado **latinoamericano** en consola
  (`la-latin1`) **y en la sesion grafica** (`00-keyboard.conf` + `kxkbrc`, layout
  `latam`) y zona horaria `America/Argentina/Buenos_Aires` (el live lo fija en
  `orion-live-setup`: archiso viene en UTC y el reloj de la barra daba otra hora).
- **Firefox**, **VLC**, **Discover**, **Steam** + `gamemode`, drivers Mesa y Vulkan
  (AMD/Intel), NVIDIA via paquete aparte.
- **Asistente** `orion-asistente` en `/usr/local/bin` (voz solo si estan Vosk+Piper;
  si no, modo texto sin fingir), y su tarjeta `org.orion.asistente` en el escritorio.
- **Menu ORION** (`org.orion.menu`): categorias que **filtran** la grilla, 6 apps
  destacadas que **lanzan** (via `orion-lanzar`: resuelve el `.desktop`, limpia
  `%U`/`%f` y ejecuta su `Exec=` con `setsid`), tarjetas de **Espacios de Trabajo**
  que **cambian de escritorio** (`workspace.currentDesktop`) y boton
  **Apagar / Reiniciar** con confirmacion (`orion-energia` → kdialog). Ademas
  **Espacios de Trabajo** (`org.orion.espacios`) en la barra superior.
- **Instalador**: `archinstall` + lanzador `orion-instalar` (se eleva con sudo en el
  live y se niega fuera del live; avisa si falta red) e icono «Instalar ORION OS».
  Instalacion desatendida: `orion-instalar --auto --disco /dev/vda` (`pacstrap` de los
  mismos paquetes del live, GPT BIOS+UEFI, GRUB en los dos modos, fstab, usuario con
  sudo), aplica `orion-identidad` al destino y deja el disco instalado arrancando solo
  hasta el escritorio (mismo mecanismo que el live: SDDM enmascarado, `getty@tty1` con
  autologin y Plasma Wayland en la consola 1). Verificado en CI con QEMU
  (`INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18%`, run 49791341622;
  `INSTALACION=OK firmware=bios paquetes=154 cobertura=93.20%`, run 49800533030).
- **Bienvenida** `orion-bienvenida`: se muestra una sola vez y aplica ajustes
  rapidos con `kwriteconfig` (animaciones, botones de ventana, iconos).
- Live: entra solo al escritorio como usuario `orion` (sin contrasena, sudo sin
  clave) por `getty@tty1`; **sin SDDM** en el live, que levantaba su greeter X11 y
  rompia el seat.
- Arranque **BIOS y UEFI**, los dos probados en CI.
- **Identidad del sistema**: `etc/os-release` propio (`NAME="ORION OS"`, `ID=orion`,
  `ID_LIKE=arch`), `etc/issue`, `hostname=orion` y `etc/machine-info`. Sin esto el
  live se presentaba como «Arch Linux» (lo hereda del paquete `filesystem`).
- **Menu de arranque con marca ORION**: `preparar.sh` reescribe el titulo de
  isolinux/syslinux/grub/systemd-boot de la base releng (`Arch Linux install medium`
  → `ORION OS live`); el disco instalado lo hace `orion-identidad` en el bootloader
  del destino. La sonda del CI imprime `SONDA_IDENTIDAD=OK`.
- **Voz offline**: `tools/ci/descargar-voz.sh` baja Vosk (lib + modelo es) y Piper + 2
  voces es a `usr/share/orion/voz/` durante `preparar.sh`; el asistente los usa con
  `--texto` o por voz si estan (si faltan, sigue en modo texto y lo dice).
- **Panel Configuracion** (`org.orion.configuracion`): 6 filas que leen y aplican con
  los binarios reales del sistema — firewall (`orion-firewall --estado|--activar`),
  copias (`orion-copias --listar|--crear`), controladores (`orion-drivers`),
  actualizaciones (`orion-actualizar --estado|--aplicar`), fondo (`orion-wallpaper
  --estado`) y energia (`orion-energia --estado|reiniciar`).
- **CI**: la suite de contrato (`unittest discover -s tests`) corre en el runner
  ANTES del build; si un test falla no se gasta la ISO.

## Que falta

- **Voz**: las piezas estan en la ISO (Vosk, modelo es, Piper, voces) pero el
  asistente de voz todavia no tiene captura in-guest que lo pruebe; el contrato
  mira que los binarios sean ejecutables (`CHK_ok=voz`) y que el asistente importe
  Vosk. Detalle en `docs/roadmap/CIERRE-F6-2026-12-15.md`.
- **Panel Configuracion sin captura**: su contrato es de texto (cada flag citado
  existe en el script que invoca); falta verlo dibujarse en el live.
- **Escritorio fino** (lo ultimo): en la captura la tarjeta del asistente sale
  duplicada y el menu se dibuja inline. El medidor de CI pasa igual porque mira
  colores y cobertura, no el layout; `.jarvis/progress.md` tiene el detalle.

## Que NO es

- No es un SO con kernel propio.
- No es mas liviano que Plasma por escribir un shell nuevo: es Plasma afinado.
- No incluye navegador escrito desde cero (es Firefox configurado).
