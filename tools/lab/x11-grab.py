#!/usr/bin/env python3
"""Captura la raiz X11 a PPM leyendo del servidor X con el protocolo minimo.

Por que no xwd/import: en este host no hay `xwd` ni ImageMagick, y el objetivo es
medir si el QML del fondo PINTA, no instalar paquetes. Con `GetImage` de X11
alcanza y no depende de nada.

Uso: python3 tools/lab/x11-grab.py :99 /tmp/frame.ppm
"""

from __future__ import annotations

import struct
import sys


class X11:
    def __init__(self, display: str):
        self.display = display
        self.sock = None
        self.seq = 0

    def connect(self) -> None:
        import socket

        # Dos formas: ":99" (socket unix) o tcp:127.0.0.1:6099. En este host /tmp
        # es de solo lectura, asi que Xvfb no puede crear /tmp/.X11-unix y la
        # unica via es TCP (display :N -> puerto 6000+N).
        if self.display.startswith("tcp:"):
            host, port = self.display[4:].rsplit(":", 1)
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((host, int(port)))
        else:
            num = self.display.split(":")[1].split(".")[0]
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.connect(f"/tmp/.X11-unix/X{num}")
        self._setup()

    def _pad(self, data: bytes) -> bytes:
        return data + b"\x00" * ((4 - len(data) % 4) % 4)

    def _setup(self) -> None:
        # Orden little-endian (0x6c 'l'), protocolo 11.0
        req = struct.pack("<BxHHHH", 0x6C, 11, 0, 0, 0)
        self.sock.sendall(req)
        head = self._recv(8)
        if head[0] != 1:
            raise SystemExit("X11: setup rechazado")
        extra_len = struct.unpack("<H", head[6:8])[0] * 4
        self.setup = self._recv(extra_len)
        self.vendor_len = struct.unpack("<H", self.setup[16:18])[0]
        self.num_formats = self.setup[21]
        self.num_screens = self.setup[20]

    def _recv(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise SystemExit("X11: conexion cerrada")
            buf += chunk
        return buf

    def root_window(self) -> tuple[int, int, int]:
        """root window y tamano de la primera screen del setup.

        Layout del setup success (sin los 8 bytes de cabecera que ya se
        consumieron): 32 bytes fijos, luego el bloque `vendor` (vendor-length
        bytes, alineado a 4), luego `number-of-pixmap-formats` entradas de 8
        bytes, y al final las screens. Usar 40 fijo sin saltar el `vendor`
        daba un root window basura: GetImage sobre un drawable invalido no
        responde y el grabber se colgaba (medido 2026-12-13).
        """
        base = 32
        vendor_len = struct.unpack("<H", self.setup[16:18])[0]
        off = base + vendor_len + ((4 - vendor_len % 4) % 4) + 8 * self.num_formats
        root = struct.unpack("<I", self.setup[off + 0 : off + 4])[0]
        width = struct.unpack("<H", self.setup[off + 20 : off + 22])[0]
        height = struct.unpack("<H", self.setup[off + 22 : off + 24])[0]
        return root, width, height

    def get_image(self, drawable: int, width: int, height: int) -> bytes:
        # GetImage: opcode 73, formato 2 = ZPixmap, planemask 0xffffffff.
        req = struct.pack(
            "<BBHIIhhHxxxx", 73, 2, 7, drawable, 0, 0, width, height, 0xFFFF
        )
        self.sock.sendall(req)
        head = self._recv(32)
        resp = head[0]
        if resp == 0:
            # Error de X11: el codigo viene en head[1] y la longitud es 0. Sin
            # este caso el grabber esperaba pixeles que nunca llegan.
            raise SystemExit(f"X11: GetImage devolvio error codigo={head[1]}")
        if resp != 1:
            raise SystemExit(f"X11: respuesta inesperada {resp}")
        depth = head[1]
        extra = struct.unpack("<I", head[4:8])[0] * 4
        data = self._recv(extra)
        return data, depth


def to_ppm(raw: bytes, width: int, height: int, depth: int) -> bytes:
    """ZPixmap 24/32 bits little-endian -> P6 RGB."""
    bpp = 4 if depth > 24 else 3
    stride = width * bpp
    out = bytearray()
    for y in range(height):
        fila = raw[y * stride : (y + 1) * stride]
        for x in range(width):
            px = fila[x * bpp : x * bpp + bpp]
            if len(px) < 3:
                out += b"\x00\x00\x00"
            else:
                out += px[2:3] + px[1:2] + px[0:1]  # BGR -> RGB
    return b"P6\n%d %d\n255\n" % (width, height) + bytes(out)


def main() -> int:
    if len(sys.argv) < 3:
        print("uso: x11-grab.py :99 salida.ppm", file=sys.stderr)
        return 64
    x = X11(sys.argv[1])
    x.connect()
    root, w, h = x.root_window()
    raw, depth = x.get_image(root, w, h)
    ppm = to_ppm(raw, w, h, depth)
    with open(sys.argv[2], "wb") as fh:
        fh.write(ppm)
    print(f"FRAME={w}x{h} depth={depth} bytes={len(ppm)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
