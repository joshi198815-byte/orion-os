# Evidencia: ORION OS instalado en disco (UEFI/OVMF, run 49791341622)

Corrida de `instalacion-vm-test.yml` con `firmware=uefi` sobre `integracion`
(HEAD `95711f9`), 2026-12-16, conclusion `success`, cache de ISO HIT (sin build,
~15 min). Descargada del artifact `evidencia-instalacion-uefi`.

## Contrato medido (lineas de `instalar-uefi-run-49791341622.log`)

    GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=si paquetes=154
    FASE_A=OK paquetes=154
    INTENTO=1 rc=1 FORMATO=P6 DIM=1280x800 COLORES=2 COBERTURA=0.24% MOTIVO=pocos_colores (2 <= 24) VEREDICTO=UNIFORME_O_NEGRA
    INTENTO=2 rc=0 FORMATO=P6 DIM=1280x800 COLORES=4479 COBERTURA=93.18% VEREDICTO=IMAGEN_CON_CONTENIDO
    INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18

## Que muestra cada archivo

- `escritorio-instalado-uefi-1280x800.png`: captura QMP (`screendump`) del disco
  instalado arrancado en OVMF, ya en el escritorio ORION (fondo, iconos, asistente,
  Bienvenida y barra en espanol). `INTENTO=1` es la pantalla negra de arranque;
  `INTENTO=2` (~30 s despues) es el escritorio.
- `serial-instalado-uefi.log`: serial del sistema instalado. OVMF carga
  `Boot0002 "ORION"` desde `HD(2,GPT,...)/\EFI\ORION\grubx64.efi`, systemd arranca
  con hostname `orion` y se abre `serial-getty@ttyS0`
  (`ORION OS 7.3.8-arch1-1 (ttyS0) - Guided by Intelligence`).
- `instalar-uefi-run-49791341622.log`: log completo del verificador (instalacion
  desatendida en el live, apagado, arranque del disco y mediciones).

## Como se reproduce

    gh workflow run instalacion-vm-test.yml -f firmware=uefi --ref integracion
    gh run download <run> -n evidencia-instalacion-uefi
