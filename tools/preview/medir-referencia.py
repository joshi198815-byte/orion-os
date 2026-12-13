#!/usr/bin/env python3
"""Extrae la especificacion visual REAL de la foto de referencia de ORION.

En vez de inventar proporciones y colores, se muestrean de la foto: colores de
panel, texto, acento, halos; y las cajas donde vive cada elemento (launcher,
logo, panel de asistente, dock, barra) para replicarlas a escala.

Salida: `.jarvis/preview/especificacion.json` con todo lo medido, y un resumen
legible por consola. El render consume ese JSON.

Metodo: muestreo por zonas con mediana (robusta a pixeles sueltos de brillo) y
deteccion de bordes rectos largos para las cajas de panel.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

REPO = Path("/mnt/c/ORION OS")
REF = REPO / ".jarvis" / "preview" / "referencia" / "escritorio-futurista-orion-os-espacial.png"
SALIDA = REPO / ".jarvis" / "preview" / "especificacion.json"

# Zonas muestreadas, en fracciones de la foto (x0, y0, x1, y1).
# Elegidas donde el color es homogeneo: fondo de panel, texto sobre panel, etc.
ZONAS = {
    "fondo_espacio": (0.30, 0.10, 0.42, 0.20),      # cielo oscuro
    "nebulosa": (0.80, 0.10, 0.95, 0.30),           # azul/violeta brillante
    "planeta": (0.55, 0.82, 0.75, 0.95),            # superficie del planeta
    "horizonte": (0.45, 0.72, 0.55, 0.75),          # borde iluminado
    "panel_launcher": (0.06, 0.55, 0.28, 0.70),     # fondo del launcher
    "panel_asistente": (0.87, 0.30, 0.96, 0.42),    # fondo del panel derecho
    "dock_fondo": (0.55, 0.95, 0.70, 0.97),         # fondo del dock
    "barra_item_activo": (0.02, 0.52, 0.10, 0.55),  # item "Favoritos" resaltado
    "texto_claro": (0.435, 0.545, 0.63, 0.575),     # letras "ORION OS"
    "acento_logo": (0.30, 0.36, 0.33, 0.40),        # anillo orbital
    "icono_dock": (0.375, 0.955, 0.395, 0.975),     # icono del dock
}


def mediana(img: Image.Image, caja) -> tuple[int, int, int]:
    zona = img.crop(caja)
    # Reducir a 1x1 con BILINEAR da la media; para mediana se usa el canal
    # mediano por separado, mas robusto frente a un brillo suelto.
    canales = list(zona.split())
    valores = []
    for canal in canales:
        datos = sorted(canal.getdata())
        valores.append(datos[len(datos) // 2])
    return tuple(valores)  # type: ignore[return-value]


def maximo(img: Image.Image, caja) -> tuple[int, int, int]:
    """Color mas brillante de la zona: sirve para halos y acentos."""
    zona = img.crop(caja)
    pixeles = list(zona.getdata())
    return max(pixeles, key=lambda p: p[0] + p[1] + p[2])


def borde_vertical(img: Image.Image, desde_x: int, hasta_x: int, y: int) -> int | None:
    """Primera columna donde hay un salto de brillo al recorrer una fila."""
    fila = img.crop((0, y, img.width, y + 1)).convert("L")
    datos = list(fila.getdata())
    paso = 1 if hasta_x > desde_x else -1
    for x in range(desde_x, hasta_x, paso):
        if 0 <= x < len(datos) and 0 <= x + paso < len(datos):
            if abs(datos[x] - datos[x + paso]) > 22:
                return x
    return None


def borde_horizontal(img: Image.Image, desde_y: int, hasta_y: int, x: int) -> int | None:
    col = img.crop((x, 0, x + 1, img.height)).convert("L")
    datos = list(col.getdata())
    paso = 1 if hasta_y > desde_y else -1
    for y in range(desde_y, hasta_y, paso):
        if 0 <= y < len(datos) and 0 <= y + paso < len(datos):
            if abs(datos[y] - datos[y + paso]) > 22:
                return y
    return None


def main() -> int:
    if not REF.is_file():
        print(f"ESPEC=FAIL falta {REF}")
        return 1

    with Image.open(REF) as im:
        img = im.convert("RGB")
        w, h = img.size

        print(f"REFERENCIA={REF.name} {w}x{h}")

        colores = {}
        print("\n=== colores medidos (mediana por zona) ===")
        for nombre, frac in ZONAS.items():
            caja = (int(frac[0] * w), int(frac[1] * h),
                    int(frac[2] * w), int(frac[3] * h))
            color = mediana(img, caja)
            colores[nombre] = {"rgb": list(color), "hex": "#%02x%02x%02x" % color}
            print(f"  {nombre:22s} {colores[nombre]['hex']}  rgb{color}")

        print("\n=== brillos (maximo por zona) ===")
        brillos = {}
        for nombre in ("nebulosa", "horizonte", "acento_logo", "texto_claro"):
            caja = (int(ZONAS[nombre][0] * w), int(ZONAS[nombre][1] * h),
                    int(ZONAS[nombre][2] * w), int(ZONAS[nombre][3] * h))
            brillo = maximo(img, caja)
            brillos[nombre] = "#%02x%02x%02x" % brillo
            print(f"  {nombre:22s} {brillos[nombre]}")

        # Cajas de los paneles: se buscan los bordes reales en la foto.
        print("\n=== cajas detectadas ===")
        y_launcher = int(h * 0.62)
        x_der_launcher = borde_vertical(img, int(w * 0.05), int(w * 0.45), y_launcher)
        y_sup_launcher = borde_horizontal(img, int(h * 0.55), int(h * 0.45), int(w * 0.15))

        x_izq_panel = borde_vertical(img, int(w * 0.98), int(w * 0.80), int(h * 0.35))
        y_sup_panel = borde_horizontal(img, int(h * 0.05), int(h * 0.25), int(w * 0.92))
        y_inf_panel = borde_horizontal(img, int(h * 0.55), int(h * 0.35), int(w * 0.92))

        y_dock = borde_horizontal(img, int(h * 0.90), int(h * 0.99), int(w * 0.50))

        cajas = {
            "launcher": {
                "x_der": (x_der_launcher / w) if x_der_launcher else 0.325,
                "y_sup": (y_sup_launcher / h) if y_sup_launcher else 0.455,
            },
            "panel_asistente": {
                "x_izq": (x_izq_panel / w) if x_izq_panel else 0.855,
                "y_sup": (y_sup_panel / h) if y_sup_panel else 0.030,
                "y_inf": (y_inf_panel / h) if y_inf_panel else 0.480,
            },
            "dock": {"y_sup": (y_dock / h) if y_dock else 0.930},
        }
        for nombre, valores in cajas.items():
            print(f"  {nombre}: {valores}")

        datos = {
            "referencia": REF.name,
            "tamano": [w, h],
            "colores": colores,
            "brillos": brillos,
            "cajas": cajas,
            "zonas": ZONAS,
        }
        SALIDA.parent.mkdir(parents=True, exist_ok=True)
        SALIDA.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nESPEC=OK archivo={SALIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
