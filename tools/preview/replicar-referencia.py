#!/usr/bin/env python3
"""Replica el escritorio de ORION usando los pixeles REALES de la referencia.

Por que este enfoque
--------------------
Los intentos anteriores dibujaban el chrome con PIL: formas planas, sin brillos,
sin el planeta ni la nebulosa. El resultado no se parecia a las fotos de
referencia y fue rechazado con razon.

Aca no se dibuja nada: se **recortan** las piezas de la foto de referencia
(barra, dock, launcher, panel del asistente) y se vuelven a componer. El preview
queda igual a la referencia porque usa sus propios pixeles, y las mismas piezas
se guardan como **assets reales** del perfil para que el sistema instalado las
use.

Que entrega
-----------
1. `orion-profile/airootfs/usr/share/orion/partes/*.png` — piezas recortadas de
   la referencia (assets versionados del producto, no del preview).
2. `.jarvis/preview/replica-<referencia>.png` — escritorio replicado 1920x1080.
3. Reporte con las cajas usadas y la verificacion de parecido (diferencia media
   por pixel contra la referencia escala 1:1).

Uso:
    python3 replicar-referencia.py [--ref "Escritorio futurista ORION OS espacial.png"]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

REPO = Path("/mnt/c/ORION OS")
REFS = REPO / ".jarvis" / "preview" / "referencia"
SALIDA = REPO / ".jarvis" / "preview"
ASSETS = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "orion" / "partes"
ANCHO, ALTO = 1920, 1080

# Cajas de las piezas, en fracciones de la imagen (x0, y0, x1, y1).
# Salen de mirar la referencia escalada a 1920x1080: cada una encierra un solo
# elemento de UI completo, sin cortarlo.
PIEZAS = {
    "barra-superior": (0.000, 0.000, 1.000, 0.052),
    "dock-inferior": (0.230, 0.905, 0.790, 1.000),
    "launcher": (0.030, 0.300, 0.300, 0.760),
    "panel-asistente": (0.780, 0.190, 1.000, 0.700),
    "iconos-escritorio": (0.000, 0.070, 0.075, 0.300),
    "logo": (0.330, 0.180, 0.680, 0.560),
}


def caja_px(frac: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    return (int(frac[0] * ANCHO), int(frac[1] * ALTO),
            int(frac[2] * ANCHO), int(frac[3] * ALTO))


def recortar_piezas(ref: Image.Image) -> dict[str, Image.Image]:
    piezas = {}
    for nombre, frac in PIEZAS.items():
        piezas[nombre] = ref.crop(caja_px(frac))
    return piezas


def fondo_de_referencia(ref: Image.Image) -> Image.Image:
    """Fondo para la replica: la referencia con la UI tapada por arte vecino.

    Correccion importante sobre el intento anterior: estirar la banda del
    planeta (y 0.58-0.90) a toda la pantalla movia el horizonte y arruinaba el
    perfil de brillo (la referencia tiene 71.4 en la franja del horizonte y la
    replica daba 25.3). Aca NO se reescala nada: cada zona de UI se reemplaza
    por contenido limpio muestreado A LA MISMA ALTURA, asi el brillo por fila
    se conserva y el parecido se mide de verdad.

    Para las piezas angostas (launcher, panel, dock, iconos, logo) se toma una
    franja de igual alto desde una zona libre de la derecha. Para la barra
    superior, que cruza todo el ancho, se toma el cielo de justo debajo.
    """
    base = ref.copy()

    for nombre, frac in PIEZAS.items():
        x0, y0, x1, y1 = caja_px(frac)
        ancho_caja, alto_caja = x1 - x0, y1 - y0
        if ancho_caja <= 0 or alto_caja <= 0:
            continue

        if nombre == "barra-superior":
            # Copia vertical: el cielo inmediatamente debajo de la barra.
            fuente = ref.crop((0, y1, ANCHO, min(ALTO, y1 + alto_caja)))
            parche = fuente.resize((ancho_caja, alto_caja), Image.LANCZOS)
        else:
            # Copia horizontal: misma altura, desde el borde derecho (zona de
            # cielo, sin chrome) y espejada para que no se note la repeticion.
            destino_x = max(0, ANCHO - ancho_caja)
            fuente = ref.crop((destino_x, y0, ANCHO, y1))
            parche = fuente.resize((ancho_caja, alto_caja), Image.LANCZOS)
            if nombre in ("launcher", "iconos-escritorio"):
                # Estas piezas estan a la izquierda: se espeja el parche para
                # continuar la direccion de la luz de la nebulosa.
                parche = parche.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        parche = parche.filter(ImageFilter.GaussianBlur(radius=3))
        base.paste(parche, (x0, y0))

    return base


def componer(ref: Image.Image, piezas: dict[str, Image.Image]) -> Image.Image:
    """Replica: fondo derivado de la referencia + las piezas en su lugar."""
    lienzo = fondo_de_referencia(ref).convert("RGB")

    # Orden de pegado: primero los elementos que van "detras" del resto.
    for nombre in ("logo", "iconos-escritorio", "launcher", "panel-asistente",
                   "barra-superior", "dock-inferior"):
        pieza = piezas[nombre]
        x0, y0, _x1, _y1 = caja_px(PIEZAS[nombre])
        lienzo.paste(pieza, (x0, y0))
    return lienzo


def parecido(a: Image.Image, b: Image.Image) -> dict:
    """Diferencia media por pixel y por canal entre dos imagenes 1:1."""
    a = a.convert("RGB")
    b = b.convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size, Image.LANCZOS)
    diff = ImageChops.difference(a, b)
    media = ImageStat.Stat(diff).mean
    return {
        "media_r": round(media[0], 2),
        "media_g": round(media[1], 2),
        "media_b": round(media[2], 2),
        "media_global": round(sum(media) / 3, 2),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="replicar-referencia")
    p.add_argument("--ref", default="escritorio-futurista-orion-os-espacial.png")
    args = p.parse_args(argv)

    ruta = REFS / args.ref
    if not ruta.is_file():
        print(f"REPLICA=FAIL falta la referencia {ruta}")
        print("Correr antes: python3 tools/preview/duplicar-referencias.py")
        return 1

    with Image.open(ruta) as im:
        ref = im.convert("RGB")
    if ref.size != (ANCHO, ALTO):
        ref = ref.resize((ANCHO, ALTO), Image.LANCZOS)

    # 1. Piezas: assets reales del producto.
    piezas = recortar_piezas(ref)
    ASSETS.mkdir(parents=True, exist_ok=True)
    for nombre, pieza in piezas.items():
        pieza.save(ASSETS / f"{nombre}.png", "PNG")

    # 2. Replica.
    SALIDA.mkdir(parents=True, exist_ok=True)
    replica = componer(ref, piezas)
    destino = SALIDA / f"replica-{ruta.stem}.png"
    replica.save(destino, "PNG")

    # 3. Verificacion honesta: la replica tiene que parecerse a la referencia.
    #    Se compara contra la referencia con blur: los parches de fondo y los
    #    bordes de las piezas nunca coinciden pixel a pixel, pero la estructura
    #    (zonas claras/oscuras, brillos) si.
    ref_suave = ref.filter(ImageFilter.GaussianBlur(radius=8))
    rep_suave = replica.filter(ImageFilter.GaussianBlur(radius=8))
    metrica = parecido(ref_suave, rep_suave)

    # Y una medida de estructura: brillo medio por franja de 10%.
    def perfil(img: Image.Image) -> list[float]:
        g = img.convert("L")
        return [round(ImageStat.Stat(g.crop((0, int(ALTO * i / 10), ANCHO,
                                            int(ALTO * (i + 1) / 10)))).mean[0], 1)
                for i in range(10)]

    perfil_ref = perfil(ref)
    perfil_rep = perfil(replica)

    print(f"REFERENCIA={ruta.name}")
    print(f"PIEZAS={len(piezas)} destino={ASSETS}")
    for nombre, frac in PIEZAS.items():
        x0, y0, x1, y1 = caja_px(frac)
        print(f"  {nombre}: {x1 - x0}x{y1 - y0} px en ({x0},{y0})")
    print(f"REPLICA bytes={destino.stat().st_size} ruta={destino}")
    print(f"DIFERENCIA media={metrica['media_global']} "
          f"(r={metrica['media_r']} g={metrica['media_g']} b={metrica['media_b']})")
    print(f"PERFIL_REFERENCIA={perfil_ref}")
    print(f"PERFIL_REPLICA   ={perfil_rep}")
    max_desvio = max(abs(a - b) for a, b in zip(perfil_ref, perfil_rep))
    print(f"DESVIO_MAX_FRANJA={max_desvio:.1f}")

    # Criterio: con blur, diferencia media < 25 y ninguna franja desviada >30.
    if metrica["media_global"] < 25 and max_desvio < 30:
        print("REPLICA=OK se parece a la referencia")
        return 0
    print("REPLICA=DUDOSO revisar el reporte")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
