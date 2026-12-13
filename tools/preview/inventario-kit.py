#!/usr/bin/env python3
"""Inventario del Brand Kit: que es material real y que es exportado.

La pregunta es si hay material propio utilizable o solo imagenes sinteticas.
Un SVG es material real (editable, escala sin perdida); un PNG de maqueta no lo
es para construir un escritorio, porque trae la UI dibujada.

Salida: arbol completo del kit, lectura del LEEME y validacion de los SVG
(que el contenido sea SVG de verdad, con viewBox y paths).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

REPO = Path("/mnt/c/ORION OS")
KIT = REPO / "real arquitectura" / "ORION_OS_Brand_Kit_1.0.zip"
VISUAL = REPO / "real arquitectura" / "ORION_OS_Desktop_Visual_Final_1.0.zip"


def revisar_kit(ruta: Path) -> None:
    print(f"=== {ruta.name} ({ruta.stat().st_size} bytes) ===")
    with zipfile.ZipFile(ruta) as z:
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            print(f"  {info.file_size:9d}  {info.filename}")

        # El LEEME dice para que sirve cada cosa segun quien lo armo.
        for nombre in z.namelist():
            if "LEEME" in nombre.upper() or nombre.endswith(".txt"):
                print(f"\n--- {nombre} ---")
                print(z.read(nombre).decode("utf-8", "replace")[:2000])

        # Validar los SVG: un SVG real tiene viewBox y elementos de dibujo.
        print("\n--- validacion de SVG ---")
        for nombre in z.namelist():
            if not nombre.lower().endswith(".svg"):
                continue
            contenido = z.read(nombre).decode("utf-8", "replace")
            tiene_viewbox = "viewBox" in contenido
            tiene_path = "<path" in contenido or "<circle" in contenido or "<rect" in contenido
            print(f"  {nombre.split('/')[-1]}: bytes={len(contenido)} "
                  f"viewBox={'si' if tiene_viewbox else 'NO'} "
                  f"formas={'si' if tiene_path else 'NO'}")


def revisar_visual(ruta: Path) -> None:
    print(f"\n=== {ruta.name} ({ruta.stat().st_size} bytes) ===")
    with zipfile.ZipFile(ruta) as z:
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            print(f"  {info.file_size:9d}  {info.filename}")
        for nombre in z.namelist():
            if nombre.endswith(".md") or nombre.endswith(".txt"):
                print(f"\n--- {nombre} ---")
                print(z.read(nombre).decode("utf-8", "replace")[:1500])


def main() -> int:
    if not KIT.is_file():
        print(f"KIT=FAIL falta {KIT}")
        return 1
    revisar_kit(KIT)
    if VISUAL.is_file():
        revisar_visual(VISUAL)
    print("\nINVENTARIO=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
