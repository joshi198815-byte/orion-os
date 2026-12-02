"""Normaliza finales de linea a LF en scripts y elimina CR de todo el repo.

Los scripts que corren en el guest (orion-session, orion-session-shell, *.sh)
fallan con `/bin/bash: syntax error near unexpected token '${\\r''` si se
guardan con CRLF: bash no tolera el CR en el final de linea. Como el repo se
edita en Windows, la normalizacion se hace aca y no a mano.

Uso: python tools/testing/normalize-eol.py [--check]
  --check  no escribe; sale 1 si encuentra archivos con CRLF.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKIP_DIRS = {
    ".git", "node_modules", "build", ".venv", "__pycache__", ".next", "work",
    "rootfs", ".jarvis",
}
SUFFIXES = {
    ".sh", ".bash", ".py", ".cmd", ".ps1", ".yml", ".yaml", ".conf", ".nft",
    ".in", ".json", ".md", ".txt", ".service", ".target",
}
NAMES = {
    "orion-session", "orion-session-shell", "orion-session-fallback",
    "Dockerfile", "VERSION", "LICENSE", "CMakeLists.txt",
}


def candidates():
    for path in REPO.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not (path.suffix in SUFFIXES or path.name in NAMES):
            continue
        try:
            # En Windows un symlink roto del rootfs (/bin) hace que is_file()
            # levante OSError: se ignora ese camino y se sigue.
            if path.is_file():
                yield path
        except OSError:
            continue


def main(argv: list[str]) -> int:
    check = "--check" in argv
    dirty: list[Path] = []
    for path in candidates():
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\r\n" not in data:
            continue
        dirty.append(path)
        if not check:
            path.write_bytes(data.replace(b"\r\n", b"\n"))
    for path in dirty:
        print(f"{'CRLF' if check else 'LF  '}: {path.relative_to(REPO)}")
    print(f"archivos con CRLF: {len(dirty)}")
    return 1 if (check and dirty) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
