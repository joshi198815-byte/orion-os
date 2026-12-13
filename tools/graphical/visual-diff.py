#!/usr/bin/env python3
"""Diff visual medible: captura actual del shell vs las 4 referencias (T2.1).

Por que existe: T2.1 del plan maestro pide un "diff visual: captura actual vs
cada PNG de referencia; tabla de desvios (color, densidad, radios, tipografia,
sombras)". Un juicio a ojo no es evidencia reproducible. Este script reduce cada
imagen a numeros estables y comparables:

* color: colorfulness (Hasler-Süsstrunk), saturacion media, luminancia media y
  desvio de luminancia;
* densidad: fraccion de pixeles que son borde (gradiente > umbral) y contraste
  local medio;
* paleta: 8 colores dominantes por frecuencia tras cuantizar a 4 bits/canal, y
  distancia minima de cada token de `Theme.qml` a esa paleta.

Las imagenes se reducen SIEMPRE a la misma caja (320x180, aspecto preservado con
recorte centrado) antes de medir, asi que la resolucion no contamina el numero.

Uso:
    python tools/graphical/visual-diff.py                 # tabla markdown
    python tools/graphical/visual-diff.py --json          # metricas crudas
    python tools/graphical/visual-diff.py --capture RUTA  # otra captura

Requiere Pillow. Si falta, sale con 2 y lo dice (no inventa numeros).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - depende del host
    print("FALTA Pillow: instalar python3-pil para medir el diff visual", file=sys.stderr)
    raise SystemExit(2)

# La consola de Windows (cp1252) no puede con las tildes ni el griego: se fuerza
# UTF-8 cuando el stream lo permite, para no morir a mitad de la tabla.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):  # pragma: no cover - streams exoticos
        pass

REPO = Path(__file__).resolve().parents[2]
REFERENCE_DIR = REPO / "real arquitectura"
CAPTURE_DIR = REPO / "docs" / "evidence" / "desktop-mvp" / "menu-orion"
THEME = REPO / "desktop" / "shell" / "orion-shell" / "Theme.qml"

BOX = (320, 180)
TOP_COLORS = 8
EDGE_STEP = 24  # diferencia maxima por canal para considerar un pixel "borde"

# Mapa explicito referencia -> nombre estable. Sin adivinar por substring.
SOURCES = {
    "Escritorio futurista ORION OS espacial.png": "espacial",
    "Escritorio futurista sobre un planeta al amanecer.png": "amanecer",
    "Identidad cósmica de ORION OS.png": "identidad",
    "Interfaz futurista de ORION OS en el espacio.png": "interfaz",
}

# Tokens de Theme.qml que la tabla contrasta. Si el token cambia de nombre, el
# script lo reporta ausente en vez de comparar contra un valor viejo.
THEME_TOKENS = (
    "midnight", "deepSpace", "electricBlue", "iceCyan", "orionViolet", "text",
)


def normalized(path: Path) -> Image.Image:
    """RGB reducido a BOX con recorte centrado (mismo encuadre para todas)."""
    with Image.open(path) as img:
        rgb = img.convert("RGB")
    src_w, src_h = rgb.size
    target = BOX[0] / BOX[1]
    if src_w / src_h > target:
        crop_w = round(src_h * target)
        left = (src_w - crop_w) // 2
        rgb = rgb.crop((left, 0, left + crop_w, src_h))
    elif src_w / src_h < target:
        crop_h = round(src_w / target)
        top = (src_h - crop_h) // 2
        rgb = rgb.crop((0, top, src_w, top + crop_h))
    return rgb.resize(BOX, Image.LANCZOS)


def colorfulness(img: Image.Image) -> float:
    """Hasler-Süsstrunk (2003): media euclidiana de rg/yb y su desvio."""
    px = list(img.getdata())
    n = len(px)
    rg = [p[0] - p[1] for p in px]
    yb = [(p[0] + p[1]) / 2 - p[2] for p in px]
    mr = sum(rg) / n
    my = sum(yb) / n
    srg = (sum((v - mr) ** 2 for v in rg) / n) ** 0.5
    syb = (sum((v - my) ** 2 for v in yb) / n) ** 0.5
    return (srg ** 2 + syb ** 2) ** 0.5 + 0.3 * (mr ** 2 + my ** 2) ** 0.5


def saturation_mean(img: Image.Image) -> float:
    hsv = img.convert("HSV")
    px = list(hsv.getdata())
    return sum(p[1] for p in px) / len(px) / 255.0


def luminance(img: Image.Image) -> tuple[float, float]:
    gray = img.convert("L")
    px = list(gray.getdata())
    n = len(px)
    mean = sum(px) / n
    var = sum((v - mean) ** 2 for v in px) / n
    return mean / 255.0, (var ** 0.5) / 255.0


def edge_density(img: Image.Image) -> float:
    """Fraccion de pixeles con gradiente alto en el canal de luminancia."""
    gray = img.convert("L")
    w, h = gray.size
    px = list(gray.getdata())
    bordes = 0
    for y in range(1, h - 1):
        fila = y * w
        for x in range(1, w - 1):
            centro = px[fila + x]
            if (
                abs(centro - px[fila + x + 1]) > EDGE_STEP
                or abs(centro - px[fila + x - 1]) > EDGE_STEP
                or abs(centro - px[fila + w + x]) > EDGE_STEP
                or abs(centro - px[fila - w + x]) > EDGE_STEP
            ):
                bordes += 1
    return bordes / ((w - 2) * (h - 2))


def top_colors(img: Image.Image, count: int = TOP_COLORS) -> list[dict]:
    """Colores dominantes: cuantiza a 4 bits/canal y ordena por frecuencia."""
    px = list(img.getdata())
    bins: dict[tuple[int, int, int], int] = {}
    for r, g, b in px:
        key = (r >> 4, g >> 4, b >> 4)
        bins[key] = bins.get(key, 0) + 1
    total = len(px)
    ordenados = sorted(bins.items(), key=lambda kv: kv[1], reverse=True)[:count]
    return [
        {
            "hex": "#%02X%02X%02X" % ((k[0] << 4) | 8, (k[1] << 4) | 8, (k[2] << 4) | 8),
            "peso": round(v / total, 4),
        }
        for k, v in ordenados
    ]


def theme_tokens() -> dict[str, str]:
    """Lee los colores declarados en Theme.qml (sin adivinar valores)."""
    import re

    tokens: dict[str, str] = {}
    if not THEME.is_file():
        return tokens
    texto = THEME.read_text(encoding="utf-8")
    for nombre in THEME_TOKENS:
        m = re.search(
            r"readonly\s+property\s+color\s+" + nombre + r"\s*:\s*\"(#[0-9A-Fa-f]{6})\"",
            texto,
        )
        if m:
            tokens[nombre] = m.group(1)
    return tokens


def hex_rgb(valor: str) -> tuple[int, int, int]:
    valor = valor.lstrip("#")
    return (int(valor[0:2], 16), int(valor[2:4], 16), int(valor[4:6], 16))


def palette_distance(tokens: dict[str, str], colores: list[dict]) -> dict[str, float]:
    """Distancia euclidiana minima de cada token al color dominante mas cercano."""
    if not colores:
        return {}
    paleta = [hex_rgb(c["hex"]) for c in colores]
    out: dict[str, float] = {}
    for nombre, valor in tokens.items():
        r, g, b = hex_rgb(valor)
        out[nombre] = round(
            min(((r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2) ** 0.5 for pr, pg, pb in paleta),
            1,
        )
    return out


def metrics(path: Path) -> dict:
    img = normalized(path)
    lum, lum_std = luminance(img)
    bordes = edge_density(img)
    return {
        "archivo": path.name,
        "colorfulness": round(colorfulness(img), 1),
        "saturacion": round(saturation_mean(img), 4),
        "luminancia": round(lum, 4),
        "luminancia_std": round(lum_std, 4),
        "bordes": round(bordes, 4),
        "bordes_exacto": round(bordes, 6),
        "colores": top_colors(img),
    }


def capture_path() -> Path | None:
    """Captura compuesta de la corrida mas reciente, si existe.

    El shell se captura por superficie: `*-orion-desktop.png` es el fondo solo
    (plano, sin UI) y comparar eso contra una referencia daria un desvio de
    densidad falso. La composicion real del escritorio es `*-orion-overlay.png`
    (todas las superficies en una imagen) y `*-pantalla.png` es el framebuffer
    del guest. Se prefiere ese orden.
    """
    if not CAPTURE_DIR.is_dir():
        return None
    for sufijo in ("-orion-overlay.png", "-pantalla.png"):
        candidatas = sorted(CAPTURE_DIR.glob(f"1920x1080-*{sufijo}"))
        if candidatas:
            return candidatas[0]
    candidatas = sorted(CAPTURE_DIR.glob("1920x1080-*.png"))
    return candidatas[0] if candidatas else None


# T2.1 fija el piso de densidad del escritorio real: la composicion del menu
# abierto medida el 2026-12-11 dio bordes=0.0581. Una captura con menos detalle
# que eso es un fondo plano, no un escritorio con UI encima.
EDGE_TARGET = 0.0581

# Resoluciones que T1.4 exige cubrir (escalado de la UI).
RESOLUTIONS = ("1920x1080", "1024x768")


def resolution_captures(res: str) -> Path | None:
    """Captura compuesta de una resolucion: overlay > pantalla > primera."""
    if not CAPTURE_DIR.is_dir():
        return None
    for sufijo in ("-orion-overlay.png", "-pantalla.png"):
        candidatas = sorted(CAPTURE_DIR.glob(f"{res}-*{sufijo}"))
        if candidatas:
            return candidatas[0]
    candidatas = sorted(CAPTURE_DIR.glob(f"{res}-*.png"))
    return candidatas[0] if candidatas else None


def resolution_report() -> tuple[list[dict], list[str]]:
    """Mide cada resolucion exigida y dice cual no alcanza EDGE_TARGET.

    Devuelve (filas, fallas). Una resolucion sin captura va a fallas: no se
    inventa un numero para una imagen que no existe.
    """
    filas: list[dict] = []
    fallas: list[str] = []
    for res in RESOLUTIONS:
        cap = resolution_captures(res)
        if cap is None:
            fallas.append(f"{res}: sin captura en {CAPTURE_DIR.relative_to(REPO)}")
            continue
        m = metrics(cap)
        ok = m["bordes_exacto"] > EDGE_TARGET
        filas.append({"resolucion": res, "archivo": m["archivo"], **m, "ok": ok})
        if not ok:
            fallas.append(
                f"{res}: bordes {m['bordes_exacto']} <= {EDGE_TARGET} ({m['archivo']})"
            )
    return filas, fallas


# Acentos de marca: tokens que deben EXISTIR en pantalla aunque ocupen poco area.
ACCENT_TOKENS = ("electricBlue", "orionViolet", "iceCyan")
# Distancia (euclidiana RGB) por debajo de la cual un pixel "es" ese acento.
ACCENT_TOL = 26.0
# Fraccion minima de pixeles para considerar el acento presente. 0.0004 de
# 320x180 son ~23 px: mas que un antialias suelto, menos que un borde de 2 px de
# ancho completo (que da ~0.003).
ACCENT_MIN_FRACTION = 0.0004


def accent_presence(path: Path, tokens: dict[str, str]) -> dict[str, dict]:
    """Presencia de cada token contando PIXELES, no area dominante.

    Por qué existe: `top_colors()` ordena por frecuencia, así que un acento de
    pocos pixeles **nunca** entra en el top-8 y su distancia a la paleta queda
    siempre alta. Eso hacía inalcanzable el criterio de T2.1 ("acento < 100")
    aunque el acento estuviera en pantalla: el instrumento respondía otra
    pregunta. Acá se mide "¿el color existe?", con distancia minima al pixel más
    cercano y fracción de pixeles dentro de la tolerancia.
    """
    # A RESOLUCION COMPLETA, no sobre `normalized()`: la normalizacion reduce a
    # 320x180, y una linea de acento de 3 px sobre 1280x800 queda en 0.75 px y se
    # mezcla con el fondo (medido 2026-12-13: distancia minima 96.6 con 0 pixeles
    # mientras el gradiente estaba visible en la barra). Para "¿existe este
    # color?" hay que mirar los pixeles reales.
    with Image.open(path) as raw:
        img = raw.convert("RGB")
    px = list(img.getdata())
    total = len(px)
    salida: dict[str, dict] = {}
    for nombre, valor in tokens.items():
        r, g, b = hex_rgb(valor)
        mejor = 1e9
        cerca = 0
        for pr, pg, pb in px:
            d = ((r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2) ** 0.5
            if d < mejor:
                mejor = d
            if d <= ACCENT_TOL:
                cerca += 1
        salida[nombre] = {
            "distancia_min": round(mejor, 1),
            "pixeles": cerca,
            "fraccion": round(cerca / total, 6) if total else 0.0,
            "presente": bool(total and cerca / total >= ACCENT_MIN_FRACTION),
        }
    return salida


def accent_report(path: Path) -> tuple[dict[str, dict], list[str]]:
    """Mide los acentos de marca en una imagen y devuelve (datos, fallas)."""
    tokens = theme_tokens()
    faltantes = [t for t in ACCENT_TOKENS if t not in tokens]
    if faltantes:
        return {}, [f"Theme.qml no declara: {', '.join(faltantes)}"]
    datos = accent_presence(path, {t: tokens[t] for t in ACCENT_TOKENS})
    fallas = [
        f"{nombre}: ausente (dist {d['distancia_min']}, "
        f"fraccion {d['fraccion']:.5f} < {ACCENT_MIN_FRACTION})"
        for nombre, d in datos.items()
        if not d["presente"]
    ]
    return datos, fallas


def desvios(ref: dict, act: dict) -> list[str]:
    """Reglas de desvio declaradas con umbral; no hay opinion sin numero."""
    out: list[str] = []
    if ref["colorfulness"] and act["colorfulness"]:
        ratio = act["colorfulness"] / ref["colorfulness"]
        if ratio < 0.6 or ratio > 1.6:
            out.append(f"color: colorfulness x{ratio:.2f} (ref {ref['colorfulness']})")
    if ref["bordes"] > 0:
        ratio = act["bordes"] / ref["bordes"]
        if ratio > 2.0 or ratio < 0.5:
            out.append(f"densidad: bordes x{ratio:.2f} (ref {ref['bordes']})")
    delta = act["luminancia"] - ref["luminancia"]
    if abs(delta) > 0.20:
        out.append(f"luminancia: delta {delta:+.2f} (ref {ref['luminancia']:.2f})")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="metricas crudas en JSON")
    parser.add_argument("--capture", help="ruta a la captura actual (PNG)")
    parser.add_argument(
        "--resolutions",
        action="store_true",
        help="mide 1920x1080 y 1024x768 contra EDGE_TARGET (T2.1/T1.4)",
    )
    parser.add_argument(
        "--accents",
        action="store_true",
        help="mide la PRESENCIA de los acentos de marca (pixeles, no area)",
    )
    args = parser.parse_args()

    if args.accents:
        cap = Path(args.capture) if args.capture else capture_path()
        if cap is None or not cap.is_file():
            print("sin captura: pasar --capture RUTA", file=sys.stderr)
            return 2
        datos, fallas = accent_report(cap)
        print(f"CAPTURA={cap.name}")
        print(f"ACCENT_TOL={ACCENT_TOL} ACCENT_MIN_FRACTION={ACCENT_MIN_FRACTION}")
        print("| Token | distancia_min | pixeles | fraccion | presente |")
        print("|---|---|---|---|---|")
        for nombre, d in datos.items():
            print(
                f"| {nombre} | {d['distancia_min']} | {d['pixeles']} | "
                f"{d['fraccion']:.5f} | {'SI' if d['presente'] else 'NO'} |"
            )
        if fallas:
            for f in fallas:
                print(f"FALLA {f}")
            return 1
        print("RESULTADO=OK")
        return 0

    if args.resolutions:
        filas, fallas = resolution_report()
        print("| Resolución | Captura | bordes | luminancia | std | T2.1 |")
        print("|---|---|---|---|---|---|")
        for f in filas:
            estado = "OK" if f["ok"] else "FALLA"
            print(
                f"| {f['resolucion']} | {f['archivo']} | {f['bordes']} | "
                f"{f['luminancia']} | {f['luminancia_std']} | {estado} |"
            )
        if len(filas) == 2:
            a, b = filas
            ratio = (b["bordes"] / a["bordes"]) if a["bordes"] else 0.0
            print()
            print(
                f"ESCALADO bordes 1024x768/1920x1080 = {ratio:.3f} "
                f"(esperado > 1.0: menos pixeles, misma UI → más densidad relativa)"
            )
        print()
        print(f"EDGE_TARGET={EDGE_TARGET}")
        if fallas:
            for f in fallas:
                print(f"FALLA {f}")
            return 1
        print("RESULTADO=OK")
        return 0

    refs = {
        nombre: REFERENCE_DIR / archivo
        for archivo, nombre in SOURCES.items()
        if (REFERENCE_DIR / archivo).is_file()
    }
    if not refs:
        print("sin referencias en 'real arquitectura/' (estan fuera de git)", file=sys.stderr)
        return 2

    cap = Path(args.capture) if args.capture else capture_path()
    ref_metrics = {nombre: metrics(path) for nombre, path in refs.items()}
    cap_metrics = metrics(cap) if cap and cap.is_file() else None
    tokens = theme_tokens()

    resultado = {
        "referencias": {
            nombre: {**data, "paleta_tema": palette_distance(tokens, data["colores"])}
            for nombre, data in ref_metrics.items()
        },
        "captura": (
            {**cap_metrics, "paleta_tema": palette_distance(tokens, cap_metrics["colores"])}
            if cap_metrics
            else None
        ),
        "desvios": (
            {nombre: desvios(data, cap_metrics) for nombre, data in ref_metrics.items()}
            if cap_metrics
            else {}
        ),
    }

    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return 0

    print("| Imagen | colorfulness | saturacion | luminancia | std luminancia | bordes |")
    print("|---|---|---|---|---|---|")
    for nombre, data in resultado["referencias"].items():
        print(
            f"| ref {nombre} | {data['colorfulness']} | {data['saturacion']} | "
            f"{data['luminancia']} | {data['luminancia_std']} | {data['bordes']} |"
        )
    if cap_metrics:
        print(
            f"| captura {cap_metrics['archivo']} | {cap_metrics['colorfulness']} | "
            f"{cap_metrics['saturacion']} | {cap_metrics['luminancia']} | "
            f"{cap_metrics['luminancia_std']} | {cap_metrics['bordes']} |"
        )
    print()
    if tokens:
        print("| Token | Hex | Distancia mínima a la paleta de la captura |")
        print("|---|---|---|")
        paleta = resultado["captura"]["paleta_tema"] if resultado["captura"] else {}
        for nombre, valor in tokens.items():
            print(f"| {nombre} | {valor} | {paleta.get(nombre, 'n/a')} |")
        print()
    if resultado["desvios"]:
        total = sum(len(v) for v in resultado["desvios"].values())
        print(f"DESVIOS={total}")
        for nombre, lista in resultado["desvios"].items():
            for item in lista:
                print(f"- {nombre}: {item}")
    else:
        print("CAPTURA=ausente (correr tools/testing/orion-shell-screenshots-res.sh)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
