#!/usr/bin/env python3
"""Extrae los ICONOS individuales de la foto de referencia de ORION.

Por que
-------
La referencia tiene los iconos que el usuario quiere: el orbe de ORION, el
navegador con anillo, la tienda, la carpeta, la papelera, el engranaje, la
terminal. Dibujarlos con PIL daba glifos genericos que no se parecian en nada.

Aca se recortan de la foto, uno por uno, como PNG con transparencia (el fondo se
vuelve alfa por umbral de luminancia) y se guardan en el perfil:

    orion-profile/airootfs/usr/share/icons/orion/<nombre>.png

Esos son los iconos que usa el escritorio instalado: dock, escritorio y launcher
quedan como en las fotos porque son los pixeles de las fotos.

Cajas medidas sobre la referencia 1920x1080 (verificado mirandola por zonas).
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

REPO = Path("/mnt/c/ORION OS")
REF = REPO / ".jarvis" / "preview" / "referencia" / "escritorio-futurista-orion-os-espacial.png"
SALIDA = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "icons" / "orion"
REPORTE = REPO / ".jarvis" / "preview" / "iconos.json"

# Cajas (x0, y0, x1, y1) en pixeles de la referencia 1920x1080.
# Solo el glifo: sin la etiqueta de texto, para que el icono escale limpio.
ICONOS = {
    # Escritorio (columna izquierda)
    "mi-equipo":       (44, 24, 112, 92),
    "carpeta-personal": (44, 142, 112, 210),
    "papelera":        (44, 258, 112, 326),
    "tienda":          (44, 372, 112, 440),
    # Dock inferior
    "orion-simbolo":   (722, 1004, 778, 1060),
    "archivos":        (796, 1004, 852, 1060),
    "navegador":       (854, 1004, 910, 1060),
    "tienda-dock":     (936, 1004, 992, 1060),
    "configuracion":   (1008, 1004, 1064, 1060),
    "terminal":        (1092, 1004, 1148, 1060),
    # Launcher: apps destacadas
    "navegador-app":   (268, 584, 320, 636),
    "asistente":       (392, 584, 444, 636),
    "tienda-app":      (516, 584, 568, 636),
    "configuracion-app": (268, 718, 320, 770),
    "archivos-app":    (392, 718, 444, 770),
    "terminal-app":    (516, 718, 568, 770),
    "editor":          (516, 852, 568, 904),
    "reproductor":     (392, 852, 444, 904),
}

# Umbral de luminancia para separar el glifo del fondo. Los iconos de la
# referencia son claros y saturados sobre un panel casi negro.
UMBRAL_ALFA = 34


def a_icono(pieza: Image.Image) -> Image.Image:
    """Recorta el glifo y le pone alfa segun luminancia.

    El fondo del panel es casi negro uniforme: por eso un umbral de luminancia
    funciona mejor que detectar el borde del glifo (que en los iconos con brillo
    se desborda hacia el halo).
    """
    rgba = pieza.convert("RGBA")
    gris = pieza.convert("L")

    # Alfa: cuanta luz hay. Se reescala para que el halo del icono quede tenue
    # y el cuerpo solido, sin cortar el brillo del centro.
    alfa = gris.point(lambda v: 0 if v < UMBRAL_ALFA else min(255, int((v - UMBRAL_ALFA) * 3.2)))
    rgba.putalpha(alfa)

    # Recortar el marco transparente para que el icono ocupe su caja completa
    # cuando el escritorio lo escale.
    caja = alfa.getbbox()
    if caja:
        rgba = rgba.crop(caja)
    return rgba


def main() -> int:
    if not REF.is_file():
        print(f"ICONOS=FAIL falta la referencia {REF}")
        return 1

    SALIDA.mkdir(parents=True, exist_ok=True)
    with Image.open(REF) as im:
        ref = im.convert("RGB")

    inventario = []
    for nombre, caja in ICONOS.items():
        pieza = ref.crop(caja)
        icono = a_icono(pieza)
        destino = SALIDA / f"{nombre}.png"
        icono.save(destino, "PNG")

        # Verificacion por icono: no vacio, tamano razonable, tiene transparencia
        # real (sin alfa el icono taparia el fondo con un cuadrado negro).
        alfa = icono.getchannel("A")
        pixeles_visibles = sum(1 for a in alfa.getdata() if a > 32)
        total = icono.width * icono.height
        cobertura = pixeles_visibles / max(1, total)
        ok = (destino.stat().st_size > 400
              and icono.width >= 20 and icono.height >= 20
              and 0.05 < cobertura < 0.98)
        inventario.append({
            "nombre": nombre,
            "caja": list(caja),
            "px": [icono.width, icono.height],
            "bytes": destino.stat().st_size,
            "cobertura": round(cobertura, 3),
            "ok": ok,
        })
        print(f"  {nombre:20s} {icono.width:3d}x{icono.height:3d} "
              f"bytes={destino.stat().st_size:5d} cobertura={cobertura:.2f} "
              f"{'OK' if ok else 'REVISAR'}")

    REPORTE.parent.mkdir(parents=True, exist_ok=True)
    REPORTE.write_text(json.dumps({
        "referencia": REF.name,
        "salida": str(SALIDA.relative_to(REPO)),
        "iconos": inventario,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    fallidos = [i for i in inventario if not i["ok"]]
    print(f"\nICONOS={len(inventario)} fallidos={len(fallidos)} "
          f"destino={SALIDA}")
    if fallidos:
        print("ICONOS=DUDOSO revisar: " + ", ".join(i["nombre"] for i in fallidos))
        return 1
    print("ICONOS=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
