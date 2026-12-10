### Fix de raíz: `/.disk/info` (live medium) — verificado 2026-12-10

El arranque declarado arriba no se sostenía: la ISO reconstruida a las 10:51 **no** llegaba a init.
Medido con el pipeline del repo (`tools/build/e2e-iso.sh --firmware bios`):

```
orion-os-0.1.0-amd64.iso (10:51) → consola serie:
Unable to find a medium containing a live file system
Attempt interactive netboot from a URL?
```

Kernel, initramfs y casper arrancaban; lo que faltaba era el marcador que casper usa para
reconocer el CD como live medium: **`/.disk/info`** (y `/.disk/casper-uuid-generic`).
El ISO tenía `live/filesystem.squashfs`, `live/vmlinuz`, `live/initrd.img` y `volid=ORIONOS`, pero
ningún `/.disk/*` ⇒ casper descarta el medio y cae al prompt de netboot.

Cambios en `tools/build/build-iso.sh`:
- escribe `/.disk/info` + `/.disk/casper-uuid-generic` en el stage antes de `grub-mkrescue`;
- quita `toram` de la cmdline (copiaba 328 MB de squashfs a RAM sin necesidad);
- verificación post-build: si la ISO no contiene `/.disk/info`, el build falla
  (antes solo se comprobaba el squashfs, y por eso el verde tapaba el fallo).

Evidencia tras el fix (misma ISO de 10:51, rearmada con `grub-mkrescue` desde el stage existente):

```
[12:00:04] PASS kernel_arrancó
[12:00:04] PASS initramfs_ok
[12:00:04] PASS init_llegó
[12:00:04] PASS boot_errors (sin panic ni fallo de montaje de raíz)
RESULTADO: PASS firmware=bios iso=orion-os-fix.iso
```

Consola del guest (`docs/evidence/phase-h1/H1-boot-bios.console`):
`Ubuntu 26.04 LTS orion ttyS0` + `orion login:` (systemd completo, agetty en ttyS0).
Log del pipeline: `docs/evidence/phase-h1/H1-e2e-bios.txt`.

### UEFI (OVMF) — misma ISO, veredicto del pipeline

`tools/build/e2e-iso.sh --firmware uefi --stop-on-init` (TCG, sin KVM anidado):

```
[12:06:36] init detectado en la consola: cortando qemu
[12:06:48] PASS kernel_arrancó
[12:06:48] PASS initramfs_ok
[12:06:48] PASS init_llegó
[12:06:48] PASS boot_errors (sin panic ni fallo de montaje de raíz)
RESULTADO: PASS firmware=uefi iso=orion-os-fix.iso
EXIT=0
```

Consola del guest: `docs/evidence/phase-h1/H1-boot-uefi.console` (mismo `orion login:` en ttyS0).
Log del pipeline: `docs/evidence/phase-h1/H1-e2e-uefi.txt`.
Scripts de soporte: `.jarvis/scripts/iso-restage.sh` (rearma el stage sin repetir `mksquashfs`),
`.jarvis/scripts/run-e2e-bios.sh` / `run-e2e-uefi.sh` (corrida con veredicto en log).

## Cierre sobre la ISO del build (no la re-stageada)

Lo de arriba se midió sobre una ISO rearmada desde el stage. Repetido el ciclo completo con el script
(12:11–12:14, `RESULTADO: PASS`) y después `sha256sum -c` + e2e BIOS + e2e UEFI sobre esa ISO:
`docs/evidence/phase-h1/H1-cierre.txt` → `sha256 cea039be3…`, `EXIT_bios=0`, `EXIT_uefi=0`, y
`H1-boot-{bios,uefi}.console` con `orion login:` en ambas firmas.

El validador del propio build tenía un falso negativo: `xorriso -find / -name 'info' -path '/.disk/*'`
devuelve vacío aunque el archivo exista, así que el build rechazaba una ISO correcta. Corregido a
búsqueda por nombre + filtro del prefijo en la salida (y ahora también reporta `casper-uuid-generic`).
