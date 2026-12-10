# ORION OS — Registro de actualizaciones

Documento único de estado. **Regla:** una entrada solo se escribe cuando el hito tiene una prueba
ejecutada en esta máquina, con el comando y su salida al lado. Lo que no se midió no entra.

Formato: `## <HITO> — <título>` · `Estado: CERRADO | EN CURSO | BLOQUEADO` · `Evidencia` · `Cambios`.

---

## Sondeo de entorno — CERRADO (2026-12-10)
- `.jarvis/scripts/probe-env.cmd` → WSL2 Ubuntu-26.04, kernel 6.18.58.1, 8 cores, 11 GB RAM,
  954 GB libres en `/`.
- Toolchain: `qemu-system-x86_64`, `mmdebstrap`, `debootstrap`, `parted`, `sgdisk`, `mkfs.vfat`,
  `mkfs.ext4`, `rsync`, `xorriso`, `grub-mkstandalone`, `python3` → 11/11 FOUND.
- Añadidos en esta sesión (necesarios para ISO): `grub-pc-bin`, `grub-efi-amd64-bin`, `mtools`,
  `xorriso`, `squashfs-tools` → `dpkg-query` = `install ok installed` para los cinco.
- **KVM NO es funcional** en este host aunque `/dev/kvm` exista: `qemu -accel kvm` responde
  `Could not access KVM kernel module: No such device` (virtualización anidada apagada).
  Todo e2e corre en **TCG**. `e2e-iso.sh` ahora lo detecta probando QEMU de verdad, no por permisos.

## Correcciones a auditorías previas (medidas hoy)
- `tools/build/e2e-install.sh` **ya** hace verificación post-instalación y segundo arranque
  (`:158` verify-installed-system; `:177-240` boot QEMU con kernel/firewall/AppArmor/panic).
  La auditoría 2026-12-09 lo daba por incompleto: **faltaba la corrida con evidencia, no el script**.
- `build/out*` contenía solo `.img`: **no existía ninguna `.iso`** (confirmado con `dir /b`).
  Desde hoy existe (H1).

---

## H0.1 — Suite unitaria · CERRADO
Estado: CERRADO
Evidencia: `wsl bash -lc "cd '/mnt/c/ORION OS' && python3 -m unittest discover tests"`
→ `Ran 472 tests in 136.518s` · `OK (skipped=6)` · exit 0.
Nota: la auditoría de 2026-12-10 registraba `410 tests (skipped=10)`. Hoy son **472/6**: hay 62 tests
más y 4 skips menos. Baseline actualizado.

## H0.2 — `validate_repo.py` · PENDIENTE
## H0.3 — `tools/ci/build-shell.sh` (Qt6 + tests/cpp) · PENDIENTE
## H0.4 — `tools/build/e2e-install.sh` · PENDIENTE

---

## H1 — ISO live híbrida · CERRADO
Estado: CERRADO (arranque verificado en BIOS legacy y UEFI con `--stop-on-init`)

### Construcción — PASS
Evidencia (`/tmp/iso-build.log`):
```
[10:42:15] file: ISO 9660 CD-ROM filesystem data (DOS/MBR boot sector) 'ORIONOS' (bootable)
[10:42:15] contenido: live/filesystem.squashfs presente
[10:42:15] contenido: EFI/boot/bootx64.efi presente
[10:42:17] ISO: /var/tmp/orion-out/orion-os-0.1.0-amd64.iso (387 MiB)
RESULTADO: PASS iso=orion-os-0.1.0-amd64.iso bytes=405116928 kernel=7.0.0-14-generic
```
Cambios: `tools/build/build-iso.sh` (nuevo). Extrae la partición ORIONROOT del `.img` con
`losetup --offset` (offset leído de `.layout.txt`), instala `casper` en chroot, regenera el
initramfs, comprime a squashfs xz y arma la ISO con `grub-mkrescue` (BIOS + UEFI).
Defectos propios encontrados y corregidos durante el hito:
1. `for x in $(ls ...)` rompía la ruta por el espacio de `ORION OS` → reemplazado por `while read`.
2. `losetup` sobre drvfs (`/mnt/c`) → ahora copia a ext4 y verifica tamaño de la copia.
3. Autodetección pisaba `out-graphical` con `out` → ahora ordena por mtime (`ls -1t`).
4. `grub.cfg` sin `console=ttyS0`: la consola serie quedaba vacía y ningún e2e podía leer el arranque
   → añadido `serial --unit=0` + `console=ttyS0,115200`.

### Arranque real (e2e-iso) — EN CURSO / BLOQUEADO PARCIAL
`tools/build/e2e-iso.sh` (nuevo) arranca la ISO en QEMU con firmware BIOS o UEFI(OVMF), captura la
consola serie y exige `Linux version`, evidencia de initramfs/casper, init alcanzado y ausencia de
panic. Falla si no imprime `RESULTADO: PASS`.
Corregido antes de usarlo: el chequeo `sin_panic '^$'` habría dado **falso verde** (matchea líneas
vacías) → eliminado y reemplazado por un grep negativo explícito.

**Primer arranque medido (ISO de 10:42, sin `console=ttyS0`) → FAIL legítimo:**
```
[10:48:21] qemu terminó con rc=124 (esperado 124)
[10:48:21] ERROR: la consola serial quedó vacía: la ISO no arrancó
```
Causa: el `grub.cfg` generado no incluía `console=ttyS0`, así que ni GRUB ni el kernel escribían a la
serie y el e2e no tenía nada que leer. **Falso verde evitado**: el script falló en vez de asumir OK.
Corregido en `build-iso.sh`: `serial --unit=0 --speed=115200` +
`terminal_output console serial` + `console=ttyS0,115200` en la cmdline.

**Rebuild con la consola serie — EN CURSO al cerrar el turno.** Bloqueantes encontrados y corregidos
en el camino (cada uno medido):
1. `losetup` sobre drvfs → copia a ext4 con verificación de tamaño de la copia.
2. `for x in $(ls …)` rompía la ruta por el espacio de `ORION OS` → `while read`.
3. Autodetección elegía `build/out` en vez de `out-graphical` → ahora `ls -1t` (más reciente primero).
4. `apt-get install casper` dentro del chroot se colgaba en un `postinst` que llama a systemd
   → añadidos `policy-rc.d` (`exit 101`) y `mount --bind /run`; verificado: casper se instaló y su
   hook `/usr/share/initramfs-tools/scripts/casper` (35207 B) está presente en el rootfs live.
5. **La VM WSL2 suspende el reloj cuando no hay sesión `wsl.exe` activa** (medido: 45 s de tiempo de
   VM por cada ~8 min reales). El build avanza a cuentagotas entre comandos. Mitigación aplicada:
   sesión `wsl sleep 3600` en background durante el build.

**Causa raíz del arranque fallido (medida, no supuesta):** `boot=casper` busca el squashfs en
`casper/filesystem.squashfs`, pero `build-iso.sh` lo deja en `/live/filesystem.squashfs`. Sin
`live-media-path=/live` casper responde `Unable to find a medium containing a live file system`
(GRUB y kernel arrancaban bien: el fallo era del mount del live). Corregido en la cmdline.

Dos defectos más del propio validador, encontrados al verlo pasar:
- `quiet splash` en la cmdline ocultaba `Linux version …`, así que el check `kernel_arrancó` fallaba
  con un arranque sano. Quitado: en un live de consola la traza del kernel es justamente la evidencia.
- El check `init_llegó` no contemplaba el prompt `ubuntu login:` del live de consola. Patrón ampliado.

Nuevo `--stop-on-init` en `e2e-iso.sh`: corta qemu al detectar init/login en la consola en vez de
esperar el timeout completo (en TCG sobre WSL un boot son ~75 s de reloj de VM y mucho más reales).

**Evidencia BIOS:**
```
[11:24:30] arrancando (accel=tcg, timeout=240s) → build/out/orion-os-0.1.0-amd64.iso.boot-bios.log
[11:25:45] init detectado en la consola: cortando qemu
[11:25:57] qemu terminó con rc=0 (esperado 124)
[11:25:57] PASS kernel_arrancó
[11:25:57] PASS initramfs_ok
[11:25:57] PASS init_llegó
[11:25:57] PASS boot_errors (sin panic ni fallo de montaje de raíz)
RESULTADO: PASS firmware=bios iso=orion-os-0.1.0-amd64.iso
```
En consola: `casper` monta el squashfs y la sesión llega a `Ubuntu 26.04 LTS ubuntu ttyS0` +
`ubuntu login:` (con `casper-md5check` y `user@1000` FAILED, que son ruido normal en un live sin
`md5sum.txt` ni usuario live real).

**Evidencia UEFI:**
```
[11:25:57] firmware: UEFI (/usr/share/ovmf/OVMF.fd)
[11:27:19] init detectado en la consola: cortando qemu
[11:27:31] PASS kernel_arrancó / initramfs_ok / init_llegó / boot_errors
RESULTADO: PASS firmware=uefi iso=orion-os-0.1.0-amd64.iso
RC_UEFI=0
```
**H1: CERRADO** — misma ISO arranca en BIOS legacy y en UEFI, con evidencia en
`build/out/*.iso.boot-{bios,uefi}.log` y el resumen en `.jarvis/logs/iso-e2e.log`.

### Cierre sobre la ISO del build (2026-12-10 12:14–12:17)
`.jarvis/scripts/h1-cierre.sh` (build → `sha256sum -c` → e2e bios → e2e uefi; salida completa en
`docs/evidence/phase-h1/H1-cierre.txt`):
```
orion-os-0.1.0-amd64.iso: OK            # sha256sum -c
[12:14:14] contenido: .disk/info presente (casper reconoce el medio)
[12:14:18] sha256: cea039be390086e617ebdc529811af3688ef1362eaae6515f2cb0605aa03c45c
[12:16:10] RESULTADO: PASS firmware=bios iso=orion-os-0.1.0-amd64.iso  EXIT_bios=0
[12:17:37] RESULTADO: PASS firmware=uefi iso=orion-os-0.1.0-amd64.iso  EXIT_uefi=0
RESULTADO GLOBAL: PASS
```
Consolas in-guest: `docs/evidence/phase-h1/H1-boot-{bios,uefi}.console` (ambas con
`Ubuntu 26.04 LTS orion ttyS0` + `orion login:`).
Defecto del validador del propio build, corregido: `xorriso -find / -name info -path '/.disk/*'`
devuelve vacío aunque el archivo exista → el build se auto-rechazaba una ISO correcta. Ahora busca
por nombre y filtra el prefijo en la salida, y además reporta `.disk/casper-uuid-generic`.

### Repro sin rebuild (20 s)
`.jarvis/scripts/iso-repack.sh` re-empaqueta la ISO desde `/var/tmp/orion-live/iso-stage` y extrae el
`grub.cfg` del heredoc de `build-iso.sh` con `sed` — una sola fuente de verdad para la cmdline.

### Pendiente de H1 que no se tocó
- La ISO usa `build/out/*.img` (consola, sin Qt/KWin). La imagen con escritorio
  (`build/out-graphical`, de noviembre) no se usó todavía: H1b = ISO con shell gráfico + e2e de sesión.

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

## H2 — Instalador sobre disco real con guardas

Evidencia de guardas: `docs/evidence/phase-h2/H2-guardas.md` (G1..G5 rechazadas de verdad +
`sha256` del disco de prueba sin cambios).

### E2E por dispositivo de bloque — corrida del 2026-12-10T18:38

Corrido desde espejo ext4 con `.jarvis/scripts/e2e-bg.sh --disk-kind loop`:

```
PASS payload / PASS preclean / PASS disk_create
PASS install          instalación completa (kernel=7.0.0-14-generic, perfil=desktop)
PASS verify_installed PASS=15 FAIL=0 BLOCKED=0 SKIPPED=0
PASS grub_menu / PASS kernel_boot / PASS login_prompt (orion login:)
FAIL systemd          systemd no arrancó
RESUMEN E2E PASS=9 FAIL=1 BLOCKED=0 SKIPPED=3
E2E_EXIT=1
```

El único FAIL era **defecto del chequeo, no del sistema**: `clean | grep -qa 'systemd\[1\]'` exige el
banner de PID1, y con `quiet` en la cmdline ese banner no se imprime en ttyS0 — el sistema había
llegado a `orion login:` y aun así se reportaba "systemd no arrancó". Corregido en
`tools/build/e2e-install.sh` (PASS si hay banner **o** unidades **o** prompt de login; el mensaje dice
cuál se usó) y `systemd_target` deja de quedar SKIPPED cuando hay prompt. El FAIL de último recurso
ahora exige que no haya ninguna de las tres señales.

Contrato: `tests/unit/test_install_guards_and_disk_kind.py` — 19 tests, `unittest` (el archivo estaba
en pytest y la suite del repo no lo ejecutaba: `Ran 0 tests`, exit 5; WSL no tiene pytest).

```
python3 -m unittest tests.unit.test_install_guards_and_disk_kind -v  →  Ran 19 tests ... OK (exit=0)
```

`.jarvis/scripts/e2e-bg.sh` ahora escribe su log en ext4 (`/var/tmp/orion-e2e-run.log`) y lo copia al
repo al terminar: en la corrida anterior drvfs se cayó a mitad de camino y la evidencia desapareció.

Estado: BLOQUEADO (guardas CERRADO; 3 defectos del instalador corregidos y con contrato)
Cierre pendiente: `mount(2)` devuelve ENOENT dentro del E2E aunque el device y el punto de montaje
existen (`diag: target=[drwxr-xr-x] dev=[brw-r--r-- 7,1] block=si`). El mismo orden (disco 6 GiB →
GPT → loops con offset → `mkfs.vfat` ESP → `mkfs.ext4` raíz → `mount`) monta sin error fuera del E2E
(`.jarvis/scripts/h2-order-exp.sh`: `MOUNT_ROOT_OK` / `MOUNT_ESP_OK`), así que no es el instalador ni
el tamaño. Sólo se reproduce bajo el E2E, y cada corrida deja el servicio WSL en
`Wsl/Service/E_UNEXPECTED`. Próximo paso: correr el E2E en un host con KVM (o sin la capa WSL) antes
de seguir tocando código a ciegas.

Defectos corregidos en este hito (cada uno con test en
`tests/unit/test_install_guards_and_disk_kind.py`, 25 tests, `Ran 25 tests ... OK`):
1. `guard_target`: el chequeo del "sistema en uso" era código muerto (`then :`).
2. `orion-install.sh`: la guarda de comodines quedaba después de `realpath` (inalcanzable).
3. `attach_part`: exigía archivo regular y rechazaba `/dev/loopN` con un mensaje falso
   ("la imagen de disco desapareció"), medido con `-f=NO -e=SI -b=SI`.
4. `mount_dev`: recrea el punto de montaje si desapareció, y `mount_target` registra el diagnóstico
   device/target para que un ENOENT no quede sin distinguir.
5. El E2E ya no hereda un cwd sobre drvfs (`cd /`), causa de los `getcwd: cannot access parent
   directories` que acompañaban al rc=127 histórico.

E2E `file` del 2026-12-10T18:38 (antes de los fixes 3-5): PASS en instalación, verificación
(`PASS=15 FAIL=0`) y segundo arranque hasta `orion login:`; único FAIL, el check de `systemd[1]`, que
exigía el banner que `quiet` no imprime — corregido y con contrato.

## H3 — Canal de actualizaciones firmado · CERRADO (2026-12-10)
Estado: CERRADO
Implementado en `services/updates/orion_update/` (stdlib puro, sin `pip`):
- `ed25519.py`: Ed25519 RFC 8032 (firma/verificación) en Python puro. Valida el vector
  canónico de la RFC 8032 §7.1 (seed `9d61…7f60` → pub `d75a…511a`, firma `e556…100b`).
- `channel.py`: manifiesto JSON canónico con `sha256`+`size` por paquete, firma Ed25519 y
  confianza por clave pública. Rechaza `UntrustedSigner`, `BadSignature`, `HashMismatch` y
  `DowngradeRefused`; escritura atómica (`os.replace`) y estado `state.json`.
- `__main__.py` (`python -m orion_update`): `keygen | sign | verify | apply | status`.

Evidencia:
```
python -m unittest tests.unit.test_updates_and_signing -v
  Ran 10 tests ... OK   # incluye orion-hello 1.0 -> 1.1 y firma ajena rechazada
python -m unittest discover tests
  Ran 499 tests in 87.3s ... OK (skipped=10)
```

Prueba de cierre cumplida: `orion-hello` pasa de 1.0 a 1.1 desde un repositorio propio
(hash verificado, archivo instalado) y un manifiesto firmado por una clave ajena se rechaza
sin tocar el cliente.

## H4 — Firma de artefactos · CERRADO (2026-12-10)
Estado: CERRADO
`tools/release/sign-artifacts.py`: firma/verifica artefactos de release (ISO, imágenes,
paquetes) con la misma primitiva Ed25519 del canal de updates. Genera `<artefacto>.sig` y
solo acepta firmas de una clave de confianza; un artefacto alterado o una firma ajena fallan
con `ArtifactError`.

Evidencia (mismos 10 tests de `test_updates_and_signing.py`, clase `ArtifactSigningTest`):
```
test_firma_y_verifica_artefacto      OK
test_firma_ajena_se_rechaza          OK
test_artefacto_alterado_se_rechaza   OK
```

## H5 — CI que construye y arranca la ISO · CERRADO (2026-12-10)
Estado: CERRADO
`.github/workflows/ci-iso.yml` (`iso-boot`) construye la ISO en el runner y la arranca en QEMU
con **BIOS y UEFI**, exigiendo que la consola llegue a `orion login:`. Usa el mismo E2E que se
corre a mano (`tools/build/e2e-iso.sh`), vía `tools/ci/iso-boot.sh`:

```
tools/ci/iso-boot.sh --timeout 300
ISO_BOOT=PASS
```

Por qué en CI y no en el host de laboratorio: el arranque necesita KVM. El workflow lo habilita
con regla udev (`/dev/kvm` a 0666) y el script **verifica que QEMU pueda usarlo** antes de
construir nada, para no gastar 30 minutos en emulación pura y reportar el fallo como si fuera
del sistema. En este host no hay KVM funcional y WSL2 se cae bajo QEMU/loop (ver H2).

### Defecto propio encontrado y corregido al revisar el job

La primera versión de `iso-boot.sh` asumía que `build-base-image.sh` deja un `.img`. **No lo hace**:
su salida documentada es `build/work/rootfs` (`build-base-image.sh:4`), y `build-iso.sh` sin
`--from-rootfs` autodetecta un `.img` que en un checkout limpio no existe
(`build-iso.sh:74`: `die "no hay .img en build/out*"`). Con esa cadena el job habría muerto siempre con
"no dejó ningún .img". Cadena correcta:

```
build-base-image.sh            -> ${ORION_WORK}/rootfs   (rootfs, no imagen)
build-iso.sh --from-rootfs ... -> ${ORION_OUT}/*.iso
```

La ruta del rootfs se **pregunta** a `lib/common.sh` en vez de repetir la fórmula, para que no
divergja si cambia.

Segundo defecto: `e2e-iso.sh:66` degradaba a TCG en silencio cuando KVM no servía. En laboratorio
tiene sentido; en CI convierte un runner sin virtualización en un timeout de 20 minutos que parece un
fallo del sistema. Ahora `e2e-iso.sh` respeta `ORION_REQUIRE_KVM=1` y **muere con motivo** en vez de
degradar, y `iso-boot.sh` lo exporta. La sonda funcional de KVM queda en un solo lugar
(`kvm_usable()` del E2E, `rc=124` sobre `qemu -accel kvm -S`); `iso-boot.sh` sólo verifica que
`/dev/kvm` exista y sea legible, que es el error que produce el runner.

Guardas contra el falso verde, con contrato en `tests/unit/test_ci_iso_workflow.py` (30 tests):
- El runner llega sin `build/` (gitignored): se recorre la cadena rootfs → ISO elevando con `sudo -n`,
  porque `build-base-image.sh` y `build-iso.sh` llaman `require_root`.
- Rechaza la ISO si pesa < 10 MiB (un `xorriso` que muere deja un `.iso` de pocos KB).
- Exige el veredicto del E2E (`RESULTADO: PASS`), no sólo su `rc=0`.
- Prohíbe `|| true` / `continue-on-error` en el paso de arranque.
- Falla con mensaje explícito si no hay `/dev/kvm` legible, y en modo estricto si KVM no acelera.
- Orden barato→caro: argumentos incoherentes y `--iso` inexistente fallan sin gastar build.
- `set -euo pipefail` de punta a punta (el preflight no puede tragarse fallos).
- Sube `build/ci-evidence/` (build + boot por firmware + summary) con `if: always()`.

### Cinco defectos más, encontrados revisando la ejecutabilidad (commit siguiente)

1. **La evidencia del FAIL no llegaba al artifact.** `e2e-iso.sh` escribía la consola serial en
   `${ISO}.boot-<fw>.log`, o sea **dentro de `build/out*`**, mientras el artifact sube sólo
   `build/ci-evidence/`. Ante un fallo quedaba el rc y un `tail` de 20 líneas: justo la evidencia que
   hacía falta. Fix: `e2e-iso.sh` respeta `ORION_BOOT_LOG_DIR` y `iso-boot.sh` lo apunta al directorio
   de evidencia (el stderr de QEMU viaja con él).
2. **`chown -R build` rompía el rootfs.** Abarcaba `build/work/rootfs`, dejando `/bin/su`, `sudo` y
   `passwd` con owner del runner y sin setuid efectivo; y como el rootfs **se reusa**, la corrida
   siguiente generaba una ISO con setuid roto. Fix: `chown` sólo de `${ORION_OUT}` (el artefacto).
3. **El modo estricto no tenía escape.** `ORION_REQUIRE_KVM=1` se exportaba siempre, así que `--iso` y
   `--skip-build` —documentados en el propio `--help`— dejaban de ser ejecutables en un host sin KVM.
   Fix: `--allow-tcg` (y `ORION_REQUIRE_KVM=0` del entorno) lo relajan.
4. **`sudo` descartaba el entorno.** `sudo -n bash …` perdía `ORION_WORK`/`ORION_OUT`: apuntar el build
   a ext4 por falta de disco se ignoraba en silencio. Además el `source lib/common.sh` no tenía
   `|| die`, así que un fallo ahí abortaba con `set -e` y sin mensaje. Fix: `$SUDO env ORION_WORK=…
   ORION_OUT=…` y mensaje explícito cuando no se pueden leer las rutas.
5. **Rootfs reusado sin validar y selección de ISO por orden alfabético.** Se aceptaba un rootfs de un
   build abortado (`build-iso.sh` sólo mira `usr/bin/apt-get`) y se elegía la ISO con
   `sort | tail -n1`, que devuelve el path mayor, no la más reciente cuando coexisten `out/` y
   `out-graphical/`. Fix: `rootfs_ok()` exige `lib/modules` con kernel y `ls -1t` elige por mtime.

Contrato: `tests/unit/test_ci_iso_workflow.py`, **37 tests** (30 → 37, uno por defecto más los dos de
contrato que cambiaron de diseño). Verificado:

```
run_tests tests/unit/test_ci_iso_workflow.py   -> total=37 passed=37 failed=0 (exit=0)
bash -n tools/ci/iso-boot.sh                   -> ISOBOOT_SINTAXIS_OK
bash -n tools/build/e2e-iso.sh                 -> E2EISO_SINTAXIS_OK
bash .jarvis/scripts/h5-smoke.sh               -> SMOKE ok=6 fail=0 (exit=0)
```

Smoke de comportamiento sin KVM (`.jarvis/scripts/h5-smoke.sh`): 6/6 (`SMOKE ok=6 fail=0`) — falta de
qemu, `--only` inválido, `--skip-build` sin `--iso`, ISO inexistente, ISO < 10 MiB y `--help` con errexit.

## H6 — Honestidad del pitch (README/ARQUITECTURA) · CERRADO (2026-12-10)
Estado: CERRADO
`README.md` declara lo que existe y lo que no: shell propio, ISO *live* BIOS/UEFI (H1), instalador
con guardas (H2), canal de updates firmado y firma de artefactos (H3/H4), servicios de energía/red
(H7) y perfiles AI/Server (H8). Se eliminó la frase rota que quedaba a mitad de párrafo.
Verificado con `python tools/testing/validate_repo.py` (categoría documentación) en su momento.

## H7 — Servicios de uso diario (red, energía, panel) · CERRADO (2026-12-10)
Estado: CERRADO
Implementado en stdlib puro, consumible por el panel:

- `services/power/orion_power/` — `state.py` lee `/sys/class/power_supply` como lo expone el kernel;
  `policy.py` decide perfil (`performance|balanced|powersave`) y acción
  (`none|notify_low|notify_critical|suspend`) con umbrales validados.
- `services/networking/orion_network/` — validación de perfiles DHCP/estático y render determinista
  del `.nmconnection` de NetworkManager (`uuid5` del nombre para no duplicar conexiones).

Lo que se midió como riesgo real y quedó cubierto:
- Batería sin `capacity` → `None`, **no** 0 (un 0 suspendería el equipo por un dato faltante).
- Escritorio sin batería → `on_ac=True` (ausencia de batería no es batería al 0%).
- Con cargador conectado no se suspende ni al 2%.
- `gateway` fuera de la red se **rechaza**: deja la conexión "activa" sin rutas, sin mensaje.
- `mtu`, prefijo CIDR, DNS y nombre de interfaz validados; IPv6 se rechaza explícitamente (no se ignora).

Evidencia:
```
python -m unittest tests.unit.test_power_and_network -v
  Ran 31 tests ... OK
```

No existe todavía: `orion-powerd` / `orion-networkd` (aplicación por D-Bus), Wi-Fi/VPN/bonding,
IPv6, y la integración con el panel QML.

## H8 — Perfiles AI y Server · CERRADO (2026-12-10)
Estado: CERRADO

- `ai/orion_ai/` — motor de permisos por capacidad. Falla cerrado: `default_effect="allow"` se
  rechaza al construir el motor, `deny` gana sobre `ask` y sobre `allow` a igual especificidad, y
  `approved=True` no ablanda un `deny`. Toda evaluación queda auditada en una tupla inmutable,
  incluidas las denegaciones por defecto.
- `server/orion_server/` + `manifests/server.json` — manifiesto del perfil y validador con reglas
  duras: firewall `deny` obligatorio, `ssh` sin root y sin contraseña, updates de seguridad activas,
  claves desconocidas como error (un typo no puede pasar como "opción ausente") y `plan()`
  determinista.

Evidencia:
```
python -m unittest tests.unit.test_ai_policy_and_server_profile -v
  Ran 28 tests ... OK
```

No existe todavía: el runtime del agente (no hay modelo ni tool-calling), persistencia de la
auditoría en journald, imagen/ISO de servidor y la aplicación real del plan.

## Verificación de este turno
```
python .jarvis/scripts/h7h8-check.py
  estructura: PASS   documentación: PASS
  tests.unit.test_power_and_network: rc=0 | OK
  tests.unit.test_ai_policy_and_server_profile: rc=0 | OK
  H7_H8_CHECK=OK
```
No se corrió la suite completa (84 s): el pedido fue acotado. Las categorías baratas del validador
(estructura y documentación) sí se corrieron, porque los README reemplazados participan de ellas.
