#!/usr/bin/env python3
"""PPM (P6) -> PNG sin dependencias. Uso: ppm2png.py <in.ppm> <out.png>"""
import sys, zlib, struct

def read_ppm(path):
    with open(path, 'rb') as f:
        data = f.read()
    assert data[:2] == b'P6', 'no es P6'
    idx = 2
    fields = []
    while len(fields) < 3:
        while data[idx:idx+1].isspace():
            idx += 1
        if data[idx:idx+1] == b'#':
            while data[idx:idx+1] not in (b'\n', b''):
                idx += 1
            continue
        start = idx
        while not data[idx:idx+1].isspace():
            idx += 1
        fields.append(int(data[start:idx]))
    idx += 1
    w, h, maxv = fields
    assert maxv == 255, f'maxval {maxv} no soportado'
    return w, h, data[idx:idx + w * h * 3]

def write_png(path, w, h, rgb):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    def chunk(tag, payload):
        c = struct.pack('>I', len(payload)) + tag + payload
        return c + struct.pack('>I', zlib.crc32(tag + payload) & 0xffffffff)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)

if __name__ == '__main__':
    w, h, rgb = read_ppm(sys.argv[1])
    write_png(sys.argv[2], w, h, rgb)
    nonblack = sum(1 for i in range(0, len(rgb), 3 * 97)
                   if rgb[i] or rgb[i + 1] or rgb[i + 2])
    sampled = len(range(0, len(rgb), 3 * 97))
    print(f'PNG_OK {sys.argv[2]} {w}x{h} muestras={sampled} no_negras={nonblack}')
