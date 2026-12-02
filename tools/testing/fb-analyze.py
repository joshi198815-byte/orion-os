#!/usr/bin/env python3
"""Analiza un framebuffer PPM/P6 o PNG de la VM para decidir si hay escritorio.

Motivo: el criterio anterior (bandas con color de texto) daba PASS falso con la
consola de fbcon y FAIL falso con la barra real, porque `panelBackground` es un
navy casi negro sobre un degradado navy: la barra existe pero no resalta.

Uso:
    python3 tools/testing/fb-analyze.py frame.ppm [--json]

Salida legible con:
  - geometria
  - perfil de filas (media RGB + colores distintos) en cortes fijos
  - banda superior detectada (filas contiguas cuyo color difiere del fondo)
  - banda inferior (dock)
Codigos de salida: 0 siempre (es un analizador, no un test con umbrales).
"""

import json
import struct
import sys
import zlib


def read_ppm(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"P6"):
        raise SystemExit(f"{path}: no es P6 (magic={data[:2]!r})")
    # Cabecera P6: tokens separados por espacios, con comentarios '#'.
    tokens = []
    i = 2
    while len(tokens) < 3:
        while i < len(data) and data[i : i + 1].isspace():
            i += 1
        if data[i : i + 1] == b"#":
            while i < len(data) and data[i : i + 1] != b"\n":
                i += 1
            continue
        start = i
        while i < len(data) and not data[i : i + 1].isspace():
            i += 1
        tokens.append(int(data[start:i]))
    i += 1  # un solo byte de separacion tras el maxval
    w, h, maxval = tokens
    if maxval != 255:
        raise SystemExit(f"{path}: maxval={maxval} (solo 8bpp)")
    need = w * h * 3
    pixels = data[i : i + need]
    if len(pixels) < need:
        raise SystemExit(f"{path}: truncado ({len(pixels)}/{need} bytes)")
    return w, h, pixels


def read_png(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SystemExit(f"{path}: no es PNG")
    pos = 8
    idat = b""
    w = h = bitdepth = colortype = None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bitdepth, colortype = struct.unpack(">IIBB", body[:10])
            interlace = body[12]
            if interlace:
                raise SystemExit(f"{path}: PNG entrelazado no soportado")
        elif ctype == b"IDAT":
            idat += body
        elif ctype == b"IEND":
            break
    if bitdepth != 8 or colortype not in (2, 6):
        raise SystemExit(
            f"{path}: PNG bitdepth={bitdepth} colortype={colortype} (solo RGB/RGBA 8bpp)"
        )
    channels = 3 if colortype == 2 else 4
    raw = zlib.decompress(idat)
    stride = w * channels
    out = bytearray(w * h * 3)
    prev = bytearray(stride)
    off = 0
    for y in range(h):
        ft = raw[off]
        off += 1
        line = bytearray(raw[off : off + stride])
        off += stride
        if ft == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif ft == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ft == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ft == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        elif ft != 0:
            raise SystemExit(f"{path}: filtro PNG {ft} desconocido")
        prev = line
        if channels == 3:
            out[y * w * 3 : (y + 1) * w * 3] = line
        else:
            for x in range(w):
                out[(y * w + x) * 3 : (y * w + x) * 3 + 3] = line[x * 4 : x * 4 + 3]
    return w, h, bytes(out)


def row_stats(w, pixels, y):
    """Media RGB + colores distintos de una fila (muestreada cada 4 px)."""
    base = y * w * 3
    sr = sg = sb = 0
    colors = set()
    n = 0
    for x in range(0, w, 4):
        p = base + x * 3
        r, g, b = pixels[p], pixels[p + 1], pixels[p + 2]
        sr += r
        sg += g
        sb += b
        colors.add((r >> 2, g >> 2, b >> 2))
        n += 1
    return (sr / n, sg / n, sb / n, len(colors))


def dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def analyze(w, h, pixels):
    profile = [row_stats(w, pixels, y) for y in range(h)]
    # Fondo de referencia: mediana de filas del centro (evita barra/dock).
    mid = [profile[y] for y in range(h // 3, (2 * h) // 3)]
    ref = tuple(sorted(p[i] for p in mid)[len(mid) // 2] for i in range(3))

    def band_from(start, step, limit, max_span):
        """Filas contiguas desde `start` que se apartan del fondo."""
        span = 0
        for k in range(max_span):
            y = start + k * step
            if not (0 <= y < h):
                break
            if dist(profile[y], ref) > limit:
                span = k + 1
            else:
                break
        return span

    top_span = band_from(0, 1, 6, 80)
    dock_span = band_from(h - 1, -1, 6, 120)

    # Texto real: filas con muchos colores distintos (glifos antialiasados).
    rich_rows = sum(1 for p in profile if p[3] > 40)
    not_black = sum(1 for p in profile if p[0] + p[1] + p[2] > 24) / h

    report = {
        "size": [w, h],
        "background_rgb": [round(v, 1) for v in ref],
        "top_band_px": top_span,
        "dock_band_px": dock_span,
        "rows_with_text": rich_rows,
        "non_black_ratio": round(not_black, 4),
        "samples": {
            f"y={y}": {
                "rgb": [round(v, 1) for v in profile[y][:3]],
                "colors": profile[y][3],
            }
            for y in (0, 5, 17, 33, 34, 60, h // 2, h - 70, h - 40, h - 1)
            if 0 <= y < h
        },
        "palette_rows": len({tuple(round(v) for v in p[:3]) for p in profile}),
    }
    report["checks"] = desktop_checks(report, profile, h)
    return report, profile


def verdict(report):
    failed = [name for name, ok in report["checks"].items() if not ok]
    return (not failed), failed


def summarize(report):
    ok, failed = verdict(report)
    return (
        f"{report['path']:<58} {report['size'][0]}x{report['size'][1]} "
        f"{'PASS' if ok else 'FAIL ' + ','.join(failed)}"
    )


# Criterios del escritorio, derivados de Theme.qml (no inventados):
#   panelBackground = rgba(8,16,35,0.82) sobre el degradado del escritorio
#                     -> la barra queda en la zona azul muy oscura.
#   topBarHeight = 34, dockHeight = 56 + spacingS*2 = 72 (el dock se ancla
#   abajo con 8 px de sangria, asi que su banda ocupa las ultimas 72 filas).
# El umbral de "hay contenido" es el numero de colores distintos en la fila
# muestreada cada 4 px: un rectangulo liso da 1-4, iconos/texto dan >15.
TOPBAR_HEIGHT = 34
DOCK_BAND = 72
PANEL_RGB = (8.0, 16.0, 35.0)
PANEL_TOL = 10.0
TEXT_COLORS = 12


def desktop_checks(report, profile, h):
    """Criterios PASS/FAIL del escritorio. Uno por banda visible."""
    checks = {}

    # 1. Escritorio pintado: el degradado cubre toda la pantalla.
    checks["DESKTOP_FILLED"] = report["non_black_ratio"] > 0.99

    # 2. Barra superior: la banda existe y su color es el token del panel.
    top_rows = range(0, min(TOPBAR_HEIGHT, h))
    top_panel_rows = 0
    top_content_rows = 0
    for y in top_rows:
        rgb = profile[y][:3]
        if all(abs(rgb[i] - PANEL_RGB[i]) <= PANEL_TOL for i in range(3)):
            top_panel_rows += 1
        if profile[y][3] >= TEXT_COLORS:
            top_content_rows += 1
    checks["TOPBAR_SURFACE"] = top_panel_rows >= (TOPBAR_HEIGHT * 3) // 4
    checks["TOPBAR_CONTENT"] = top_content_rows >= 2

    # 3. Dock: banda inferior con contenido (iconos), no una franja lisa.
    dock_start = max(0, h - DOCK_BAND)
    dock_content_rows = sum(1 for y in range(dock_start, h) if profile[y][3] >= TEXT_COLORS)
    checks["DOCK_CONTENT"] = dock_content_rows >= 2

    # 4. Contraste barra/escritorio: si la barra no se distingue del fondo del
    #    escritorio no es una superficie propia, es el mismo degradado.
    bar = profile[min(5, h - 1)][:3]
    desk = profile[h // 2][:3]
    checks["TOPBAR_DISTINCT"] = dist(bar, desk) >= 3

    return checks


def main(argv):
    paths = [a for a in argv[1:] if not a.startswith("-")]
    if not paths:
        raise SystemExit(__doc__)
    if "--json" in argv:
        w, h, pixels = (
            read_png(paths[0]) if paths[0].lower().endswith(".png") else read_ppm(paths[0])
        )
        report, _profile = analyze(w, h, pixels)
        report["path"] = paths[0]
        print(json.dumps(report, indent=2))
        return 0
    if len(paths) > 1:
        any_fail = False
        for path in paths:
            try:
                w, h, pixels = (
                    read_png(path) if path.lower().endswith(".png") else read_ppm(path)
                )
            except SystemExit as exc:
                print(f"{path:<58} ERROR {exc}")
                any_fail = True
                continue
            rep, _profile = analyze(w, h, pixels)
            rep["path"] = path
            ok, _failed = verdict(rep)
            any_fail = any_fail or not ok
            print(summarize(rep))
        return 1 if any_fail else 0
    path = paths[0]
    w, h, pixels = read_png(path) if path.lower().endswith(".png") else read_ppm(path)
    report, _profile = analyze(w, h, pixels)
    report["path"] = path
    print(f"archivo        : {path}")
    print(f"tamano         : {w}x{h}")
    print(f"fondo (mediana): {report['background_rgb']}")
    print(f"banda superior : {report['top_band_px']} px  (esperado ~34 = topBarHeight)")
    print(f"banda inferior : {report['dock_band_px']} px  (esperado ~64 = dock+sangria)")
    print(f"filas con texto: {report['rows_with_text']}")
    print(f"no-negro       : {report['non_black_ratio'] * 100:.2f}% de las filas")
    print(f"paleta por fila: {report['palette_rows']} medias distintas")
    print("cortes:")
    for y, s in report["samples"].items():
        print(f"  {y:>7}: rgb={s['rgb']} colores/4px={s['colors']}")
    ok, failed = verdict(report)
    print("criterios:")
    for name, passed in report["checks"].items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    print("VEREDICTO      :", "ESCRITORIO_OK" if ok else "ESCRITORIO_INCOMPLETO " + ",".join(failed))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
