# Construir la ISO de ORION: lo que costó 4 corridas (2026-12-13)

Documento de lecciones. Cada punto es un fallo real medido, no una precaución
teórica. Sirve para no repetirlos en la próxima máquina.

## Entorno que funciona

- Windows + **ArchWSL** (`wsl --install -d archlinux --no-launch --web-download`).
- systemd como PID 1 dentro de la distro (`systemd=true` en `/etc/wsl.conf`).
- `archiso` instalado: `pacman -Sy archiso squashfs-tools libisoburn mtools dosfstools`.

Por qué ArchWSL y no Docker: `mkarchiso` necesita montajes reales, loop devices
y systemd. En Docker sobre Windows eso queda limitado por la VM; ArchWSL los
tiene nativos.

## Fallo 1 — ArchWSL viene sin keyring inicializado

Síntoma: `==> ERROR: You do not have sufficient permissions to read the pacman keyring.`

El directorio `/etc/pacman.d/gnupg` existe con dueño/permisos incorrectos, y
`pacman-key --init` no lo arregla porque no está vacío. Solución:

```bash
rm -rf /etc/pacman.d/gnupg
mkdir -p /etc/pacman.d/gnupg && chown root:root /etc/pacman.d/gnupg && chmod 700 /etc/pacman.d/gnupg
pacman-key --init && pacman-key --populate archlinux
```

Script: `.jarvis/scripts/archwsl-instalar-archiso.sh`.

## Fallo 2 — nombres de bootmode cambiaron

`bootmodes=('bios.syslinux.mbr' 'uefi-x86_64.systemd-boot.esp' ...)` aborta con
`not a valid boot mode`. Los válidos hoy son **`bios.syslinux`** y
**`uefi.systemd-boot`**. El perfil releng del archiso instalado es la fuente de
verdad: `/usr/share/archiso/configs/releng/profiledef.sh`.

## Fallo 3 — faltaban paquetes que el releng trae por defecto

Al reemplazar `packages.x86_64` por una lista propia se perdieron:

| Paquete | Qué rompe sin él |
|---|---|
| `syslinux`, `memtest86+`, `memtest86+-efi` | mkarchiso aborta antes de empezar: "The 'syslinux' package is missing" |
| `mkinitcpio-archiso`, `mkinitcpio-nfs-utils` | el build termina con "Hook 'archiso_pxe_nfs' cannot be found" y "the image may not be complete" |
| `arch-install-scripts` | `archinstall` no puede instalar (falta pacstrap/genfstab) |

**Regla**: al personalizar el perfil, comparar contra `releng/packages.x86_64` y
justificar cada paquete quitado.

## Fallo 4 — calamares y libva-mesa-driver no existen en repos oficiales

- `calamares` vive en **AUR**. Ponerlo en `packages.x86_64` hace fallar la
  resolución de dependencias. El instalador oficial es **`archinstall`**.
- `libva-mesa-driver` fue absorbido por **`mesa`**; pedirlo falla.

Verificación previa que evita el fallo tardío: `.jarvis/scripts/check-paquetes.sh`
consulta `pacman -Si` por cada línea. Resultado esperado: `TOTAL=N FALTAN=0`.

## Fallo 5 — el mirror de Fastly aborta la transacción de 890 paquetes

Síntoma exacto:

```
error: failed retrieving file '...' from fastly.mirror.pkgbuild.com :
Operation too slow. Less than 1 bytes/sec transferred the last 10 seconds
warning: too many errors from fastly.mirror.pkgbuild.com, skipping
==> ERROR: Failed to install packages to new root
```

No es red del usuario: es el mirror elegido. Dos arreglos, los dos necesarios:

1. `mirrorlist` con mirrors de alta disponibilidad
   (`geo.mirror.pkgbuild.com`, `america.mirror.pkgbuild.com`, `mirrors.kernel.org`,
   `mirror.rackspace.com`, `mirrors.ocf.berkeley.edu`).
2. `DisableDownloadTimeout` en `[options]` de `/etc/pacman.conf`: sin eso pacman
   abandona al primer mirror lento.

Script: `.jarvis/scripts/fix-mirrors.sh`.

## Fallo 6 — el build muere cuando se cierra la sesión

`wsl -d archlinux -- bash script.sh` desde Windows: si el PTY se cierra, el
proceso muere a mitad (medido: 258 MB descargados, `pgrep mkarchiso` vacío, sin
ISO). La solución es `setsid ... &` con `< /dev/null` y log en archivo:

```bash
setsid bash build.sh >/root/orion-build.log 2>&1 < /dev/null &
```

Y monitorear con consultas cortas, nunca con `Start-Sleep` largo dentro de la
misma llamada.

## Fallo 7 — matar `mkarchiso` no alcanza

Después de un build fallido quedan `pacstrap`, `mksquashfs` y montajes del
chroot abiertos. Hay que matar el árbol, desmontar lo que esté bajo el work dir
y recién ahí `rm -rf`. Script: `.jarvis/scripts/archwsl-stop-build.sh`.

## Dónde construir: nunca en `/mnt/c`

`/mnt/c` es drvfs (Windows): sin permisos POSIX reales ni hardlinks, y 10-50×
más lento. Se copia el perfil a `$HOME`, se construye ahí y se copia la ISO de
vuelta a `out/`. La ISO resultante **sí** puede vivir en `/mnt/c`.

## Comandos, en orden

```bash
# 1. Preparar la distro (una sola vez)
bash .jarvis/scripts/archwsl-instalar-archiso.sh
bash .jarvis/scripts/fix-mirrors.sh

# 2. Verificar que cada paquete del perfil exista
bash .jarvis/scripts/check-paquetes.sh      # esperado: FALTAN=0

# 3. Construir desacoplado
wsl -d archlinux -u root -- bash -lc ": > /root/orion-build.log; setsid bash '/mnt/c/ORION OS/.jarvis/scripts/archwsl-build.sh' >/root/orion-build.log 2>&1 &"

# 4. Consultar estado (llamadas cortas)
bash .jarvis/scripts/archwsl-diag-build.sh
```

## Criterio de cierre

No es "el build no se quejó". Es: existe `out/orion-os-*.iso`, pesa más de
100 MB, `ls` la muestra en el repo y el script imprime `BUILD=OK iso=... bytes=...`.
Hasta entonces la ISO **no existe**.
