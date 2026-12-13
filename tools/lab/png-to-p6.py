#!/usr/bin/env python3
"""PNG -> PPM P6: lo que `screendump` de QMP NO hace bien.

`qemu-lab-qmp.py screendump salida.ppm` escribe **PNG** aunque el destino se
llame `.ppm` (medido: la cabecera del archivo es ``\\x89PNG``). El medidor de
taskbar (`tools/lab/taskbar-activity.py:27-28`) solo entiende P6 binario y
rechaza cualquier otra cosa con "solo P6 (binario) es soportado"; el rechazo se
veía como `TASKBAR_CHIPS=0` y parecía "no hay chips en el dock" (fallo real del
cierre p9, 2026-12-12).

Este conversor no depende de Pillow a propósito: el CI no la tiene y un paso de
evidencia que se saltea por una dependencia ausente no verifica nada.

Soporta lo que produce QEMU: color types 2 (RGB), 6 (RGBA), 0 (gris),
4 (gris+alfa) y 3 (paleta), a 8 bits. El alfa se compone sobre negro, que es el
fondo del escritorio y no altera los conteos de chips.

Uso:
    python3 tools/lab/png-to-p6.py entrada.png salida.ppm
    python3 tools/lab/png-to-p6.py --check          # autotest con imagen sintética
"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _iter_chunks(data: bytes):
    pos = len(PNG_MAGIC)
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tipo = data[pos + 4 : pos + 8]
        cuerpo = data[pos + 8 : pos + 8 + length]
        yield tipo, cuerpo
        pos += 12 + length
        if tipo == b"IEND":
            break


def decode_png(path: Path) -> tuple[int, int, list[bytes]]:
    """Devuelve (ancho, alto, filas RGB de 3 bytes por pixel)."""
    data = path.read_bytes()
    if not data.startswith(PNG_MAGIC):
        raise ValueError(f"{path.name}: no es PNG (cabecera {data[:4]!r})")

    ancho = alto = 0
    bit_depth = color_type = interlace = -1
    idat = b""
    paleta: list[tuple[int, int, int]] = []
    trns: bytes | None = None

    for tipo, cuerpo in _iter_chunks(data):
        if tipo == b"IHDR":
            ancho, alto, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", cuerpo
            )
        elif tipo == b"PLTE":
            paleta = [tuple(cuerpo[i : i + 3]) for i in range(0, len(cuerpo), 3)]
        elif tipo == b"tRNS":
            trns = cuerpo
        elif tipo == b"IDAT":
            idat += cuerpo

    if bit_depth != 8:
        raise ValueError(f"{path.name}: {bit_depth} bits por canal no soportado")
    if interlace != 0:
        raise ValueError(f"{path.name}: PNG entrelazado no soportado")

    canales = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if canales is None:
        raise ValueError(f"{path.name}: color type {color_type} no soportado")

    crudo = zlib.decompress(idat)
    stride = ancho * canales
    previa = bytearray(stride)
    filas: list[bytes] = []
    off = 0

    for _ in range(alto):
        filtro = crudo[off]
        off += 1
        linea = bytearray(crudo[off : off + stride])
        off += stride
        if filtro == 1:  # Sub
            for i in range(canales, stride):
                linea[i] = (linea[i] + linea[i - canales]) & 0xFF
        elif filtro == 2:  # Up
            for i in range(stride):
                linea[i] = (linea[i] + previa[i]) & 0xFF
        elif filtro == 3:  # Average
            for i in range(stride):
                izq = linea[i - canales] if i >= canales else 0
                linea[i] = (linea[i] + ((izq + previa[i]) >> 1)) & 0xFF
        elif filtro == 4:  # Paeth
            for i in range(stride):
                a = linea[i - canales] if i >= canales else 0
                b = previa[i]
                c = previa[i - canales] if i >= canales else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                linea[i] = (linea[i] + pred) & 0xFF
        elif filtro != 0:
            raise ValueError(f"{path.name}: filtro {filtro} invalido")

        filas.append(_a_rgb(bytes(linea), canales, color_type, paleta, trns))
        previa = linea

    return ancho, alto, filas


def _a_rgb(
    linea: bytes,
    canales: int,
    color_type: int,
    paleta: list[tuple[int, int, int]],
    trns: bytes | None,
) -> bytes:
    """Convierte una fila al formato RGB, componiendo alfa sobre negro."""
    if color_type == 2:
        return linea
    if color_type == 6:
        salida = bytearray()
        for i in range(0, len(linea), 4):
            r, g, b, a = linea[i : i + 4]
            salida += bytes((r * a // 255, g * a // 255, b * a // 255))
        return bytes(salida)
    if color_type == 0:
        salida = bytearray()
        for v in linea:
            salida += bytes((v, v, v))
        return bytes(salida)
    if color_type == 4:
        salida = bytearray()
        for i in range(0, len(linea), 2):
            v, a = linea[i], linea[i + 1]
            g = v * a // 255
            salida += bytes((g, g, g))
        return bytes(salida)
    # paleta
    salida = bytearray()
    for idx in linea:
        if idx < len(paleta):
            r, g, b = paleta[idx]
        else:
            r = g = b = 0
        if trns is not None and idx < len(trns):
            a = trns[idx]
            r, g, b = r * a // 255, g * a // 255, b * a // 255
        salida += bytes((r, g, b))
    return bytes(salida)


def convertir(origen: Path, destino: Path) -> tuple[int, int]:
    ancho, alto, filas = decode_png(origen)
    with destino.open("wb") as fh:
        fh.write(b"P6\n%d %d\n255\n" % (ancho, alto))
        for fila in filas:
            fh.write(fila)
    return ancho, alto


def autotest() -> int:
    """Escribe un PNG sintético (con filtro 0) y exige recuperar los pixeles."""
    import tempfile

    ancho, alto = 4, 3
    pixeles = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 0] * alto)
    filas = b"".join(b"\x00" + pixeles[i * ancho * 3 : (i + 1) * ancho * 3] for i in range(alto))
    crudo = zlib.compress(filas)

    def chunk(tipo: bytes, cuerpo: bytes) -> bytes:
        return (
            struct.pack(">I", len(cuerpo))
            + tipo
            + cuerpo
            + struct.pack(">I", zlib.crc32(tipo + cuerpo) & 0xFFFFFFFF)
        )

    png = (
        PNG_MAGIC
        + chunk(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", crudo)
        + chunk(b"IEND", b"")
    )
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "t.png"
        dst = Path(tmp) / "t.ppm"
        src.write_bytes(png)
        w, h = convertir(src, dst)
        data = dst.read_bytes()
    ok = (
        (w, h) == (ancho, alto)
        and data.startswith(b"P6\n4 3\n255\n")
        and data.endswith(pixeles)
    )
    print(f"{'PASS' if ok else 'FAIL'} sintetico {w}x{h} cabecera_ok={data.startswith(b'P6')}")
    print(f"AUTOTEST_FALLOS={0 if ok else 1}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("origen", nargs="?")
    p.add_argument("destino", nargs="?")
    p.add_argument("--check", action="store_true", help="autotest con PNG sintetico")
    args = p.parse_args(argv)

    if args.check:
        return autotest()
    if not args.origen or not args.destino:
        p.error("faltan origen y destino (o usá --check)")

    origen, destino = Path(args.origen), Path(args.destino)
    if not origen.is_file():
        print(f"FALLA: no existe {origen}", file=sys.stderr)
        return 2
    try:
        ancho, alto = convertir(origen, destino)
    except (ValueError, zlib.error) as exc:
        print(f"FALLA: {exc}", file=sys.stderr)
        return 2
    print(f"PPM={destino} {ancho}x{alto} {destino.stat().st_size}B")
    return 0


if __name__ == "__main__":
    sys.exit(main())
