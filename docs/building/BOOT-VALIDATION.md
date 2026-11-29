# Validación de arranque (UEFI + QEMU)

Procedimiento reproducible para comprobar que la imagen generada por
`tools/build/build.sh` arranca hasta el prompt de login real.

## Requisitos

- `qemu-system-x86_64` y firmware `ovmf` (instalados por `tools/development/check-env.*`
  y por el provisionamiento de WSL: ver `docs/development/DEVELOPMENT-ENVIRONMENT.md`).
- Imagen construida en `build/out/orion-os-<ver>-<arch>.img`.

## Ejecución

```bash
# build completo (rootfs + imagen)
bash tools/build/build.sh

# arranque con captura de consola serie, esperando el login
bash tools/build/run-qemu.sh --timeout 300 --wait-login
```

Desde Windows, el build y el arranque se lanzan dentro de WSL2:

```powershell
.wsl-run.cmd .jarvis/scripts/orion-build.sh
.wsl-run.cmd tools/build/run-qemu.sh --timeout 300 --wait-login
```

## Validación completa en una sola corrida

`tools/build/verify-image.sh` (coherencia interna, sin arrancar) y
`tools/build/run-qemu.sh` (arranque real) se encadenan en
`.jarvis/scripts/validate-e2e.sh`, que deja la evidencia en
`build/logs/validate-e2e.log` y resume el veredicto:

```bash
bash .jarvis/scripts/validate-e2e.sh          # sale 0 sólo si verify=0 y qemu=0
tail -n 3 build/logs/validate-e2e.log          # última línea: RESULT: PASS/FAIL
```

Desde Windows el arranque de QEMU dura varios minutos, así que se lanza
desacoplado del shell de WSL (si no, al cerrarse el wrapper muere QEMU):

```powershell
wsl -d Ubuntu-26.04 -- bash -lc "bash '/mnt/c/ORION OS/.jarvis/scripts/e2e-bg.sh'"
```

`e2e-bg.sh` mata corridas previas (el patrón de `pkill` vive en el script, no en
la línea de comandos, para no matar al propio shell) y relanza con `setsid nohup`.

## Qué verifica

`run-qemu.sh` arranca la imagen con OVMF (UEFI, sin NVRAM persistente), disco virtio,
consola serie en `-nographic` y escribe la salida en `$ORION_WORK/qemu/console.log`.
Se considera éxito si en el log aparece un prompt de login:

```
orion-os login:
```

y además junta evidencia de:

| Hito | Patrón en consola |
|------|-------------------|
| GRUB UEFI | `GRUB` / `EFI stub` |
| Kernel | `Linux version` |
| systemd como PID 1 | `systemd\[1\]` |
| Unidades alcanzadas | `Reached target` |
| Prompt final | `login:` |

## Credenciales de desarrollo

El rootfs base crea un usuario de consola para pruebas:

- usuario: `orion`
- password: `orion`
- `root` / `root` (sólo en imagen de desarrollo; el endurecimiento está previsto
  para la fase de instalador)

## Diagnóstico de fallos

| Síntoma | Causa probable | Acción |
|---------|----------------|--------|
| No aparece `BOOTX64.EFI` en el build | `grub-install --removable` falló | revisar `build/logs/build-full.log` |
| `Kernel panic - not syncing: VFS: Unable to mount root fs` | `fstab`/`LABEL` no coinciden con la partición | verificar `blkid` en la imagen y `etc/fstab` |
| Arranca pero no hay `login:` | `getty@tty1` no habilitado en `getty.target.wants` | revisar la sección de personalización de `build-base-image.sh` |
| `backup GPT table is corrupt` | la GPT de respaldo no se relocalizó | `sgdisk --move-second-header` (ya aplicado en `build-disk-image.sh`) |
| QEMU cuelga sin salida | falta OVMF o `accel=tcg` no disponible | instalar `ovmf`; en WSL no hay KVM por defecto |

## Artefactos de la corrida

- `build/out/orion-os-<ver>-<arch>.img` — imagen GPT/UEFI (ESP FAT32 + raíz ext4)
- `build/out/*.img.sha256` — checksum
- `build/out/*.img.layout.txt` — tabla de particiones
- `build/out/*.manifest`, `*.rootfs.manifest` — metadatos y lista de paquetes
- `build/logs/build-full.log` — log completo del build (unit `systemd-run` en WSL)
