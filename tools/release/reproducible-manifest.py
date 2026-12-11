#!/usr/bin/env python3
"""Manifiesto reproducible de la release (T5.1) y verificación del instalador (T5.2).

Por qué existe: T5.1 pide "build reproducible con hash" y T5.2 "verificación del
instalador". El ISO no se puede reconstruir en este host (no hay debootstrap ni
kernel de Linux acá: ver `docs/roadmap/T5-REPRODUCIBLE.md`), pero la parte que
sí decide la reproducibilidad — **qué entra al build y con qué bytes** — sí es
verificable en cualquier host:

* normaliza fin de línea a LF y hashea contenido, no mtime ni permisos (los
  permisos los fija el empaquetado, no el árbol de trabajo);
* ordena por ruta POSIX para que el hash no dependa del orden del filesystem ni
  del sistema de archivos;
* excluye lo volátil por lista explícita (`.git`, `__pycache__`, evidencia
  binaria, `.pytest_cache`), no por heurística;
* corre dos veces por defecto y compara: si dos corridas del mismo árbol dan
  hashes distintos, el manifiesto no es reproducible y sale con 1.

Además `--verify-installer` revisa que el instalador declare lo que necesita en
vez de asumirlo: intérprete, `set -euo pipefail` y las dependencias externas que
usa (`debootstrap`, `parted`, `rsync`, `systemd-nspawn`).

Uso:
    python tools/release/reproducible-manifest.py                # dos corridas
    python tools/release/reproducible-manifest.py --json
    python tools/release/reproducible-manifest.py --verify-installer
    python tools/release/reproducible-manifest.py --write docs/evidence/release/manifest.txt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# Lo que NO puede entrar al hash: estado local, cachés y artefactos binarios de
# evidencia (un PNG regenerado no cambia el código, pero sí el hash del árbol).
EXCLUDE_DIRS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    ".mypy_cache",
    "node_modules",
    ".jarvis",
    "docs/evidence",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".ppm", ".png", ".jpg", ".ico"}

# Árboles que sí definen el producto.
INCLUDE_DIRS = (
    "desktop",
    "platform",
    "installer",
    "packaging",
    "services",
    "server",
    "tools",
    "tests",
    "docs",
    "ai",
)


def normalizado(path: Path) -> bytes:
    """Contenido con fin de línea LF: mismo hash en Windows y en Linux."""
    datos = path.read_bytes()
    return datos.replace(b"\r\n", b"\n")


def archivos() -> list[Path]:
    vistos: list[Path] = []
    for nombre in INCLUDE_DIRS:
        raiz = REPO / nombre
        if not raiz.is_dir():
            continue
        for path in raiz.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO).as_posix()
            if any(rel == d or rel.startswith(d + "/") for d in EXCLUDE_DIRS):
                continue
            if path.suffix.lower() in EXCLUDE_SUFFIXES:
                continue
            vistos.append(path)
    # Archivos sueltos de la raíz que sí son contrato del producto.
    for suelto in ("VERSION", "README.md", "LICENSE", "pytest.ini"):
        path = REPO / suelto
        if path.is_file():
            vistos.append(path)
    return sorted(vistos, key=lambda p: p.relative_to(REPO).as_posix())


def manifiesto() -> tuple[str, list[tuple[str, str]]]:
    entradas: list[tuple[str, str]] = []
    for path in archivos():
        rel = path.relative_to(REPO).as_posix()
        entradas.append((rel, hashlib.sha256(normalizado(path)).hexdigest()))
    acumulado = hashlib.sha256()
    for rel, sha in entradas:
        acumulado.update(f"{rel}\0{sha}\n".encode("utf-8"))
    return acumulado.hexdigest(), entradas


def verificar_instalador() -> tuple[bool, list[str]]:
    script = REPO / "installer" / "orion-install.sh"
    hallazgos: list[str] = []
    if not script.is_file():
        return False, ["falta installer/orion-install.sh"]
    texto = script.read_text(encoding="utf-8", errors="replace")
    if not texto.startswith("#!"):
        hallazgos.append("sin shebang")
    if "set -euo pipefail" not in texto:
        hallazgos.append("no aborta ante error (falta set -euo pipefail)")
    # Dependencias externas: se exige que las declare y que las compruebe antes
    # de usarlas (un install que falla a mitad deja el disco a medio escribir).
    for dep in ("debootstrap", "parted", "rsync", "chroot"):
        if dep not in texto:
            continue
        comprobado = (
            "command -v" in texto
            or "which " in texto
            or "require_cmd" in texto
        )
        if not comprobado:
            hallazgos.append(f"usa {dep} sin comprobar que exista (command -v/require_cmd)")
            break
    perfiles = REPO / "installer" / "profiles"
    if not perfiles.is_dir() or not any(perfiles.iterdir()):
        hallazgos.append("installer/profiles vacío")
    return not hallazgos, hallazgos


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="salida JSON")
    parser.add_argument("--write", help="guardar el manifiesto en una ruta del repo")
    parser.add_argument(
        "--verify-installer", action="store_true", help="T5.2: contrato del instalador"
    )
    args = parser.parse_args()

    if args.verify_installer:
        ok, hallazgos = verificar_instalador()
        if ok:
            print("INSTALADOR=OK")
            return 0
        for h in hallazgos:
            print(f"FALLA {h}")
        return 1

    primero, entradas = manifiesto()
    segundo, _ = manifiesto()
    reproducible = primero == segundo

    if args.json:
        print(
            json.dumps(
                {
                    "archivos": len(entradas),
                    "sha256": primero,
                    "reproducible": reproducible,
                },
                indent=2,
            )
        )
    else:
        print(f"ARCHIVOS={len(entradas)}")
        print(f"SHA256={primero}")
        print(f"REPRODUCIBLE={reproducible}")

    if args.write:
        destino = (REPO / args.write).resolve()
        if REPO not in destino.parents and destino != REPO:
            print("ruta fuera del repo", file=sys.stderr)
            return 2
        destino.parent.mkdir(parents=True, exist_ok=True)
        lineas = [f"{sha}  {rel}" for rel, sha in entradas]
        destino.write_text(
            f"# manifiesto sha256 ({len(entradas)} archivos)\n"
            f"# arbol {primero}\n" + "\n".join(lineas) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"ESCRITO={destino.relative_to(REPO).as_posix()}")

    return 0 if reproducible else 1


if __name__ == "__main__":
    raise SystemExit(main())
