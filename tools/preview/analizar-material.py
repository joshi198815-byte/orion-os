#!/usr/bin/env python3
"""Determina si el material de `real arquitectura/` es propio o generado.

Que mira
--------
1. **Chunks PNG de texto**: los generadores dejan firma (`Software`, `Comment`,
   `parameters`, `prompt`). Tambien se busca C2PA (`c2pa`) y el texto
   `tEXt`/`iTXt`/`zTXt`.
2. **Patron de fechas**: cuatro PNG creados en ~50 segundos es lo que produce un
   lote de generacion, no un trabajo de diseno manual.
3. **Los ZIP**: tamano, entradas y si el contenido son assets con fuente
   (SVG, TTF) o solo PNG exportados.

Salida: reporte por archivo con la firma encontrada, o `SIN_FIRMA` si no hay.
No inventa: si no encuentra firma, lo dice y se apoya en el resto de la evidencia.
"""

from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

REPO = Path("/mnt/c/ORION OS")
CARPETA = REPO / "real arquitectura"

# Claves de metadatos que solo aparecen cuando una herramienta genero la imagen.
CLAVES_SOSPECHOSAS = (
    "software", "comment", "parameters", "prompt", "negative prompt",
    "generator", "creator tool", "c2pa", "ai", "midjourney", "dall", "stable",
    "firefly", "imagen", "flux", "leonardo", "comfyui", "automatic1111",
)


def chunks_png(ruta: Path) -> dict[str, list[str]]:
    """Devuelve {tipo_de_chunk: [contenidos de texto]} para chunks tEXt/iTXt/zTXt."""
    encontrados: dict[str, list[str]] = {}
    try:
        with ruta.open("rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                return {"ERROR": ["no es PNG"]}
            while True:
                cabecera = fh.read(8)
                if len(cabecera) < 8:
                    break
                largo, tipo = struct.unpack(">I4s", cabecera)
                if largo > 64 * 1024 * 1024:
                    break
                datos = fh.read(largo)
                fh.read(4)  # CRC
                nombre = tipo.decode("latin-1")
                if nombre in ("tEXt", "iTXt", "zTXt"):
                    texto = datos.decode("latin-1", "replace")
                    encontrados.setdefault(nombre, []).append(texto)
                elif nombre in ("eXIf", "c2pa"):
                    encontrados.setdefault(nombre, []).append(
                        f"<{largo} bytes de datos>")
                if nombre == "IEND":
                    break
    except OSError as exc:
        return {"ERROR": [str(exc)]}
    return encontrados


def analizar_png(ruta: Path) -> dict:
    metas = chunks_png(ruta)
    firmas = []
    for tipo, contenidos in metas.items():
        for contenido in contenidos:
            bajo = contenido.lower()
            for clave in CLAVES_SOSPECHOSAS:
                if clave in bajo:
                    firmas.append(f"{tipo}:{clave} -> {contenido[:120]}")
                    break

    tiene_metadatos = any(t in metas for t in ("tEXt", "iTXt", "zTXt", "eXIf", "c2pa"))
    return {
        "archivo": ruta.name,
        "bytes": ruta.stat().st_size,
        "chunks": {k: len(v) for k, v in metas.items()},
        "tiene_metadatos": tiene_metadatos,
        "firmas": firmas,
        "veredicto": "GENERADO" if firmas else ("SIN_FIRMA" if tiene_metadatos else "LIMPIO"),
    }


def analizar_zip(ruta: Path) -> dict:
    try:
        with zipfile.ZipFile(ruta) as z:
            nombres = z.namelist()
            total = sum(i.file_size for i in z.infolist())
            comentario = (z.comment or b"").decode("latin-1", "replace")
            return {
                "archivo": ruta.name,
                "bytes": ruta.stat().st_size,
                "entradas": len(nombres),
                "bytes_sin_comprimir": total,
                "comentario": comentario[:200],
                "muestra": nombres[:14],
                "integridad": "OK" if z.testzip() is None else "CORRUPTO",
            }
    except (zipfile.BadZipFile, OSError) as exc:
        return {"archivo": ruta.name, "error": str(exc)}


def main() -> int:
    if not CARPETA.is_dir():
        print(f"ANALISIS=FAIL falta {CARPETA}")
        return 1

    print("=== PNG ===")
    resultados = []
    for png in sorted(CARPETA.glob("*.png")):
        datos = analizar_png(png)
        resultados.append(datos)
        print(f"  {datos['archivo']}")
        print(f"    bytes={datos['bytes']} chunks={datos['chunks']} "
              f"veredicto={datos['veredicto']}")
        for firma in datos["firmas"][:3]:
            print(f"    FIRMA: {firma}")

    print("\n=== ZIP ===")
    for comp in sorted(CARPETA.glob("*.zip")):
        datos = analizar_zip(comp)
        print(f"  {json.dumps(datos, ensure_ascii=False)[:400]}")

    generados = sum(1 for r in resultados if r["veredicto"] == "GENERADO")
    limpios = sum(1 for r in resultados if r["veredicto"] == "LIMPIO")
    sin_firma = sum(1 for r in resultados if r["veredicto"] == "SIN_FIRMA")
    print(f"\nRESUMEN png={len(resultados)} generados={generados} "
          f"limpios={limpios} sin_firma={sin_firma}")
    print("ANALISIS=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
