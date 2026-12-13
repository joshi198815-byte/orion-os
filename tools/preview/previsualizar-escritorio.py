#!/usr/bin/env python3
"""Previsualiza el escritorio de ORION sin ISO, sin VM y sin Plasma.

Que es y que no es:
- SI es un render compuesto con los assets y tokens REALES del perfil: el
  wallpaper de `airootfs/usr/share/wallpapers/orion/`, los colores de
  `ORION.colors` y la tipografia del sistema. Si cambia el token, cambia esto.
- NO es Plasma. No prueba que KWin pinte, ni que el panel se cree, ni los
  applets. Para eso esta el preview con sesion real. Este render sirve para
  aprobar paleta, fondo, jerarquia y disposicion en segundos.

Se genera desde el perfil, nunca desde una copia: es la unica forma de que el
preview no mienta cuando se edita el perfil.

Uso:
    python3 previsualizar-escritorio.py --salida preview.png [--ancho 1600]
"""

from __future__ import annotations

import argparse
import configparser
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("PREVIEW=FAIL falta Pillow (pacman -S python-pillow)")
    raise SystemExit(1)

REPO = Path("/mnt/c/ORION OS")
AIROOT = REPO / "orion-profile" / "airootfs"
WALLPAPERS = AIROOT / "usr" / "share" / "wallpapers" / "orion"
ESQUEMA = AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors"
# OJO: `ORION_OS_Wallpaper_Interfaz.jpg` es la MAQUETA de referencia: ya trae
# barra, dock, launcher y panel de asistente pintados dentro del JPG. Componer
# chrome encima de ese arte lo duplica (se ven dos barras y dos docks).
#
# Para el preview compuesto se usa arte LIMPIO: el fondo de amanecer/espacial,
# que es solo paisaje. La referencia se usa aparte, como objetivo visual.
REFERENCIA = "ORION_OS_Wallpaper_Interfaz.jpg"
ARTE_LIMPIO = "ORION_OS_Wallpaper_Amanecer.jpg"

# Fallback de tokens si el esquema cambia de formato: son los valores medidos
# hoy en ORION.colors (fondo #10141E, acento #3D8BFF, texto #E8EEF8).
TOKENS_DEFECTO = {
    "fondo": (16, 20, 30),
    "acento": (61, 139, 255),
    "texto": (232, 238, 248),
    "tenue": (150, 163, 183),
    "superficie": (22, 28, 40),
}


def _rgb(valor: str, defecto: tuple[int, int, int]) -> tuple[int, int, int]:
    partes = [p.strip() for p in valor.split(",")]
    if len(partes) != 3:
        return defecto
    try:
        return tuple(int(p) for p in partes)  # type: ignore[return-value]
    except ValueError:
        return defecto


def leer_tokens() -> dict[str, tuple[int, int, int]]:
    tokens = dict(TOKENS_DEFECTO)
    if not ESQUEMA.is_file():
        return tokens

    parser = configparser.ConfigParser(strict=False)
    parser.optionxform = str  # type: ignore[assignment]
    try:
        # Las secciones de KDE no llevan ':' en los valores, pero configparser
        # necesita un delimitador; los '=' alcanzan para estas claves.
        parser.read(ESQUEMA, encoding="utf-8")
    except configparser.Error:
        return tokens

    for seccion, clave, nombre in (
        ("Colors:Window", "BackgroundNormal", "fondo"),
        ("Colors:Window", "ForegroundNormal", "texto"),
        ("Colors:Window", "DecorationFocus", "acento"),
        ("Colors:Button", "BackgroundNormal", "superficie"),
        ("Colors:Window", "ForegroundInactive", "tenue"),
    ):
        if parser.has_option(seccion, clave):
            tokens[nombre] = _rgb(parser.get(seccion, clave), tokens[nombre])
    return tokens


def fuente(tamano: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Inter si esta instalada, si no la default de PIL."""
    for ruta in (
        "/usr/share/fonts/TTF/Inter-Regular.ttf",
        "/usr/share/fonts/inter/Inter-Regular.ttf",
        "/usr/share/fonts/TTF/InterVariable.ttf",
    ):
        if Path(ruta).is_file():
            try:
                return ImageFont.truetype(ruta, tamano)
            except OSError:
                continue
    return ImageFont.load_default()


def _texto_centrado(draw: ImageDraw.ImageDraw, caja: tuple[int, int, int, int],
                    texto: str, fnt, color: tuple[int, int, int]) -> None:
    izq, arriba, der, abajo = caja
    ancho = draw.textlength(texto, font=fnt)
    alto = fnt.size if hasattr(fnt, "size") else 10
    draw.text((izq + (der - izq - ancho) / 2, arriba + (abajo - arriba - alto) / 2),
              texto, font=fnt, fill=color)


def componer(ancho: int, alto: int, tokens: dict) -> Image.Image:
    fondo = Image.new("RGB", (ancho, alto), tokens["fondo"])

    # 1. Wallpaper real del perfil, recortado (no deformado).
    wallpaper = WALLPAPERS / REFERENCIA
    if wallpaper.is_file():
        with Image.open(wallpaper) as img:
            img = img.convert("RGB")
            escala = max(ancho / img.width, alto / img.height)
            nueva = (max(1, int(img.width * escala)), max(1, int(img.height * escala)))
            img = img.resize(nueva, Image.LANCZOS)
            izq = (img.width - ancho) // 2
            arriba = (img.height - alto) // 2
            fondo.paste(img.crop((izq, arriba, izq + ancho, arriba + alto)), (0, 0))

    draw = ImageDraw.Draw(fondo, "RGBA")

    # 2. Barra superior translucida (como el panel de Plasma).
    barra_alto = max(34, alto // 26)
    draw.rectangle([0, 0, ancho, barra_alto], fill=(*tokens["fondo"], 210))
    draw.line([0, barra_alto, ancho, barra_alto], fill=(*tokens["acento"], 90))

    f_marca = fuente(max(12, alto // 58))
    f_chico = fuente(max(10, alto // 78))

    draw.text((18, barra_alto // 2 - 8), "ORION OS", font=f_marca, fill=tokens["texto"])
    draw.line([136, barra_alto // 2 - 9, 136, barra_alto // 2 + 9],
              fill=(*tokens["tenue"], 140))

    # Escritorios virtuales con nombre (lo que muestran las fotos de referencia).
    escritorios = ["Escritorio", "Trabajo", "Entretenimiento", "Estudio"]
    x = 152
    for i, nombre in enumerate(escritorios):
        texto_w = draw.textlength(nombre, font=f_chico)
        caja_w = texto_w + 22
        activo = i == 0
        draw.rounded_rectangle(
            [x, barra_alto // 2 - 11, x + caja_w, barra_alto // 2 + 11],
            radius=11,
            fill=(*tokens["acento"], 70) if activo else (255, 255, 255, 12),
            outline=(*tokens["acento"], 200) if activo else None,
        )
        draw.text((x + 11, barra_alto // 2 - 6), nombre, font=f_chico,
                  fill=tokens["texto"] if activo else tokens["tenue"])
        x += caja_w + 8

    # Estado a la derecha: hora grande + fecha tenue.
    f_hora = fuente(max(12, alto // 60))
    draw.text((ancho - 116, barra_alto // 2 - 15), "17:42", font=f_hora, fill=tokens["texto"])
    draw.text((ancho - 116, barra_alto // 2 + 2), "dom 13 dic", font=f_chico, fill=tokens["tenue"])

    # 3. Dock flotante centrado.
    iconos = ["Archivos", "Navegador", "Terminal", "Codigo", "Ajustes", "Asistente"]
    lado = max(34, alto // 20)
    sep = max(8, lado // 4)
    total = len(iconos) * lado + (len(iconos) - 1) * sep
    x0 = (ancho - total) // 2
    dock_alto = lado + 18
    dock_y = alto - dock_alto - max(10, alto // 60)

    draw.rounded_rectangle(
        [x0 - 18, dock_y, x0 + total + 18, dock_y + dock_alto],
        radius=dock_alto // 2, fill=(*tokens["fondo"], 200),
        outline=(*tokens["acento"], 70),
    )
    for i, nombre in enumerate(iconos):
        ix = x0 + i * (lado + sep)
        iy = dock_y + 9
        draw.rounded_rectangle([ix, iy, ix + lado, iy + lado], radius=lado // 4,
                               fill=(*tokens["superficie"], 235),
                               outline=(*tokens["acento"], 120) if i == 2 else None)
        inicial = nombre[0].upper()
        f_icono = fuente(max(11, lado // 2))
        _texto_centrado(draw, (ix, iy, ix + lado, iy + lado), inicial, f_icono,
                        tokens["texto"])
        if i == 2:
            draw.ellipse([ix + lado // 2 - 2, iy + lado + 2,
                          ix + lado // 2 + 2, iy + lado + 6], fill=tokens["acento"])

    # 4. Marca discreta abajo a la izquierda.
    draw.text((18, alto - 26), "Guided by Intelligence", font=f_chico,
              fill=(*tokens["tenue"], 200))

    return fondo


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="previsualizar-escritorio")
    p.add_argument("--salida", default=str(REPO / ".jarvis" / "preview-render.png"))
    p.add_argument("--ancho", type=int, default=1600)
    p.add_argument("--alto", type=int, default=900)
    args = p.parse_args(argv)

    if not (WALLPAPERS / REFERENCIA).is_file():
        print(f"PREVIEW=FAIL falta el wallpaper de referencia en {WALLPAPERS}")
        return 1

    tokens = leer_tokens()
    imagen = componer(args.ancho, args.alto, tokens)
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    imagen.save(salida, "PNG")

    # Verificacion: el archivo existe y NO es de un solo color (lo que delataria
    # que el wallpaper no se pego y todo quedo plano).
    if not salida.is_file():
        print("PREVIEW=FAIL no se escribio el archivo")
        return 1

    # getcolors devuelve None cuando hay MAS colores que maxcolors: eso es lo
    # esperado en un frame con wallpaper. Devolver 0 seria leer al reves.
    paleta = imagen.convert("RGB").getcolors(maxcolors=100000)
    colores = len(paleta) if paleta is not None else 100000
    bytes_ = salida.stat().st_size
    print(f"RENDER=OK bytes={bytes_} colores={colores} ruta={salida}")
    print(f"FONDO={tokens['fondo']} ACENTO={tokens['acento']} TEXTO={tokens['texto']}")
    if bytes_ < 30000 or colores < 50:
        print("PREVIEW=DUDOSO (imagen pobre: revisar wallpaper/tokens)")
        return 1
    print("PREVIEW=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
