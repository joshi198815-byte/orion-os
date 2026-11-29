# ORION OS — Arquitectura del instalador

- Estado: implementado (Fase 3)
- Versión del instalador: 3.0
- Entrada: `installer/orion-install.sh`
- Decisiones relacionadas: ADR-0004, ADR-0005
- Prueba de extremo a extremo: `tools/build/e2e-install.sh`

## 1. Alcance

El instalador de ORION OS instala el sistema base ya construido (rootfs de la
Fase 2, o cualquier payload equivalente) sobre un **disco virtual**: un archivo
de imagen o un `/dev/loopN`. Produce un disco GPT/UEFI con GRUB, arrancable,
con usuario inicial, perfil Desktop o Server y línea base de seguridad aplicada
y comprobada.

Fuera de alcance por diseño (FASE3 §10):

- no particiona discos físicos ni ejecuta instalaciones sobre hardware real;
- no sustituye `parted`/`sgdisk`/`debootstrap` por herramientas propias;
- no promete Secure Boot ni cifrado de disco (no validados en esta fase);
- no implementa rollback (no existe: no se declara).

## 2. Estructura

```
installer/
  orion-install.sh        # entrada: parseo de flags, orquestación, salida
  lib/common.sh           # log, perfiles, guard_target, geometría GPT
  lib/partition.sh        # plan/create/format/mount/unmount del destino
  lib/system.sh           # copia del payload, identidad, usuario, GRUB, fstab
  lib/hardening.sh        # firewall, AppArmor, sysctl, privilegios, updates, sshd
  profiles/desktop.conf   # perfil Desktop
  profiles/server.conf    # perfil Server
```

Cada librería se carga con `.` desde la entrada y no se invoca sola. Ninguna
función de librería asume estado global más allá de las variables `PRE_*`
exportadas por `load_profile` y `MNT_TARGET`.

## 3. Flujo de ejecución

1. **Parseo y validación de flags.** `--disk` es obligatorio; `--yes` es
   obligatorio en modo no interactivo. Códigos de salida: `0` instalación
   completa, `1` error, `2` uso incorrecto.
2. **Perfil.** `load_profile` lee `profiles/<perfil>.conf` y exporta cada clave
   como `PRE_<CLAVE>`; las claves desconocidas no se interpretan.
3. **Guardas destructivas.** `guard_target` clasifica el destino y
   `confirm_destructive` exige consentimiento explícito (§2.2 de FASE3).
4. **Particionado.** `plan_partitions` calcula la geometría a partir del tamaño
   real del destino y de `MIN_DISK_MIB` del perfil; `create_partitions` escribe
   la GPT; `format_partitions` crea ESP FAT32, raíz ext4 y swap opcional.
5. **Montaje.** `mount_target` monta cada partición con un loop device de
   `offset`/`sizelimit` derivados de la GPT real. No depende de que el kernel
   escanee la tabla (WSL2 y contenedores no traen `udev`/partscan fiable).
6. **Copia del payload.** `system.sh` copia el rootfs preservando atributos y
   enlaces duros, sin cruzar sistemas de archivos ajenos.
7. **Identidad.** hostname, `/etc/hosts`, `machine-id` vacío (se genera en el
   primer arranque), `os-release` de ORION, `/etc/orion/profile`.
8. **Usuario inicial.** Se crea el usuario, se le añade a `sudo` y la
   contraseña se entrega por `chpasswd` en un pipe: no se escribe en disco ni
   se registra en el log.
9. **Arranque.** `grub-install` en modo `--removable`, `grub.cfg` con raíz por
   `LABEL`, `fstab` por etiqueta (independiente del orden de discos).
10. **Endurecimiento.** `apply_security_baseline` aplica firewall, AppArmor,
    sysctl, política de privilegios, de actualizaciones y de SSH según perfil.
11. **Desmontaje y cierre.** `unmount_target` desmonta en orden inverso y se
    liberan los loops. El resumen final lista cada control con su estado.

## 4. Esquema de particiones

| # | Uso | FS | Etiqueta | Tamaño |
|---|-----|----|----------|--------|
| p1 | EFI System Partition | FAT32 | `ORIONESP` | 512 MiB |
| p2 | raíz | ext4 | `ORIONROOT` | resto menos swap |
| p3 | swap (opcional) | swap | `ORIONSWAP` | `--swap-mib N`, sólo si `N > 0` |

Se fija GPT + UEFI. No hay partición `/boot` separada: GRUB lee la raíz ext4
por etiqueta y la ESP sólo contiene el cargador.

## 5. Protecciones contra operaciones destructivas

`guard_target` aborta si el destino:

- es un disco físico (`/dev/sd*`, `/dev/nvme*`, `/dev/vd*`, `/dev/mmcblk*`,
  `/dev/hd*`) — se acepta únicamente con el doble opt-in
  `ORION_I_KNOW_THIS_ERASES_DATA=1`;
- no es un archivo regular ni un `/dev/loop*`;
- está montado o tiene particiones montadas;
- es una selección ambigua (comodines `*` o `?` en la ruta).

`confirm_destructive` imprime modelo, tamaño y particiones del destino y después
exige confirmación: `--yes` en modo no interactivo; en terminal interactiva hay
que **escribir la ruta exacta** del disco. No existe selección automática: el
script nunca deduce el disco con `lsblk`.

## 6. Controles de seguridad aplicados

Ver ADR-0005 para la justificación de cada control y
`docs/development/SECURITY-TESTING.md` para cómo se comprueba.

| Control | Implementación | Comprobación |
|---------|----------------|--------------|
| Firewall | `nftables-{desktop,server}.nft` + `nftables.service` | `nft list ruleset` y política por defecto `drop` |
| AppArmor | perfiles del sistema base + `apparmor.service` | `aa-status` y unidades cargadas |
| Sysctl | `99-orion-hardening.conf` | valores efectivos en `/proc/sys` |
| Privilegios | grupo `sudo` con contraseña, `sudo` auditado | `/etc/sudoers.d/orion` y journal |
| Actualizaciones | `unattended-upgrades` + política de ventana | unidad activa y configuración |
| SSH | `sshd-orion.conf` (`PermitRootLogin no`, `AllowGroups sudo`) | `sshd -T` y perfil (Desktop lo deja apagado) |

Un control que no puede comprobarse se reporta como **no verificado** y el
instalador no lo declara implementado (FASE3 §9).

## 7. Perfiles

`desktop` y `server` comparten esquema de particiones y controles; cambian
política de red, servicios habilitados y SSH. Ver INSTALLATION-GUIDE §4 y
`installer/README.md`.

## 8. Limitaciones conocidas

- Instalación sobre disco virtual únicamente; no hay soporte de hardware real
  ni de instalación en paralelo con otro SO.
- Sin Secure Boot validado y sin cifrado de disco: no se prometen.
- Sin rollback ni snapshot: si el instalador falla a mitad, el disco queda
  inconsistente y la recuperación es reinstalar sobre un disco nuevo.
- El `machine-id` se genera en el primer arranque, no durante la instalación.
- GRUB usa la ruta `--removable` (`BOOTX64.EFI`); no se registran entradas
  NVRAM ni se manipula el firmware.
