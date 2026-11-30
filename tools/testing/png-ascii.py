#!/usr/bin/env python3
"""Decodifica un PNG RGB/RGBA de 8 bits y lo imprime como ASCII coloreable.

Sólo usa stdlib (zlib) para que funcione en imágenes de laboratorio sin Pillow.

Uso:
    python3 tools/testing/png-ascii.py imagen.png [ancho=120]
"""

from __future__ import annotations

import struct
import sys
import zlib

RAMP = " .:-=+*#%@"


def read_png(path: str):
    raw = open(path, "rb").read()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "no es PNG"
    pos = 8
    idat = bytearray()
    width = height = depth = ctype = None
    while pos < len(raw):
        (length,) = struct.unpack(">I", raw[pos : pos + 4])
        ctype_name = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype_name == b"IHDR":
            width, height, depth, ctype = struct.unpack(">IIBB", data[:10])
        elif ctype_name == b"IDAT":
            idat += data
        elif ctype_name == b"IEND":
            break
    assert depth == 8, f"bit depth no soportado: {depth}"
    assert ctype in (2, 6), f"color type no soportado: {ctype}"
    channels = 3 if ctype == 2 else 4
    stride = width * channels
    buf = zlib.decompress(bytes(idat))
    out = bytearray(height * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(height):
        f = buf[p]
        p += 1
        line = bytearray(buf[p : p + stride])
        p += stride
        if f == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride : (y + 1) * stride] = line
        prev = line
    return width, height, channels, out


def main() -> int:
    path = sys.argv[1]
    cols = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    width, height, channels, data = read_png(path)
    stride = width * channels
    rows = max(1, round(cols * height / width / 2.1))
    ys = [int(y * height / rows) for y in range(rows)]
    xs = [int(x * width / cols) for x in range(cols)]
    print(f"# {path} {width}x{height} ch={channels} -> {cols}x{rows}")
    for y in ys:
        line = []
        for x in xs:
            i = y * stride + x * channels
            r, g, b = data[i], data[i + 1], data[i + 2]
            lum = (299 * r + 587 * g + 114 * b) // 1000
            line.append(RAMP[lum * (len(RAMP) - 1) // 255])
        print("".join(line))
    # paleta dominante
    counts: dict[tuple[int, int, int], int] = {}
    step = 7
    for y in range(0, height, step):
        for x in range(0, width, step):
            i = y * stride + x * channels
            key = (data[i] >> 3 << 3, data[i + 1] >> 3 << 3, data[i + 2] >> 3 << 3)
            counts[key] = counts.get(key, 0) + 1
    total = sum(counts.values())
    print("# paleta dominante:")
    for color, n in sorted(counts.items(), key=lambda kv: -kv[1])[:8]:
        print(f"#   rgb{color} {100 * n / total:5.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
