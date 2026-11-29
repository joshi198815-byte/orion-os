# testing

Herramientas de validación y pruebas del repositorio.

## Contenido

| Archivo | Qué hace |
|---------|----------|
| `validate_repo.py` | Validador del repositorio (stdlib puro, 7 categorías): estructura, documentación obligatoria, configuración, secretos, VERSION/CHANGELOG, presencia de pruebas y ejecución de `unittest`. Sale 0 sólo si todo pasa. |
| `run-checks.sh` | Suite completa (pytest + validador) con salida de **una sola línea** `RESULT: PASS/FAIL`. El log íntegro queda en `build/logs/checks.log`. |
| `run-checks.cmd` | Equivalente para Windows (cmd.exe), mismo contrato de salida. |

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
