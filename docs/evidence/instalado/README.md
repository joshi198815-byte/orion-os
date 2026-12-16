# Evidencia: ORION OS instalado en disco (UEFI y BIOS)

- **UEFI/OVMF**: `instalacion-vm-test.yml` con `firmware=uefi` sobre `integracion`
  (HEAD `95711f9`), run **49791341622**, 2026-12-16, conclusion `success`, cache de
  ISO HIT (~19 min).
- **BIOS**: `instalacion-vm-test.yml` con `firmware=bios` sobre `integracion`, run
  **49800533030**, 2026-12-16, conclusion `success`, cache de la ISO **1.0.0** HIT
  (~18 min, `version_instalada=1.0.0`).

Descargadas de los artifacts `evidencia-instalacion-uefi` y `evidencia-instalacion-bios`.

## Contrato medido UEFI (lineas de `instalar-uefi-run-49791341622.log`)

    GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=si paquetes=154
    FASE_A=OK paquetes=154
    INTENTO=1 rc=1 FORMATO=P6 DIM=1280x800 COLORES=2 COBERTURA=0.24% MOTIVO=pocos_colores (2 <= 24) VEREDICTO=UNIFORME_O_NEGRA
    INTENTO=2 rc=0 FORMATO=P6 DIM=1280x800 COLORES=4479 COBERTURA=93.18% VEREDICTO=IMAGEN_CON_CONTENIDO
    INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18

## Contrato medido BIOS (lineas de `instalar-bios-run-49800533030.log`)

    GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=no paquetes=154
    FASE_A=OK paquetes=154
    INTENTO=1 rc=1 FORMATO=P6 DIM=1280x800 COLORES=2 COBERTURA=0.25% MOTIVO=pocos_colores (2 <= 24) VEREDICTO=UNIFORME_O_NEGRA
    INTENTO=2 rc=0 FORMATO=P6 DIM=1280x800 COLORES=4525 COBERTURA=93.20% VEREDICTO=IMAGEN_CON_CONTENIDO
    INSTALACION=OK firmware=bios paquetes=154 cobertura=93.20

## Que muestra cada archivo

- `escritorio-instalado-uefi-1280x800.png` / `escritorio-instalado-bios-1280x800.png`:
  capturas QMP (`screendump`) del disco instalado ya en el escritorio ORION (fondo,
  iconos, asistente, Bienvenida y barra en espanol). `INTENTO=1` es la pantalla negra
  de arranque; `INTENTO=2` (~15-30 s despues) es el escritorio.
- `serial-instalado-uefi.log`: serial UEFI. OVMF carga `Boot0002 "ORION"` desde
  `HD(2,GPT,...)/\EFI\ORION\grubx64.efi`, systemd arranca con hostname `orion` y se
  abre `serial-getty@ttyS0` (`ORION OS 7.3.8-arch1-1 (ttyS0) - Guided by Intelligence`).
- `serial-instalado-bios.log`: mismo arranque del disco en BIOS (sin OVMF);
  hostname `orion` y `serial-getty@ttyS0`.
- `instalar-uefi-run-49791341622.log` / `instalar-bios-run-49800533030.log`: log
  completo del verificador (instalacion desatendida en el live, apagado, arranque
  del disco y mediciones).

## Como se reproduce

    gh workflow run instalacion-vm-test.yml -f firmware=uefi --ref integracion
    gh workflow run instalacion-vm-test.yml -f firmware=bios --ref integracion
    gh run download <run> -n evidencia-instalacion-<firmware>
