# ORION OS — Guía de instalación

- Aplica a: instalador 3.0 (Fase 3)
- Requisito: rootfs construido con `tools/build/build-base-image.sh`
- Prueba reproducible: `sudo tools/build/e2e-install.sh`

## 1. Requisitos

Host de instalación (Linux o WSL2 con systemd):

| Componente | Uso |
|------------|-----|
| `parted`, `sgdisk` | GPT del destino |
| `mkfs.vfat`, `mkfs.ext4`, `mkswap` | formateo |
| `losetup`, `mount` | montaje por partición |
| `grub-install`, `grub-mkconfig` | arranque UEFI |
| `chroot`, `chpasswd`, `useradd` | identidad y usuario |
| `nft`, `apparmor` (destino) | controles de seguridad |

El destino debe ser un **archivo de imagen** o un `/dev/loopN` de al menos
`MIN_DISK_MIB` (4 GiB para Desktop/Server; 32 GiB recomendados).

## 2. Preparar el payload

```bash
sudo tools/build/build-base-image.sh      # → build/work/rootfs
```

El instalador copia ese árbol tal cual. Si no se pasa `--payload`, usa
`build/work/rootfs` del repo.

## 3. Crear el disco destino

```bash
truncate -s 8G /var/tmp/orion-test.img
LOSETUP=$(sudo losetup --find --show /var/tmp/orion-test.img)
```

Un archivo de imagen también es válido como `--disk`; el instalador lo trata
como archivo regular y monta las particiones con loops de `offset`/`sizelimit`.
`losetup` sólo es necesario si se quiere usar un dispositivo de bloque.

## 4. Instalar

```bash
sudo installer/orion-install.sh \
  --disk "$LOSETUP" \
  --hostname orion \
  --profile desktop \
  --user orion \
  --password-env ORION_INSTALL_PASSWORD \
  --yes
```

Flags:

| Flag | Default | Descripción |
|------|---------|-------------|
| `--disk RUTA` | — (obligatorio) | archivo de imagen o `/dev/loopN` |
| `--hostname NOMBRE` | `orion` | hostname del sistema instalado |
| `--profile desktop\|server` | `desktop` | perfil de instalación |
| `--user NOMBRE` | `orion` | usuario inicial (grupo `sudo`) |
| `--password-env VAR` | — | variable de entorno con la contraseña |
| `--payload RUTA` | `build/work/rootfs` | rootfs a instalar |
| `--swap-mib N` | `0` | swap opcional, en MiB |
| `--enable-ssh` | deshabilitado | habilita SSH (el perfil Server lo trae por defecto) |
| `--yes` | — | confirmación no interactiva (obligatoria sin terminal) |
| `--work-dir RUTA` | `/var/tmp/orion-install` | directorio de trabajo |

Sin `--password-env` la contraseña se lee de stdin sin eco. En una terminal
interactiva, además de `--yes`, hay que escribir la ruta exacta del disco.

Códigos de salida: `0` instalación completa, `1` error, `2` uso incorrecto.

## 5. Verificar el resultado

```bash
sudo tools/build/verify-installed-system.sh --disk "$LOSETUP"
```

Reporta `PASS` / `FAIL` / `SKIPPED` por control. Un `SKIPPED` nunca cuenta como
`PASS`: el script sale distinto de 0 si hay algún `FAIL` o `BLOCKED`.

## 6. Arrancar el sistema instalado

```bash
sudo tools/build/run-qemu.sh --disk "$LOSETUP"     # UEFI/OVMF, consola serie
```

La secuencia esperada en la consola es GRUB → kernel → systemd → prompt de
`login` de ORION. El login del usuario creado con `--user` confirma que la
instalación está completa.

## 7. Prueba de extremo a extremo

```bash
sudo tools/build/e2e-install.sh
```

Crea un disco desechable, instala, verifica desde fuera, arranca en QEMU y
comprueba la secuencia de login. Resultado por paso: `PASS`, `FAIL`, `BLOCKED`
o `SKIPPED`; sale 0 sólo si todos los pasos obligatorios son `PASS`.

## 8. Perfiles

| Aspecto | `desktop` | `server` |
|---------|-----------|----------|
| SSH | deshabilitado | habilitado con `sshd-orion.conf` |
| Firewall | `nftables-desktop.nft` (salida + loopback) | `nftables-server.nft` (puertos declarados) |
| Servicios | NetworkManager, timesyncd, nftables, apparmor | + sshd; sin entorno gráfico |
| Disco mínimo | 4 GiB (32 GiB recomendado) | 4 GiB (32 GiB recomendado) |

El perfil elegido queda registrado en `/etc/orion/profile` del sistema
instalado.

## 9. Recuperación

No hay rollback. Si la instalación falla, el disco destino queda en estado
parcial: se descarta y se repite sobre un disco nuevo. Nunca se reintenta sobre
un disco con datos del usuario.
