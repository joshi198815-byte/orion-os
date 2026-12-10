#!/usr/bin/env python3
"""Limpieza de artefactos regenerables del arbol de ORION OS.

Regla del proyecto (docs/development/DISK-HYGIENE.md): todo lo que genera un
build, un test o una corrida de laboratorio se puede borrar y regenerar. Lo
unico que se conserva es el entregable vivo (la imagen .img/.qcow2/.iso mas
reciente de cada directorio de salida) y lo que esta versionado en git.

Uso:
    python tools/development/clean-artifacts.py            # dry-run, no borra
    python tools/development/clean-artifacts.py --apply    # borra de verdad

Seguridad:
  * La raiz por defecto es la raiz del repo. Cualquier otra raiz exige
    --force-root explicito: sin ese flag el script aborta sin tocar nada.
  * Sólo borra rutas dentro de la raiz y nunca dentro de .git/.
  * Rutas con '..', symlinks que escapan la raiz o rutas absolutas externas se
    rechazan y se reportan como SKIP (exit=2).
  * Sin --apply no toca el disco: imprime el plan.

Codigos de salida:
  0 = limpio / limpieza aplicada sin fallos
  1 = hubo rutas que no se pudieron borrar
  2 = hubo avisos (rutas rechazadas) o quedan avisos pendientes
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Nombres de archivo que son siempre basura de una corrida anterior.
JUNK_FILE_GLOBS = (
    "*.pristine.*",
    "*.truncated-*",
    "*.log.run",
    "*.log.prev",
    "*.pid",
    "*.tmp",
    "*.qemu.log",
)

# Directorios cuyo contenido completo es regenerable.
JUNK_DIRS = (
    "build/work",
    "build/p5-tests",
    ".pytest_cache",
    "out",
)

# Directorios regenerables que aparecen repetidos en varios subarboles.
# Se acota la busqueda a los arboles de codigo para no recorrer build/ (que
# contiene imagenes de varios GB).
JUNK_DIR_GLOBS = (
    "docs/evidence/**/VIRGL-*",
    "docs/evidence/**/prev-run-*",
    "tools/**/__pycache__",
    "tests/**/__pycache__",
    "server/**/__pycache__",
    "services/**/__pycache__",
    "platform/**/__pycache__",
    "desktop/**/__pycache__",
    "installer/**/__pycache__",
    "packaging/**/__pycache__",
    "ai/**/__pycache__",
)

# Basura creada por error en la raiz del repo (nombres literales).
ROOT_JUNK_NAMES = ("$M", "$LOG")

# Basura suelta en la raiz. NO es recursivo: build/logs/ tiene su propio
# tratamiento y los logs de una corrida viven ahi, no en la raiz.
ROOT_JUNK_GLOBS = ("*.log",)

# Extensiones que identifican una imagen de disco (el entregable).
IMAGE_SUFFIXES = (".img", ".qcow2", ".iso")


def is_junk_name(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in JUNK_FILE_GLOBS)


def is_inside(path: Path, root: Path) -> bool:
    """True si path resuelve dentro de root y no dentro de root/.git."""
    try:
        resolved = path.resolve()
    except OSError:
        return False
    root = root.resolve()
    if resolved != root and root not in resolved.parents:
        return False
    git_dir = root / ".git"
    return not (resolved == git_dir or git_dir in resolved.parents)


def _files_under(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return [p for p in directory.rglob("*") if p.is_file()]


def sidecar_owner(name: str) -> str | None:
    """Nombre de la imagen a la que pertenece un sidecar, o None.

    Un sidecar es un archivo cuyo nombre empieza por el nombre de una imagen
    ('...img.sha256', '...img.layout.txt'). El patron de pristine/truncated se
    resuelve aparte por JUNK_FILE_GLOBS.
    """
    for suffix in IMAGE_SUFFIXES:
        marker = suffix + "."
        index = name.find(marker)
        if index != -1:
            return name[: index + len(suffix)]
    return None


def plan_output_dir(directory: Path) -> list[Path]:
    """En un directorio de salida conserva la imagen mas reciente y sus
    sidecars; borra el resto de imagenes, sus sidecars y los sidecars
    huerfanos (cuyo .img ya no existe)."""
    files = _files_under(directory)
    junk: set[Path] = {p for p in files if is_junk_name(p.name)}
    images = [p for p in files if p.suffix in IMAGE_SUFFIXES and p not in junk]

    keep: Path | None = None
    if images:
        def _mtime(path: Path) -> float:
            # El .img puede desaparecer entre rglob y la medicion (build en
            # paralelo): no debe tumbar el dry-run entero.
            try:
                return path.stat().st_mtime
            except OSError:
                return 0.0

        keep = max(images, key=_mtime)
        for old in images:
            if old == keep:
                continue
            junk.add(old)
            for side in files:
                if side != old and side.name.startswith(old.name):
                    junk.add(side)

    # Sidecars sin imagen viva: su .img base ya no esta en el directorio.
    existing = {p.name for p in files}
    for candidate in files:
        if candidate in junk:
            continue
        owner = sidecar_owner(candidate.name)
        if owner is None or owner == candidate.name:
            continue
        if owner not in existing:
            junk.add(candidate)

    return sorted(junk)


def tracked_paths(root: Path) -> set[Path] | None:
    """Rutas versionadas en git bajo root, o None si git no respondio.

    La distincion entre 'el repo no tiene nada versionado' (set vacio) y 'git
    no respondio' (None) es de seguridad: sin ella, un git ausente o un indice
    ilegible dejaria el protegido vacio y --apply borraria artefactos
    versionados (un .gitignore no desindexa).
    """
    try:
        top = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            check=True,
        )
        toplevel = Path(top.stdout.decode("utf-8", "replace").strip()).resolve()
        listed = subprocess.run(
            ["git", "-C", str(toplevel), "ls-files", "-z"],
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    names = listed.stdout.decode("utf-8", "replace").split("\0")
    return {toplevel / name for name in names if name}


def is_tracked(path: Path, tracked: set[Path] | None) -> bool:
    if not tracked:
        return False
    return any(t == path or path in t.parents for t in tracked)


def candidate_paths(root: Path = REPO_ROOT) -> tuple[list[Path], list[str]]:
    """Candidatos a borrar (sin filtrar por git) y avisos, sin tocar el disco."""
    targets: set[Path] = set()
    warnings: list[str] = []

    for name in ROOT_JUNK_NAMES:
        candidate = root / name
        if candidate.exists() or candidate.is_symlink():
            targets.add(candidate)

    for pattern in ROOT_JUNK_GLOBS:
        # glob sin '**': solo la raiz, nunca recursivo.
        for match in root.glob(pattern):
            if match.is_file() or match.is_symlink():
                targets.add(match)

    for rel in JUNK_DIRS:
        directory = root / rel
        if directory.is_dir():
            targets.add(directory)

    for pattern in JUNK_DIR_GLOBS:
        for match in root.glob(pattern):
            if match.is_dir() or match.is_symlink():
                targets.add(match)

    out_dirs = sorted(d for d in root.glob("build/out*") if d.is_dir())
    for directory in out_dirs:
        targets.update(plan_output_dir(directory))

    logs = root / "build" / "logs"
    if logs.is_dir():
        targets.update(p for p in logs.iterdir() if is_junk_name(p.name))

    safe: list[Path] = []
    for path in sorted(targets):
        if is_inside(path, root):
            safe.append(path)
        else:
            warnings.append(f"SKIP fuera de la raiz: {path}")

    # Si un ancestro ya esta en la lista, el hijo es redundante.
    result = [
        p
        for p in safe
        if not any(p != other and other in p.parents for other in safe)
    ]
    return result, warnings


def build_plan(root: Path = REPO_ROOT) -> tuple[list[Path], list[str]]:
    """Rutas realmente borrables: candidatos que no estan versionados en git."""
    candidates, warnings = candidate_paths(root)
    tracked = tracked_paths(root)
    return [p for p in candidates if not is_tracked(p, tracked)], warnings

def path_size(path: Path) -> int:
    try:
        if path.is_symlink() or path.is_file():
            return path.stat().st_size
    except OSError:
        # Symlink colgante o archivo que desaparecio entre el plan y la medicion.
        return 0
    total = 0
    for current, _dirs, files in os.walk(path):
        for name in files:
            f = Path(current) / name
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total


def human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def _handle_remove_error(func, path, exc):
    """Reintenta tras quitar el bit de solo-lectura (Windows deja .img readonly).

    Si el reintento tambien falla, re-lanza: shutil.rmtree se traga las
    excepciones del handler, y un borrado a medias reportado como OK es peor
    que un fallo visible.
    """
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError as retry_exc:
        raise OSError(f"no se pudo borrar {path}: {retry_exc}") from exc


def remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        try:
            path.unlink()
        except PermissionError:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            path.unlink()
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_handle_remove_error)
    else:
        shutil.rmtree(path, onerror=_handle_remove_error)
        # Con `onerror` rmtree no propaga: si quedo algo, es un fallo real.
        if path.exists():
            raise OSError(f"quedo sin borrar: {path}")
    if path.exists():
        raise OSError(f"quedo sin borrar: {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Borra artefactos regenerables de ORION OS (dry-run por defecto)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="borra de verdad; sin este flag solo se imprime el plan",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="raiz a limpiar (default: raiz del repo; otra raiz exige --force-root)",
    )
    parser.add_argument(
        "--force-root",
        action="store_true",
        help="permite limpiar una raiz fuera del repo; sin esto el script aborta",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()
    repo = REPO_ROOT.resolve()
    if not args.force_root and root != repo and repo not in root.parents:
        print(f"ERROR: --root fuera del repo: {root}")
        print("       La garantia de 'solo dentro del repo' se rompe asi.")
        print("       Si es intencional, repetir con --force-root.")
        return 2
    if not root.is_dir():
        print(f"ERROR: --root no es un directorio existente: {root}")
        return 2

    git_ok = tracked_paths(root) is not None
    if not git_ok:
        print(f"ERROR: no se pudo leer el indice git de {root}")
        print("       Sin esa lista no se puede garantizar que no se borre")
        print("       evidencia versionada (un .gitignore no desindexa).")
        if args.apply:
            print("       Abortado sin borrar nada. Revisar git o commitear.")
            return 2
        print("       AVISO: el plan de abajo se calculo sin la proteccion de git.")

    candidates, warnings = candidate_paths(root)
    tracked = tracked_paths(root)
    protected = [p for p in candidates if is_tracked(p, tracked)]
    targets = [p for p in candidates if not is_tracked(p, tracked)]

    for warning in warnings:
        print(warning)
    for path in protected:
        print(f"INFO versionado en git (se conserva): {path.relative_to(root)}")

    if not targets:
        suffix = " (con avisos)" if warnings or not git_ok else ""
        print(f"LIMPIEZA: nada que borrar{suffix}.")
        return 2 if (warnings or not git_ok) else 0

    sizes: dict[Path, int] = {}
    total = 0
    for path in targets:
        size = path_size(path)
        sizes[path] = size
        total += size
        print(f"{human(size):>9}  {path.relative_to(root)}")

    mode = "APLICADO" if args.apply else "DRY-RUN"
    print(f"--- {len(targets)} rutas, {human(total)} recuperables ({mode})")
    if not args.apply:
        print("Para borrar: volve a correr con --apply")
        return 2 if (warnings or not git_ok) else 0

    failed = 0
    freed = 0
    for path in targets:
        try:
            remove(path)
        except OSError as exc:
            failed += 1
            print(f"ERROR borrando {path}: {exc}")
        else:
            freed += sizes[path]

    if failed:
        status = "FALLO"
    elif warnings or not git_ok:
        status = "AVISO"
    else:
        status = "OK"
    print(
        f"RESULTADO={status} liberado={human(freed)} "
        f"fallos={failed} rutas={len(targets)}"
    )
    if failed:
        return 1
    return 2 if (warnings or not git_ok) else 0


if __name__ == "__main__":
    sys.exit(main())
