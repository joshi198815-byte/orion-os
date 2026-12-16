# Cierre FASE 7 - instalacion a disco verificada y version 1.0.0 (2026-12-16)

Plan: `docs/roadmap/PLAN-INTEGRAL-2026-12-15.md`. Previo:
`docs/roadmap/CIERRE-F6-2026-12-15.md` y `docs/roadmap/EVIDENCIA-FINAL-2026-12-15.md`.

## 1. Resultado de la instalacion en disco

Run **49791341622** (`instalacion-vm-test.yml`, `firmware=uefi`, rama `integracion`,
HEAD `95711f9`, conclusion `success`, cache de ISO HIT ~15 min):

    GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=si paquetes=154
    FASE_A=OK paquetes=154
    INTENTO=1 rc=1 FORMATO=P6 DIM=1280x800 COLORES=2 COBERTURA=0.24% MOTIVO=pocos_colores (2 <= 24) VEREDICTO=UNIFORME_O_NEGRA
    INTENTO=2 rc=0 FORMATO=P6 DIM=1280x800 COLORES=4479 COBERTURA=93.18% VEREDICTO=IMAGEN_CON_CONTENIDO
    INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18

Evidencia archivada en `docs/evidence/instalado/`:
`escritorio-instalado-uefi-1280x800.png` (escritorio ORION real del disco
instalado), `serial-instalado-uefi.log` (OVMF `Boot0002 "ORION"` ->
`EFI/ORION/grubx64.efi` -> hostname `orion`), `instalar-uefi-run-49791341622.log`.

Corrida BIOS sobre la ISO 1.0.0 ya cacheada: run **49800533030**
(`firmware=bios`, `integracion`, cache HIT, conclusion `success`):
`version_instalada=1.0.0`, `GUEST INSTALADO=OK disco=/dev/vda usuario=orion
efi=no paquetes=154`, `FASE_A=OK paquetes=154`, `INTENTO=1` negra, `INTENTO=2
rc=0 FORMATO=P6 DIM=1280x800 COLORES=4525 COBERTURA=93.20%
VEREDICTO=IMAGEN_CON_CONTENIDO`, `INSTALACION=OK firmware=bios paquetes=154
cobertura=93.20`. Evidencia en `docs/evidence/instalado/`:
`escritorio-instalado-bios-1280x800.png`, `serial-instalado-bios.log`,
`instalar-bios-run-49800533030.log`.

## 2. Las dos causas del fallo anterior (run 49780680967)

El run 49780680967 habia dado `FASE_A=OK paquetes=154` y
`INSTALACION=FAIL motivo=fase_b_sin_escritorio_instalado`, sin PNGs ni lineas
`INTENTO=` en el artefacto.

| Causa | Evidencia | Fix (commit `95711f9`) |
|---|---|---|
| `Qmp` de `verificar-instalacion.py` no negociaba `qmp_capabilities` (si lo hace `verificar-escritorio.py`). QEMU rechazaba `screendump` (cero frames) y `quit` (el `TimeoutExpired` del run 49777697219) | cero `frame-instalado-*.png`; `serial-instalado.log` solo llega a `orion login:` | `Qmp.__init__` envia `qmp_capabilities`; `screendump` sin `format` (QEMU escribe PNG) y devuelve exito; `fase_b` imprime `INTENTO=... screendump=fallo`/`sin_frame` |
| El sistema instalado no tenia autologin: `orion-identidad` solo generaba `10-orion-theme.conf`, asi que SDDM quedaba en su greeter X11 (el mecanismo que en el live se midio roto en KVM: `sddm` + greeter se queda con el seat) | `serial-instalado.log` llega al login del sistema, `FRAME` no existia; mismo journal del live 0.2.0 (run 49380489923) | `orion-identidad --usuario` GENERA en `$DESTINO` (sin copiar nada del live): enmascara `sddm.service`, borra `display-manager.service`, crea `etc/systemd/system/getty@tty1.service.d/autologin.conf` (`--autologin $USUARIO`) y agrega `exec startplasma-wayland` a `~/.bash_profile`; imprime `IDENTIDAD_AUTOLOGIN=OK usuario=...`. El tema `10-orion-theme.conf` se sigue generando |

Contratos nuevos/actualizados: `tests/test_identidad_instalado.py`
(`test_configura_el_autologin_del_instalado_sin_copiar_el_del_live`) y
`tests/test_identidad_funcional.py` (ejecuta el script con `--origen/--destino` en
/tmp y verifica `autologin.conf`, `sddm.service -> /dev/null` y `.bash_profile`;
12/12 en WSL). `getty@tty1.service.d` sigue en `PROHIBIDAS`: no se copia del live.

## 3. ISO 0.3.0 reusada para el run exitoso

El cambio en `orion-identidad` cambio la clave de cache de la ISO. Se dejo que
`iso-vm-test.yml` (run **49786624149**, push de `95711f9`) construyera y cacheara
la ISO: `BUILD=OK iso=orion-os-0.3.0-x86_64.iso bytes=4405196800`,
`SONDA_IDENTIDAD=OK checks=34`, `ESCRITORIO=OK` BIOS (`intento=6`) y UEFI
(`intento=11`), `SFS_PIPER_MODO=-rwxr-xr-x`. Despues el run de instalacion fue
cache HIT (build skipped). Leccion ya conocida: no lanzar la instalacion con cache
MISS (ENOSPC en `/`).

## 4. Version 1.0.0

- `VERSION` -> `1.0.0`; `orion-profile/profiledef.sh` `iso_version="1.0.0"`;
  `orion-profile/airootfs/etc/os-release` `PRETTY_NAME="ORION OS 1.0.0"`,
  `VERSION="1.0.0 (Guided by Intelligence)"`, `VERSION_ID=1.0.0`.
  Lo exige `tests/test_identidad_os.py` (VERSION == VERSION_ID == iso_version).
- Tests locales: `531 passed, 21 skipped, 16 subtests passed` (pytest completo).
- `docs/roadmap/PENDIENTE-IDENTIDAD-INSTALADO-2026-12-15.md` pasa a **cerrado**.
- README: F6/F7 marcados, seccion del instalador actualizada y "Que falta"
  reducida a lo no medido (BIOS del instalador en CI, captura de voz, captura del
  panel, escritorio fino).

## 5. Release v1.0.0

Tag anotado `v1.0.0` sobre `146be72`. `release-iso.yml` run **49800534880**
(`conclusion=success`, ~29 min; el tag no hereda el cache de rama, asi que
construyo su propia ISO):

    BUILD=OK iso=/work/out/orion-os-1.0.0-x86_64.iso bytes=4405196800
    RELEASE_ARCHIVOS=OK version=1.0.0 partes=3 bytes=4405196800 sha256=366ad752b66d96d1180505ff10a73c95e1f6d5b50689ac66990d7356a146d9be
    RELEASE=OK version=1.0.0 tag=v1.0.0 assets=6

Release: https://github.com/joshi198815-byte/orion-os/releases/tag/v1.0.0

Assets (6): `orion-os-1.0.0-x86_64.iso.part01` (1,992,294,400 B), `.part02`
(1,992,294,400 B), `.part03` (420,608,000 B), `SHA256SUMS`, `Unir-ORION.bat`,
`Unir-ORION.sh`. Las 3 partes suman 4,405,196,800 B = tamano del ISO.

Spot-check de descarga: `part03` bajado con `gh release download` y su sha256
(`b776aa440721017e6f207fbc5ecf9c11ae8b79d0c2941c1da197da01a1e95d9f`) coincide con
`SHA256SUMS`; `Unir-ORION.sh` concatena las 3 partes y corre
`sha256sum -c SHA256SUMS`; el sha256 del ISO (`366ad752...d9be`) coincide con el
del build. Matriz completa en `docs/roadmap/EVIDENCIA-FINAL-1.0.0-2026-12-16.md`.
