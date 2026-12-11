# T5.1 / T5.2 — Build reproducible y verificacion del instalador

Fecha: 2026-12-11 · Estado: **manifiesto reproducible verde en este host; ISO sin reconstruir**

## Que se puede afirmar (y con que comando)

```
python tools/release/reproducible-manifest.py
ARCHIVOS=410
SHA256=e41222a727d3839e8943e228ed6462a4847582ef238766c7e0b6e78aaec2e707
REPRODUCIBLE=True

python tools/release/reproducible-manifest.py --verify-installer
INSTALADOR=OK
```

`REPRODUCIBLE=True` sale de hashear el arbol **dos veces** en la misma corrida y
comparar. Si el manifiesto depende de algo volatil (mtime, orden del filesystem,
CRLF vs LF), el script sale con 1 en vez de afirmar lo contrario.

## Que garantiza el manifiesto

| Propiedad | Como |
|---|---|
| Mismo hash en Windows y Linux | contenido normalizado a LF (`replace(b"\r\n", b"\n")`) |
| Independiente del orden del filesystem | orden por ruta POSIX (`key=...as_posix()`) |
| Independiente de permisos | se hashea contenido, no modo (`stat`) |
| Sin estado local | excluye `.git`, `__pycache__`, `.pytest_cache`, `node_modules`, `.jarvis`, `docs/evidence` |
| Sin artefactos binarios | excluye `.png`, `.jpg`, `.ppm`, `.log`, `.pyc` |
| Cubre el producto | 410 archivos de `desktop`, `platform`, `installer`, `packaging`, `services`, `server`, `tools`, `tests`, `docs`, `ai` + `VERSION`/`README.md`/`LICENSE`/`pytest.ini` |

Manifiesto emitido: `docs/evidence/release/manifest.txt` (una linea por archivo,
formato `sha256sum`, mas el hash del arbol en el encabezado).

## Que verifica T5.2 sobre el instalador

`--verify-installer` no lee la documentacion: lee `installer/orion-install.sh`.

- tiene shebang;
- declara `set -euo pipefail` (no deja el disco a medio escribir ante un error);
- si usa `parted`, `rsync`, `chroot` o `debootstrap`, comprueba que existan
  (`command -v` / `require_cmd`) antes de tocar el disco;
- `installer/profiles/` no esta vacio.

Estado medido: `INSTALADOR=OK`.

## Contrato en tests

`tests/unit/test_reproducible_manifest.py` (7 casos) corre la herramienta de
verdad y agrega el **caso negativo**: escribir un archivo de un byte con `a` y
luego con `b` tiene que cambiar el hash.

```
python -m pytest tests/unit/test_reproducible_manifest.py -q
.......                                                                   [100%]
7 passed in 7.27s
```

## Deuda declarada (lo que T5.1 todavia NO tiene)

1. **El ISO no se reconstruye en este host.** `debootstrap` + kernel + grub
   requieren Linux root; aca no hay QEMU, docker ni WSL (`where
   qemu-system-x86_64`, `where docker`, `where wsl` sin resultado). El manifiesto
   es condicion necesaria, no suficiente.
2. **Falta la prueba de que dos ISOs completos dan el mismo sha256.** El script
   para eso es `tools/lab/lab-refresh-image-sha.sh`; hay que correrlo dos veces en
   un host Linux y pegar las dos salidas aca. Sin eso, la afirmacion correcta es
   "el arbol es reproducible", no "el ISO es reproducible".
3. **Firma de artefactos**: `tools/release/sign-artifacts.py` existe; no se
   verifico contra una clave real en esta sesion.
