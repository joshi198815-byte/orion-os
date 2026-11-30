# testing

Herramientas de validación y pruebas del repositorio.

## Contenido

| Archivo | Qué hace |
|---------|----------|
| `validate_repo.py` | Validador del repositorio (stdlib puro, 7 categorías): estructura, documentación obligatoria, configuración, secretos, VERSION/CHANGELOG, presencia de pruebas y ejecución de `unittest`. Sale 0 sólo si todo pasa. |
| `run-checks.sh` | Suite completa (pytest + validador) con salida de **una sola línea** `RESULT: PASS/FAIL`. El log íntegro queda en `build/logs/checks.log`. |
| `run-checks.cmd` | Equivalente para Windows (cmd.exe), mismo contrato de salida. |
| `lab-prep.sh` | Fase 4 / Escenario C: verifica el sha256 de la imagen original y crea la copia de trabajo en ext4 nativo de WSL, sin montarla en escritura. No toca el original. |
| `lab-graphical-up.sh` | Arranque gráfico (TCG + WSLg) sobre la copia verificada; deja QMP, serial y capturas en `/var/tmp/orion-lab/logs`. |
| `lab-boot.sh` / `lab-boot-c.sh` | Arranque gráfico sobre la copia de trabajo; `-c` entra directo a `orion-graphical.target` para forzar la sesión Wayland sin display-manager. |
| `lab-prepare-login.sh` | Prepara una copia dedicada para entrar por consola serie y diagnosticar la sesión gráfica. |
| `lab-status.sh` / `lab-observe.sh` / `lab-shot.sh` / `lab-graphical-shot.sh` | Estado del arranque en curso y capturas del framebuffer por QMP. Solo lectura: no arrancan ni matan nada. |
| `lab-inspect.sh` / `lab-bootinv.sh` / `lab-credprobe.sh` / `lab-pamprobe.sh` / `lab-units.sh` | Sondas de solo lectura sobre la copia de trabajo: inventario de arranque, credenciales, PAM/scripts de sesión y unidades de arranque gráfico. |
| `qemu-lab-qmp.py` / `lab-type.py` / `png-ascii.py` | Cliente QMP (status, screendump, key), envío de texto y teclas al guest, y volcado PNG→ASCII para leer capturas sin GUI. |

## Arnés del Escenario C (arranque gráfico)

Todos los `lab-*` trabajan **sobre una copia** en `/var/tmp/orion-lab`; la imagen
de `build/out-graphical` y la de `build/out` no se modifican (el sha256 se
verifica antes y después). El arranque en QEMU corre en **TCG** (no hay KVM
anidable en este host), así que sirve para verificar hitos, no para uso
interactivo.

## Por qué la salida es de una línea

Los wrappers que parsean la salida combinada de los tests (CI, agentes) truncan
el stdout largo y pueden perder la línea de resumen (`32 passed, 9 skipped`),
lo que se reporta como "sin resumen de conteo" aunque la suite haya pasado.
`run-checks.*` manda todo el detalle a `build/logs/checks.log` y deja en stdout
un único veredicto con los conteos **copiados del log**:

```
RESULT: PASS - pytest rc=0 (32 passed, 9 skipped, 88 subtests passed in 3.5s) - validate_repo rc=0 (RESUMEN 7/7 categorias PASS)
```

Una línea no se puede truncar a medias sin que desaparezca el veredicto, así que
"no hay resumen" pasa a ser imposible de confundir con "los tests pasaron".

## Uso

```bash
bash tools/testing/run-checks.sh          # Linux / WSL
tools\testing\run-checks.cmd              # Windows
```

Conteos completos: `build/logs/checks.log`.

Si `pytest` no está instalado en el intérprete (caso típico de un host Linux
recién provisionado, p.ej. WSL con el `python3` del sistema) el script corre
`python -m unittest discover -s tests -t .`, que ejecuta los mismos tests, y lo
dice en el veredicto:

```
RESULT: PASS - unittest rc=0 (Ran 41 tests in 1.407s) - validate_repo rc=0 (RESUMEN 7/7 categorias PASS)
```

Nunca reporta PASS sin haber corrido la suite: si no hay Python en PATH sale 2
con `RESULT: FAIL - no hay python en PATH`.

**Estado:** funcional. Sin dependencias externas (pytest se usa si está
instalado; el validador corre con Python estándar).
