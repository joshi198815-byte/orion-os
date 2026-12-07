#!/usr/bin/env python3
"""PPM (P6) -> PNG sin dependencias. Uso: ppm2png.py in.ppm out.png"""
import re
import struct
import sys
import zlib


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def main(src, dst):
    d = open(src, "rb").read()
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", d)
    if not m:
        raise SystemExit("no es P6: %s" % src)
    w, h, _mx = (int(x) for x in m.groups())
    off = m.end()
    rows = [b"\x00" + d[off + y * w * 3:off + (y + 1) * w * 3] for y in range(h)]
    raw = b"".join(rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6))
           + chunk(b"IEND", b""))
    open(dst, "wb").write(png)
    print("PNG=%s SIZE=%dx%d BYTES=%d" % (dst, w, h, len(png)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
