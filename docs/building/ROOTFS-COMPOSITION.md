# Composición del rootfs base

## Base

| Elemento | Valor |
|---|---|
| Distribución base | Ubuntu 26.04 LTS (`resolute`) |
| Variante de debootstrap | `minbase` + `merged-usr` |
| Arquitectura | `amd64` |
| Componentes APT | `main`, `universe` |
| Gestor de paquetes | `apt` + `dpkg` (sin snap ni flatpak) |
| Init | `systemd` (`systemd-sysv`) |

Decisión y justificación en `docs/decisions/ADR-0002-linux-base.md`.

## Manifiestos

`platform/system-base/config/` contiene tres listas independientes, un paquete por línea, `#` inicia comentario:

| Archivo | Incluido por defecto | Contenido |
|---|---|---|
| `packages-base.txt` | sí | sistema mínimo arrancable: kernel `linux-image-virtual`, `systemd`, `apt`, `network-manager`, `grub-efi-amd64-bin`, `initramfs-tools`, herramientas de disco |
| `packages-diagnostics.txt` | no (`--with-diagnostics`) | utilidades de diagnóstico para imágenes de laboratorio |
| `packages-optional.txt` | no (`--with-optional`) | extras de escritorio/consola no esenciales |

Reglas del manifiesto:

1. Sólo nombres de paquete (sin versiones pinneadas): la versión exacta queda registrada en el
   `rootfs.manifest.packages` generado, que es la fuente de verdad de la reproducibilidad.
2. Sin duplicados (verificado por `tests/unit/test_build_scripts.py`).
3. Nada de credenciales, tokens ni claves.

## Personalización aplicada por `build-base-image.sh`

| Ruta en el rootfs | Origen / contenido |
|---|---|
| `/usr/lib/os-release`, `/etc/os-release` | `config/os-release.in/orion-os-release`, con la versión de `VERSION` |
| `/etc/hostname` | `orion` (`ORION_HOSTNAME`) |
| `/etc/hosts` | loopback + nombre del equipo |
| `/etc/fstab` | montajes por `LABEL=ORIONROOT`, `LABEL=ORIONESP` y `tmpfs /tmp` |
| `/etc/apt/sources.list` | `suite`, `suite-updates`, `suite-security` sobre `ORION_MIRROR` |
| `/etc/machine-id` | vacío: systemd lo genera en el primer arranque |
| `multi-user.target.wants/` | `NetworkManager`, `systemd-timesyncd`, `getty@tty1` |

## Credenciales de laboratorio

La imagen de Fase 2 crea `root/root` y `orion/orion` (grupos `sudo`, `adm`) para poder
verificar el login en QEMU de forma automatizada. **Es una credencial de laboratorio**: la
Fase 3 debe reemplazarla por `first-boot` obligatorio (ver `docs/roadmap/IMPLEMENTATION-ROADMAP.md`).

## Verificación

```bash
# lista de paquetes instalados y sus versiones exactas
build/out/orion-os-<ver>-<arch>.rootfs.manifest.packages
# resumen de la corrida
build/out/orion-os-<ver>-<arch>.rootfs.manifest
# identidad dentro de la imagen
grep -E '^(NAME|VERSION_ID|BASE_CODENAME)=' /etc/os-release
```
