#!/usr/bin/env python3
"""Previsualizador de ORION: arma el escritorio y lo pone al lado del objetivo.

Para que sirve
---------------
Aprobar el escritorio SIN compilar la ISO y SIN arrancar una VM. Lee los tokens
REALES del perfil (`ORION.colors`, `kdeglobals`) y compone como quedaria. Si el
token cambia en el perfil, cambia esto: no hay copia de valores.

Por que el fondo se genera y no se usa el del Brand Kit
------------------------------------------------------
Los cuatro artes del kit son MAQUETAS: traen barra, dock, launcher, logo y panel
de asistente pintados dentro del JPG (verificado a ojo, `.jarvis/preview/artes.json`).
Usar cualquiera como wallpaper muestra la UI dos veces, y recortar una "region
limpia" igual arrastra el logo central.

Por eso el fondo se DIBUJA a partir de los tokens: degradado del color de fondo
del esquema, halo con el color de acento y estrellas deterministas. Cero UI
ajena. La maqueta queda solo como objetivo, del lado izquierdo.

Uso
---
    python3 preview-aprobar.py --todo        # escritorio + launcher + login
    python3 preview-aprobar.py               # solo escritorio (comparativa)
    python3 preview-aprobar.py --login
"""

from __future__ import annotations

import argparse
import configparser
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path("/mnt/c/ORION OS")
AIROOT = REPO / "orion-profile" / "airootfs"
WALLS = AIROOT / "usr" / "share" / "wallpapers" / "orion"
ESQUEMA = AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors"
GLOBALS = AIROOT / "etc" / "skel" / ".config" / "kdeglobals"
SALIDA_DIR = REPO / ".jarvis" / "preview"

# Arte que se usa como OBJETIVO (lado izquierdo de la comparativa).
ARTE_OBJETIVO = "ORION_OS_Wallpaper_Espacial.jpg"

TOKENS_DEFECTO = {
    "fondo": (16, 20, 30),
    "acento": (61, 139, 255),
    "texto": (232, 238, 248),
    "tenue": (150, 163, 183),
    "superficie": (22, 28, 40),
}


# --- tokens y fuentes -----------------------------------------------------

def _rgb(valor: str, defecto):
    partes = [p.strip() for p in valor.split(",")]
    if len(partes) != 3:
        return defecto
    try:
        return tuple(int(p) for p in partes)
    except ValueError:
        return defecto


def leer_tokens() -> dict:
    tokens = dict(TOKENS_DEFECTO)
    if not ESQUEMA.is_file():
        return tokens
    parser = configparser.ConfigParser(strict=False)
    parser.optionxform = str
    try:
        parser.read(ESQUEMA, encoding="utf-8")
        for seccion, clave, nombre in (
            ("Colors:Window", "BackgroundNormal", "fondo"),
            ("Colors:Window", "ForegroundNormal", "texto"),
            ("Colors:Window", "DecorationFocus", "acento"),
            ("Colors:Button", "BackgroundNormal", "superficie"),
            ("Colors:Window", "ForegroundInactive", "tenue"),
        ):
            if parser.has_option(seccion, clave):
                tokens[nombre] = _rgb(parser.get(seccion, clave), tokens[nombre])
    except configparser.Error:
        pass
    return tokens


def tipografia_declarada() -> str:
    if not GLOBALS.is_file():
        return "Inter"
    for linea in GLOBALS.read_text(encoding="utf-8").splitlines():
        if linea.startswith("font="):
            return linea.split("=", 1)[1].split(",")[0]
    return "Inter"


def _fuente(tam: int, negrita: bool = False):
    base = "Inter-Bold.ttf" if negrita else "Inter-Regular.ttf"
    for carpeta in ("/usr/share/fonts/TTF", "/usr/share/fonts/inter",
                    "/usr/share/fonts/OTF", "/usr/share/fonts/truetype/inter"):
        ruta = Path(carpeta) / base
        if ruta.is_file():
            try:
                return ImageFont.truetype(str(ruta), tam)
            except OSError:
                continue
    return ImageFont.load_default()


# --- fondo generado -------------------------------------------------------

def fondo_generado(ancho: int, alto: int, tokens: dict) -> Image.Image:
    """Fondo sin UI: degradado de tokens + halo de acento + estrellas.

    Determinista (semilla fija): la misma semilla da el mismo cielo, asi dos
    renders del mismo perfil son comparables pixel a pixel.
    """
    fr, fg, fb = tokens["fondo"]
    ar, ag, ab = tokens["acento"]

    base = Image.new("RGB", (ancho, alto), tokens["fondo"])
    px = base.load()

    # 1. Degradado vertical: mas claro arriba (cielo) y mas oscuro al pie.
    for y in range(alto):
        f = y / max(1, alto - 1)
        factor = 1.0 - 0.55 * f
        for x in range(0, ancho, 4):
            px[x, y] = (int(fr * factor) + 4, int(fg * factor) + 6, int(fb * factor) + 12)
        # Relleno del resto de la fila con el mismo valor (evita bucle completo).
        for x in range(1, ancho):
            if x % 4:
                px[x, y] = px[x - 1, y]

    # 2. Halo radial del acento, abajo al centro (horizonte de planeta).
    halo = Image.new("RGB", (ancho, alto), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    cx, cy = int(ancho * 0.62), int(alto * 1.06)
    for i in range(26, 0, -1):
        radio = int(ancho * 0.10 * i)
        alfa = int(14 * (1 - i / 26))
        if alfa <= 0:
            continue
        hd.ellipse([cx - radio, cy - radio, cx + radio, cy + radio],
                   fill=(int(ar * alfa / 255) * 6, int(ag * alfa / 255) * 6,
                         int(ab * alfa / 255) * 6))
    base = Image.blend(base, Image.blend(base, halo, 0.35), 0.55)

    # 3. Estrellas: puntos de brillo variable, sin tocar la mitad inferior.
    draw = ImageDraw.Draw(base, "RGBA")
    rnd = random.Random(20261213)
    for _ in range(int(ancho * alto / 5200)):
        x = rnd.randrange(0, ancho)
        y = rnd.randrange(0, int(alto * 0.72))
        b = rnd.randint(70, 190)
        r = 1 if rnd.random() < 0.86 else 2
        draw.ellipse([x, y, x + r, y + r], fill=(b, b + 18, 235, 150))

    # 4. Bruma suave arriba a la izquierda, para que no quede plano.
    bruma = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bruma)
    bd.ellipse([-int(ancho * 0.25), -int(alto * 0.35),
                int(ancho * 0.55), int(alto * 0.55)],
               fill=(*tokens["acento"], 26))
    base = Image.alpha_composite(base.convert("RGBA"), bruma).convert("RGB")
    return base


def _cubrir(img: Image.Image, ancho: int, alto: int) -> Image.Image:
    img = img.convert("RGB")
    escala = max(ancho / img.width, alto / img.height)
    nueva = (max(1, int(img.width * escala)), max(1, int(img.height * escala)))
    img = img.resize(nueva, Image.LANCZOS)
    izq = (img.width - ancho) // 2
    arr = (img.height - alto) // 2
    return img.crop((izq, arr, izq + ancho, arr + alto))


# --- piezas de UI ---------------------------------------------------------

def barra_superior(draw, ancho, alto, tokens, f):
    alto_barra = max(36, alto // 25)
    cy = alto_barra // 2

    draw.rectangle([0, 0, ancho, alto_barra], fill=(*tokens["fondo"], 236))
    draw.line([0, alto_barra, ancho, alto_barra], fill=(*tokens["acento"], 120))

    # 1. Marca: anillo de acento + nombre.
    r = max(7, alto_barra // 4)
    draw.ellipse([18, cy - r, 18 + 2 * r, cy + r], outline=tokens["acento"], width=2)
    draw.ellipse([18 + r - 2, cy - 2, 18 + r + 2, cy + 2], fill=tokens["acento"])
    x = 18 + 2 * r + 12
    draw.text((x, cy - f["marca"].size // 2 - 2), "ORION OS",
              font=f["marca"], fill=tokens["texto"])
    x += int(draw.textlength("ORION OS", font=f["marca"])) + 26

    # 2. Escritorios con nombre (lo que pide la referencia, no un contador).
    for i, nombre in enumerate(["Escritorio", "Trabajo", "Entretenimiento", "Estudio"]):
        ancho_texto = draw.textlength(nombre, font=f["chico"])
        caja = ancho_texto + 26
        activo = i == 0
        draw.rounded_rectangle(
            [x, cy - 14, x + caja, cy + 14], radius=14,
            fill=(*tokens["acento"], 90) if activo else (255, 255, 255, 16),
            outline=(*tokens["acento"], 220) if activo else None,
        )
        draw.text((x + 13, cy - f["chico"].size // 2 - 1), nombre, font=f["chico"],
                  fill=tokens["texto"] if activo else tokens["tenue"])
        x += caja + 8

    # 3. Estado: glifos reconocibles (wifi, volumen, bateria) + reloj 2 lineas.
    gx = ancho - 236
    for i in range(3):
        bx = gx + i * 30
        if i == 0:  # wifi: tres arcos
            for k in range(3):
                r = 3 + k * 4
                draw.arc([bx, cy + 6 - r * 2, bx + 18, cy + 10], 200, 340,
                         fill=(*tokens["tenue"], 225), width=2)
            draw.ellipse([bx + 7, cy + 2, bx + 11, cy + 6], fill=tokens["tenue"])
        elif i == 1:  # volumen: bocina + onda
            draw.rectangle([bx + 2, cy - 3, bx + 6, cy + 3], fill=tokens["tenue"])
            draw.polygon([(bx + 6, cy - 3), (bx + 11, cy - 7),
                          (bx + 11, cy + 7), (bx + 6, cy + 3)], fill=tokens["tenue"])
            draw.arc([bx + 9, cy - 8, bx + 19, cy + 8], 300, 60,
                     fill=(*tokens["tenue"], 200), width=2)
        else:  # bateria
            draw.rounded_rectangle([bx, cy - 5, bx + 17, cy + 5], radius=2,
                                   outline=(*tokens["tenue"], 225), width=2)
            draw.rectangle([bx + 18, cy - 3, bx + 21, cy + 3], fill=tokens["tenue"])
            draw.rectangle([bx + 3, cy - 2, bx + 12, cy + 2], fill=tokens["texto"])

    hora, fecha = "17:42", "dom 13 dic"
    ancho_hora = max(draw.textlength(hora, font=f["hora"]),
                     draw.textlength(fecha, font=f["chico"]))
    # Margen derecho real: antes la fecha se cortaba contra el borde.
    ax = ancho - int(ancho_hora) - 30
    draw.text((ax, cy - f["hora"].size // 2 - 8), hora, font=f["hora"], fill=tokens["texto"])
    draw.text((ax, cy + f["hora"].size // 2 - 10), fecha, font=f["chico"],
              fill=tokens["tenue"])
    return alto_barra


def _glifo(draw, tipo, cx, cy, lado, tokens):
    """Dibuja un glifo de app. Reemplaza las letras sueltas del dock, que se
    leian como 'A N T C A A' y no identificaban nada."""
    color = tokens["texto"]
    acento = tokens["acento"]
    if tipo == "archivos":       # carpeta
        draw.line([cx - 9, cy - 5, cx - 3, cy - 5], fill=color, width=2)
        draw.rounded_rectangle([cx - 9, cy - 5, cx + 9, cy + 7], radius=2,
                               outline=color, width=2)
    elif tipo == "navegador":    # globo
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=color, width=2)
        draw.arc([cx - 4, cy - 8, cx + 4, cy + 8], 270, 90, fill=color, width=2)
        draw.line([cx - 8, cy, cx + 8, cy], fill=color, width=2)
    elif tipo == "terminal":     # chevron + linea
        draw.line([cx - 6, cy - 5, cx, cy, cx - 6, cy + 5], fill=color, width=2)
        draw.line([cx + 2, cy + 6, cx + 8, cy + 6], fill=color, width=2)
    elif tipo == "codigo":       # < >
        draw.line([cx - 3, cy - 6, cx - 9, cy, cx - 3, cy + 6], fill=color, width=2)
        draw.line([cx + 3, cy - 6, cx + 9, cy, cx + 3, cy + 6], fill=color, width=2)
    elif tipo == "ajustes":      # engranaje simplificado
        draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], outline=color, width=2)
        draw.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=color)
        for dx, dy in ((0, -9), (0, 9), (-9, 0), (9, 0)):
            draw.line([cx + dx * 0.6, cy + dy * 0.6, cx + dx, cy + dy],
                      fill=color, width=2)
    else:                        # asistente: orbe de acento
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=acento, width=2)
        draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=acento)


def dock_inferior(draw, ancho, alto, tokens, f):
    apps = [("Archivos", "archivos"), ("Navegador", "navegador"),
            ("Terminal", "terminal"), ("Codigo", "codigo"),
            ("Ajustes", "ajustes"), ("Asistente", "asistente")]
    activo = 2
    lado = max(38, alto // 18)
    sep = max(10, lado // 3)
    ancho_iconos = len(apps) * lado + (len(apps) - 1) * sep
    sep_ancho = 18
    ancho_panel = ancho_iconos + sep_ancho + lado + 44
    x0 = (ancho - ancho_panel) // 2
    alto_dock = lado + 22
    y0 = alto - alto_dock - max(14, alto // 50)

    draw.rounded_rectangle([x0, y0, x0 + ancho_panel, y0 + alto_dock],
                           radius=alto_dock // 2, fill=(*tokens["fondo"], 214),
                           outline=(*tokens["acento"], 100))

    ix0 = x0 + 22
    iy = y0 + 11
    for i, (_nombre, tipo) in enumerate(apps):
        ix = ix0 + i * (lado + sep)
        draw.rounded_rectangle([ix, iy, ix + lado, iy + lado], radius=lado // 4,
                               fill=(*tokens["superficie"], 240),
                               outline=(*tokens["acento"], 160) if i == activo else None)
        _glifo(draw, tipo, int(ix + lado / 2), int(iy + lado / 2), lado, tokens)
        if i == activo:
            cx = ix + lado // 2
            draw.ellipse([cx - 3, iy + lado + 4, cx + 3, iy + lado + 10],
                         fill=tokens["acento"])

    # Separador vertical + papelera.
    sx = ix0 + ancho_iconos + 4
    draw.line([sx, iy + 6, sx, iy + lado - 6], fill=(*tokens["tenue"], 120), width=2)
    px = sx + sep_ancho - 4
    draw.rounded_rectangle([px, iy, px + lado, iy + lado], radius=lado // 4,
                           outline=(*tokens["tenue"], 150))
    draw.line([px + lado * 0.28, iy + lado * 0.34,
               px + lado * 0.72, iy + lado * 0.34],
              fill=(*tokens["tenue"], 200), width=2)


def iconos_escritorio(draw, ancho, alto, tokens, f, alto_barra):
    """Iconos con glifo dibujado: antes eran cajas vacias."""
    items = [
        ("Mi Equipo", "equipo"),
        ("Carpeta Personal", "carpeta"),
        ("Papelera", "papelera"),
        ("Asistente", "orbe"),
    ]
    x = 30
    y = alto_barra + 34
    lado = max(44, alto // 20)
    for nombre, tipo in items:
        caja = [x, y, x + lado, y + lado]
        draw.rounded_rectangle(caja, radius=11, fill=(*tokens["superficie"], 225),
                               outline=(*tokens["acento"], 110))
        cx, cy = x + lado / 2, y + lado / 2
        if tipo == "equipo":
            draw.rounded_rectangle([cx - lado * 0.28, cy - lado * 0.22,
                                    cx + lado * 0.28, cy + lado * 0.14],
                                   radius=3, outline=tokens["texto"], width=2)
            draw.line([cx - lado * 0.12, cy + lado * 0.28,
                       cx + lado * 0.12, cy + lado * 0.28],
                      fill=tokens["texto"], width=2)
        elif tipo == "carpeta":
            draw.line([cx - lado * 0.3, cy - lado * 0.1,
                       cx - lado * 0.1, cy - lado * 0.1], fill=tokens["texto"], width=2)
            draw.rounded_rectangle([cx - lado * 0.3, cy - lado * 0.1,
                                    cx + lado * 0.3, cy + lado * 0.22],
                                   radius=3, outline=tokens["texto"], width=2)
        elif tipo == "papelera":
            draw.line([cx - lado * 0.22, cy - lado * 0.18,
                       cx + lado * 0.22, cy - lado * 0.18],
                      fill=tokens["texto"], width=2)
            draw.rounded_rectangle([cx - lado * 0.18, cy - lado * 0.12,
                                    cx + lado * 0.18, cy + lado * 0.26],
                                   radius=3, outline=tokens["texto"], width=2)
        else:  # orbe del asistente
            r = lado * 0.18
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=tokens["acento"], width=2)
            draw.ellipse([cx - r * 0.4, cy - r * 0.4, cx + r * 0.4, cy + r * 0.4],
                         fill=tokens["acento"])

        etiqueta = nombre if draw.textlength(nombre, font=f["chico"]) < lado + 40 else nombre[:9] + "."
        tw = draw.textlength(etiqueta, font=f["chico"])
        draw.text((x + (lado - tw) / 2, y + lado + 8), etiqueta,
                  font=f["chico"], fill=tokens["texto"])
        y += lado + f["chico"].size + 36


def panel_asistente(draw, ancho, alto, tokens, f, alto_barra):
    w, h = int(ancho * 0.165), int(alto * 0.32)
    x = ancho - w - 26
    y = alto_barra + 30
    draw.rounded_rectangle([x, y, x + w, y + h], radius=16,
                           fill=(*tokens["fondo"], 220),
                           outline=(*tokens["acento"], 115))

    draw.text((x + 18, y + 16), "Hola!", font=f["marca"], fill=tokens["texto"])
    draw.text((x + 18, y + 16 + f["marca"].size + 6), "En que puedo ayudarte?",
              font=f["chico"], fill=tokens["tenue"])

    cx, cy = x + w // 2, y + int(h * 0.55)
    r = max(12, min(w, h) // 7)
    for k, alfa in ((11, 34), (7, 80), (0, 255)):
        draw.ellipse([cx - r - k, cy - r - k, cx + r + k, cy + r + k],
                     outline=(*tokens["acento"], alfa), width=2)

    tw = draw.textlength("ORION", font=f["chico"])
    draw.text((cx - tw / 2, cy + r + 20), "ORION", font=f["chico"], fill=tokens["texto"])

    oy = y + h - 32
    for i in range(16):
        alto_onda = 4 + (i * 9 % 18)
        draw.line([x + 20 + i * 7, oy - alto_onda // 2,
                   x + 20 + i * 7, oy + alto_onda // 2],
                  fill=(*tokens["acento"], 215), width=2)


def launcher(draw, ancho, alto, tokens, f, alto_barra):
    w, h = int(ancho * 0.35), int(alto * 0.68)
    x, y = 26, alto - h - max(20, alto // 40)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=14,
                           fill=(*tokens["fondo"], 236),
                           outline=(*tokens["acento"], 110))

    draw.text((x + 20, y + 16), "ORION OS", font=f["marca"], fill=tokens["texto"])
    draw.rounded_rectangle([x + 20, y + 56, x + w - 20, y + 94], radius=10,
                           fill=(*tokens["superficie"], 238),
                           outline=(*tokens["tenue"], 100))
    draw.text((x + 34, y + 67), "Buscar aplicaciones...   Ctrl+K",
              font=f["chico"], fill=tokens["tenue"])

    cy = y + 116
    for i, cat in enumerate(["Favoritos", "Aplicaciones", "Desarrollo", "Graficos",
                             "Internet", "Multimedia", "Oficina", "Sistema"]):
        if i == 0:
            draw.rounded_rectangle([x + 14, cy - 5, x + int(w * 0.42), cy + 27],
                                   radius=8, fill=(*tokens["acento"], 88))
        draw.text((x + 26, cy + 2), cat, font=f["chico"],
                  fill=tokens["texto"] if i == 0 else tokens["tenue"])
        cy += 35

    gx0 = x + int(w * 0.47)
    gy = y + 116
    lado = max(46, int(alto * 0.062))
    apps = ["Navegador", "Asistente", "Tienda", "Ajustes",
            "Archivos", "Terminal", "Editor", "Multimedia", "Juegos"]
    for i, app in enumerate(apps):
        col, fila = i % 3, i // 3
        ax = gx0 + col * (lado + 26)
        ay = gy + fila * (lado + 36)
        draw.rounded_rectangle([ax, ay, ax + lado, ay + lado], radius=14,
                               fill=(*tokens["superficie"], 238),
                               outline=(*tokens["acento"], 130))
        inicial = app[0].upper()
        tw = draw.textlength(inicial, font=f["icono"])
        draw.text((ax + (lado - tw) / 2, ay + lado / 2 - f["icono"].size / 2 - 1),
                  inicial, font=f["icono"], fill=tokens["texto"])
        tw = draw.textlength(app, font=f["chico"])
        draw.text((ax + (lado - tw) / 2, ay + lado + 6), app, font=f["chico"],
                  fill=tokens["tenue"])


def pantalla_login(tokens, ancho, alto) -> Image.Image:
    fondo = fondo_generado(ancho, alto, tokens)
    velo = Image.new("RGBA", (ancho, alto), (*tokens["fondo"], 150))
    img = Image.alpha_composite(fondo.convert("RGBA"), velo).convert("RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    f_titulo = _fuente(max(30, alto // 20), negrita=True)
    f_sub = _fuente(max(13, alto // 62))
    f_campo = _fuente(max(14, alto // 56))
    f_marca = _fuente(max(11, alto // 82))

    # Anillo de marca arriba del titulo.
    cx, cy = ancho // 2, int(alto * 0.27)
    r = max(16, alto // 26)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=tokens["acento"], width=3)
    draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=tokens["acento"])

    titulo = "ORION OS"
    tw = draw.textlength(titulo, font=f_titulo)
    draw.text((cx - tw / 2, cy + r + 18), titulo, font=f_titulo, fill=tokens["texto"])

    sub = "Ligero, rapido, en espanol"
    tw = draw.textlength(sub, font=f_sub)
    draw.text((cx - tw / 2, cy + r + 18 + f_titulo.size + 10), sub,
              font=f_sub, fill=tokens["tenue"])

    cw, ch = int(ancho * 0.21), max(44, alto // 19)
    cx0 = (ancho - cw) // 2
    y0 = int(alto * 0.56)
    draw.rounded_rectangle([cx0, y0, cx0 + cw, y0 + ch], radius=10,
                           fill=(*tokens["superficie"], 238),
                           outline=tokens["acento"], width=2)
    draw.text((cx0 + 16, y0 + ch / 2 - f_campo.size / 2), "root",
              font=f_campo, fill=tokens["texto"])

    y1 = y0 + ch + 16
    draw.rounded_rectangle([cx0, y1, cx0 + cw, y1 + ch], radius=10,
                           fill=(*tokens["superficie"], 205),
                           outline=(*tokens["tenue"], 130))
    draw.text((cx0 + 16, y1 + ch / 2 - f_campo.size / 2), "********",
              font=f_campo, fill=tokens["tenue"])

    pista = "Enter para iniciar sesion"
    tw = draw.textlength(pista, font=f_sub)
    draw.text((cx - tw / 2, y1 + ch + 20), pista, font=f_sub, fill=tokens["acento"])

    pie = "ORION OS 0.2.0  ·  Arch Linux  ·  Plasma"
    tw = draw.textlength(pie, font=f_marca)
    draw.text((cx - tw / 2, alto - 42), pie, font=f_marca, fill=tokens["tenue"])
    return img


# --- composicion ----------------------------------------------------------

def fuentes_para(alto: int) -> dict:
    return {
        "marca": _fuente(max(13, alto // 58), negrita=True),
        "hora": _fuente(max(15, alto // 52), negrita=True),
        "chico": _fuente(max(10, alto // 78)),
        "icono": _fuente(max(12, alto // 58), negrita=True),
    }


def componer(ancho: int, alto: int, tokens: dict, con_launcher: bool) -> Image.Image:
    base = fondo_generado(ancho, alto, tokens).convert("RGBA")
    capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    draw = ImageDraw.Draw(capa, "RGBA")
    f = fuentes_para(alto)

    alto_barra = barra_superior(draw, ancho, alto, tokens, f)
    dock_inferior(draw, ancho, alto, tokens, f)
    iconos_escritorio(draw, ancho, alto, tokens, f, alto_barra)
    panel_asistente(draw, ancho, alto, tokens, f, alto_barra)
    if con_launcher:
        launcher(draw, ancho, alto, tokens, f, alto_barra)

    return Image.alpha_composite(base, capa).convert("RGB")


def comparativa(objetivo: Image.Image, simulado: Image.Image, tokens,
                leyenda_izq: str, leyenda_der: str) -> Image.Image:
    w, h = objetivo.size
    cab = 46
    lienzo = Image.new("RGB", (w * 2, h + cab), tokens["fondo"])
    lienzo.paste(objetivo, (0, cab))
    lienzo.paste(simulado, (w, cab))

    draw = ImageDraw.Draw(lienzo)
    f = _fuente(19, negrita=True)
    draw.text((18, 13), leyenda_izq, font=f, fill=tokens["texto"])
    draw.text((w + 18, 13), leyenda_der, font=f, fill=tokens["texto"])
    draw.line([w, cab, w, h + cab], fill=tokens["acento"], width=2)
    return lienzo


def _verificar(img: Image.Image, ruta: Path, tokens: dict) -> tuple[bool, str]:
    """Verifica que el PNG tenga contenido real y los colores del perfil.

    `getcolors(maxcolors=N)` devuelve None cuando hay MAS de N colores: con una
    foto o un degradado eso es lo esperado, no un fallo. Interpretarlo como 0
    fue el bug que marco "DUDOSO" un render correcto de 1,9 MB.
    """
    if not ruta.is_file():
        return False, "no se escribio el archivo"
    bytes_ = ruta.stat().st_size

    rgb = img.convert("RGB")
    paleta = rgb.getcolors(maxcolors=8192)
    colores = 8192 if paleta is None else len(paleta)

    # El acento tiene que aparecer en la imagen: si no esta, el chrome se dibujo
    # sin leer los tokens del perfil (seria una simulacion que miente).
    acento = tokens["acento"]
    if paleta is None:
        # Demasiados colores para listar: se busca el acento muestreando.
        datos = rgb.resize((min(400, rgb.width), min(400, rgb.height))).getdata()
        hay_acento = any(abs(p[0] - acento[0]) <= 6 and
                         abs(p[1] - acento[1]) <= 6 and
                         abs(p[2] - acento[2]) <= 6 for p in datos)
    else:
        hay_acento = any(col == acento for _n, col in paleta)

    # El tamano en bytes de un PNG mide COMPRESIBILIDAD, no calidad: un fondo
    # de degradado liso pesa 30 KB aunque este perfecto, y la maqueta con foto
    # pesa 2 MB. El criterio real es que haya colores variados y el acento.
    ok = bytes_ > 8000 and colores > 100 and hay_acento
    return ok, (f"bytes={bytes_} colores={colores} "
                f"acento={'si' if hay_acento else 'NO'}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="preview-aprobar")
    p.add_argument("--salida-dir", default=str(SALIDA_DIR))
    p.add_argument("--ancho", type=int, default=1600)
    p.add_argument("--alto", type=int, default=900)
    p.add_argument("--launcher", action="store_true")
    p.add_argument("--login", action="store_true")
    p.add_argument("--todo", action="store_true",
                   help="genera escritorio, launcher, login y comparativas")
    args = p.parse_args(argv)

    tokens = leer_tokens()
    destino = Path(args.salida_dir)
    destino.mkdir(parents=True, exist_ok=True)

    print(f"TOKENS fondo={tokens['fondo']} acento={tokens['acento']} "
          f"texto={tokens['texto']} tipografia={tipografia_declarada()}")

    generados = []

    if args.login:
        img = pantalla_login(tokens, args.ancho, args.alto)
        ruta = destino / "login.png"
        img.save(ruta, "PNG")
        ok, detalle = _verificar(img, ruta, tokens)
        print(f"LOGIN={'OK' if ok else 'DUDOSO'} {detalle} ruta={ruta}")
        generados.append(ok)
        return 0 if all(generados) else 1

    vistas = [("escritorio", False)]
    if args.launcher or args.todo:
        vistas.append(("escritorio-launcher", True))

    arte = WALLS / ARTE_OBJETIVO
    objetivo = None
    if arte.is_file():
        with Image.open(arte) as ref:
            objetivo = _cubrir(ref, args.ancho, args.alto)

    for nombre, con_launcher in vistas:
        simulado = componer(args.ancho, args.alto, tokens, con_launcher)
        ruta = destino / f"{nombre}.png"
        simulado.save(ruta, "PNG")
        ok, detalle = _verificar(simulado, ruta, tokens)
        print(f"{nombre.upper()}={'OK' if ok else 'DUDOSO'} {detalle} ruta={ruta}")
        generados.append(ok)

        if objetivo is not None:
            cmp_ = comparativa(objetivo, simulado, tokens,
                               "OBJETIVO (maqueta del kit)",
                               "SIMULACION (perfil + tokens)")
            ruta_cmp = destino / f"comparativa-{nombre}.png"
            cmp_.save(ruta_cmp, "PNG")
            ok_c, det_c = _verificar(cmp_, ruta_cmp, tokens)
            print(f"COMPARATIVA-{nombre.upper()}={'OK' if ok_c else 'DUDOSO'} "
                  f"{det_c} ruta={ruta_cmp}")

    if args.todo:
        login = pantalla_login(tokens, args.ancho, args.alto)
        ruta_login = destino / "login.png"
        login.save(ruta_login, "PNG")
        ok_l, det_l = _verificar(login, ruta_login, tokens)
        print(f"LOGIN={'OK' if ok_l else 'DUDOSO'} {det_l} ruta={ruta_login}")
        generados.append(ok_l)

    print(f"PREVIEW={'OK' if all(generados) else 'REVISAR'} archivos={len(generados)}")
    return 0 if all(generados) else 1


if __name__ == "__main__":
    raise SystemExit(main())
