#!/usr/bin/env python3
"""Respaldo verificable antes de borrar Windows.

El usuario no tiene disco externo: copia los documentos a un celular Android por
USB. Copiar y confiar es como se pierden archivos, porque el explorador de
Windows no avisa si un archivo se cortó a mitad.

Este script cubre el hueco:

    # 1. Antes de copiar: manifiesto de lo que hay en el disco
    python tools/verificar-respaldo.py generar --origen C:\\Users\\yo ^
        --salida respaldo.json

    # 2. Despues de copiar al celular (montado como unidad), se verifica
    python tools/verificar-respaldo.py verificar --manifiesto respaldo.json ^
        --destino D:\\Respaldo

Contrato: si falta un archivo o el tamano no coincide, sale != 0 y lo lista.
Nunca dice "OK" sin haber recorrido el destino.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Carpetas del perfil de Windows que valen la pena respaldar. Lo que no este
# aca se puede volver a bajar; esto no.
CARPETAS_TIPICAS = (
    "Documents", "Desktop", "Downloads", "Pictures", "Videos", "Music",
    "OneDrive", "AppData/Roaming",
)

# Ruido que no se respalda: caches y binarios regenerables.
EXCLUIR = (
    "node_modules", ".git", "__pycache__", "$RECYCLE.BIN", "System Volume Information",
    "AppData/Local/Temp", "AppData/Local/Packages", "AppData/Local/Microsoft/Edge",
    "AppData/Local/Google/Chrome", "AppData/Local/Mozilla",
)


def _excluido(relativa: str) -> bool:
    normal = relativa.replace("\\", "/")
    return any(frag in normal for frag in EXCLUIR)


def sha256(path: Path, bloque: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            trozo = fh.read(bloque)
            if not trozo:
                break
            h.update(trozo)
    return h.hexdigest()


def recorrer(raiz: Path, con_hash: bool = False) -> dict:
    """Devuelve {ruta_relativa: {size, sha256?}} de todo lo respaldable."""
    raiz = Path(raiz)
    if not raiz.exists():
        raise SystemExit(f"ERROR: no existe el origen {raiz}")
    entradas: dict[str, dict] = {}
    for path in sorted(raiz.rglob("*")):
        if not path.is_file():
            continue
        # Normalizar a "/" : en Windows `relative_to` devuelve backslash y el
        # manifiesto no seria comparable con la ruta del celular.
        relativa = str(path.relative_to(raiz)).replace("\\", "/")
        if _excluido(relativa):
            continue
        info: dict[str, object] = {"size": path.stat().st_size}
        if con_hash:
            info["sha256"] = sha256(path)
        entradas[relativa] = info
    return entradas


def generar(origenes: list[Path], con_hash: bool) -> dict:
    manifiesto: dict[str, dict] = {}
    total = 0
    for origen in origenes:
        for relativa, info in recorrer(origen, con_hash).items():
            clave = f"{origen.name}/{relativa}"
            manifiesto[clave] = info
            total += int(info["size"])
    return {"version": 1, "archivos": manifiesto, "total_bytes": total,
            "total_archivos": len(manifiesto), "con_hash": con_hash}


def verificar(manifiesto: dict, destino: Path) -> tuple[bool, list[str]]:
    """Compara el manifiesto contra el destino. Devuelve (ok, problemas)."""
    destino = Path(destino)
    if not destino.exists():
        return False, [f"no existe el destino {destino}"]

    problemas: list[str] = []
    archivos = manifiesto.get("archivos", {})
    if not archivos:
        return False, ["el manifiesto esta vacio: no hay nada que verificar"]

    con_hash = bool(manifiesto.get("con_hash"))
    for relativa, info in archivos.items():
        # El celular puede guardar el arbol con o sin la carpeta de origen.
        candidatos = [destino / relativa]
        partes = relativa.split("/", 1)
        if len(partes) == 2:
            candidatos.append(destino / partes[1])

        encontrado = next((c for c in candidatos if c.is_file()), None)
        if encontrado is None:
            problemas.append(f"FALTA {relativa}")
            continue

        tam = encontrado.stat().st_size
        if tam != info["size"]:
            problemas.append(f"TAMANO {relativa}: esperado {info['size']}, hay {tam}")
            continue

        if con_hash and "sha256" in info:
            if sha256(encontrado) != info["sha256"]:
                problemas.append(f"HASH {relativa}: contenido distinto")

    return (not problemas), problemas


def _rutas_perfil() -> list[Path]:
    home = Path.home()
    return [home / c for c in CARPETAS_TIPICAS if (home / c).is_dir()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verificar-respaldo")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generar", help="escribe el manifiesto de lo que hay")
    g.add_argument("--origen", action="append", default=None,
                   help="carpeta a respaldar (repetible). Sin esto usa las del perfil")
    g.add_argument("--salida", default="respaldo.json")
    g.add_argument("--hash", action="store_true",
                   help="calcula sha256 (lento pero detecta archivos cortados)")

    v = sub.add_parser("verificar", help="compara el manifiesto contra la copia")
    v.add_argument("--manifiesto", required=True)
    v.add_argument("--destino", required=True)

    args = parser.parse_args(argv)

    if args.cmd == "generar":
        origenes = [Path(p) for p in args.origen] if args.origen else _rutas_perfil()
        if not origenes:
            print("ERROR: no hay carpetas para respaldar. Pasa --origen")
            return 2
        datos = generar(origenes, args.hash)
        Path(args.salida).write_text(json.dumps(datos, indent=2), encoding="utf-8")
        mb = datos["total_bytes"] / (1024 * 1024)
        print(f"MANIFIESTO=OK archivos={datos['total_archivos']} "
              f"bytes={datos['total_bytes']} mb={mb:.1f} hash={datos['con_hash']}")
        print(f"salida={args.salida}")
        print("AHORA copia esas carpetas al celular y despues corre:")
        print(f"  python tools/verificar-respaldo.py verificar --manifiesto "
              f"{args.salida} --destino <unidad-del-celular>")
        return 0

    datos = json.loads(Path(args.manifiesto).read_text(encoding="utf-8"))
    ok, problemas = verificar(datos, Path(args.destino))
    if ok:
        print(f"RESPALDO=OK archivos_verificados={datos['total_archivos']}")
        return 0

    print(f"RESPALDO=FALLA problemas={len(problemas)} de {datos['total_archivos']}")
    for p in problemas[:40]:
        print("  " + p)
    if len(problemas) > 40:
        print(f"  ... y {len(problemas) - 40} mas")
    print("NO borres Windows hasta que esto salga RESPALDO=OK.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
