#!/usr/bin/env python3
"""Limpieza de artefactos regenerables del árbol de ORION OS.

Regla del proyecto (docs/development/DISK-HYGIENE.md): todo lo que genera un
build, un test o una corrida de laboratorio se puede borrar y regenerar. Lo
único que se conserva es el entregable vivo (la imagen .img mas reciente de
cada directorio de salida) y lo que está versionado en git.

Uso:
    python tools/development/clean-artifacts.py            # dry-run, no borra
    python tools/development/clean-artifacts.py --apply    # borra de verdad

Seguridad:
  * Sólo borra rutas dentro de la raíz del repo y nunca dentro de .git/.
  * Rutas con '..', symlinks que escapan la raíz o rutas absolutas externas se
    rechazan y se reportan como SKIP.
  * Sin --apply no toca el disco: imprime el plan.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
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

# Basura creada por error en la raíz del repo (nombres literales).
ROOT_JUNK_NAMES = ("$M", "$LOG")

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


def plan_output_dir(directory: Path) -> list[Path]:
    """En un directorio de salida conserva la imagen mas reciente y sus
    sidecars; el resto de imagenes y sus sidecars son basura."""
    files = _files_under(directory)
    junk: set[Path] = {p for p in files if is_junk_name(p.name)}
    images = [
        p
        for p in files
        if p.suffix in IMAGE_SUFFIXES and p not in junk
    ]
    if len(images) > 1:
        newest = max(images, key=lambda p: p.stat().st_mtime)
        for old in images:
            if old == newest:
                continue
            junk.add(old)
            for side in files:
                if side != old and side.name.startswith(old.name):
                    junk.add(side)
    return sorted(junk)


def build_plan(root: Path = REPO_ROOT) -> tuple[list[Path], list[str]]:
    """Devuelve (rutas_a_borrar, avisos) sin tocar el disco."""
    targets: set[Path] = set()
    warnings: list[str] = []

    for name in ROOT_JUNK_NAMES:
        candidate = root / name
        if candidate.exists():
            targets.add(candidate)

    for rel in JUNK_DIRS:
        directory = root / rel
        if directory.is_dir():
            targets.add(directory)

    out_dirs = sorted(
        d for d in root.glob("build/out*") if d.is_dir()
    )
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

    # Si un ancestro ya está en la lista, el hijo es redundante.
    result = [
        p
        for p in safe
        if not any(p != other and other in p.parents for other in safe)
    ]
    return result, warnings


def path_size(path: Path) -> int:
    if path.is_symlink() or path.is_file():
        return path.stat().st_size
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


def remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    else:
        shutil.rmtree(path)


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
        help="raiz a limpiar (default: raiz del repo)",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()
    targets, warnings = build_plan(root)

    for warning in warnings:
        print(warning)

    if not targets:
        print("LIMPIEZA: nada que borrar.")
        return 0

    total = 0
    for path in targets:
        size = path_size(path)
        total += size
        rel = path.relative_to(root)
        print(f"{human(size):>9}  {rel}")

    mode = "APLICADO" if args.apply else "DRY-RUN"
    print(f"--- {len(targets)} rutas, {human(total)} recuperables ({mode})")
    if not args.apply:
        print("Para borrar: volve a correr con --apply")
        return 0

    failed = 0
    for path in targets:
        try:
            remove(path)
        except OSError as exc:
            failed += 1
            print(f"ERROR borrando {path}: {exc}")

    print(f"RESULTADO={'FALLO' if failed else 'OK'} liberado={human(total)} fallos={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
