#!/usr/bin/env python3
"""Deriva el fondo de ORION desde el ARTE REAL de la maqueta, sin su UI.

Historial de intentos (para no repetirlos)
------------------------------------------
1. Degradado generado desde los tokens: no se parecia en nada a la maqueta. El
   usuario lo rechazo con razon: la maqueta tiene planeta, nebulosa y columnas
   de luz; un degradado plano no es eso.
2. Parche de cielo sobre las zonas de UI: tapaba el logo pero dejaba bandas
   difuminadas que ensuciaban el planeta. Peor que el original.

Enfoque actual: **recortar** del arte una zona que no tenga UI, en vez de tapar
la UI. En `Espacial` la zona del planeta y su nebulosa esta abajo al centro.
El recorte conserva el arte a resolucion real (nada inventado, nada borroso) y
se descartan las zonas con chrome: launcher (izq.), logo (centro-arriba), panel
(der.), barra (arriba) y dock/buscador (abajo).

Uso:
    python3 extraer-fondo-limpio.py [--arte Espacial] [--salida fondo-limpio.png]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

REPO = Path("/mnt/c/ORION OS")
WALLS = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "wallpapers" / "orion"
SALIDA = REPO / ".jarvis" / "preview" / "fondo-limpio.png"
MANIFIESTO = REPO / ".jarvis" / "preview" / "artes.json"

# Caja de recorte por arte, en fracciones (x0, y0, x1, y1).
#
# Espacial (1920x1080), medido sobre el arte real:
#   y < 0.55  -> barra superior, logo grande y el texto "RION OS / Guided by
#                Intelligence", que se extiende hasta x=0.65
#   y > 0.93  -> dock inferior y buscador (dock empieza en y=1010/1080)
#   x < 0.30  -> iconos de escritorio
#   x > 0.78  -> panel del asistente
# Queda la franja del planeta con su horizonte, nebulosa y estrellas: el arte de
# la maqueta sin un solo elemento de UI.
CAJAS = {
    # Medido en corridas anteriores: con y0=0.36 el recorte agarraba el texto
    # "RION OS" (el logo baja hasta ~0.58) y con x1=0.96 entraba el borde del
    # panel de asistente. La franja util es la del planeta, y es estrecha:
    # por debajo del logo y por encima del dock (que arranca en 0.935).
    "ORION_OS_Wallpaper_Espacial.jpg": (0.08, 0.63, 0.72, 0.90),
    "ORION_OS_Wallpaper_Amanecer.jpg": (0.34, 0.62, 0.70, 0.88),
    "ORION_OS_Wallpaper_Interfaz.jpg": (0.28, 0.58, 0.80, 0.88),
    # Identidad es el arte mas limpio: marca sobre espacio, sin paneles.
    "ORION_OS_Wallpaper_Identidad.jpg": (0.10, 0.60, 0.90, 0.88),
}


def cubrir(img: Image.Image, ancho: int, alto: int) -> Image.Image:
    """Escala cubriendo el marco y recorta el excedente (sin deformar)."""
    escala = max(ancho / img.width, alto / img.height)
    nueva = (max(1, int(img.width * escala)), max(1, int(img.height * escala)))
    img = img.resize(nueva, Image.LANCZOS)
    izq = (img.width - ancho) // 2
    arr = (img.height - alto) // 2
    return img.crop((izq, arr, izq + ancho, arr + alto))


def recortar_arte(arte: Path, ancho: int, alto: int) -> tuple[Image.Image, tuple]:
    """Devuelve (fondo recortado y escalado, caja en fracciones usada)."""
    with Image.open(arte) as im:
        img = im.convert("RGB")

    frac = CAJAS.get(arte.name)
    if frac is None:
        # Sin caja conocida: se usa el tercio central, que es lo que menos UI
        # tiene en las cuatro composiciones del kit.
        frac = (0.33, 0.33, 0.67, 0.67)

    w, h = img.size
    caja = (int(frac[0] * w), int(frac[1] * h),
            int(frac[2] * w), int(frac[3] * h))
    recorte = img.crop(caja)
    return cubrir(recorte, ancho, alto), frac


def verificar(fondo: Image.Image, arte: Path, caja: tuple) -> tuple[bool, dict]:
    """Comprueba que el fondo sea el arte real y que la UI haya quedado fuera.

    - Colores: un recorte de arte tiene miles; un degradado plano, unos pocos.
    - Sin UI: en la maqueta la zona de la barra es casi negra (el chrome) y la
      del logo tiene blancos puros (255). El recorte no debe tener ni pixeles
      saturados de blanco ni la barra.
    """
    datos = {}
    colores = fondo.getcolors(maxcolors=16384)
    datos["colores"] = 16384 if colores is None else len(colores)

    gris = fondo.convert("L")
    brillos = list(gris.getdata())
    datos["brillo_max"] = max(brillos)
    datos["brillo_medio"] = round(sum(brillos) / len(brillos), 1)

    # El blanco puro del TEXTO de la UI aparece en la parte alta del recorte si
    # la caja todavia lo incluye. Contarlo en todo el frame daba falso positivo:
    # el horizonte iluminado del planeta tambien llega a 255 y es legitimo.
    alto = fondo.height
    banda_alta = gris.crop((0, 0, fondo.width, max(1, int(alto * 0.35))))
    datos["blanco_puro_arriba"] = sum(1 for b in banda_alta.getdata() if b >= 250)
    datos["caja"] = list(caja)

    ok = (datos["colores"] > 2000
          and datos["blanco_puro_arriba"] < 300
          and datos["brillo_medio"] > 8)
    return ok, datos


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="extraer-fondo-limpio")
    p.add_argument("--arte", default="ORION_OS_Wallpaper_Espacial.jpg")
    p.add_argument("--salida", default=str(SALIDA))
    p.add_argument("--ancho", type=int, default=1920)
    p.add_argument("--alto", type=int, default=1080)
    args = p.parse_args(argv)

    arte = WALLS / args.arte
    if not arte.is_file():
        print(f"EXTRAER=FAIL falta {arte}")
        return 1

    fondo, caja = recortar_arte(arte, args.ancho, args.alto)
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    fondo.save(salida, "PNG")

    ok, datos = verificar(fondo, arte, caja)
    print(f"EXTRAER arte={arte.name} caja={datos['caja']}")
    print(f"COLORES={datos['colores']} BRILLO_MAX={datos['brillo_max']} "
          f"BRILLO_MEDIO={datos['brillo_medio']} "
          f"BLANCO_PURO_ARRIBA={datos['blanco_puro_arriba']}")
    print(f"EXTRAER bytes={salida.stat().st_size} fondo={salida}")

    if not ok:
        print("EXTRAER=DUDOSO (el recorte no parece arte real sin UI)")
        return 1
    print("EXTRAER=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
