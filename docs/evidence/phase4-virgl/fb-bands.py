#!/usr/bin/env python3
"""Analiza un PPM del framebuffer del guest y reporta bandas horizontales.

Objetivo: probar de forma objetiva (no a ojo) que el escritorio ORION dibuja
la topbar superior y el dock inferior, en vez de solo el fondo degradado.
Salida: resumen de color por franjas + deteccion de bandas con color propio.
"""
import sys
from collections import Counter


def read_ppm(path):
    with open(path, "rb") as fh:
        data = fh.read()
    # P6\n<w> <h>\n255\n
    fields, pos = [], 0
    while len(fields) < 4:
        while pos < len(data) and data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b'#':
            while pos < len(data) and data[pos] != 10:
                pos += 1
            continue
        start = pos
        while pos < len(data) and not data[pos:pos + 1].isspace():
            pos += 1
        fields.append(data[start:pos])
    magic, w, h, maxv = fields[0], int(fields[1]), int(fields[2]), int(fields[3])
    assert magic == b'P6' and maxv == 255, (magic, maxv)
    pos += 1
    px = data[pos:pos + w * h * 3]
    assert len(px) == w * h * 3, (len(px), w * h * 3)
    return w, h, px


def row_mean(w, px, y):
    base = y * w * 3
    r = g = b = 0
    for x in range(w):
        o = base + x * 3
        r += px[o]
        g += px[o + 1]
        b += px[o + 2]
    return (r // w, g // w, b // w)


def row_colors(w, px, y):
    base = y * w * 3
    seen = Counter()
    for x in range(w):
        o = base + x * 3
        seen[(px[o], px[o + 1], px[o + 2])] += 1
    return seen


def main(path):
    w, h, px = read_ppm(path)
    print(f"size={w}x{h}")
    bg = row_mean(w, px, h // 2)
    print(f"bg_center=#{bg[0]:02x}{bg[1]:02x}{bg[2]:02x}")

    bands = []
    prev = None
    for y in range(h):
        m = row_mean(w, px, y)
        d = max(abs(m[0] - bg[0]), abs(m[1] - bg[1]), abs(m[2] - bg[2]))
        dominant = row_colors(w, px, y).most_common(1)[0]
        tag = "BG" if d <= 6 else "FG"
        if tag != prev:
            bands.append([tag, y, y, m])
            prev = tag
        else:
            bands[-1][2] = y
            bands[-1][3] = m

    print(f"band_count={len(bands)}")
    for tag, y0, y1, m in bands:
        print(f"  {tag} y={y0:4d}-{y1:4d} h={y1 - y0 + 1:4d} "
              f"mean=#{m[0]:02x}{m[1]:02x}{m[2]:02x}")

    top = [b for b in bands if b[0] == "FG"]
    ok = bool(top)
    print(f"TOPBAR_BAND={'PASS' if ok else 'FAIL'}")
    if ok:
        fg = top[0]
        print(f"first_fg_band=y{fg[1]}-{fg[2]} h={fg[2] - fg[1] + 1} "
              f"mean=#{fg[3][0]:02x}{fg[3][1]:02x}{fg[3][2]:02x}")
    # dock: franja FG cerca del borde inferior
    low = [b for b in bands if b[0] == "FG" and b[1] > h * 0.6]
    print(f"DOCK_BAND={'PASS' if low else 'FAIL'}")
    for b in low:
        print(f"  dock y={b[1]}-{b[2]} h={b[2] - b[1] + 1} "
              f"mean=#{b[3][0]:02x}{b[3][1]:02x}{b[3][2]:02x}")
    # firma de color para detectar cambios entre corridas
    sig = Counter()
    step = max(1, (w * h) // 20000)
    for i in range(0, w * h, step):
        o = i * 3
        sig[(px[o] // 16, px[o + 1] // 16, px[o + 2] // 16)] += 1
    print("TOP_COLORS=" + ",".join(
        f"#{r * 16 + 8:02x}{g * 16 + 8:02x}{b * 16 + 8:02x}:{c}"
        for (r, g, b), c in sig.most_common(5)))


if __name__ == "__main__":
    main(sys.argv[1])
