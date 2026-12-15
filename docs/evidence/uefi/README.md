# Arranque UEFI de ORION OS — evidencia

Run **49464370157** (`iso-y-escritorio`, `conclusion=success`) ·
https://github.com/joshi198815-byte/orion-os/actions/runs/49464370157

`orion-profile/profiledef.sh` declara dos bootmodes:

```
bootmodes=('bios.syslinux' 'uefi.systemd-boot')
```

Hasta este run el CI solo arrancaba la ISO con el firmware por defecto (BIOS):
la rama **UEFI nunca se habia probado**. Ahora el workflow tiene un paso propio
`Arrancar la ISO en UEFI (OVMF)` que corre el mismo verificador con
`ORION_FIRMWARE=uefi`, y exige el **mismo** veredicto (`ESCRITORIO=OK`).

## Veredicto medido (`verificar-uefi-run-49464370157.log`)

```
ACELERACION=kvm
FIRMWARE=uefi code=/usr/share/OVMF/OVMF_CODE_4M.fd vars=/usr/share/OVMF/OVMF_VARS_4M.fd
INTENTO=1  DIM=1280x800 COLORES=2    COBERTURA=1.08%  MOTIVO=pocos_colores
INTENTO=7  DIM=1280x800 COLORES=6    COBERTURA=6.28%  MOTIVO=pocos_colores
INTENTO=9  DIM=1280x800 COLORES=221  COBERTURA=0.70%  MOTIVO=sin_cobertura (splash)
INTENTO=10 DIM=1280x800 COLORES=3919 COBERTURA=92.65% VEREDICTO=IMAGEN_CON_CONTENIDO
ESCRITORIO=OK intento=10 evidencia=evidencia-uefi/escritorio.png
```

Los intentos 1 a 9 son el arranque de OVMF, la consola y el splash: el medidor
los rechaza y por eso el OK del intento 10 vale. La misma corrida verifico
tambien BIOS (`verificar.log`, `ESCRITORIO=OK intento=6`).

## Como se prueba

```bash
# en el runner (ya lo hace .github/workflows/iso-vm-test.yml)
ORION_FIRMWARE=uefi python3 tools/ci/verificar-escritorio.py out/*.iso ./evidencia-uefi
```

- `ORION_FIRMWARE=uefi` monta OVMF con `pflash` (CODE en solo lectura + una
  **copia escribible** de las VARS, porque las NVRAM se escriben al arrancar).
  Si falta OVMF el verificador falla con `ESCRITORIO=FAIL motivo=sin_ovmf`.
- El paquete `ovmf` se instala en el paso de herramientas del workflow.
- El medidor es el mismo de siempre (`tools/ci/medir-captura.py`): resolucion
  >=1024x700, >24 colores y COBERTURA >=20% de pixeles no negros.

## Archivos

| Archivo | Que es |
|---|---|
| `escritorio-uefi-1280x800.png` | captura del escritorio arrancando por UEFI |
| `verificar-uefi-run-49464370157.log` | log del verificador con los 10 intentos |
| `serial-uefi.log` | serial del guest durante el arranque UEFI |

## Contrato

`tests/test_ci_uefi.py` (6 casos) fija que el perfil declare `uefi.systemd-boot`,
que el runner tenga `ovmf`, que exista el paso UEFI y que exija `ESCRITORIO=OK`
del medidor (no un criterio mas laxo).
