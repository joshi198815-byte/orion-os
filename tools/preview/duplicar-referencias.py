#!/usr/bin/env python3
"""Duplica las fotos de referencia de ORION como objetivo del escritorio.

Que hace
--------
Copia literal cada PNG de `real arquitectura/` a la resolucion del perfil
(1920x1080, cubriendo sin deformar) en `.jarvis/preview/referencia/`.

Para que sirve
--------------
Es el objetivo contra el que se compara. NO se interpreta ni se "mejora": la
foto se usa tal cual, que es lo que se pidio. Cualquier render propio tiene que
parecerse a esto, no al reves.

Aviso que queda registrado en el reporte
----------------------------------------
Las fotos traen la UI pintada dentro (barra, dock, launcher, logo, panel del
asistente). Eso significa dos cosas distintas y hay que no confundirlas:

- Para APROBAR el aspecto: la foto es la referencia, y el render tiene que
  acercarse a ella en brillos, iconos, menu, archivos y asistente.
- Para el ESCRITORIO REAL: si se usa la foto como wallpaper, Plasma dibuja su
  propio panel encima y la UI se ve dos veces. Por eso el fondo del escritorio
  instalado no puede ser esta foto entera.

Uso:
    python3 duplicar-referencias.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

REPO = Path("/mnt/c/ORION OS")
ORIGEN = REPO / "real arquitectura"
DESTINO = REPO / ".jarvis" / "preview" / "referencia"
ANCHO, ALTO = 1920, 1080


def cubrir(img: Image.Image, ancho: int, alto: int) -> Image.Image:
    """Escala cubriendo y recorta el excedente: replica sin deformar."""
    img = img.convert("RGB")
    escala = max(ancho / img.width, alto / img.height)
    nueva = (max(1, int(img.width * escala)), max(1, int(img.height * escala)))
    img = img.resize(nueva, Image.LANCZOS)
    izq = (img.width - ancho) // 2
    arr = (img.height - alto) // 2
    return img.crop((izq, arr, izq + ancho, arr + alto))


def main() -> int:
    if not ORIGEN.is_dir():
        print(f"REFERENCIAS=FAIL falta {ORIGEN}")
        return 1

    DESTINO.mkdir(parents=True, exist_ok=True)
    # Limpiar duplicados de corridas anteriores para no aprobar uno viejo.
    for viejo in DESTINO.glob("*.png"):
        viejo.unlink()

    inventario = []
    for origen in sorted(ORIGEN.glob("*.png")):
        with Image.open(origen) as im:
            original = im.size
            duplicado = cubrir(im, ANCHO, ALTO)

        # Nombre estable y sin espacios: se usa en scripts y en el reporte.
        nombre = (origen.stem.lower()
                  .replace(" ", "-")
                  .replace("ó", "o").replace("í", "i")
                  .replace("á", "a").replace("é", "e")
                  .replace("ú", "u").replace("ñ", "n"))
        destino = DESTINO / f"{nombre}.png"
        duplicado.save(destino, "PNG")

        # Verificacion: el duplicado tiene el tamano pedido y no es un recorte
        # vacio (mismo chequeo de contenido que el resto del preview).
        paleta = duplicado.getcolors(maxcolors=8192)
        colores = 8192 if paleta is None else len(paleta)
        ok = destino.is_file() and duplicado.size == (ANCHO, ALTO) and colores > 100
        inventario.append({
            "origen": origen.name,
            "destino": str(destino.relative_to(REPO)),
            "bytes": destino.stat().st_size,
            "original_px": list(original),
            "duplicado_px": list(duplicado.size),
            "colores": colores,
            "ok": ok,
        })
        print(f"  {origen.name}")
        print(f"    {original[0]}x{original[1]} -> {ANCHO}x{ALTO} "
              f"bytes={destino.stat().st_size} colores={colores} "
              f"{'OK' if ok else 'DUDOSO'}")

    if not inventario:
        print("REFERENCIAS=FAIL no hay PNG en el origen")
        return 1

    reporte = DESTINO / "inventario.json"
    reporte.write_text(json.dumps({
        "resolucion_objetivo": [ANCHO, ALTO],
        "aviso": ("Las referencias traen la UI pintada: sirven como objetivo de "
                  "aprobacion, no como wallpaper del sistema instalado."),
        "archivos": inventario,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    fallidos = [i for i in inventario if not i["ok"]]
    print(f"\nREFERENCIAS={len(inventario)} fallidas={len(fallidos)} reporte={reporte}")
    if fallidos:
        print("REFERENCIAS=DUDOSO revisar los de arriba")
        return 1
    print("REFERENCIAS=OK replica=1920x1080")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
