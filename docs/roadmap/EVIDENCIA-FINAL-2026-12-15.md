# ORION OS — matriz de evidencia final (2026-12-15)

Todo lo de abajo sale de un run de esta sesion, no de documentos previos.
Fuente principal: run **49655367631** (rama `integracion`, head `ffb4c10`), `conclusion=success`.

## 1. Estado del repositorio

| Dato | Valor | Como se midio |
|---|---|---|
| Rama | `integracion`, sincronizada con origin | `git status` |
| Version declarada | `0.3.0` | `VERSION` |
| Tests locales | 537 total / 518 passed / 0 failed / 19 skipped | `run_tests` completo |
| Releases publicadas | ninguna (solo el tag `legacy-pre-rebuild`) | `gh release list` |

## 2. La ISO y el escritorio (run 49655367631, success)

| Medicion | Valor | Linea del log |
|---|---|---|
| Binarios de voz en el perfil | `VOZ_BIN=OK piper modo=755`, `VOZ_BIN=OK espeak-ng modo=755` | 925-926 |
| Modo de piper dentro del `airootfs.sfs` | `SFS_PIPER_MODO=-rwxr-xr-x` | 4313 |
| Voz dentro del live | `CHK_ok=voz`, `CHK_ok=vosk_import` | 4396-4398 |
| Sonda de identidad | `SONDA_IDENTIDAD=OK checks=35` | 4411 |
| Escritorio BIOS (KVM) | `ESCRITORIO=OK intento=5 evidencia=evidencia/escritorio.png` | 4486 |
| Escritorio UEFI (OVMF) | `ESCRITORIO=OK intento=9 evidencia=evidencia-uefi/escritorio.png` | 4468 |

### Lo que arreglo este numero

Hasta el run `49633068349` el live daba `SONDA_IDENTIDAD=FAIL motivo=voz` con
`CHK_FAIL=voz VOZ_FALTA=:piper`: el archivo estaba en la imagen pero **no era ejecutable**.
La causa raiz medida en `49641168232`: `preparar.sh` imprimia `VOZ_BIN=OK modo=755` sobre el
perfil, y archiso **rearma los modos** al construir el `airootfs.sfs` — el registro que se aplica
de verdad es `profiledef.sh -> file_permissions`. Con las dos lineas nuevas
(`/usr/share/orion/voz/piper/piper` y `espeak-ng` en `0:0:755`) el guest ya ve `CHK_ok=voz`.

## 3. Costo de CI (para no volver a gastar media hora por un fix chico)

| Workflow | Disparo | Duracion | Para que |
|---|---|---|---|
| `pruebas.yml` | push/PR que toque `tests/**`, `tools/**`, `orion-profile/**` | ~1 min | suite de contrato |
| `iso-vm-test.yml` | push solo a lo que cambia la imagen o su medicion; `workflow_dispatch` | ~25-30 min | construir ISO + escritorio BIOS/UEFI + sonda |
| `instalacion-vm-test.yml` | **solo `workflow_dispatch`** | ~25 min | instalar a disco en QEMU |
| `release-iso.yml` | tag `v*` | ~30 min | publicar ISO en el release |

Verificado en `49654633843`: un push del workflow rapido NO disparo `iso-vm-test.yml`.

## 4. Deudas declaradas (sin captura que las pruebe todavia)

- **Instalacion a disco**: `instalacion-vm-test.yml` nunca corrio; no hay `INSTALADO=OK` medido.
- **Release**: no hay ningun release publicado; `out/orion-os-0.2.0-x86_64.iso` es del 14/12.
- **Voz como experiencia de usuario**: la sonda prueba binarios + import de Vosk, no una sesion de
  voz de punta a punta.
- **Panel de Configuracion**: el contrato es de texto (cada flag citado existe en el script que
  invoca); falta verlo dibujarse en el live.

## 5. Regla que costaron estas corridas

Tres veces el instrumento de CI se leyo como fallo del producto: el prefijo `squashfs-root/` en el
listado del sfs, el `screendump` que escribe PNG con nombre `.ppm`, y el `SFS_PIPER_MODO` medido
sobre un sfs ya borrado. **El instrumento se prueba antes de acusar.**
