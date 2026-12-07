#!/usr/bin/env python3
"""ORION OS - Fase 4: veredicto de escritorio sobre un framebuffer PPM (P6).

Por que no se mide por color
----------------------------
El escritorio de ORION pinta TopBar y Dock como paneles translucidos sobre un
fondo con gradiente: no existe ninguna banda de color solido distinto del fondo,
asi que las heuristicas "cobertura de color por banda" dan falso negativo.

Lo que separa escritorio de consola es DONDE hay estructura de alto contraste:

  * Gradiente de fondo  -> diferencia entre pixeles vecinos de 1-2 niveles.
  * Texto / iconos / bordes de panel -> saltos de decenas de niveles.

Se cuenta por fila la fraccion de pixeles con un salto fuerte contra el vecino
izquierdo ("borde"). Un escritorio concentra bordes en los bordes de pantalla
(TopBar arriba, Dock abajo) y deja el centro vacio; una consola de texto tiene
bordes repartidos por todas las filas.

Uso:
  desktop-verdict.py <archivo.ppm> [--expect WxH] [--table]

Salida: claves CLAVE=valor + DESKTOP=PASS|FAIL. Exit 0 solo en PASS.
"""
import sys

EDGE = 14             # salto por canal que cuenta como borde de contenido
STEP = 2              # muestreo horizontal
EDGE_TOP = 0.09       # franja superior (TopBar = 40px sobre 800)
EDGE_BOT = 0.13       # franja inferior (Dock = 56px + margen)
MID = (0.30, 0.62)    # franja central que en un escritorio debe estar vacia
TOP_PEAK_MIN = 0.010     # 1.0% de la fila: texto real en el TopBar
TOP_PEAK_XNOISE = 4.0    # ...y al menos 4x el ruido de fondo (gradiente/dither)
DOCK_PEAK_MIN = 0.007    # 0.7%: iconos del Dock
DOCK_PEAK_XNOISE = 2.5
MID_VS_TOP = 0.5         # el centro no puede tener tanta estructura como el TopBar
MIN_EDGE_ROWS = 4        # filas con contenido exigidas en cada borde


def read_ppm(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] != b"P6":
        raise SystemExit("no es P6: %r" % data[:2])
    fields, i = [], 2
    while len(fields) < 3:
        while i < len(data) and data[i : i + 1].isspace():
            i += 1
        if data[i : i + 1] == b"#":
            while i < len(data) and data[i : i + 1] != b"\n":
                i += 1
            continue
        start = i
        while i < len(data) and not data[i : i + 1].isspace():
            i += 1
        fields.append(int(data[start:i]))
    i += 1
    w, h, _maxval = fields
    return w, h, data[i : i + w * h * 3]


def row_edges(w, px, y):
    """Fraccion de pixeles de la fila con salto fuerte contra su vecino izq."""
    base = y * w * 3
    n = 0
    hits = 0
    prev = None
    for x in range(0, w, STEP):
        o = base + x * 3
        cur = (px[o], px[o + 1], px[o + 2])
        if prev is not None:
            n += 1
            if max(abs(cur[0] - prev[0]), abs(cur[1] - prev[1]), abs(cur[2] - prev[2])) > EDGE:
                hits += 1
        prev = cur
    return 0.0 if n == 0 else hits / float(n)


def main():
    if len(sys.argv) < 2:
        raise SystemExit("uso: desktop-verdict.py <file.ppm> [--expect WxH] [--table]")
    path = sys.argv[1]
    expect = None
    if "--expect" in sys.argv:
        expect = sys.argv[sys.argv.index("--expect") + 1]

    w, h, px = read_ppm(path)
    print("PPM=%s" % path)
    print("SIZE=%dx%d" % (w, h))

    edges = [row_edges(w, px, y) for y in range(h)]

    def band(lo, hi):
        a, b = int(h * lo), min(h, int(h * hi))
        vals = sorted(edges[a:b]) or [0.0]
        return {
            "y0": a,
            "y1": b,
            "peak": vals[-1],
            "argmax": edges.index(vals[-1], a, b),
        }

    # Ruido de base: mediana global de bordes por fila (gradiente + dither).
    ordered = sorted(edges)
    noise = ordered[len(ordered) // 2] or ordered[0]

    top = band(0.0, EDGE_TOP)
    dock = band(1.0 - EDGE_BOT, 1.0)
    mid = band(MID[0], MID[1])

    print("NOISE=%.3f%%" % (100 * noise))
    print("TOPBAR=%dy..%dy peak=%.2f%%(y%d) xnoise=%.1f"
          % (top["y0"], top["y1"], 100 * top["peak"], top["argmax"],
             top["peak"] / noise if noise else 0.0))
    print("DOCK=%dy..%dy peak=%.2f%%(y%d) xnoise=%.1f"
          % (dock["y0"], dock["y1"], 100 * dock["peak"], dock["argmax"],
             dock["peak"] / noise if noise else 0.0))
    print("MID=%dy..%dy peak=%.2f%% vs TOP=%.0f%%"
          % (mid["y0"], mid["y1"], 100 * mid["peak"],
             100.0 * mid["peak"] / top["peak"] if top["peak"] else 0.0))

    if "--table" in sys.argv:
        print("ROW y bordes%")
        for y in range(0, h, 8):
            print("ROW %4d %6.2f%%" % (y, 100 * edges[y]))

    fails = []
    if top["peak"] < TOP_PEAK_MIN or top["peak"] < TOP_PEAK_XNOISE * noise:
        fails.append("TOPBAR_AUSENTE(peak=%.2f%% ruido=%.2f%%: sin texto/estructura en el %.0f%% superior)"
                     % (100 * top["peak"], 100 * noise, 100 * EDGE_TOP))
    if dock["peak"] < DOCK_PEAK_MIN or dock["peak"] < DOCK_PEAK_XNOISE * noise:
        fails.append("DOCK_AUSENTE(peak=%.2f%% ruido=%.2f%%: sin iconos en el %.0f%% inferior)"
                     % (100 * dock["peak"], 100 * noise, 100 * EDGE_BOT))
    if top["peak"] and mid["peak"] > MID_VS_TOP * top["peak"]:
        fails.append("CENTRO_OCUPADO(centro=%.2f%% > %.0f%% del TopBar=%.2f%%: patron de consola)"
                     % (100 * mid["peak"], 100 * MID_VS_TOP, 100 * top["peak"]))
    if expect:
        ew, eh = (int(v) for v in expect.lower().split("x"))
        if (w, h) != (ew, eh):
            fails.append("SIZE_MISMATCH(%dx%d!=%s)" % (w, h, expect))
        else:
            print("SIZE_OK=%s" % expect)

    for f in fails:
        print("FAIL=%s" % f)
    print("DESKTOP=%s" % ("FAIL" if fails else "PASS"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
