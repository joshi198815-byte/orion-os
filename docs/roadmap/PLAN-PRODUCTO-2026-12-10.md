# ORION OS — Plan para producto real end-to-end

> Fecha: 2026-12-10. Base: `docs/audit/AUDITORIA-END-TO-END.md` + `docs/roadmap/AUDIT-END-TO-END-2026-12-09.md`
> **re-verificados en esta máquina**, no heredados. Entorno medido (`.jarvis/scripts/probe-env.cmd`):
> WSL2 Ubuntu-26.04, kernel 6.18, 8 cores, 11 GB RAM, 954 GB libres en ext4, `/dev/kvm` presente.
> `qemu-system-x86_64`, `mmdebstrap`, `debootstrap`, `parted`, `sgdisk`, `mkfs.vfat`, `mkfs.ext4`,
> `rsync`, `xorriso`, `grub-mkstandalone`, `python3` → **todos FOUND**.
> Conclusión del sondeo: **ISO, boot real y e2e con KVM son ejecutables en esta máquina**, no teóricos.

## Reglas de ejecución (no negociables)

1. **Nada se declara hecho sin un comando corrido en esta sesión con su exit y su salida al lado.**
   Lo que venga de una auditoría previa se re-mide antes de contarlo como cerrado.
2. Cada hito cierra con **tres artefactos**: (a) prueba ejecutada y su log, (b) entrada en
   `docs/UPDATES.md`, (c) commit con mensaje `feat|fix(hn): …`.
3. Si una prueba falla, se arregla **en el hito** — no se difiere ni se marca SKIPPED sin motivo escrito.
4. Nada de prometer lo que no está: si un pilar queda fuera de alcance, se lo quita del `README.md`
   y de `ARQUITECTURA.md` en el mismo commit.
5. Artefactos regenerables (`build/work`, `build/out/*.tmp`) se limpian con
   `python tools/development/clean-artifacts.py --apply` al cerrar cada hito.

## Corrección a la auditoría vigente (medida, no opinada)

`tools/build/e2e-install.sh` (255 líneas) **sí implementa el segundo arranque**: PASO 1 crea el disco
archivo (`:111`), PASO 2 instala (`:136`), PASO 3 `verify-installed-system.sh` (`:158`), y PASO 5
arranca en QEMU y valida kernel/firewall/AppArmor/panic (`:177-240`). La auditoría del 2026-12-09
afirmaba que faltaba "`e2e-install.sh` completo". **Lo que falta es la corrida con evidencia sobre la
imagen vigente, no el script.** H0 lo resuelve.

---

## H0 — Baseline honesto (½ día) · sin esto todo lo demás es fe

**Objetivo:** saber qué pasa hoy, con números.

| # | Comando | Criterio PASS |
|---|---|---|
| 0.1 | `wsl bash -lc "cd '/mnt/c/ORION OS' && python3 -m unittest discover tests"` | `OK` y nº de tests ≥ 410 |
| 0.2 | `python tools/testing/validate_repo.py` | `RESUMEN 7/7 categorias PASS` |
| 0.3 | `bash tools/ci/build-shell.sh` | compila `orion-shell` + tests `tests/cpp` verdes |
| 0.4 | `sudo bash tools/build/e2e-install.sh` | `RESULTADO` con `PASS` en `disk_create`, `install`, `verify_installed`, `kernel_boot`, `boot_errors` |

**Salida:** tabla de baseline en `docs/UPDATES.md`. Cualquier rojo de 0.1–0.4 se arregla antes de
seguir (es deuda que ya existe, no del plan).

**Riesgo:** 0.4 instala en archivo de disco con `chroot` y `losetup`; en WSL puede requerir
`modprobe loop` (ya previsto en `installer/lib/partition.sh:87`) y correr como root dentro de WSL.

---

## H1 — ISO live híbrida arrancable (2–3 días) · bloqueador #1 del producto

**Por qué primero:** hoy solo hay `.img` (`build/out*/orion-os-0.1.0-amd64.img`, verificado con `dir`).
Sin ISO no hay entrega: no se puede grabar un USB ni arrancar en un equipo.

**Trabajo:**
1. `tools/build/build-iso.sh` (nuevo, mismo estilo que `build-disk-image.sh`: `set -euo pipefail`,
   `die`, `require_cmd`, trap con `rc=$?`):
   - rootfs live vía `mmdebstrap --variant=essential` + overlay de `desktop/` (reusa `ORION_WORK`/`ORION_OUT`).
   - `mksquashfs` del rootfs → `/live/filesystem.squashfs` (comprimir `xz`, un solo hilo por defecto).
   - kernel + initramfs copiados del rootfs a `/live/`.
   - `grub-mkstandalone` para `BOOTX64.EFI` (UEFI) + `eltorito` BIOS con `grub-mkrescue`/`xorriso`,
     `-isohybrid-mbr` para arranque desde USB.
   - `sha256` del `.iso` + `.manifest`.
2. `tools/build/e2e-iso.sh` (nuevo): arranca la ISO en QEMU dos veces —(a) `-bios OVMF` UEFI,
   (b) BIOS legacy— y exige en la consola serial evidencia de initramfs + shell arrancado.

**Prueba de cierre:**

```bash
sudo bash tools/build/build-iso.sh                       # ISO en build/out
file build/out/orion-os-*-amd64.iso                      # "ISO 9660 CD-ROM filesystem ... (DOS/MBR boot sector)"
sha256sum -c build/out/orion-os-*-amd64.iso.sha256
bash tools/build/e2e-iso.sh --firmware uefi              # PASS: arrancó y levantó el shell
bash tools/build/e2e-iso.sh --firmware bios              # PASS idem
```

**Criterio PASS:** las 4 líneas con exit 0 y `RESULTADO: PASS` de `e2e-iso.sh` en ambas firmas.
**Riesgo:** OVMF puede no estar instalado (`ovmf` package) → `require_cmd` con mensaje claro, y
`e2e-iso.sh --firmware bios` sigue siendo obligatorio.

---

## H2 — Instalador sobre disco real, con guardas (2 días) · bloqueador #1b

**Por qué:** `installer/orion-install.sh:4` dice literalmente "disco VIRTUAL (archivo de imagen o loop)".
Eso es lo único que hoy impide instalar en un equipo.

**Trabajo:**
1. `installer/lib/partition.sh`: distinguir destino archivo vs dispositivo de bloque
   (`-b "$DISK"`); rechazar si contiene el sistema live (`findmnt -no SOURCE`), si está montado,
   si es removible sin `--i-know` , si < 32 GB, o si no es `disk` entero (`/sys/block/*/partition`).
2. `--yes-destroy-disk <DISK>` obligatorio para dispositivo de bloque: sin esa bandera, `die`.
3. Detección NVMe (`/dev/nvme0n1` → `p1`) vs SATA (`/dev/sda` → `1`) en el particionado y en GRUB.
4. `e2e-install.sh` gana `--disk-kind block`: usa un `virtio-blk` de verdad dentro de un guest
   (no loop desde el host) y repite PASO 3 + PASO 5 sobre `/dev/vda`.

**Prueba de cierre:**

```bash
bash -n installer/orion-install.sh && shellcheck installer/**/*.sh   # sin errores
sudo bash tools/build/e2e-install.sh                                 # PASO 1-5 PASS (archivo)
sudo bash tools/build/e2e-install.sh --disk-kind block               # PASS sobre /dev/vda
# guarda negativa: debe fallar con die, no instalar
sudo installer/orion-install.sh --disk /dev/sda --hostname x --user u   # exit != 0, "falta --yes-destroy-disk"
```

**Riesgo real:** un bug de guarda puede borrar el disco del usuario. Los tests negativos 3 y 4 son
obligatorios antes de commitear; nunca se corre `--disk-kind block` contra hardware del host.

---

## H3 — Canal de actualizaciones firmado (3 días) · bloqueador #2

**Por qué:** `services/updates/` está vacío (verificado con `dir`). Un OS sin parches es un OS muerto.

**Trabajo:**
1. `services/updates/orion-repo/`: `make-repo.sh` con `apt-ftparchive` + `gpg --detach-sign` de
   `Release`, keyring `orion-archive-keyring.gpg` embebido en el rootfs, `sources.list.d/orion.list`
   con `signed-by=`.
2. `services/updates/orion-update` (Python o shell POSIX): `status|check|upgrade|rollback-check`,
   con `apt-get -o Dir::Etc::TrustedParts` y salida legible; unit + timer systemd.
3. `services/updates/orion-repo/build-package.sh` para empaquetar un DEB de prueba (`orion-hello`).
4. Integración en `build-base-image.sh`: keyring + sources.list + unidad del timer.

**Prueba de cierre (dentro del guest, no simulada):**

```bash
# host: publicar orion-hello 1.0 y 1.1
bash services/updates/orion-repo/make-repo.sh build/repo
# guest instalado: orion-update check → ve 1.1; orion-update upgrade → instala
# guest: apt-get install -y orion-hello && dpkg -s orion-hello | grep Version  → 1.1
# prueba negativa: firmar con clave ajena → apt-get update DEBE fallar por NO_PUBKEY
```

**Criterio PASS:** versión instalada cambia 1.0 → 1.1 desde el repo propio, y la prueba negativa
rechaza la firma. Evidencia: `docs/evidence/updates/T11-update-channel.txt`.

---

## H4 — Firma de artefactos y verificación en el instalador (1 día)

`gpg --armor --detach-sign` de `.iso`/`.img` + `tools/build/verify-signature.sh`; el instalador se
niega a desplegar un payload sin firma válida (o con `--allow-unsigned` explícito para laboratorio).
**Prueba:** firma válida → PASS; byte alterado → falla con "firma inválida".

---

## H5 — CI que prueba el producto (2 días) · bloqueador #3

Hoy `.github/workflows/ci.yml` tiene `validate` (Python) y `shell` (Qt6 + `tests/cpp`), pero **no
construye la imagen ni arranca QEMU** (leído: 72 líneas, jobs `validate` y `shell`).

**Trabajo:** job `image` en `ubuntu-24.04` con `mmdebstrap`+`qemu-system-x86` instalados, que:
1. construye ISO con `ORION_WORK=/var/tmp`,
2. corre `e2e-iso.sh --firmware bios` con TCG (`-accel tcg`, sin KVM en runner),
3. sube logs y el `.manifest` como artifact; **falla** si el boot no llega a shell.

**Prueba:** `gh workflow view` + run verde con artifact `orion-iso-logs` y `PASS` dentro del log.
**Riesgo:** tiempo de runner (25–40 min). Se cachea el rootfs base por hash de `build-base-image.sh`.

---

## H6 — Honestidad de producto (½ día, obligatorio antes de cualquier release)

`README.md` y `ARQUITECTURA.md` declaran pilares vacíos (`ai/`, `server/`, `packaging/`). Decisión
explícita, una de dos por pilar:
- **arrancar** (H7/H8), o
- **quitar del pitch** y dejar `docs/roadmap/BACKLOG.md` con el motivo.

**Prueba:** `grep -rn "AI\|Server" README.md ARQUITECTURA.md` sin afirmaciones no respaldadas por código.
Hoy `server/`, `ai/*` y `packaging/` contienen **solo `README.md`** (verificado).

---

## H7 — Servicios de uso diario (4–5 días)

`services/networking/orion-network` (NetworkManager D-Bus real), `services/power/orion-power`
(UPower + sysfs backlight), panel de control mínimo en QML consumiendo los D-Bus. Cierra deuda
#2, #14, #15 de `docs/roadmap/PHASE4-TECH-DEBT.md`.
**Prueba:** `test_*` con D-Bus mockeado + corrida in-guest con captura de pantalla del panel.

## H8 — Perfil AI / Server (solo si H6 decide arrancarlos)

`ai/` con permisos explícitos (`ai/permissions/` ya existe como carpeta vacía) y `server/` con
`installer/profiles/server.conf` ya escrito. Sin esto, se quitan del pitch.

---

## Orden y dependencias

```
H0 (medir) ──┬─► H1 (ISO) ──► H2 (instalar en disco real) ──► H3 (updates) ──► H4 (firmas)
             └─► H5 (CI)  ◄── H1        H6 (honestidad) en paralelo, obligatorio antes de release
                                           H7 / H8 después de H3
```

**Primer verde con derecho a llamarse producto:** H0+H1+H2+H3 con evidencia en `docs/UPDATES.md`
y CI de H5 en verde. Eso es "se instala desde USB, arranca en hardware y se actualiza firmado".

## Presupuesto estimado

| Hito | Días | Bloqueador que cierra |
|---|---|---|
| H0 | 0.5 | — (baseline) |
| H1 | 2–3 | #1 ISO |
| H2 | 2 | #1b disco real |
| H3 | 3 | #2 updates |
| H4 | 1 | #2b firmas |
| H5 | 2 | #3 CI |
| H6 | 0.5 | honestidad |
| H7 | 4–5 | uso diario |
| H8 | 5+ | pilares vacíos |

Total hasta el primer release defendible (H0–H6): **~11 días de trabajo de una persona**.
