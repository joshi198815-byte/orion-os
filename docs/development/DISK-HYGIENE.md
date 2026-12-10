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
| La imagen `.img`/`.qcow2`/`.iso` **más reciente** de cada `build/out*/` | Imágenes anteriores y sus sidecars (`.sha256`, `.manifest`) |
| Sus sidecars (`.layout.txt`, `.sha256`, `.manifest`) | `*.pristine.*`, `*.truncated-*`, `*.log.run`, `*.log.prev`, `*.tmp` |
| Resúmenes fijos en `docs/evidence/` (`.txt`, `.png`, veredicto) | Volcados por corrida: `VIRGL-*/`, `prev-run-*/`, logs de QEMU |
| `docs/decisions/`, código de `tools/build/` y `desktop/` | `.pytest_cache/`, `__pycache__/`, `.next/`, `node_modules/` |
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

## Presupuesto (techo duro)

| Directorio | Techo |
|---|---|
| `build/out*/` (entregables) | 2 imágenes vivas, ≤ 8 GB en total |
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

Salida esperada del modo `--apply`: `RESULTADO=OK liberado=<n> GB fallos=0`.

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
  nuevo necesita limpieza, se suma a `JUNK_FILE_GLOBS` / `JUNK_DIRS` en
  `tools/development/clean-artifacts.py` **y** al test de contrato.
- Prohibido commitear artefactos "por si hacen falta": si son regenerables, se
  regeneran; si no lo son, van a `docs/evidence/` como resumen.

El contrato de esta regla vive en `tests/unit/test_disk_hygiene.py`.
