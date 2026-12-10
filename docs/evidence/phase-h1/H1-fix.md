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
Log del pipeline: `docs/evidence/phase-h1/H1-e2e-bios.log`.
Scripts de soporte: `.jarvis/scripts/iso-restage.sh` (rearma el stage sin repetir `mksquashfs`),
`.jarvis/scripts/run-e2e-bios.sh` / `run-e2e-uefi.sh` (corrida con veredicto en log).
