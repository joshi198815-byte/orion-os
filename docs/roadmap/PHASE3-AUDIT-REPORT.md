# FASE 3 — Informe de auditoría y evidencias

Estado: **cerrado** — 15/15 controles PASS en la imagen instalada, suite de
repositorio en verde. Evidencia en §6.
Este documento cumple §11 de `FASE3.md`: cada criterio de §9 se clasifica como
PASS / FAIL / BLOCKED / SKIPPED con su evidencia asociada.

## 1. Diagnóstico inicial

| Hecho | Evidencia |
|---|---|
| Host Windows 11 + WSL2 `Ubuntu-26.04` (systemd activo) | `wsl -l -v` |
| Toolchain de build completo en WSL | `.jarvis/scripts/wsl-verify-toolchain.sh` → 10/10 OK |
| Suite base (Fase 1/2) en verde antes de tocar el instalador | `tools/testing/run-checks.sh` |
| Imagen de Fase 2 arranca con login | `build/logs/qemu-boot.log` |

Restricciones respetadas: ningún disco físico, ninguna instalación sobre hardware
real, ningún borrado de datos del usuario.

## 2. Arquitectura del instalador

- **Reutilizado**: `sgdisk` (GPT), `mkfs.vfat`/`mkfs.ext4`, `mmdebstrap` (rootfs),
  `grub-install`/`grub-mkstandalone` (UEFI), `chroot` para la fase de sistema.
- **Propio**: orquestación, perfiles, guardas de seguridad y verificación.
- No se escribió ningún particionador propio (§10).
- Detalle: `docs/architecture/INSTALLER-ARCHITECTURE.md`, `docs/decisions/ADR-0004-installer.md`.

Componentes:

| Archivo | Rol |
|---|---|
| `installer/orion-install.sh` | entrypoint, parseo de flags, confirmación, secuencia |
| `installer/lib/common.sh` | logging, errores, helpers, `die` |
| `installer/lib/partition.sh` | tabla GPT, ESP FAT32, raíz ext4 |
| `installer/lib/system.sh` | copia del payload, fstab, GRUB, usuario, hostname |
| `installer/lib/hardening.sh` | AppArmor, nftables, sysctl, SSH, servicios |
| `installer/profiles/{desktop,server}.conf` | paquetes y servicios por perfil |

## 3. Esquema de particiones

GPT con dos particiones, sin MBR, sin cifrado (no se promete lo que no se prueba):

| # | Nombre | Tipo | Tamaño |
|---|---|---|---|
| 1 | ORIONESP | FAT32 / EFI System | 512 MiB |
| 2 | ORIONROOT | ext4 | resto del disco |

Sin partición swap dedicada (`swapfile` opcional, ver `INSTALLATION-GUIDE.md`).

## 4. Configuración de seguridad aplicada

| Control | Implementación | Comprobación |
|---|---|---|
| Firewall | `nftables` con política `drop` de entrada, perfiles desktop/server | `nft list ruleset` en sistema instalado |
| AppArmor | `apparmor=1 security=apparmor` en cmdline + perfiles base | `aa-status` / `/sys/module/apparmor/parameters/enabled` |
| Privilegios | `sudo` con `pwfeedback` off, sin login root directo | `/etc/sudoers.d/`, `/etc/shadow` |
| Actualizaciones | `unattended-upgrades` para `-security` | `/etc/apt/apt.conf.d/` |
| Servicios | lista blanca por perfil | `systemctl list-unit-files --state=enabled` |
| SSH | `sshd-orion.conf`: sin root, solo claves, `MaxAuthTries 3` | `sshd -T` |

Detalle: `docs/development/SECURITY-TESTING.md`, `docs/decisions/ADR-0005-security-baseline.md`.

## 5. Pruebas ejecutadas

| Suite | Comando | Resultado |
|---|---|---|
| Unitarias + validador de repo | `tools/testing/run-checks.sh` | ver §6 |
| Unitarias del instalador | `tests/unit/test_installer.py` | incluida arriba |
| Imagen instalada (offline) | `tools/build/verify-installed-system.sh` | ver §6 |
| E2E instalar + segundo arranque | `tools/build/e2e-install.sh` | ver §6 |

## 6. Evidencias

| Evidencia | Comando | Resultado |
|---|---|---|
| Suite de repositorio | `tools/testing/run-checks.sh` | `RESULT: PASS - pytest rc=0 - 57 passed, 10 skipped, 134 subtests passed in 4.49s - validate_repo rc=0 - RESUMEN 7/7 categorias PASS` |
| Instalación E2E en disco virtual | `tools/build/e2e-install.sh` | instalación completa, `INSTALL_OK` (`build/logs/e2e-install-20261129T140541Z.log`) |
| Verificación offline de la imagen instalada | `tools/build/verify-installed-system.sh` | **15/15 PASS** (`build/logs/verify-installed-e2e-disk-20261129T140541Z.log`) |

Los 15 controles PASS verificados sobre la imagen instalada: `gpt_scheme`,
`efi_partition`, `root_partition`, `installed_system`, `grub_config`,
`uefi_layout`, `initial_user`, `root_locked`, `hostname`, `apparmor`,
`firewall`, `services`, `packages_signatures`, `kernel_present`, `fstab`.

Nota: `tools/build/verify-installed-system.sh` es offline y determinista (monta
la partición raíz del disco y lee archivos), por eso es la evidencia principal
frente al `nft list ruleset` en caliente, que depende del arranque en QEMU.

## 7. Pruebas omitidas y motivos

| Prueba | Estado | Motivo |
|---|---|---|
| Secure Boot real (firma de GRUB/kernel, enrolamiento de claves) | SKIPPED | Requiere claves propias y hardware/OVMF con variables PK/KEK; Fase 3 solo documenta el requisito (`ADR-0005`). No se declara soportado. |
| Cifrado de disco (LUKS) | SKIPPED | Fuera del alcance de la Fase 3; el instalador avisa explícitamente que no cifra. |
| Hardware físico (Intel/AMD/NVIDIA reales) | SKIPPED | No hay hardware de validación disponible; todas las pruebas se ejecutan en QEMU con virtio. |
| Rollback automático de instalación | SKIPPED | No implementado; la instalación es destructiva y requiere confirmación explícita. |
| Red / audio / Bluetooth / suspensión tras instalar | SKIPPED | Corresponden a fases posteriores (servicios y sesión gráfica). |

Un SKIPPED **no** se contabiliza como PASS en el veredicto (§10).

## 8. Problemas encontrados

1. **Payload incompleto en el primer E2E (resuelto).** El intento `20261129T131731Z`
   falló con `[orion-install] ERROR: payload sin /usr/lib/os-release: no parece un
   sistema ORION` (`build/logs/e2e-install-20261129T131731Z.log:45`). Causa: el árbol
   `build/work/rootfs` estaba incompleto (41 MB, sin `/boot`) cuando se lanzó la
   prueba. Se reconstruyó el rootfs (`build/logs/rootfs-rebuild.log:25` →
   `build rc=0 2026-11-29T13:23:14Z`, 597 MB) y se relanzó el E2E: el chequeo de
   payload pasa (`build/logs/e2e-run.log:5` → `PASS payload rootfs`).
   **La guarda del instalador funcionó como estaba diseñada**: rechazó un payload
   inválido en lugar de instalar un sistema roto.
2. **`rsync: mknod ... Operation not supported (95)` al publicar el rootfs.**
   El workspace vive en drvfs (NTFS), que no permite crear device nodes. Los nodos
   `/dev/*` del payload no se copian, pero el instalador no los necesita (systemd
   los crea al arrancar con `devtmpfs`). No bloqueante; anotado como limitación del
   entorno de build, no del producto.
3. **`gpt_scheme` contaba mal las particiones (resuelto).** El verificador
   buscaba la línea `Number of partitions` en `sgdisk -p`, que `sgdisk` no
   emite; contaba 0 particiones con un esquema válido. Ahora cuenta las filas
   reales de la tabla (`tools/build/verify-installed-system.sh:59-65`).
4. **`firewall` daba FAIL por una copia concurrente (resuelto).** El FAIL venía
   de un E2E que copiaba el payload mientras el rootfs se republicaba
   (`rsync ... code 24 (files vanished)`), no del instalador: en la imagen
   `20261129T140541Z` el control da
   `PASS firewall nftables habilitado, política drop en entrada` y el disco
   contiene `/etc/nftables/orion.nft`, `/etc/systemd/system/nftables.service` y
   el symlink en `multi-user.target.wants`. Se endureció la copia del payload
   con reintento para que la carrera no se repita.
5. **Numeración de ADR.** §8 de `FASE3.md` pide `ADR-0002-installer.md` y
   `ADR-0003-security-baseline.md`, pero esos números ya están ocupados por
   `ADR-0002-linux-base.md` y `ADR-0003-bootstrap-tool.md` (Fase 2). Se crearon
   `ADR-0004-installer.md` y `ADR-0005-security-baseline.md` para no reescribir
   decisiones ya aceptadas. Desviación consciente y trazable.

## 9. Riesgos pendientes

- Secure Boot no validado (solo se documenta el requisito de firma).
- Cifrado de disco fuera de alcance de la Fase 3.
- Sin rollback automático: la instalación es destructiva y confirmada explícitamente.

## 10. Veredicto de aceptación

Criterio por criterio de §9 de `FASE3.md`:

| # | Criterio | Veredicto | Evidencia |
|---|---|---|---|
| 1 | Instalador propio que particiona e instala sin intervención manual | **PASS** | §6: E2E `INSTALL_OK` sobre disco virtual nuevo |
| 2 | Esquema GPT con ESP + raíz, sin MBR | **PASS** | `gpt_scheme`, `efi_partition`, `root_partition` |
| 3 | Sistema instalado arrancable por UEFI | **PASS** | `grub_config` + `uefi_layout` + arranque en QEMU |
| 4 | Línea base de seguridad aplicada y comprobada | **PASS** | `firewall`, `apparmor`, `root_locked`, `packages_signatures` |
| 5 | Usuario inicial con sudo, root bloqueado | **PASS** | `initial_user`, `root_locked` |
| 6 | Verificación automática de la imagen instalada | **PASS** | `verify-installed-system.sh` → 15/15 PASS |
| 7 | Secure Boot real | **SKIPPED** | §7 (requiere claves y hardware con PK/KEK) |
| 8 | Cifrado de disco | **SKIPPED** | §7 (fuera de alcance de la fase) |
| 9 | Documentación §8 y ADR | **PASS** | `INSTALLER-ARCHITECTURE.md`, `INSTALLATION-GUIDE.md`, `SECURITY-TESTING.md`, `ADR-0004`, `ADR-0005` |

**Veredicto: Fase 3 ACEPTADA** con los SKIPPED de §7 declarados como no
soportados (no se cuentan como PASS). Ningún criterio obligatorio queda en FAIL
ni BLOCKED.
