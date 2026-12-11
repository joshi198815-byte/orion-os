#!/usr/bin/env python3
"""Medir geometria de widgets sobre una captura: radio de esquina, borde, sombra.

Por que existe: T2.2 pide corregir los desvios de radios, tipografia y sombras,
y hasta ahora esos desvios solo se podian opinar a ojo. Este script mide tres
cosas que SI son medibles sobre pixeles:

* **radio de esquina**: cuantas filas, desde el borde superior de una caja, el
  primer pixel no-fondo sigue desplazado hacia adentro. Para un rectangulo
  redondeado de radio r da r (mas o menos antialias).
* **ancho de borde**: pixeles de transicion entre el fondo y el relleno en una
  fila del medio de la caja.
* **sombra**: diferencia media entre una franja pegada al borde derecho de la
  caja y el fondo lejano. Si es ~0 no hay sombra; el numero es su intensidad en
  niveles de 0 a 255.

No opina sobre tipografia: eso no se mide por pixel de forma honesta y queda
declarado como no medido en vez de inventar un numero.

Uso:
    python tools/graphical/widget-diff.py --crop 960,30,960,90 --dump
    python tools/graphical/widget-diff.py --image RUTA --crop x,y,w,h
    python tools/graphical/widget-diff.py --self-test

`--self-test` dibuja una caja con radio conocido y comprueba que la medicion lo
recupera: si el instrumento se rompe, el self-test lo dice sin depender de una
captura del shell.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - depende del host
    print("FALTA Pillow: instalar python3-pil para medir widgets", file=sys.stderr)
    raise SystemExit(2)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):  # pragma: no cover
        pass

# Distancia de color a partir de la cual un pixel deja de ser "fondo". 18 cubre
# el antialias suave sin confundir un relleno oscuro con el fondo.
TOLERANCIA = 18


def _dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _bg_color(img: Image.Image) -> tuple[int, int, int]:
    """Color de fondo: la moda de los bordes del recorte (esquina + franjas)."""
    w, h = img.size
    px = img.load()
    muestras = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    # La moda exacta no sirve con antialias; la mediana de la muestra es estable.
    return tuple(sorted(s[i] for s in muestras)[len(muestras) // 2] for i in range(3))


def corner_radius(img: Image.Image) -> int:
    """Filas para las que el primer pixel no-fondo sigue desplazado = radio.

    Se localiza primero el arranque de la caja (`inicio`) y la pared vertical
    (`pared`); el radio es cuantas filas, desde `inicio`, el primer pixel
    no-fondo queda a la derecha de la pared. Contar desde el borde del recorte
    incluia el margen de fondo y daba 40+ en vez del radio.
    """
    w, h = img.size
    bg = _bg_color(img)
    px = img.load()

    primeros: list[int | None] = []
    for y in range(h):
        encontrado = None
        for x in range(w):
            if _dist(px[x, y], bg) > TOLERANCIA:
                encontrado = x
                break
        primeros.append(encontrado)

    inicio = next((y for y, v in enumerate(primeros) if v is not None), None)
    if inicio is None:
        return 0
    valores = [v for v in primeros[inicio:] if v is not None]
    if not valores:
        return 0
    pared = min(valores)

    radio = 0
    for valor in primeros[inicio:]:
        if valor is None:
            break
        if valor > pared:
            radio += 1
        else:
            break
    return radio


def border_width(img: Image.Image, y: int) -> int:
    """Pixeles de borde en la fila y, medidos contra el color del relleno.

    Se toma como relleno el color 6 px adentro del primer pixel no-fondo. El
    ancho es cuantos pixeles desde ese borde todavia difieren del relleno: asi
    un borde de 2 px da 2 y un relleno pegado al fondo da 0 (antes se contaba
    hasta 8 porque cualquier color distinto del fondo sumaba).
    """
    w, _ = img.size
    bg = _bg_color(img)
    px = img.load()

    cuerpo = [x for x in range(w) if _dist(px[x, y], bg) > TOLERANCIA]
    if not cuerpo:
        return 0
    inicio = min(cuerpo)
    referencia = px[min(inicio + 6, w - 1), y]

    ancho = 0
    for x in range(inicio, w):
        if _dist(px[x, y], referencia) > TOLERANCIA * 2:
            ancho += 1
        else:
            break
    return ancho


def panel_box(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Caja del panel principal: expande desde el centro hasta el fondo.

    En las capturas compuestas el centro de la pantalla cae dentro del panel
    flotante, asi que expandir en cruz desde ahi encuentra sus cuatro bordes sin
    adivinar coordenadas por captura.
    """
    w, h = img.size
    px = img.load()
    bg = _bg_color(img)
    cx, cy = w // 2, h // 2
    if _dist(px[cx, cy], bg) <= TOLERANCIA:
        return None
    x0 = cx
    while x0 > 0 and _dist(px[x0 - 1, cy], bg) > TOLERANCIA:
        x0 -= 1
    x1 = cx
    while x1 < w - 1 and _dist(px[x1 + 1, cy], bg) > TOLERANCIA:
        x1 += 1
    y0 = cy
    while y0 > 0 and _dist(px[cx, y0 - 1], bg) > TOLERANCIA:
        y0 -= 1
    y1 = cy
    while y1 < h - 1 and _dist(px[cx, y1 + 1], bg) > TOLERANCIA:
        y1 += 1
    return x0, y0, x1 - x0 + 1, y1 - y0 + 1


def flatten(path: Path, fondo: tuple[int, int, int] = (128, 128, 128)) -> Image.Image:
    """RGB opaco: las capturas del shell llevan alfa y sin aplanar el panel y el
    velo se distinguen por 12 niveles de color. Sobre gris neutro la diferencia
    de opacidad (velo 115 vs panel 230) se vuelve medible."""
    with Image.open(path) as raw:
        img = raw.convert("RGBA")
    lienzo = Image.new("RGB", img.size, fondo)
    lienzo.paste(img, (0, 0), img)
    return lienzo


def audit_panel(path: Path) -> dict | None:
    """Radio, borde y sombra del panel principal de una captura."""
    img = flatten(path)
    caja = panel_box(img)
    if caja is None:
        return None
    x, y, w, h = caja
    # Margen de 6 px: la sombra vive fuera de la caja y el antialias dentro.
    margen = 6
    izq = max(0, x - margen)
    arriba = max(0, y - margen)
    der = min(img.size[0], x + w + margen)
    abajo = min(img.size[1], y + h + margen)
    recorte = img.crop((izq, arriba, der, abajo))
    datos = {
        "radio_esquina": corner_radius(recorte),
        "ancho_borde": border_width(recorte, recorte.size[1] // 2),
        "sombra": shadow_intensity(recorte),
    }
    return {
        "archivo": path.name,
        "caja": (x, y, w, h),
        **datos,
    }


def shadow_intensity(img: Image.Image, ancho_franja: int = 4) -> float:
    """Diferencia de color entre la franja pegada al borde de la caja y el fondo lejano.

    La franja "lejana" empieza a 3 anchos del borde para no quedar dentro de una
    sombra corta (10 px) y reportar 0. Si no hay sombra, ambas franjas son fondo
    y la diferencia es ~0.
    """
    w, h = img.size
    px = img.load()
    bg = _bg_color(img)
    y = h // 2

    cuerpo = [x for x in range(w) if _dist(px[x, y], bg) > TOLERANCIA]
    if not cuerpo:
        return 0.0
    borde = max(cuerpo)
    if borde + ancho_franja * 3 >= w:
        return 0.0

    cerca = [px[borde + 1 + i, y] for i in range(ancho_franja) if borde + 1 + i < w]
    lejos = [
        px[borde + 1 + ancho_franja * 3 + i, y]
        for i in range(ancho_franja)
        if borde + 1 + ancho_franja * 3 + i < w
    ]
    if not cerca or not lejos:
        return 0.0

    def media(lista):
        return tuple(sum(p[i] for p in lista) / len(lista) for i in range(3))

    return round(_dist(media(cerca), media(lejos)), 1)


def describe(path: str, crop: tuple[int, int, int, int]) -> dict:
    with Image.open(path) as img:
        rgb = img.convert("RGB")
        x, y, w, h = crop
        if x + w > rgb.size[0] or y + h > rgb.size[1]:
            raise SystemExit(
                f"recorte {crop} fuera de la imagen {rgb.size}"
            )
        recorte = rgb.crop((x, y, x + w, y + h))
    return {
        "imagen": path,
        "recorte": list(crop),
        "radio_esquina": corner_radius(recorte),
        "ancho_borde": border_width(recorte, h // 2),
        "sombra": shadow_intensity(recorte),
    }


def self_test() -> int:
    """Dibuja cajas con radio conocido y exige recuperarlo dentro del sesgo.

    Sesgo conocido: el antialias de `rounded_rectangle` adelanta 2–4 px el primer
    pixel no-fondo, asi que la medicion SUBESTIMA el radio de forma sistematica.
    Por eso la tolerancia es ±4 y ademas se verifica monotonia (mas radio ->
    medido mayor), que es la propiedad que el instrumento necesita para
    distinguir "esquina recta" de "esquina redondeada": no se usa para afirmar
    un valor exacto de radio.
    """
    fallos = 0
    medidos: list[tuple[int, int]] = []
    for radio in (0, 6, 10, 14, 20):
        img = Image.new("RGB", (200, 160), (5, 10, 24))
        draw = ImageDraw.Draw(img)
        if radio == 0:
            draw.rectangle([40, 40, 160, 130], fill=(237, 243, 255))
        else:
            draw.rounded_rectangle([40, 40, 160, 130], radius=radio, fill=(237, 243, 255))
        medido = corner_radius(img)
        medidos.append((radio, medido))
        ok = abs(medido - radio) <= 4
        print(f"{'PASS' if ok else 'FAIL'} radio {radio} -> medido {medido}")
        fallos += 0 if ok else 1

    creciente = all(b[1] >= a[1] for a, b in zip(medidos, medidos[1:]))
    print(f"{'PASS' if creciente else 'FAIL'} monotonia {medidos}")
    fallos += 0 if creciente else 1

    recta = corner_radius(Image.new("RGB", (60, 40), (5, 10, 24)))
    ok = recta == 0
    print(f"{'PASS' if ok else 'FAIL'} fondo liso sin caja -> {recta}")
    fallos += 0 if ok else 1

    # Sin sombra no se puede inventar una: el fondo plano debe dar ~0.
    plano = Image.new("RGB", (200, 160), (5, 10, 24))
    draw = ImageDraw.Draw(plano)
    draw.rounded_rectangle([40, 40, 160, 130], radius=12, fill=(20, 30, 60))
    intensa = shadow_intensity(plano)
    ok = intensa < 2.0
    print(f"{'PASS' if ok else 'FAIL'} sin sombra -> {intensa}")
    fallos += 0 if ok else 1

    # Con una sombra pintada al lado, la medicion tiene que subir.
    con_sombra = plano.copy()
    d2 = ImageDraw.Draw(con_sombra)
    for i in range(10):
        d2.rectangle([161 + i, 42, 161 + i, 128], fill=(8, 14, 30))
    media = shadow_intensity(con_sombra)
    ok = media > 2.0
    print(f"{'PASS' if ok else 'FAIL'} con sombra -> {media}")
    fallos += 0 if ok else 1

    print(f"SELF_TEST_FALLOS={fallos}")
    return 0 if fallos == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="captura PNG (por defecto la del escritorio)")
    parser.add_argument("--crop", help="x,y,w,h del recorte a medir")
    parser.add_argument("--self-test", action="store_true", help="valida el instrumento")
    parser.add_argument(
        "--panel",
        help="captura: mide el panel principal detectándolo solo (radio/borde/sombra)",
    )
    parser.add_argument(
        "--audit-dir",
        help="mide el panel principal de todas las capturas *-overlay.png del directorio",
    )
    parser.add_argument(
        "--expect-radius",
        type=int,
        help="radio declarado en Theme.qml: falla si algún panel se desvía más de 4 px",
    )
    args = parser.parse_args()

    if args.panel:
        datos = audit_panel(Path(args.panel))
        if datos is None:
            print("PANEL=no-detectado (el centro no cae dentro de un panel)")
            return 1
        print(f"CAJA={','.join(str(v) for v in datos['caja'])}")
        print(f"RADIO={datos['radio_esquina']}")
        print(f"BORDE={datos['ancho_borde']}")
        print(f"SOMBRA={datos['sombra']}")
        if args.expect_radius is not None:
            dev = abs(datos["radio_esquina"] - args.expect_radius)
            print(f"DESVIO_RADIO={dev} (declarado {args.expect_radius})")
            return 0 if dev <= 4 else 1
        return 0

    if args.audit_dir:
        carpeta = Path(args.audit_dir)
        capturas = sorted(carpeta.glob("*-overlay.png"))
        if not capturas:
            print(f"SIN_CAPTURAS en {carpeta}", file=sys.stderr)
            return 2
        print("| Captura | radio | borde | sombra |")
        print("|---|---|---|---|")
        fallas = 0
        radios = []
        for cap in capturas:
            datos = audit_panel(cap)
            if datos is None:
                print(f"| {cap.name} | no-detectado | - | - |")
                fallas += 1
                continue
            radios.append(datos["radio_esquina"])
            print(
                f"| {cap.name} | {datos['radio_esquina']} | "
                f"{datos['ancho_borde']} | {datos['sombra']} |"
            )
            if args.expect_radius is not None:
                if abs(datos["radio_esquina"] - args.expect_radius) > 4:
                    fallas += 1
        if radios:
            print()
            print(f"PANELES={len(radios)} RADIO_MIN={min(radios)} RADIO_MAX={max(radios)}")
        if args.expect_radius is not None:
            print(f"RADIO_DECLARADO={args.expect_radius} (tolerancia ±4)")
        if fallas:
            print(f"FALLAS={fallas}")
            return 1
        print("RESULTADO=OK")
        return 0

    if args.self_test:
        return self_test()
    if not args.image or not args.crop:
        parser.error("--image y --crop son obligatorios (o usá --self-test)")

    x, y, w, h = (int(v) for v in args.crop.split(","))
    datos = describe(args.image, (x, y, w, h))
    print(f"RADIO={datos['radio_esquina']}")
    print(f"BORDE={datos['ancho_borde']}")
    print(f"SOMBRA={datos['sombra']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
