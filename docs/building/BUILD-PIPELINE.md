# Pipeline de construcción — ORION OS

Estado: Fase 2 (Linux Base System). Cierra la etapa 2.3 de `docs/roadmap/IMPLEMENTATION-ROADMAP.md`.

## Etapas

```
platform/system-base/config/packages-*.txt   ← qué paquetes
platform/system-base/config/os-release.in/   ← identidad del sistema
                │
                ▼
tools/build/build-base-image.sh   → build/work/rootfs            (árbol Debian/Ubuntu)
                │
                ▼
tools/build/build-disk-image.sh   → build/out/orion-os-<ver>-<arch>.img  (GPT/UEFI)
                │
                ▼
tools/build/run-qemu.sh           → build/work/qemu/console.log  (prueba de arranque)
```

`tools/build/build.sh` orquesta las tres etapas.

## Contrato de entrada y salida

| Etapa | Entrada | Salida |
|---|---|---|
| rootfs | `packages-base.txt` (+ `optional`, `diagnostics`), `os-release.in`, `VERSION` | `build/work/rootfs` y `build/out/<base>.rootfs.manifest[.packages]` |
| imagen | `build/work/rootfs` | `build/out/<base>.img`, `.sha256`, `.layout.txt`, `<base>.manifest` |
| arranque | imagen | `build/work/qemu/console.log` (+ `login.ok` si hubo prompt) |

`<base>` = `orion-os-${VERSION}-${ARCH}`, con `VERSION` leída de `VERSION` y `ARCH` por defecto `amd64`.

## Uso

```bash
sudo tools/build/build.sh                 # rootfs + imagen
sudo tools/build/build.sh --rootfs-only   # sólo rootfs
sudo tools/build/build.sh --image-only    # sólo empaquetado
sudo tools/build/build.sh --clean         # rm -rf build/
sudo tools/build/build.sh --with-diagnostics --with-optional
sudo tools/build/run-qemu.sh --timeout 240
```

En Windows el build corre dentro de WSL2 mediante `.jarvis/scripts/wsl-run.cmd`:

```bat
.jarvis\scripts\wsl-run.cmd tools/build/build.sh
```

## Variables de entorno

| Variable | Default | Uso |
|---|---|---|
| `ORION_VERSION` | contenido de `VERSION` | nombre de artefactos y `/etc/os-release` |
| `ORION_ARCH` | `amd64` | arquitectura de debootstrap y GRUB |
| `ORION_SUITE` | `resolute` | suite de Ubuntu usada como base |
| `ORION_MIRROR` | `http://archive.ubuntu.com/ubuntu` | mirror de paquetes |
| `ORION_COMPONENTS` | `main,universe` | componentes APT |
| `ORION_WORK` | `build/work` | rootfs + montajes temporales |
| `ORION_OUT` | `build/out` | imágenes, checksums y manifiestos |
| `ORION_ESP_SIZE_MB` | `512` | tamaño de la ESP |
| `ORION_ROOT_EXTRA_MB` | `1024` | holgura libre sobre el rootfs |
| `ORION_LABEL_ESP` / `ORION_LABEL_ROOT` | `ORIONESP` / `ORIONROOT` | etiquetas usadas por `/etc/fstab` |

`build/work` sobre `/mnt/c` (9p de WSL) es lento y no preserva todos los atributos POSIX: para builds reales usá un `ORION_WORK` en el filesystem nativo, por ejemplo
`ORION_WORK=/root/orion-build/work`.

## Requisitos de la toolchain

`qemu-system-x86`, `qemu-utils`, `ovmf`, `mmdebstrap`, `debootstrap`, `gdisk`, `parted`,
`dosfstools`, `e2fsprogs`, `grub-efi-amd64-bin`, `grub-common`, `xorriso`, `mtools`, `rsync`.

Se instalan con `.jarvis/scripts/wsl-toolchain.sh` y se verifican con
`.jarvis/scripts/wsl-verify-toolchain.sh` (10 checks, exit 0 = toolchain completa).

## Garantías

- **Idempotente**: cada corrida descarta el rootfs previo y regenera la imagen.
- **Sin root global**: sólo se requiere root dentro del contenedor/WSL para montajes y `chroot`.
- **Trazable**: `.manifest` registra versión, suite, mirror, cantidad de paquetes y `sha256` de la imagen.
- **Verificable sin root**: `python -m unittest discover -s tests` valida contratos y, si la imagen existe, su layout real.
