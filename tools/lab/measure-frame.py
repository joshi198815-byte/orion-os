#!/usr/bin/env python3
"""Mide un frame PNG/PPM sin Pillow: luminancia, color y densidad de bordes.

Por qué existe: el medidor bueno del repo (`tools/graphical/visual-diff.py`) usa
Pillow, y el entorno de WSL —donde viven sway, grim y el shell— no la tiene.
Resultado medido el 2026-12-13: `check-composicion-sway.sh` generaba un frame de
225 KB y luego moría con "FALTA Pillow", así que el veredicto `COMPUESTO=` nunca
se imprimía y el test no podía atribuir el negro a nadie.

Este medidor reusa el decoder PNG propio de `tools/lab/png-to-p6.py` (sin
dependencias) y calcula las mismas tres señales que hacen falta para distinguir
"frame negro" de "escritorio compuesto":

    luminancia  media de L (0..1)
    colorfulness  media de |max-min| por pixel, normalizada
    bordes      fracción de pixeles con gradiente alto (detalle/UI)

Uso:
    python3 tools/lab/measure-frame.py frame.png
    python3 tools/lab/measure-frame.py frame.png --check   # autotest
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import zlib
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _decoder():
    spec = importlib.util.spec_from_file_location("png_to_p6", HERE / "png-to-p6.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def leer_rgb(path: Path) -> tuple[int, int, list[bytes]]:
    """Devuelve (ancho, alto, filas RGB) de un PNG o P6."""
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        dec = _decoder()
        return dec.decode_png(path)
    if data.startswith(b"P6"):
        # Cabecera P6: ancho alto maxval, separados por espacios, luego binario.
        campos, off = [], 2
        while len(campos) < 3:
            while off < len(data) and data[off : off + 1].isspace():
                off += 1
            ini = off
            while off < len(data) and not data[off : off + 1].isspace():
                off += 1
            campos.append(int(data[ini:off]))
        off += 1  # un solo blanco tras maxval
        ancho, alto, _max = campos
        stride = ancho * 3
        filas = [data[off + y * stride : off + (y + 1) * stride] for y in range(alto)]
        return ancho, alto, filas
    raise ValueError(f"{path.name}: no es PNG ni P6")


def medir(path: Path) -> dict:
    ancho, alto, filas = leer_rgb(path)
    total = 0
    suma_l = 0
    suma_color = 0
    bordes = 0
    umbral = 24

    # Banda central: 20%..80% del alto y del ancho. Es donde debe estar el
    # wallpaper; la barra (arriba) y el dock (abajo) quedan fuera a proposito,
    # porque su contenido puede dar "compuesto" a un escritorio vacio.
    y0 = int(alto * 0.20)
    y1 = max(y0 + 1, int(alto * 0.80))
    x0 = int(ancho * 0.20)
    x1 = max(x0 + 1, int(ancho * 0.80))
    c_total = 0
    c_l = 0
    c_color = 0

    previa = None
    for y, fila in enumerate(filas):
        n = len(fila) // 3
        for i in range(n):
            r, g, b = fila[i * 3 : i * 3 + 3]
            # Luma ITU-R BT.601
            l = (299 * r + 587 * g + 114 * b) // 1000
            suma_l += l
            suma_color += max(r, g, b) - min(r, g, b)
            if previa is not None and i < len(previa) // 3:
                pr, pg, pb = previa[i * 3 : i * 3 + 3]
                if abs(l - (299 * pr + 587 * pg + 114 * pb) // 1000) > umbral:
                    bordes += 1
            if y0 <= y < y1 and x0 <= i < x1:
                c_l += l
                c_color += max(r, g, b) - min(r, g, b)
                c_total += 1
            total += 1
        previa = fila

    if total == 0:
        raise ValueError(f"{path.name}: frame vacío")

    central = {
        "luminancia": round(c_l / c_total / 255.0, 4) if c_total else 0.0,
        "colorfulness": round(c_color / c_total * 100.0 / 255.0, 1) if c_total else 0.0,
        "pixeles": c_total,
    }

    return {
        "ancho": ancho,
        "alto": alto,
        "luminancia": round(suma_l / total / 255.0, 4),
        "colorfulness": round(suma_color / total * 100.0 / 255.0, 1),
        "bordes": round(bordes / total, 4),
        "central": central,
    }


def autotest() -> int:
    """Frame sintético: negro debe dar ~0, degradado debe dar > 0."""
    import tempfile

    def png(ancho: int, alto: int, pixel) -> bytes:
        filas = b"".join(
            b"\x00" + b"".join(pixel(x, y) for x in range(ancho)) for y in range(alto)
        )

        def chunk(t, c):
            return (struct.pack(">I", len(c)) + t + c
                    + struct.pack(">I", zlib.crc32(t + c) & 0xFFFFFFFF))

        return (b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(filas))
                + chunk(b"IEND", b""))

    fallos = 0
    with tempfile.TemporaryDirectory() as tmp:
        negro = Path(tmp) / "negro.png"
        # Negro PURO: el frame in-guest sin composicion medía lum 0.0006 y
        # color 2.2. (8,16,32) no es negro: tiene tinte y da color 9.4.
        negro.write_bytes(png(64, 64, lambda x, y: bytes((0, 0, 0))))
        m = medir(negro)
        ok = m["luminancia"] < 0.05 and m["colorfulness"] < 2.0
        print(f"{'PASS' if ok else 'FAIL'} negro {m}")
        fallos += 0 if ok else 1

        colorido = Path(tmp) / "color.png"
        colorido.write_bytes(
            png(64, 64, lambda x, y: bytes((x * 4 % 256, y * 4 % 256, 200)))
        )
        m2 = medir(colorido)
        ok2 = m2["luminancia"] > 0.1 and m2["colorfulness"] > 20
        print(f"{'PASS' if ok2 else 'FAIL'} colorido {m2}")
        fallos += 0 if ok2 else 1

    print(f"AUTOTEST_FALLOS={fallos}")
    return 0 if fallos == 0 else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frame", nargs="?")
    p.add_argument("--check", action="store_true", help="autotest")
    args = p.parse_args(argv)

    if args.check:
        return autotest()
    if not args.frame:
        p.error("falta el frame (o usá --check)")

    path = Path(args.frame)
    if not path.is_file():
        print(f"FALLA: no existe {path}", file=sys.stderr)
        return 2
    try:
        m = medir(path)
    except (ValueError, zlib.error) as exc:
        print(f"FALLA: {exc}", file=sys.stderr)
        return 2

    cen = m["central"]
    print(f"FRAME={m['ancho']}x{m['alto']} lum={m['luminancia']} "
          f"color={m['colorfulness']} bordes={m['bordes']}")
    print(f"CENTRAL lum={cen['luminancia']} color={cen['colorfulness']} "
          f"pixeles={cen['pixeles']}")

    # Veredicto en dos niveles, porque un frame con solo barra y dock NO es un
    # escritorio (falso positivo real: color=7.2 sin wallpaper).
    #   UI=SI       hay algo pintado (barra/dock): el compositor compone
    #   FONDO=SI    la banda central tiene imagen (el wallpaper)
    #   COMPUESTO   exige AMBOS
    ui = m["colorfulness"] > 3.0 or m["luminancia"] > 0.02
    # El fondo exige MAS que "hay algo de color": un degradado plano del tema
    # pasa cualquier umbral bajo. Valores de referencia medidos el 2026-12-13:
    #   sway  con wallpaper: central color=15.0  lum=0.0634
    #   guest sin wallpaper: central color=7.0   lum=0.0356
    fondo = cen["colorfulness"] > 11.0 and cen["luminancia"] > 0.05
    print(f"UI={'SI' if ui else 'NO'}")
    print(f"FONDO={'SI' if fondo else 'NO'}")
    compuesto = ui and fondo
    print("COMPUESTO=SI" if compuesto else "COMPUESTO=NO")
    return 0 if compuesto else 1


if __name__ == "__main__":
    sys.exit(main())
