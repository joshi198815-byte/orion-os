#!/usr/bin/env python3
"""Mide si el acento de marca aparece en la FRANJA donde vive, no en el frame.

Por qué existe: `visual-diff.py` cuenta los 8 colores dominantes del frame
completo. En un tema oscuro con acentos puntuales (bordes, puntos, indicadores), el
acento nunca entra en ese top-8 aunque esté perfectamente visible: el criterio
premia ÁREA, no presencia de marca. Medido el 2026-12-13: tras pintar el indicador
de escritorio con `Theme.accent`, la distancia de `electricBlue` no se movió
(169.5) mientras el indicador sí se veía en la barra.

Este script responde la pregunta correcta: **¿está el acento en la franja de la
barra superior?** Recorta la barra, cuenta sus colores y busca la distancia mínima
de cada token de `Theme.qml` a esa paleta.

Uso:
    python tools/graphical/medir-acento-barra.py captura.png
    python tools/graphical/medir-acento-barra.py captura.png --alto 34 --check
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - depende del host
    print("FALTA Pillow: instalar pillow para medir el acento", file=sys.stderr)
    raise SystemExit(2)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):  # pragma: no cover
        pass

REPO = Path(__file__).resolve().parents[2]
THEME = REPO / "desktop" / "shell" / "orion-shell" / "Theme.qml"

# Tokens de marca cuyo acento se busca en la barra.
TOKENS = ("electricBlue", "iceCyan", "orionViolet")
# Distancia a partir de la cual el acento NO está en la franja.
UMBRAL = 60.0


def tokens_del_tema() -> dict[str, tuple[int, int, int]]:
    texto = THEME.read_text(encoding="utf-8")
    out: dict[str, tuple[int, int, int]] = {}
    for nombre in TOKENS:
        m = re.search(
            r'readonly\s+property\s+color\s+' + nombre + r'\s*:\s*"(#[0-9A-Fa-f]{6})"',
            texto,
        )
        if m:
            v = m.group(1).lstrip("#")
            out[nombre] = (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))
    return out


def paleta(franja: Image.Image, cuantos: int = 12) -> list[tuple[int, int, int]]:
    """Colores más frecuentes de la franja, cuantizados a 16 niveles por canal."""
    bins: dict[tuple[int, int, int], int] = {}
    for r, g, b in franja.convert("RGB").getdata():
        k = (r >> 3, g >> 3, b >> 3)
        bins[k] = bins.get(k, 0) + 1
    top = sorted(bins.items(), key=lambda kv: kv[1], reverse=True)[:cuantos]
    return [((k[0] << 3) | 4, (k[1] << 3) | 4, (k[2] << 3) | 4) for k, _ in top]


def distancia(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("captura")
    p.add_argument("--alto", type=int, default=0,
                   help="alto de la franja; 0 = deducirlo de la imagen (34 px a 800)")
    p.add_argument("--check", action="store_true",
                   help="sale 1 si ningún token de marca aparece en la franja")
    args = p.parse_args(argv)

    ruta = Path(args.captura)
    if not ruta.is_file():
        print(f"FALLA: no existe {ruta}", file=sys.stderr)
        return 2

    with Image.open(ruta) as img:
        rgb = img.convert("RGB")
        # La barra escala con la altura: 34 px sobre 800 de alto.
        alto = args.alto or max(8, round(rgb.height * 34 / 800))
        franja = rgb.crop((0, 0, rgb.width, alto))

    pal = paleta(franja)
    print(f"FRANJA={franja.width}x{franja.height} colores={len(pal)}")
    mejor = None
    for nombre, valor in tokens_del_tema().items():
        d = min(distancia(valor, c) for c in pal)
        print(f"{nombre}=#{valor[0]:02X}{valor[1]:02X}{valor[2]:02X} distancia={d:.1f}")
        if mejor is None or d < mejor[1]:
            mejor = (nombre, d)

    if mejor is None:
        print("ACENTO=NO (no se pudieron leer los tokens del tema)")
        return 1 if args.check else 0

    presente = mejor[1] <= UMBRAL
    print(f"ACENTO={'SI' if presente else 'NO'} token={mejor[0]} distancia={mejor[1]:.1f}")
    if args.check and not presente:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
