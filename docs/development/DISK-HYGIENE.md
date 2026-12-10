# Higiene de disco: regla de no acumular basura

Esta regla es obligatoria para cualquier build, test, corrida de laboratorio o
sonda que se ejecute sobre ORION OS. El disco es un recurso compartido y una
imagen de 3-4 GB repetida cinco veces deja la máquina sin espacio para el
siguiente build.

> **Regla única:** todo artefacto que se puede regenerar con un comando se borra
> al cerrar el hito. Lo único que se conserva es lo versionado en git y el
> entregable vivo (una imagen por directorio de salida).

## Qué se conserva y qué se borra

| Se conserva | Se borra |
|---|---|
| Todo lo versionado en git (`git ls-files`) | `build/work/`, `build/p5-tests/`, `build/logs/*.pid` |
| La imagen `.img`/`.qcow2`/`.iso` **más reciente** de cada `build/out*/` (1 imagen viva por salida) | Imágenes anteriores y sus sidecars (`.sha256`, `.manifest`) |
| Sus sidecars (`.layout.txt`, `.sha256`, `.manifest`) | Sidecars huérfanos (su `.img` ya no existe) |
| Resúmenes fijos en `docs/evidence/` (`.txt`, `.png`, veredicto) | `docs/evidence/**/VIRGL-*/`, `docs/evidence/**/prev-run-*/` |
| `docs/decisions/`, código de `tools/build/` y `desktop/` | `*.pristine.*`, `*.truncated-*`, `*.log.run`, `*.log.prev`, `*.qemu.log`, `*.tmp`, `*.pid` |
| | `__pycache__/` (bajo `tools/`, `tests/`, `server/`, `services/`, `platform/`, `desktop/`, `installer/`, `packaging/`, `ai/`) |
| | `.pytest_cache/`, `out/` |
| | Basura creada por error en la raíz: `$M`, `$LOG`, `*.log` |

## Dónde se genera

- **Código y docs:** dentro del repo, versionado.
- **Artefactos de build (rootfs, tree de trabajo):** fuera del repo cuando se
  pueda, con los overrides de `tools/build/lib/common.sh`:
  `ORION_WORK=/var/tmp/orion-work` (ext4 nativo, no drvfs).
- **Logs:** siempre en `build/logs/` o en el log del run de CI. Nunca en la raíz
  del repo y nunca un archivo por corrida sin retención.
- **Evidencia de una corrida puntual:** en un directorio `VIRGL-<timestamp>/`
  ignorado por git, y se borra cuando el veredicto quedó escrito.
- **`node_modules/` y `.next/`:** los ignora git; si existen se regeneran con
  `npm install` / `npm run build`. No entran en la allowlist del script para no
  recorrer árboles de terceros: se borran a mano cuando estorban.

## Presupuesto (techo duro)

| Directorio | Techo |
|---|---|
| `build/out*/` (entregables) | 1 imagen viva por salida, ≤ 4 GB por imagen |
| `build/work/` | ≤ 2 GB; se borra al terminar el build |
| `build/logs/` | ≤ 200 MB; retención de la última corrida por tipo |
| `docs/evidence/` | ≤ 200 MB; solo resúmenes, nunca volcados crudos |

Si un directorio supera su techo, la limpieza no es opcional: el hito no está
cerrado hasta que baje.

## Cómo se limpia

El camino único es `tools/development/clean-artifacts.py`. Corre en dry-run por
defecto, sólo borra dentro de la raíz del repo, nunca dentro de `.git/` y rechaza
rutas con `..` o symlinks que escapan la raíz.

```bash
# Ver qué se borraría y cuánto se recupera
python tools/development/clean-artifacts.py

# Borrar
python tools/development/clean-artifacts.py --apply
```

La raíz por defecto es la del repo. Una raíz **fuera del repo** exige
`--force-root` explícito; sin ese flag el script aborta con exit 2 y no toca nada
(así el `--root` no puede usarse para borrar fuera del proyecto). Las rutas se
validan por **resolución real** (`Path.resolve()` + comprobación de ancestros), no
por sintaxis: `..` y symlinks que salen del árbol quedan fuera por construcción.

Si el índice de git no se puede leer (git ausente, repositorio ajeno, índice
ilegible), el script **aborta cualquier `--apply`** con exit 2: sin la lista de
versionados no puede garantizar que no borra evidencia. En dry-run sólo advierte.

Salida esperada del modo `--apply`: `RESULTADO=OK liberado=<n> GB fallos=0` y
exit 0. Con rutas que no se pudieron borrar imprime `RESULTADO=FALLO` y sale 1
(contando como liberado sólo lo que efectivamente se borró; un `rmtree` que deja
parte del árbol tampoco se declara OK). Con avisos de rutas rechazadas o con git
ilegible imprime `RESULTADO=AVISO` y sale 2.

### Un `.gitignore` no desindexa

`docs/evidence/**/VIRGL-*/` y `prev-run-*/` están en `.gitignore`, pero varios de
esos directorios **ya están en el índice**: el patrón no los saca de git. Por eso
el script consulta `git ls-files` (`tracked_paths`) y **nunca borra una ruta que
contenga archivos versionados**; la informa como
`INFO versionado en git (se conserva): <ruta>`. Si git no responde la lista de
protegidos no es un conjunto vacío, es **desconocida**: `tracked_paths()` devuelve
`None`, cualquier `--apply` aborta con exit 2 y el dry-run muestra el plan con
`AVISO` (exit 2) sin borrar nada.

Para que un artefacto deje de ser candidato, hay que sacarlo del índice
(`git rm --cached`) en un commit explícito, no sólo ignorarlo.

## Checklist de cierre de hito

1. `git status --short` no muestra artefactos nuevos fuera de código/docs.
2. `python tools/development/clean-artifacts.py` → si reporta más de 1 GB,
   ejecutar `--apply` antes de dar el hito por cerrado.
3. `build/out*/` conserva sólo la imagen más reciente de cada salida.
4. Ningún `*.log`, `*.pid` ni archivo temporal en la raíz del repo.

## Prohibiciones

- Prohibido `rm -rf "$VAR"` sin validar la variable: ya se documentó el caso de
  un `rm` con variable de entorno vacía. Validar el prefijo (`case "$WORK" in
  */orion*)`) antes de borrar un árbol.
- Prohibido borrar fuera de la allowlist de este documento; si un artefacto
  nuevo necesita limpieza, se suma a `JUNK_FILE_GLOBS`, `JUNK_DIRS` o
  `JUNK_DIR_GLOBS` en `tools/development/clean-artifacts.py` **y** al test de
  contrato (que falla si el doc y el código se desalinean).
- Prohibido commitear artefactos "por si hacen falta": si son regenerables, se
  regeneran; si no lo son, van a `docs/evidence/` como resumen.

El contrato de esta regla vive en `tests/unit/test_disk_hygiene.py`.
