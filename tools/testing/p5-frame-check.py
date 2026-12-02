#!/usr/bin/env python3
"""Mide y exporta los frames P5 in-guest (PPM P6 -> PNG con zlib).

Uso:
  python3 .jarvis/scripts/p5-frame-check.py                # tabla resumen
  python3 .jarvis/scripts/p5-frame-check.py --top 6        # detalle de barras
  python3 .jarvis/scripts/p5-frame-check.py --export a.ppm a.png
Sin dependencias: parsea PPM y escribe PNG con zlib de la stdlib.
"""
import os
import struct
import sys
import zlib

BASE = "docs/evidence/desktop-mvp/p5-escritorios/in-guest"


def read_ppm(path):
    with open(path, "rb") as fh:
        data = fh.read()
    tokens = []
    i = 0
    while len(tokens) < 4:
        while data[i : i + 1].isspace():
            i += 1
        if data[i : i + 1] == b"#":
            while data[i : i + 1] != b"\n":
                i += 1
            continue
        j = i
        while not data[j : j + 1].isspace():
            j += 1
        tokens.append(data[i:j])
        i = j
    i += 1
    w, h = int(tokens[1]), int(tokens[2])
    return w, h, data[i : i + w * h * 3]


def read_png(path):
    """Decodifica PNG 8-bit truecolor/truecolor-alpha a RGB plano."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("no es PNG: %s" % path)
    i = 8
    w = h = depth = ctype = 0
    idat = bytearray()
    while i < len(data):
        (length,) = struct.unpack(">I", data[i : i + 4])
        tag = data[i + 4 : i + 8]
        body = data[i + 8 : i + 8 + length]
        i += 12 + length
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    if depth != 8 or ctype not in (2, 6):
        raise ValueError("PNG no soportado (depth=%d ctype=%d)" % (depth, ctype))
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    out = bytearray(w * h * 3)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        ftype = raw[pos]
        pos += 1
        line = bytearray(raw[pos : pos + stride])
        pos += stride
        if ftype == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif ftype == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        prev = line
        base_src = 0
        base_dst = y * w * 3
        for x in range(w):
            s = base_src + x * bpp
            d = base_dst + x * 3
            out[d] = line[s]
            out[d + 1] = line[s + 1]
            out[d + 2] = line[s + 2]
    return w, h, bytes(out)


def load(path):
    if path.endswith(".png"):
        return read_png(path)
    return read_ppm(path)


def write_png(path, w, h, rgb):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride : (y + 1) * stride]

    def chunk(tag, payload):
        body = tag + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")
        fh.write(chunk(b"IHDR", ihdr))
        fh.write(chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
        fh.write(chunk(b"IEND", b""))


def row_profile(w, h, px):
    """% de píxeles no-negros por fila, muestreado cada 4 px en x."""
    prof = []
    for y in range(h):
        row = y * w * 3
        lit = 0
        total = 0
        for x in range(0, w, 4):
            o = row + x * 3
            total += 1
            if px[o] + px[o + 1] + px[o + 2] > 24:
                lit += 1
        prof.append(100.0 * lit / max(total, 1))
    return prof


def summarize(name, w, h, prof):
    third = h // 3
    top = max(prof[:third]) if third else 0
    mid = sum(prof[third : 2 * third]) / max(h - 2 * third, 1)
    bot = max(prof[2 * third :]) if h - 2 * third else 0
    lit_rows = [y for y, p in enumerate(prof) if p >= 5.0]
    span = "%d..%d" % (lit_rows[0], lit_rows[-1]) if lit_rows else "ninguna"
    return "%-24s %4dx%-4d top=%5.1f%% mid=%5.1f%% bot=%5.1f%% filas>=5%%=%s" % (
        name,
        w,
        h,
        top,
        mid,
        bot,
        span,
    )


def main(argv):
    if "--cols" in argv:
        i = argv.index("--cols")
        path, y0, y1 = argv[i + 1], int(argv[i + 2]), int(argv[i + 3])
        w, h, px = load(path)
        hits = []
        for x in range(w):
            n = 0
            for y in range(y0, min(y1, h)):
                o = (y * w + x) * 3
                if px[o] + px[o + 1] + px[o + 2] > 250:
                    n += 1
            if n:
                hits.append(x)
        clusters = []
        for x in hits:
            if clusters and x - clusters[-1][1] <= 3:
                clusters[-1][1] = x
            else:
                clusters.append([x, x])
        print("%s  banda y=%d..%d  clusters=%d" % (os.path.basename(path), y0, y1, len(clusters)))
        for a, b in clusters[:24]:
            print("  x=%4d..%4d  ancho=%3d" % (a, b, b - a + 1))
        return 0

    if "--bright" in argv:
        path = argv[argv.index("--bright") + 1]
        w, h, px = load(path)
        for y0 in range(0, h, 8):
            lit = 0
            for y in range(y0, min(y0 + 8, h)):
                row = y * w * 3
                for x in range(w):
                    o = row + x * 3
                    if px[o] + px[o + 1] + px[o + 2] > 250:
                        lit += 1
            if lit:
                print("  y=%3d..%3d  brillantes=%5d  (%.2f%% de la franja)" % (
                    y0, min(y0 + 7, h - 1), lit, 100.0 * lit / (8 * w)))
        return 0

    if "--colors" in argv:
        path = argv[argv.index("--colors") + 1]
        w, h, px = load(path)
        hist = {}
        for k in range(0, len(px), 3):
            key = px[k : k + 3]
            hist[key] = hist.get(key, 0) + 1
        total = w * h
        top = sorted(hist.items(), key=lambda kv: -kv[1])[:8]
        print("%s  %dx%d  colores distintos=%d" % (os.path.basename(path), w, h, len(hist)))
        for col, n in top:
            print("  #%02X%02X%02X  %6.2f%%" % (col[0], col[1], col[2], 100.0 * n / total))
        return 0

    if "--diff" in argv:
        i = argv.index("--diff")
        a, b = argv[i + 1], argv[i + 2]
        w1, h1, p1 = load(a)
        w2, h2, p2 = load(b)
        if (w1, h1) != (w2, h2):
            print("tamanos distintos: %dx%d vs %dx%d" % (w1, h1, w2, h2))
            return 1
        diff = sum(1 for k in range(0, len(p1), 3) if p1[k : k + 3] != p2[k : k + 3])
        total = w1 * h1
        cols = []
        for x in range(w1):
            changed = 0
            for y in range(h1):
                o = (y * w1 + x) * 3
                if p1[o : o + 3] != p2[o : o + 3]:
                    changed += 1
            if changed:
                cols.append(x)
        span = "%d..%d" % (cols[0], cols[-1]) if cols else "ninguna"
        print(
            "%s -> %s : %.2f%% de pixeles distintos (%d/%d), columnas con cambio=%s"
            % (os.path.basename(a), os.path.basename(b), 100.0 * diff / total, diff, total, span)
        )
        return 0

    if "--dir" in argv:
        root = argv[argv.index("--dir") + 1]
        for name in sorted(f for f in os.listdir(root) if f.endswith((".ppm", ".png"))):
            w, h, px = load(os.path.join(root, name))
            print(summarize(name, w, h, row_profile(w, h, px)))
        return 0

    if "--export" in argv:
        i = argv.index("--export")
        src, dst = argv[i + 1], argv[i + 2]
        w, h, px = read_ppm(src)
        write_png(dst, w, h, px)
        prof = row_profile(w, h, px)
        print(summarize(os.path.basename(dst), w, h, prof))
        return 0

    if "--top" in argv:
        name = argv[argv.index("--top") + 1]
        path = os.path.join(BASE, name)
        name = os.path.basename(path)
        w, h, px = load(path)
        prof = row_profile(w, h, px)
        print(summarize(name, w, h, prof))
        for y, p in enumerate(prof[: h // 4]):
            if p >= 0.5:
                print("  y=%3d  %5.1f%%" % (y, p))
        return 0

    for name in sorted(f for f in os.listdir(BASE) if f.endswith(".ppm")):
        w, h, px = read_ppm(os.path.join(BASE, name))
        print(summarize(name, w, h, row_profile(w, h, px)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
