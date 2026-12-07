#!/usr/bin/env python3
"""ORION OS - T1: mide el Dock en un PPM y decide si esta REVELADO y con ACTIVIDAD.

Versionado en `tools/lab/` (no en `.jarvis/`, que esta ignorado): el criterio que
emite el PASS de T1 tiene que ser auditable desde un clone.

Por que no sirve la banda generica
----------------------------------
`desktop-verdict.py` mide "estructura en el 13% inferior" por luminancia contra el
ruido del gradiente: con el Dock revelado da 2.82% sobre ruido 1.72% (x1.6) y no
llega al umbral x2.5. El Dock ocupa pocos pixeles y su relleno es casi del mismo
azul que el fondo, asi que la luminancia no lo distingue.

Firmas de color medidas sobre frames reales 1280x800
---------------------------------------------------
`tools/lab/ppm-sample.py` sobre desk-p6-1.ppm / dock-ventanas.ppm (corrida
2026-12-07 18:41Z, guest con kate abierto):

  fondo del escritorio        (7, 16, 34) / (8, 18, 38)
  borde/panel del Dock        (21, 56, 91)
  glifo de icono (tile)       (89, 177, 211)

El fondo nunca supera b=40, el panel vive en b=66..132 y los glifos en g>=135. El
punto de actividad comparte color con el glifo pero es un blob de ~6x6 px en la
fila inferior del icono, asi que se separa por geometria (blobs, no pixeles
sueltos).

Uso:
  dock-activity.py <frame.ppm> [--hist]

Salida: CLAVE=valor, DOCK_REVEALED=SI|NO, DOCK_ACTIVITY=SI|NO.
Exit 0 solo si REVEALED y ACTIVITY.
"""
import sys

BG_MAX_B = 45                        # el fondo no pasa de azul 40
PANEL = lambda r, g, b: 12 <= r <= 48 and 38 <= g <= 92 and 66 <= b <= 132
GLYPH = lambda r, g, b: 55 <= r <= 140 and 135 <= g <= 225 and 170 <= b <= 250

MIN_PANEL = 300     # el contorno redondeado del panel son miles de px
MIN_GLYPHS = 40     # glifos de los iconos del Dock
MIN_BLOBS = 1       # un punto de actividad por icono con ventana
MIN_BLOB_PX = 8     # un punto son ~6x6 px; menos que eso es un glifo que roza la banda


def read_ppm(path):
    """Parsea P6 validando truncado (no se cuelga ni revienta con IndexError)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] != b"P6":
        raise SystemExit("FAIL=PPM_no_P6 %r" % data[:2])
    fields, i = [], 2
    while len(fields) < 3:
        if i >= len(data):
            raise SystemExit("FAIL=PPM_truncado_en_cabecera")
        while i < len(data) and data[i : i + 1].isspace():
            i += 1
        if i >= len(data):
            raise SystemExit("FAIL=PPM_truncado_en_cabecera")
        if data[i : i + 1] == b"#":
            while i < len(data) and data[i : i + 1] != b"\n":
                i += 1
            continue
        start = i
        while i < len(data) and not data[i : i + 1].isspace():
            i += 1
        if start == i:
            raise SystemExit("FAIL=PPM_cabecera_ilegible")
        try:
            fields.append(int(data[start:i]))
        except ValueError:
            raise SystemExit("FAIL=PPM_cabecera_no_numerica %r" % data[start:i][:12])
    i += 1
    w, h, _maxval = fields
    px = data[i:]
    if w <= 0 or h <= 0 or len(px) != w * h * 3:
        raise SystemExit(
            "FAIL=PPM_payload %dx%d: esperaba %d B, hay %d B"
            % (w, h, w * h * 3, len(px))
        )
    return w, h, px


def band(h, ref_h=800, px=72):
    """Alto de la banda del Dock escalado al alto real (no fijo a 1280x800)."""
    return max(24, int(round(px * h / float(ref_h))))


def count_blobs(cols, gap=2):
    """Columnas contiguas = un punto. Devuelve (blobs, pixeles en blobs validos)."""
    if not cols:
        return 0, 0
    xs = sorted(cols)
    blobs, runs, cur = 0, [], [xs[0]]
    for a, b in zip(xs, xs[1:]):
        if b - a <= gap:
            cur.append(b)
        else:
            runs.append(cur)
            cur = [b]
    runs.append(cur)
    valid_px = 0
    for run in runs:
        npix = sum(cols[x] for x in run)
        width = run[-1] - run[0] + 1
        # Un punto es ancho chico (<= 20 px) y con masa suficiente.
        if width <= 20 and npix >= MIN_BLOB_PX:
            blobs += 1
            valid_px += npix
    return blobs, valid_px


def main():
    path = sys.argv[1]
    hist_mode = "--hist" in sys.argv
    w, h, px = read_ppm(path)
    bh = band(h)
    y0 = max(0, h - bh)
    y1 = h - max(2, bh // 9)
    dot_y0 = h - max(12, bh // 2)
    panel = glyphs = 0
    blob_cols = {}
    hist = {}
    for y in range(y0, y1):
        base = y * w * 3
        for x in range(w):
            o = base + x * 3
            r, g, b = px[o], px[o + 1], px[o + 2]
            if b <= BG_MAX_B:
                continue
            if hist_mode:
                k = (r // 32 * 32, g // 32 * 32, b // 32 * 32)
                hist[k] = hist.get(k, 0) + 1
            if GLYPH(r, g, b):
                glyphs += 1
                if y >= dot_y0:
                    blob_cols[x] = blob_cols.get(x, 0) + 1
            elif PANEL(r, g, b):
                panel += 1
    blobs, dots = count_blobs(blob_cols)
    print("FRAME=%s" % path)
    print("SIZE=%dx%d dock_band=%dy..%dy dots_band=%dy..%d"
          % (w, h, y0, y1 - 1, dot_y0, y1 - 1))
    print("DOCK_PANEL=%d DOCK_GLYPHS=%d DOCK_DOTS=%d DOTS_BLOBS=%d"
          % (panel, glyphs, dots, blobs))
    if blob_cols:
        xs = sorted(blob_cols)
        print("DOT_X=%d..%d" % (xs[0], xs[-1]))
    if hist_mode:
        print("HIST top10:")
        for k, v in sorted(hist.items(), key=lambda kv: -kv[1])[:10]:
            print("  rgb~%-16s %d" % (str(k), v))
    revealed = panel >= MIN_PANEL
    activity = revealed and glyphs >= MIN_GLYPHS and blobs >= MIN_BLOBS
    print("DOCK_REVEALED=%s" % ("SI" if revealed else "NO"))
    print("DOCK_ACTIVITY=%s" % ("SI" if activity else "NO"))
    return 0 if activity else 1


if __name__ == "__main__":
    sys.exit(main())
