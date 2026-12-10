#!/usr/bin/env python3
"""ORION OS — mide la taskbar en un frame del guest.

La taskbar vive en la franja de la barra superior: chips con el titulo de cada
ventana y, si la ventana tiene foco, un chip pintado con el acento del tema.
Este medidor no "ve" titulos (es un raster): cuenta chips por contraste contra el
fondo de la barra y pixeles de acento. El contenido textual lo prueba el modelo
C++ (`tests/cpp/test_windowtracker.cpp`) y el smoke QML, no este script.

Uso:
    taskbar-activity.py <frame.ppm> [--bar-height N] [--min-chip-width N]

Salida (KEY=VAL, una por linea) y TASKBAR_VERDICT=CHIPS|NO_CHIPS.
Exit 0 solo si encuentra al menos un chip; exit 2 = insumo invalido.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter


def load_ppm(path: str) -> tuple[int, int, list[bytes]]:
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"P6"):
        raise ValueError("solo P6 (binario) es soportado")
    fields: list[bytes] = []
    pos = 2
    while len(fields) < 3:
        while pos < len(data) and data[pos : pos + 1].isspace():
            pos += 1
        if data[pos : pos + 1] == b"#":
            while pos < len(data) and data[pos : pos + 1] != b"\n":
                pos += 1
            continue
        start = pos
        while pos < len(data) and not data[pos : pos + 1].isspace():
            pos += 1
        fields.append(data[start:pos])
    pos += 1  # un solo byte de espacio tras maxval
    width, height, maxval = int(fields[0]), int(fields[1]), int(fields[2])
    if maxval != 255:
        raise ValueError(f"maxval {maxval} no soportado")
    pixels = data[pos:]
    if len(pixels) < width * height * 3:
        raise ValueError("frame truncado")
    return width, height, pixels


def row_rgb(pixels: list[bytes], width: int, y: int) -> list[tuple[int, int, int]]:
    base = y * width * 3
    return [
        (pixels[base + 3 * x], pixels[base + 3 * x + 1], pixels[base + 3 * x + 2])
        for x in range(width)
    ]


def dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("frame")
    parser.add_argument("--bar-height", type=int, default=0, help="0 = 5%% de la altura")
    parser.add_argument("--min-chip-width", type=int, default=24)
    parser.add_argument("--max-chip-ratio", type=float, default=0.45,
                        help="un chip nunca ocupa mas de esta fraccion del ancho")
    parser.add_argument("--threshold", type=int, default=60)
    # La barra del shell v0.1 es un dock FLOTANTE anclado abajo (Main.qml), no la
    # franja superior: medir solo arriba daba TASKBAR_CHIPS=0 con el dock lleno
    # de chips (medido 2026-12-10 04:13Z sobre el frame 21). `auto` escanea las
    # dos franjas y se queda con la que tiene mas chips.
    parser.add_argument("--zone", choices=["auto", "top", "bottom", "full"], default="auto")
    args = parser.parse_args(argv)

    try:
        width, height, pixels = load_ppm(args.frame)
    except (OSError, ValueError) as exc:
        print(f"TASKBAR_ERROR={exc}")
        print("TASKBAR_VERDICT=ERROR")
        return 2

    band_h = args.bar_height or max(16, height // 20)
    band_h = min(band_h, height)

    # Un chip es un tramo acotado: si un "tramo" cubre casi todo el ancho es el
    # fondo/gradiente de la barra, no un chip (falso positivo que ya se vio en un
    # frame real con 0 ventanas). Por eso se descartan los tramos demasiado anchos.
    max_chip_w = max(args.min_chip_width + 1, int(width * args.max_chip_ratio))

    def scan(y0: int, y1: int) -> tuple[int, int, list[tuple[int, int]], tuple[int, int, int]]:
        """Devuelve (fila, chips, tramos, fondo) de la banda [y0, y1)."""
        counts: Counter[tuple[int, int, int]] = Counter()
        for y in range(y0, y1, max(1, (y1 - y0) // 12 or 1)):
            counts.update(row_rgb(pixels, width, y))
        background = counts.most_common(1)[0][0]
        best_row, best_chips, best_runs = -1, -1, []
        for y in range(max(y0 + 1, y0 + (y1 - y0) // 4), max(y0 + 2, y1 - 1)):
            runs: list[tuple[int, int]] = []
            run_start = -1
            for x, px in enumerate(row_rgb(pixels, width, y)):
                far = dist(px, background) > args.threshold
                if far and run_start < 0:
                    run_start = x
                elif not far and run_start >= 0:
                    if args.min_chip_width <= x - run_start <= max_chip_w:
                        runs.append((run_start, x))
                    run_start = -1
            if run_start >= 0 and args.min_chip_width <= width - run_start <= max_chip_w:
                runs.append((run_start, width))
            if len(runs) > best_chips:
                best_row, best_chips, best_runs = y, len(runs), runs
        return best_row, best_chips, best_runs, background

    zones = {
        "top": [(0, band_h)],
        "bottom": [(height - band_h, height)],
        "full": [(0, height)],
        "auto": [(0, band_h), (height - band_h, height)],
    }[args.zone]

    best_row, best_chips, best_runs, background = -1, -1, [], (0, 0, 0)
    zone_name = args.zone
    band = zones[0]
    for idx, (y0, y1) in enumerate(zones):
        row, chips, runs, bg = scan(y0, y1)
        if chips > best_chips:
            best_row, best_chips, best_runs, background = row, chips, runs, bg
            band = (y0, y1)
            if args.zone == "auto":
                zone_name = "bottom" if idx == 1 else "top"

    accent = 0
    for y in range(band[0], band[1]):
        for r, g, b in row_rgb(pixels, width, y):
            if b > 150 and b - r > 60 and 120 <= g <= 205:
                accent += 1

    print(f"TASKBAR_FRAME={args.frame}")
    print(f"FRAME={width}x{height}")
    print(f"BAR_ZONE={zone_name} band={band[0]}-{band[1]}")
    print(f"BAR_HEIGHT={band[1] - band[0]}")
    print(f"BAR_BG={background[0]},{background[1]},{background[2]}")
    print(f"TASKBAR_PEAK_ROW={best_row}")
    print(f"TASKBAR_CHIPS={best_chips}")
    print(f"TASKBAR_RUNS={' '.join(f'{a}-{b}' for a, b in best_runs) or 'ninguno'}")
    print(f"TASKBAR_ACCENT_PX={accent}")
    if best_chips > 0:
        print("TASKBAR_VERDICT=CHIPS")
        return 0
    print("TASKBAR_VERDICT=NO_CHIPS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
