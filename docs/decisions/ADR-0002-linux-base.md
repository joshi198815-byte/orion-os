# ADR-0002 — Base Linux y herramienta de bootstrap para ORION OS

- **Estado:** Aceptado
- **Fecha:** Fase 2 (Sistema base Linux)
- **Decisores:** equipo de plataforma de ORION OS
- **Reemplaza a:** ninguno

## Contexto

La Fase 2 debe producir una imagen de disco arrancable por UEFI con kernel, initramfs, GRUB EFI, systemd y una raíz mínima propia (no una Ubuntu Desktop despojada).

Restricciones reales del entorno de construcción medido el 2026-11-29:

| Hecho verificado | Evidencia |
| --- | --- |
| Host: Windows 10 (10.0.19045) con WSL 3.0.5.0 | `wsl --version` |
| Distro de construcción: **Ubuntu 26.04.1 LTS (resolute)**, amd64 | `/etc/os-release`, `dpkg --print-architecture` |
| Kernel del host de build: `6.18.58.1-microsoft-standard-WSL2` | `uname -r` |
| `debootstrap` 1.0.142ubuntu2 incluye `scripts/resolute` | `/usr/share/debootstrap/scripts/resolute` |
| `mmdebstrap` 1.5.7-3 disponible en `resolute/universe` | `apt-get install mmdebstrap` |
| Root cloud oficial de resolute publicado | `HTTP 200` en `cloud-images.ubuntu.com/resolute/current/resolute-server-cloudimg-amd64-root.tar.xz` |
| `sgdisk` 1.0.10, `mke2fs` 1.47.2, `python3` 3.14.4 presentes | `--version` |

No hay KVM anidado disponible en WSL2; la validación de arranque debe usar TCG.

## Opciones evaluadas

| Opción | Ventajas | Costos |
| --- | --- | --- |
| **Root cloud oficial** (`*-root.tar.xz`) | Reproducible, publicado y firmado (`SHA256SUMS.gpg`), ya trae systemd y kernel. | Raíz "opinada" del proveedor; incluye paquetes de cloud (cloud-init, netplan, snapd) que hay que retirar; difícil de auditar paquete por paquete. |
| **`debootstrap`** | Universal, en todas las distros Debian/Ubuntu, script `resolute` presente. | Segunda etapa frágil, no verifica firmas por defecto sin keyring explícito, ensucia el host, poca reproducibilidad. |
| **`mmdebstrap`** | Verifica firmas de `Release` con keyring explícito, usa `apt` real, soporta modos `auto`, `unshare`, `root`, es rápido, genera manifiesto de paquetes, pensado para reproducibilidad. | Paquete de `universe` (no `main`); requiere keyring y mirror explícitos. |
| Construir una imagen con `systemd-repack`/`mkosi` | Moderno y declarativo. | Introduce otra cadena de herramientas no instalada y difícil de auditar en esta fase; se sale del alcance mínimo. |

## Decisión

1. **Distribución base:** Ubuntu 26.04 LTS, codename `resolute`, arquitectura `amd64`.
2. **Herramienta de bootstrap:** **`mmdebstrap`** en modo `root`, con:
   - `--variant=important` (sin `Recommends`),
   - `--components=main,universe`,
   - mirror explícito `http://archive.ubuntu.com/ubuntu`,
   - `/usr/share/keyrings/ubuntu-archive-keyring.gpg`,
   - `--include` alimentado desde `platform/system-base/config/packages-*.txt`.
3. **`debootstrap` queda como herramienta de respaldo**, no como camino principal, porque soporta `resolute` pero no verifica firmas por defecto.
4. **Root cloud descartado** para la imagen final: se usó sólo como verificación de que la distribución y su cadena de herramientas existen, no como fuente de la raíz.

Razón principal: `mmdebstrap` es la única opción disponible que combina verificación criptográfica de metadatos APT, una raíz mínima realmente elegida por nosotros (no recortada) y un manifiesto de paquetes utilizable como entrada de reproducibilidad.

## Consecuencias

- La construcción requiere `mmdebstrap` y `dpkg`/`apt` en el host de build (WSL2 Ubuntu 26.04 lo cumple).
- El artefacto final se genera con `grub-efi-amd64-bin` + `linux-image-virtual` y **no** con `linux-image-generic` completo, para mantener el tamaño bajo control; esto se registra en el manifiesto de build.
- Sin KVM, cada arranque de validación en QEMU usa emulación TCG: es lento (minutos) y no representa rendimiento real.
- La firma de `Release` se valida, pero **no** se afirma reproducibilidad bit-a-bit: sólo se registra el hash SHA-256 del artefacto y las versiones exactas de cada paquete.

## Riesgos

| Riesgo | Mitigación |
| --- | --- |
| `resolute` es una versión en desarrollo: los paquetes cambian entre builds. | Registrar versiones exactas y hash del artefacto en cada build; snapshots APT en una fase posterior. |
| WSL2 no permite arranque UEFI real. | La validación UEFI se hace con QEMU + OVMF; el hardware real queda para fase posterior. |
| `mmdebstrap` vive en `universe`, que puede deshabilitarse en el host. | `00-check-host.sh` verifica el binario y falla con código distinto de cero. |
| El chroot dentro de WSL puede fallar por `mount` no permitido. | El pipeline monta `/proc`, `/sys`, `/dev` con `--bind` sólo dentro del chroot y desmonta en un `trap`; si falla, aborta. |

## Verificación

- `tools/build/build-base-image.sh` falla si `mmdebstrap` no está o si la firma de `Release` no valida.
- `tests/integration/test-base-image.py` comprueba que el manifiesto generado contiene `mmdebstrap`, `resolute` y `amd64`.
- El arranque real se valida con `tools/qemu/boot-uefi.sh` (ver `docs/development/QEMU-TESTING.md`).

## Referencias

- `FASE2.md` §3 (decisión de distribución base)
- `docs/architecture/BASE-SYSTEM-ARCHITECTURE.md`
- `docs/development/BASE-SYSTEM-BUILD.md`
- [`ADR-0001-monorepo.md`](ADR-0001-monorepo.md)
