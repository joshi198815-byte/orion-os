#!/usr/bin/env python3
"""Respaldo verificable antes de borrar Windows.

El usuario no tiene disco externo: copia los documentos a un celular Android por
USB, y despues **borra Windows**. Copiar y confiar es como se pierden archivos,
porque el explorador no avisa si un archivo se corto a mitad.

    # 1. Antes de copiar: manifiesto de las carpetas de usuario
    python tools/verificar-respaldo.py generar --hash

    # 2. Despues de copiar al celular (montado como unidad), se verifica
    python tools/verificar-respaldo.py verificar --manifiesto respaldo.json ^
        --destino D:\\Respaldo

Contrato:
- `RESPALDO=OK` solo si TODOS los archivos del manifiesto se encontraron con el
  tamano (y el hash, si se pidio) correctos.
- Un manifiesto vacio es FALLA: cero archivos no es "todo bien".
- Un archivo ilegible se reporta y la corrida sale distinto de 0, pero el
  manifiesto se escribe igual (si no, se pierden minutos de hashing).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

VERSION_MANIFIESTO = 2

# Carpetas del perfil de Windows que valen la pena respaldar. Lo que no este
# aca se puede volver a bajar; esto no.
CARPETAS_TIPICAS = (
    "Documents", "Desktop", "Downloads", "Pictures", "Videos", "Music",
    "OneDrive", "AppData/Roaming",
)

# Se compara por SEGMENTO de ruta, no por substring: con `frag in ruta`, ".git"
# excluia tambien `.gitignore` y `node_modules` excluia `node_modules_viejos`.
EXCLUIR_SEGMENTOS = (
    "node_modules", ".git", "__pycache__", ".venv", "venv", ".cache",
    "$RECYCLE.BIN", "System Volume Information",
)

# Prefijos excluidos: caches que se regeneran y que en AppData son gigabytes.
EXCLUIR_PREFIJOS = (
    "AppData/Local/Temp",
    "AppData/Local/Cache",
    "AppData/Local/Packages",
    "AppData/Local/D3DSCache",
    "AppData/Local/Microsoft/Edge",
    "AppData/Local/Google/Chrome",
    "AppData/Local/Mozilla",
)


def motivo_exclusion(relativa: str) -> str | None:
    """Devuelve el motivo por el que una ruta no se respalda, o None."""
    normal = relativa.replace("\\", "/").strip("/")
    segmentos = normal.split("/")
    for frag in EXCLUIR_SEGMENTOS:
        if frag in segmentos:
            return frag
    for prefijo in EXCLUIR_PREFIJOS:
        if normal == prefijo or normal.startswith(prefijo + "/"):
            return prefijo
    return None


def sha256(path: Path, bloque: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            trozo = fh.read(bloque)
            if not trozo:
                break
            h.update(trozo)
    return h.hexdigest()


def recorrer(raiz: Path, con_hash: bool = False,
             excluir_abs: tuple[Path, ...] = ()) -> tuple[dict, Counter, list]:
    """Recorre una raiz y devuelve (entradas, excluidos por motivo, ilegibles).

    Un archivo bloqueado (PST de Outlook, base de una app abierta) NO aborta la
    corrida: se anota en `ilegibles` y se sigue.
    """
    raiz = Path(raiz)
    if not raiz.exists():
        raise SystemExit(f"ERROR: no existe el origen {raiz}")

    excluir_resueltos = {p.resolve() for p in excluir_abs}
    entradas: dict[str, dict] = {}
    excluidos: Counter = Counter()
    ilegibles: list[str] = []

    for path in sorted(raiz.rglob("*")):
        try:
            if not path.is_file():
                continue
        except OSError:
            ilegibles.append(str(path))
            continue

        if path.resolve() in excluir_resueltos:
            excluidos["manifiesto"] += 1
            continue

        # Normalizar a "/" : en Windows `relative_to` devuelve backslash y el
        # manifiesto no seria comparable con la ruta del celular.
        relativa = str(path.relative_to(raiz)).replace("\\", "/")

        motivo = motivo_exclusion(relativa)
        if motivo is not None:
            excluidos[motivo] += 1
            continue

        try:
            info: dict[str, object] = {"size": path.stat().st_size}
            if con_hash:
                info["sha256"] = sha256(path)
        except OSError as exc:
            ilegibles.append(f"{relativa} ({exc.__class__.__name__})")
            continue

        entradas[relativa] = info

    return entradas, excluidos, ilegibles


def generar(origenes: list[Path], con_hash: bool = False,
            excluir_abs: tuple[Path, ...] = ()) -> dict:
    archivos: dict[str, dict] = {}
    excluidos: Counter = Counter()
    ilegibles: list[str] = []
    total = 0

    # Si dos origenes se llaman igual (C:\Fotos y D:\Fotos), la clave lleva un
    # indice. Antes colisionaban y el segundo pisaba al primero: el manifiesto
    # se achicaba y `verificar` daba OK sobre un subconjunto.
    nombres = Counter(Path(o).name for o in origenes)
    vistos: Counter = Counter()

    for origen in origenes:
        origen = Path(origen)
        nombre = origen.name
        if nombres[nombre] > 1:
            vistos[nombre] += 1
            nombre = f"{nombre}#{vistos[nombre]}"

        entradas, excl_orig, ileg_orig = recorrer(origen, con_hash, excluir_abs)
        excluidos.update(excl_orig)
        ilegibles.extend(ileg_orig)

        for relativa, info in entradas.items():
            clave = f"{nombre}/{relativa}"
            if clave in archivos:
                raise SystemExit(f"ERROR: clave duplicada en el manifiesto: {clave}")
            archivos[clave] = {"origin": nombre, "path": relativa, **info}
            total += int(info["size"])

    return {
        "version": VERSION_MANIFIESTO,
        "archivos": archivos,
        "total_bytes": total,
        "total_archivos": len(archivos),
        "con_hash": con_hash,
        "excluidos": dict(excluidos),
        "ilegibles": ilegibles,
    }


def verificar(manifiesto: dict, destino: Path) -> tuple[bool, list[str]]:
    """Compara el manifiesto contra el destino. Devuelve (ok, problemas)."""
    destino = Path(destino)
    if not destino.exists():
        return False, [f"no existe el destino {destino}"]

    archivos = manifiesto.get("archivos", {})
    if not archivos:
        # Sin esta guarda, "cero problemas" para cero archivos daria RESPALDO=OK.
        return False, ["el manifiesto esta vacio: no hay nada que verificar"]

    problemas: list[str] = []
    con_hash = bool(manifiesto.get("con_hash"))

    for clave, info in archivos.items():
        # `path` es relativa al origen; la clave no se usa para ubicar el archivo
        # porque lleva el nombre del origen (y un indice si hubo colision).
        relativa = str(info.get("path") or clave)
        origin = info.get("origin")

        candidatos = [destino / relativa]
        if origin:
            candidatos.append(destino / str(origin) / relativa)
        # Copiar el contenido y no la carpeta es habitual en el celular.
        partes = relativa.split("/", 1)
        if len(partes) == 2:
            candidatos.append(destino / partes[1])

        encontrado = next((c for c in candidatos if c.is_file()), None)
        if encontrado is None:
            problemas.append(f"FALTA {relativa}")
            continue

        try:
            tam = encontrado.stat().st_size
        except OSError as exc:
            problemas.append(f"ILEGIBLE {relativa} ({exc.__class__.__name__})")
            continue

        if tam != info["size"]:
            problemas.append(f"TAMANO {relativa}: esperado {info['size']}, hay {tam}")
            continue

        if con_hash and "sha256" in info:
            try:
                if sha256(encontrado) != info["sha256"]:
                    problemas.append(f"HASH {relativa}: contenido distinto")
            except OSError as exc:
                problemas.append(f"ILEGIBLE {relativa} ({exc.__class__.__name__})")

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

        salida = Path(args.salida)
        datos = generar(origenes, args.hash, excluir_abs=(salida.resolve(),))
        salida.write_text(json.dumps(datos, indent=2), encoding="utf-8")

        mb = datos["total_bytes"] / (1024 * 1024)
        print(f"MANIFIESTO=OK archivos={datos['total_archivos']} "
              f"bytes={datos['total_bytes']} mb={mb:.1f} hash={datos['con_hash']}")
        if datos["excluidos"]:
            detalle = " ".join(f"{k}={v}" for k, v in sorted(datos["excluidos"].items()))
            print(f"NO_RESPALDADO={sum(datos['excluidos'].values())} ({detalle})")
        if datos["ilegibles"]:
            print(f"ILEGIBLES={len(datos['ilegibles'])} (cerra la app que los tiene abiertos)")
            for item in datos["ilegibles"][:20]:
                print("  " + item)
            print(f"manifiesto escrito igual en {args.salida}; resolver los ilegibles "
                  f"antes de borrar Windows")
            return 1

        print(f"salida={args.salida}")
        print("AHORA copia esas carpetas al celular y despues corre:")
        print(f"  python tools/verificar-respaldo.py verificar --manifiesto "
              f"{args.salida} --destino <unidad-del-celular>")
        return 0

    try:
        datos = json.loads(Path(args.manifiesto).read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"RESPALDO=FALLA no se pudo leer {args.manifiesto}: {exc}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"RESPALDO=FALLA el manifiesto no es JSON valido: {exc}")
        return 2

    if not isinstance(datos, dict):
        print("RESPALDO=FALLA el manifiesto no tiene el formato esperado")
        return 2

    version = datos.get("version")
    if version != VERSION_MANIFIESTO:
        print(f"RESPALDO=FALLA manifiesto de version {version}, se esperaba "
              f"{VERSION_MANIFIESTO}: regeneralo con 'generar'")
        return 2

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
