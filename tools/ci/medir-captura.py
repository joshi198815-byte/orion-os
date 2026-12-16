#!/usr/bin/env python3
"""Mide si una captura QMP es el ESCRITORIO, no la consola ni el menu de arranque.

QMP `screendump` escribe PNG aunque el destino se llame .ppm (medido 2026-12-12),
asi que NO se asume extension: se mira la cabecera.

Contrato de salida (siempre se imprime, se lee):
  FORMATO=PNG|P6|OTRO
  DIM=<w>x<h>
  COLORES=<unicos cuantizados a 5 bits por canal, sobre muestra>
  MOTIVO=<...>            (solo cuando NO hay escritorio)
  VEREDICTO=IMAGEN_CON_CONTENIDO|UNIFORME_O_NEGRA
exit 0 solo si VEREDICTO=IMAGEN_CON_CONTENIDO

Por que la resolucion tambien se exige: la primera captura del live es el menu
de arranque de syslinux (640x480, con degradado = 248 colores). Con el criterio
viejo ("mas de 12 colores") esa pantalla de texto pasaba como escritorio. El
escritorio corre a 1280x800.
"""
import os
import struct
import sys
import zlib

ANCHO_MIN = int(os.environ.get("ORION_ANCHO_MIN", "1024"))
ALTO_MIN = int(os.environ.get("ORION_ALTO_MIN", "700"))
COLORES_MIN = int(os.environ.get("ORION_COLORES_MIN", "24"))
COBERTURA_MIN = float(os.environ.get("ORION_COBERTURA_MIN", "20"))


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def leer_png(d):
    off, idat = 8, []
    w = h = bd = ct = None
    while off + 8 <= len(d):
        largo = struct.unpack(">I", d[off:off + 4])[0]
        tipo = d[off + 4:off + 8]
        cuerpo = d[off + 8:off + 8 + largo]
        off += 12 + largo
        if tipo == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", cuerpo[:10])
        elif tipo == b"IDAT":
            idat.append(cuerpo)
        elif tipo == b"IEND":
            break
    if w is None or bd != 8 or ct not in (0, 2, 4, 6):
        return None
    canales = {0: 1, 2: 3, 4: 2, 6: 4}[ct]
    fila = w * canales
    crudo = zlib.decompress(b"".join(idat))
    prev = bytearray(fila)
    px = bytearray()
    p = 0
    for _ in range(h):
        f = crudo[p]
        p += 1
        act = bytearray(crudo[p:p + fila])
        p += fila
        if f == 1:
            for i in range(canales, fila):
                act[i] = (act[i] + act[i - canales]) & 0xFF
        elif f == 2:
            for i in range(fila):
                act[i] = (act[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(fila):
                izq = act[i - canales] if i >= canales else 0
                act[i] = (act[i] + ((izq + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(fila):
                izq = act[i - canales] if i >= canales else 0
                arr = prev[i - canales] if i >= canales else 0
                act[i] = (act[i] + paeth(izq, prev[i], arr)) & 0xFF
        px += act
        prev = act
    return w, h, canales, px


def pixeles(d):
    """(w, h, canales, bytes_por_pixel) de una captura PNG o P6; None si no."""
    if d[:8] == b"\x89PNG\r\n\x1a\n":
        return leer_png(d)
    if d[:2] == b"P6":
        cab, sep, resto = d.partition(b"\n255\n")
        if not sep:
            return None
        try:
            w, h = [int(x) for x in cab.split()[1:3]]
        except Exception:
            return None
        return w, h, 3, resto
    return None


def diferencia_fraccion(base, otra, umbral=16):
    """Fraccion de pixeles que cambiaron entre dos capturas del mismo tamano.

    La usa el verificador para saber si un click en el boton Configuracion
    abrio el popup: el escritorio quieto no cambia. None si no son comparables.
    """
    a, b = pixeles(base), pixeles(otra)
    if not a or not b:
        return None
    wa, ha, ca, pa = a
    wb, hb, cb, pb = b
    if (wa, ha) != (wb, hb):
        return None
    total = wa * ha
    paso = max(1, total // 200000)
    cambiados = 0
    muestras = 0
    for i in range(0, total, paso):
        oa, ob = i * ca, i * cb
        if (abs(pa[oa] - pb[ob]) > umbral
                or abs(pa[oa + 1] - pb[ob + 1]) > umbral
                or abs(pa[oa + 2] - pb[ob + 2]) > umbral):
            cambiados += 1
        muestras += 1
    return cambiados / max(1, muestras)


def medir(d):
    if d[:8] == b"\x89PNG\r\n\x1a\n":
        print("FORMATO=PNG")
        r = leer_png(d)
        if not r:
            print("MOTIVO=png_no_soportado")
            print("VEREDICTO=UNIFORME_O_NEGRA")
            return 2
        w, h, canales, px = r
    elif d[:2] == b"P6":
        print("FORMATO=P6")
        cab, _, resto = d.partition(b"\n255\n")
        try:
            w, h = [int(x) for x in cab.split()[1:3]]
        except Exception:
            print("MOTIVO=p6_ilegible")
            print("VEREDICTO=UNIFORME_O_NEGRA")
            return 2
        canales, px = 3, resto
    else:
        print("FORMATO=OTRO cabecera=%r" % d[:8])
        print("MOTIVO=formato_desconocido")
        print("VEREDICTO=UNIFORME_O_NEGRA")
        return 2

    print("DIM=%dx%d" % (w, h))
    total = w * h
    paso = max(1, total // 200000)
    cols = set()
    for i in range(0, total, paso):
        o = i * canales
        cols.add((px[o] >> 3, px[o + 1] >> 3, px[o + 2] >> 3))
    print("COLORES=%d" % len(cols))

    # Cobertura: fraccion de pixeles que NO son casi negros. Sin este criterio
    # el medidor aprobo el SPLASH de Plasma (logo centrado sobre negro): tiene
    # 220 colores pero solo 0.7% de pixeles encendidos (medido, run 49396205294).
    # Los wallpapers de ORION tienen 74-91%; el umbral de 20% los distingue.
    claros = 0
    for i in range(0, total, paso):
        o = i * canales
        if px[o] >= 24 or px[o + 1] >= 24 or px[o + 2] >= 24:
            claros += 1
    cobertura = 100.0 * claros / max(1, len(range(0, total, paso)))
    print("COBERTURA=%.2f%%" % cobertura)

    # 1) resolucion de escritorio, no de consola/menu de arranque
    if w < ANCHO_MIN or h < ALTO_MIN:
        print("MOTIVO=resolucion_baja (min %dx%d)" % (ANCHO_MIN, ALTO_MIN))
        print("VEREDICTO=UNIFORME_O_NEGRA")
        return 1
    # 2) contenido real dibujado
    if len(cols) <= COLORES_MIN:
        print("MOTIVO=pocos_colores (%d <= %d)" % (len(cols), COLORES_MIN))
        print("VEREDICTO=UNIFORME_O_NEGRA")
        return 1
    # 3) que cubra la pantalla: un logo centrado no es un escritorio
    if cobertura < COBERTURA_MIN:
        print("MOTIVO=sin_cobertura (%.2f%% < %.1f%%): splash o pantalla vacia"
              % (cobertura, COBERTURA_MIN))
        print("VEREDICTO=UNIFORME_O_NEGRA")
        return 1
    print("VEREDICTO=IMAGEN_CON_CONTENIDO")
    return 0


if __name__ == "__main__":
    sys.exit(medir(open(sys.argv[1], "rb").read()))
