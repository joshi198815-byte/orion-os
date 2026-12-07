#!/usr/bin/env python3
"""Recorta y escala un PPM (P6) y lo guarda como PNG.

Uso: ppm-crop.py in.ppm out.png x y w h [escala]
"""
import re
import struct
import sys
import zlib


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def read_p6(path):
    d = open(path, "rb").read()
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", d)
    if not m:
        raise SystemExit("no es P6: %s" % path)
    w, h = int(m.group(1)), int(m.group(2))
    return w, h, d[m.end():]


def main(argv):
    src, dst = argv[1], argv[2]
    x, y, w, h = (int(v) for v in argv[3:7])
    scale = int(argv[7]) if len(argv) > 7 else 1
    W, H, px = read_p6(src)
    out_w, out_h = w * scale, h * scale
    rows = []
    for oy in range(out_h):
        sy = y + oy // scale
        row = bytearray(b"\x00")
        base = (sy * W) * 3
        for ox in range(out_w):
            sx = x + ox // scale
            o = base + sx * 3
            row += px[o:o + 3]
        rows.append(bytes(row))
    raw = b"".join(rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    open(dst, "wb").write(png)
    print("CROP=%s SRC=%dx%d REGION=%d+%d %dx%d SCALE=%dx OUT=%dx%d"
          % (dst, W, H, x, y, w, h, scale, out_w, out_h))


if __name__ == "__main__":
    main(sys.argv)
