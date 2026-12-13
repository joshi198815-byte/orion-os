#!/usr/bin/env python3
"""Genera las variantes de fondo de ORION OS a partir de las referencias visuales.

Por que existe: el panel de Configuracion (P22) enumera los fondos que existen de
verdad en la carpeta de assets; no hay una lista escrita a mano. Para que esa
lista tenga mas de un elemento, las 4 referencias PNG de ``real arquitectura/``
se convierten a fondos 1920x1080 con **recorte centrado** (cover): nunca se
estira la imagen, asi que la relacion de aspecto de cada pixel se conserva y el
resultado no queda deformado.

Los PNG de referencia estan fuera de git (moodboard regenerable). Este script es
la receta reproducible: correrlo de nuevo rehace los mismos archivos.

Uso:
    python tools/graphical/make-wallpapers.py            # genera
    python tools/graphical/make-wallpapers.py --check     # solo verifica

Requiere Pillow (PIL). En el host de desarrollo esta disponible; si falta, el
script lo dice y sale con codigo 2 en vez de fallar a mitad de camino.
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

TARGET_W = 1920
TARGET_H = 1080

# Imagen oficial del Brand Kit: es el default del escritorio
# (`settingsservice.h`: m_wallpaper = ORION_OS_Wallpaper_1920x1080) y tiene que
# vivir en la misma carpeta que las variantes, porque `AssetPaths::wallpapers()`
# enumera esa carpeta y `wallpaperFor()` resuelve contra ella.

# Mapa explicito referencia -> variante. La clave es el nombre exacto del archivo
# en `real arquitectura/`; el valor es el stem que queda en assets/. Sin
# adivinanzas por substring: si un archivo no esta, el script lo reporta.
SOURCES = {
    "Escritorio futurista ORION OS espacial.png": "ORION_OS_Wallpaper_Espacial",
    "Escritorio futurista sobre un planeta al amanecer.png": "ORION_OS_Wallpaper_Amanecer",
    "Identidad cósmica de ORION OS.png": "ORION_OS_Wallpaper_Identidad",
    "Interfaz futurista de ORION OS en el espacio.png": "ORION_OS_Wallpaper_Interfaz",
}

REPO = Path(__file__).resolve().parents[2]
REFERENCE_DIR = REPO / "real arquitectura"
ASSET_DIR = REPO / "desktop" / "ORION_OS_Desktop_Visual_Final" / "assets"


def cover_box(src_w: int, src_h: int) -> tuple[int, int, int, int]:
    """Recorte centrado con la relacion de aspecto del destino.

    Devuelve (left, top, right, bottom). Escala por el lado que falta y recorta
    el sobrante del otro: la imagen final tiene la proporcion pedida sin cambiar
    la de sus pixeles.
    """
    src_ratio = src_w / src_h
    target_ratio = TARGET_W / TARGET_H
    if abs(src_ratio - target_ratio) < 1e-9:
        return (0, 0, src_w, src_h)
    if src_ratio > target_ratio:
        # La fuente es mas ancha: se recorta a los lados.
        crop_w = round(src_h * target_ratio)
        left = (src_w - crop_w) // 2
        return (left, 0, left + crop_w, src_h)
    # La fuente es mas alta: se recorta arriba y abajo.
    crop_h = round(src_w / target_ratio)
    top = (src_h - crop_h) // 2
    return (0, top, src_w, top + crop_h)


def jpeg_size(path: Path) -> tuple[int, int] | None:
    """Lee ancho/alto de un JPEG sin depender de Pillow (para --check y tests)."""
    with path.open("rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            return None
        while True:
            marker = fh.read(2)
            if len(marker) < 2:
                return None
            if marker[0] != 0xFF:
                return None
            code = marker[1]
            if code in (0xD8, 0xD9) or 0xD0 <= code <= 0xD7:
                continue
            length_bytes = fh.read(2)
            if len(length_bytes) < 2:
                return None
            length = struct.unpack(">H", length_bytes)[0]
            if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                payload = fh.read(5)
                if len(payload) < 5:
                    return None
                height, width = struct.unpack(">HH", payload[1:5])
                return width, height
            fh.seek(length - 2, 1)


def generate() -> int:
    try:
        from PIL import Image
    except ImportError:
        print("FALTA Pillow: instalá pillow para regenerar los fondos", file=sys.stderr)
        return 2

    missing = [name for name in SOURCES if not (REFERENCE_DIR / name).is_file()]
    if missing:
        print("NO ESTAN las referencias:", *missing, sep="\n  ", file=sys.stderr)
        return 2

    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    print(f"destino: {ASSET_DIR}")
    for name, stem in SOURCES.items():
        source = REFERENCE_DIR / name
        with Image.open(source) as img:
            src_w, src_h = img.size
            box = cover_box(src_w, src_h)
            cropped = img.crop(box)
            resized = cropped.resize((TARGET_W, TARGET_H), Image.LANCZOS)
            if resized.mode not in ("RGB", "L"):
                resized = resized.convert("RGB")
            out = ASSET_DIR / f"{stem}.jpg"
            # Sin EXIF: la orientacion ya esta aplicada y no se deben arrastrar
            # metadatos del moodboard al escritorio.
            resized.save(out, "JPEG", quality=88, optimize=True, progressive=True)
        print(
            f"  {out.name}: {src_w}x{src_h} (ratio {src_w / src_h:.4f}) "
            f"-> crop {box} -> {TARGET_W}x{TARGET_H}"
        )

    # El fondo base del Brand Kit ya es 1920x1080 y es la referencia "neutra".
    # No se copia a la carpeta de assets: ya entra en la imagen por assets.map,
    # y duplicarlo serian dos origenes para el mismo archivo instalado.
    brand = REPO / "desktop" / "ORION_OS_Brand_Kit" / "03_Sistema" / "ORION_OS_Wallpaper_1920x1080.jpg"
    with Image.open(brand) as img:
        if img.size != (TARGET_W, TARGET_H):
            print(
                f"AVISO: {brand.name} mide {img.size}, no es el tamano del escritorio",
                file=sys.stderr,
            )
    return 0


def check() -> int:
    failures = 0
    # Las 4 variantes derivadas de las referencias + la imagen oficial del
    # Brand Kit: NO se copia a assets/. Se instala por tools/graphical/assets.map
    # (un solo origen por destino); si faltara, `wallpaperFor` cae al SVG base.
    expected = set(SOURCES.values())
    for stem in sorted(expected):
        path = ASSET_DIR / f"{stem}.jpg"
        if not path.is_file():
            print(f"FALTA {path.name}")
            failures += 1
            continue
        size = jpeg_size(path)
        if size is None:
            print(f"ILEGIBLE {path.name}: no es un JPEG valido")
            failures += 1
            continue
        width, height = size
        ratio = width / height
        target = TARGET_W / TARGET_H
        ok = (width, height) == (TARGET_W, TARGET_H) and abs(ratio - target) < 1e-6
        print(
            f"{'OK  ' if ok else 'MAL '} {path.name}: {width}x{height} "
            f"ratio={ratio:.6f} bytes={path.stat().st_size}"
        )
        if not ok:
            failures += 1
    print(f"VARIANTES={len(expected)} FALLOS={failures}")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="no genera; solo verifica")
    args = parser.parse_args()
    return check() if args.check else generate()


if __name__ == "__main__":
    raise SystemExit(main())
