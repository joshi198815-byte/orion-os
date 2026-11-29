# installer — instalador de ORION OS (Fase 3)

Instalador UEFI verificable sobre GPT. **No** implementa un particionador propio:
compone `parted`/`sgdisk`, `mkfs.vfat`, `mkfs.ext4`, `rsync`, `chroot` y
`grub-mkstandalone` (ver `docs/decisions/ADR-0004-installer-architecture.md`).

| Componente | Rol |
| --- | --- |
| `orion-install.sh` | entrypoint: parseo de flags, guardas, orquestación |
| `lib/common.sh` | logging, `die`, `require_*`, saneamiento de secretos |
| `lib/partition.sh` | guardas destructivas, GPT/ESP/raíz/swap, montaje |
| `lib/system.sh` | copia del payload, identidad, usuario, GRUB, servicios |
| `lib/hardening.sh` | AppArmor, nftables por perfil, sysctl, sshd |
| `profiles/desktop.conf` | perfil Desktop (sin SSH, política de firewall de escritorio) |
| `profiles/server.conf` | perfil Server (SSH opcional explícito, entrada restringida) |

## Uso

```bash
sudo installer/orion-install.sh \
  --disk /var/tmp/orion-e2e/disk.img \
  --hostname orion \
  --profile desktop \
  --user orion \
  --password-env ORION_INSTALL_PASSWORD \
  --payload /var/tmp/orion/work/rootfs \
  --swap-mib 512 \
  --yes
```

Sin `--yes` el instalador aborta. En terminal interactiva además exige escribir la
ruta exacta del disco. La contraseña se toma de la variable indicada por
`--password-env` o de stdin sin eco; nunca se escribe en el log ni en el sistema
instalado en claro (`chpasswd` con entrada por stdin).

## Protecciones destructivas (§2.2 de FASE3)

1. `--disk` es obligatorio: el instalador nunca elige el disco solo.
2. `guard_target` rechaza `/dev/sd*`, `/dev/nvme*`, `/dev/vd*`, `/dev/mmcblk*`
   y cualquier dispositivo de bloque físico (sólo archivos de imagen o loop
   devices; `--allow-physical-disk` es una excepción explícita y auditada).
3. `confirm_destructive` imprime modelo, capacidad y particiones que se van a
   destruir antes de tocar nada.
4. Selección ambigua (symlink, ruta inexistente, tamaño 0) se rechaza.

## Esquema de particiones (GPT)

| # | Tipo | Tamaño | Etiqueta | FS |
| --- | --- | --- | --- | --- |
| 1 | ESP (`EF00`) | 512 MiB (mín. 260) | `ORIONESP` | FAT32 |
| 2 | Linux root (`8300`) | resto − swap | `ORIONROOT` | ext4 |
| 3 | Linux swap (`8200`) | sólo si `--swap-mib > 0` | `ORIONSWAP` | swap |

Mínimos: 4 GiB de disco sin swap, 6 GiB con swap de 512 MiB. El rootfs de la Fase 2
(≈565 MiB comprimido en paquetes) deja menos de 1 GiB usado tras instalar.
El `fstab` usa `LABEL=` (no UUID) para no depender del orden de discos.

## Estado real de características

| Característica | Estado | Evidencia |
| --- | --- | --- |
| Instalación en disco virtual UEFI + arranque | ver `docs/reports/PHASE3-AUDIT.md` | `tools/build/e2e-install.sh` |
| GRUB EFI (`grub-mkstandalone` → `BOOTX64.EFI`) | implementado | `lib/system.sh::install_bootloader` |
| Firewall nftables Desktop/Server | implementado y aplicado en la instalación | `platform/system-base/config/security/*.nft` |
| AppArmor | habilitado; perfiles del paquete | `lib/hardening.sh` |
| LUKS2 | **BLOCKED** (no implementado) | — |
| Secure Boot | **BLOCKED** (sin cadena de confianza validada) | — |
| Rollback de actualizaciones | **BLOCKED** (no existe) | — |

Cifrado, Secure Boot y rollback **no** son características disponibles: figuran
como pendientes por requisito explícito de FASE3 §3 y §4.4.

## Pruebas

```bash
tools/testing/run-checks.sh          # suite unitaria + validador del repo
sudo tools/build/e2e-install.sh      # instalación real en disco virtual + doble arranque
```
