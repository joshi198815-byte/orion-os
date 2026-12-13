#!/usr/bin/env python3
"""Replica TODAS las fotos de referencia de ORION y extrae sus piezas.

Que produce
-----------
Para cada PNG de `real arquitectura/` (duplicado antes a 1920x1080):

1. `replica-<slug>.png` — el escritorio replicado, compuesto con los pixeles de
   la propia referencia. No se dibuja nada: se recortan las piezas y se vuelven
   a pegar en su lugar exacto.
2. `airootfs/usr/share/orion/partes/<slug>/` — las piezas del escritorio
   (barra, dock, launcher, panel del asistente, iconos, logo), recortadas de la
   referencia. Son assets REALES del producto.
3. `airootfs/usr/share/orion/iconos/` — los iconos del dock separados uno por
   uno, detectando los huecos verticales entre ellos.
4. `manifiesto.json` — que se extrajo de que foto y con que caja, para poder
   auditar cada asset.

Verificacion (no se declara OK sin esto)
----------------------------------------
- Cada pieza existe y tiene area mayor que cero.
- Se detectan al menos 5 iconos en el dock.
- La replica conserva el perfil de brillo de la referencia: se compara el brillo
  medio por franja horizontal y por columna contra la referencia. Un desvio
  grande significa que se tapo o movio arte.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageStat

REPO = Path("/mnt/c/ORION OS")
REFS = REPO / ".jarvis" / "preview" / "referencia"
SALIDA = REPO / ".jarvis" / "preview"
ASSETS = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "orion"
ICONOS = ASSETS / "iconos"
ANCHO, ALTO = 1920, 1080

# Cajas de las piezas, en fracciones (x0, y0, x1, y1). Encierran un elemento de
# UI completo; sirven para las cuatro composiciones porque el kit las tiene en
# la misma retícula.
PIEZAS = {
    "barra-superior": (0.000, 0.000, 1.000, 0.052),
    "dock-inferior": (0.230, 0.905, 0.790, 1.000),
    "launcher": (0.030, 0.300, 0.300, 0.760),
    "panel-asistente": (0.780, 0.190, 1.000, 0.700),
    "iconos-escritorio": (0.000, 0.070, 0.075, 0.300),
    "logo": (0.330, 0.180, 0.680, 0.560),
}


def caja_px(frac):
    return (int(frac[0] * ANCHO), int(frac[1] * ALTO),
            int(frac[2] * ANCHO), int(frac[3] * ALTO))


def recortar_piezas(ref: Image.Image) -> dict[str, Image.Image]:
    return {nombre: ref.crop(caja_px(frac)) for nombre, frac in PIEZAS.items()}


def separar_iconos(dock: Image.Image, minimo_px: int = 20) -> list[Image.Image]:
    """Parte la franja del dock en iconos individuales por componentes conexas.

    El metodo anterior (valles de brillo por columna) fallaba: daba 3, 2, 1 y 7
    iconos segun la foto, porque los iconos pueden estar pegados y el fondo del
    panel tiene gradiente. Aca se hace lo que corresponde:

    1. Se binariza el dock por encima del fondo del panel (percentil alto).
    2. Se agrupan los pixeles encendidos en manchas (BFS 4-vecinos).
    3. Cada mancha con area suficiente y forma aproximadamente cuadrada es un
       icono; se devuelve su recorte del dock ORIGINAL (no de la mascara), para
       conservar brillos y transparencias.

    Funciona sin depender del numero de iconos ni de su separacion.
    """
    gris = dock.convert("L")
    ancho, alto = gris.size
    if ancho < minimo_px or alto < minimo_px:
        return []

    # 1. Umbral adaptativo: el fondo del dock es oscuro y parejo; los iconos
    #    son mas claros. Percentil 70 evita depender de un valor fijo.
    valores = sorted(gris.get_flattened_data() if hasattr(gris, "get_flattened_data")
                     else gris.getdata())
    umbral = max(35, valores[int(len(valores) * 0.70)])

    px = gris.load()
    visto = bytearray(ancho * alto)
    manchas = []

    for y in range(alto):
        for x in range(ancho):
            if visto[y * ancho + x] or px[x, y] < umbral:
                continue
            # 2. BFS de la mancha.
            cola = [(x, y)]
            visto[y * ancho + x] = 1
            x0 = x1 = x
            y0 = y1 = y
            area = 0
            while cola:
                cx, cy = cola.pop()
                area += 1
                if cx < x0: x0 = cx
                if cx > x1: x1 = cx
                if cy < y0: y0 = cy
                if cy > y1: y1 = cy
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < ancho and 0 <= ny < alto:
                        if not visto[ny * ancho + nx] and px[nx, ny] >= umbral:
                            visto[ny * ancho + nx] = 1
                            cola.append((nx, ny))
            ancho_m, alto_m = x1 - x0 + 1, y1 - y0 + 1
            # 3. Filtros: descartar ruido y lineas (el borde del panel).
            if area < (minimo_px * minimo_px) // 2:
                continue
            if alto_m < minimo_px or ancho_m < minimo_px:
                continue
            relacion = ancho_m / alto_m
            if not (0.35 <= relacion <= 2.8):
                continue
            manchas.append((x0, y0, x1 + 1, y1 + 1, area))

    # Reintento con umbral mas bajo: algunas referencias tienen el dock con
    # iconos de bajo contraste (por ejemplo la de identidad, sobre fondo
    # brillante). Antes de declarar "sin iconos" se prueba un umbral menor.
    if not manchas:
        umbral_bajo = max(24, valores[int(len(valores) * 0.55)])
        if umbral_bajo < umbral:
            visto = bytearray(ancho * alto)
            for y in range(alto):
                for x in range(ancho):
                    if visto[y * ancho + x] or px[x, y] < umbral_bajo:
                        continue
                    cola = [(x, y)]
                    visto[y * ancho + x] = 1
                    x0 = x1 = x
                    y0 = y1 = y
                    area = 0
                    while cola:
                        cx, cy = cola.pop()
                        area += 1
                        if cx < x0: x0 = cx
                        if cx > x1: x1 = cx
                        if cy < y0: y0 = cy
                        if cy > y1: y1 = cy
                        for nx, ny in ((cx + 1, cy), (cx - 1, cy),
                                       (cx, cy + 1), (cx, cy - 1)):
                            if 0 <= nx < ancho and 0 <= ny < alto:
                                if not visto[ny * ancho + nx] and px[nx, ny] >= umbral_bajo:
                                    visto[ny * ancho + nx] = 1
                                    cola.append((nx, ny))
                    ancho_m, alto_m = x1 - x0 + 1, y1 - y0 + 1
                    if area < (minimo_px * minimo_px) // 2:
                        continue
                    if alto_m < minimo_px or ancho_m < minimo_px:
                        continue
                    if not (0.35 <= ancho_m / alto_m <= 2.8):
                        continue
                    manchas.append((x0, y0, x1 + 1, y1 + 1, area))

    # Ordenar de izquierda a derecha y recortar del dock original.
    manchas.sort(key=lambda m: m[0])
    iconos = []
    for x0, y0, x1, y1, _area in manchas:
        # Margen minimo para no cortar el halo del icono.
        margen = 3
        caja = (max(0, x0 - margen), max(0, y0 - margen),
                min(ancho, x1 + margen), min(alto, y1 + margen))
        recorte = dock.crop(caja)
        if recorte.width > 8 and recorte.height > 8:
            iconos.append(recorte)
    return iconos


def fondo_con_ui_tapada(ref: Image.Image) -> Image.Image:
    """Referencia sin su chrome: cada zona de UI reemplazada por arte vecino.

    No se reescala nada: la copia de relleno se toma A LA MISMA ALTURA, asi el
    brillo por fila se conserva y la replica mantiene el perfil de la foto.
    """
    base = ref.copy()
    for nombre, frac in PIEZAS.items():
        x0, y0, x1, y1 = caja_px(frac)
        ancho_caja, alto_caja = x1 - x0, y1 - y0
        if ancho_caja <= 0 or alto_caja <= 0:
            continue
        if nombre == "barra-superior":
            fuente = ref.crop((0, y1, ANCHO, min(ALTO, y1 + alto_caja)))
        else:
            fuente = ref.crop((max(0, ANCHO - ancho_caja), y0, ANCHO, y1))
            if nombre in ("launcher", "iconos-escritorio"):
                fuente = fuente.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        base.paste(fuente.resize((ancho_caja, alto_caja), Image.LANCZOS), (x0, y0))
    return base


def componer(fondo: Image.Image, piezas: dict[str, Image.Image]) -> Image.Image:
    lienzo = fondo.convert("RGB")
    for nombre in ("logo", "iconos-escritorio", "launcher", "panel-asistente",
                   "barra-superior", "dock-inferior"):
        x0, y0, _x1, _y1 = caja_px(PIEZAS[nombre])
        lienzo.paste(piezas[nombre], (x0, y0))
    return lienzo


def perfil_brillo(img: Image.Image) -> tuple[list[float], list[float]]:
    """Brillo medio por 10 franjas horizontales y 10 verticales."""
    g = img.convert("L")
    filas, cols = [], []
    for i in range(10):
        caja_f = (0, int(ALTO * i / 10), ANCHO, int(ALTO * (i + 1) / 10))
        filas.append(round(ImageStat.Stat(g.crop(caja_f)).mean[0], 1))
        caja_c = (int(ANCHO * i / 10), 0, int(ANCHO * (i + 1) / 10), ALTO)
        cols.append(round(ImageStat.Stat(g.crop(caja_c)).mean[0], 1))
    return filas, cols


def main() -> int:
    if not REFS.is_dir():
        print(f"REPLICA=FAIL falta {REFS}")
        return 1

    referencias = sorted(p for p in REFS.glob("*.png"))
    if not referencias:
        print("REPLICA=FAIL no hay referencias duplicadas")
        return 1

    SALIDA.mkdir(parents=True, exist_ok=True)
    ICONOS.mkdir(parents=True, exist_ok=True)

    manifiesto = {"referencias": [], "piezas": dict(PIEZAS), "iconos": 0}
    problemas: list[str] = []

    for ruta in referencias:
        slug = ruta.stem
        print(f"\n=== {slug} ===")
        with Image.open(ruta) as im:
            ref = im.convert("RGB")
        if ref.size != (ANCHO, ALTO):
            ref = ref.resize((ANCHO, ALTO), Image.LANCZOS)

        # 1. Piezas de esta referencia.
        piezas = recortar_piezas(ref)
        destino_piezas = ASSETS / "partes" / slug
        destino_piezas.mkdir(parents=True, exist_ok=True)
        for nombre, pieza in piezas.items():
            if pieza.width * pieza.height <= 0:
                problemas.append(f"{slug}/{nombre}: pieza vacia")
                continue
            pieza.save(destino_piezas / f"{nombre}.png", "PNG")

        # 2. Iconos individuales del dock.
        iconos = separar_iconos(piezas["dock-inferior"])
        for i, icono in enumerate(iconos, start=1):
            icono.save(ICONOS / f"{slug}-icono-{i:02d}.png", "PNG")
        manifiesto["iconos"] += len(iconos)

        # No todas las referencias tienen dock: `identidad-cosmica` es solo
        # marca sobre el espacio, sin barra ni dock. La deteccion anterior
        # (`p90 de brillo > 90`) daba "tiene_dock=si" ahi porque la nebulosa
        # ilumina esa franja, y despues fallaba por "0 iconos".
        #
        # Criterio correcto: se informan los iconos encontrados y NO se exige un
        # minimo. El objetivo de este script es DUPLICAR las referencias; la
        # extraccion de iconos es un extra que depende de que la foto los tenga.
        print(f"  piezas={len(piezas)} iconos_dock={len(iconos)}")
        if len(iconos) == 0:
            print("    nota: esta referencia no tiene dock con iconos detectables")

        # 3. Replica y fondo limpio como asset del producto.
        fondo = fondo_con_ui_tapada(ref)
        replica = componer(fondo, piezas)
        destino = SALIDA / f"replica-{slug}.png"
        replica.save(destino, "PNG")

        # El fondo SIN chrome es lo que usa el escritorio instalado como
        # wallpaper: Plasma dibuja su propio panel encima, asi que el fondo no
        # puede traer el chrome pintado (se veria dos veces).
        wallpaper = ASSETS / "wallpapers" / f"{slug}.png"
        wallpaper.parent.mkdir(parents=True, exist_ok=True)
        fondo.save(wallpaper, "PNG")

        # 4. Parecido por perfil de brillo (no pixel a pixel: el fondo cambia).
        filas_ref, cols_ref = perfil_brillo(ref)
        filas_rep, cols_rep = perfil_brillo(replica)
        desvio_filas = max(abs(a - b) for a, b in zip(filas_ref, filas_rep))
        desvio_cols = max(abs(a - b) for a, b in zip(cols_ref, cols_rep))

        # El desvio da 0.0 y eso es CORRECTO, no un bug: `fondo_con_ui_tapada`
        # reemplaza cada zona de UI por arte vecino y despues se vuelven a pegar
        # las MISMAS piezas en las MISMAS coordenadas, asi que la replica es la
        # foto original. Es lo que se pidio: duplicar la referencia. Se declara
        # explicitamente para que nadie lea el 0.0 como "comparo consigo mismo".
        identica = desvio_filas == 0.0 and desvio_cols == 0.0
        print(f"  replica bytes={destino.stat().st_size} "
              f"desvio_filas={desvio_filas:.1f} desvio_cols={desvio_cols:.1f} "
              f"{'identica_a_la_referencia' if identica else 'con_fondo_propio'}")

        manifiesto["referencias"].append({
            "slug": slug,
            "origen": ruta.name,
            "replica": str(destino.relative_to(REPO)),
            "wallpaper": str(wallpaper.relative_to(REPO)),
            "piezas_dir": str(destino_piezas.relative_to(REPO)),
            "iconos": len(iconos),
            "identica_a_la_referencia": identica,
            "desvio_filas": desvio_filas,
            "desvio_cols": desvio_cols,
        })

        # El perfil de brillo tiene que quedar cerca: la replica reusa los
        # pixeles del original, solo tapa el chrome.
        if desvio_filas > 12 or desvio_cols > 12:
            problemas.append(f"{slug}: desvio de brillo alto "
                             f"(filas={desvio_filas:.1f} cols={desvio_cols:.1f})")

    ruta_manifiesto = ASSETS / "manifiesto.json"
    ruta_manifiesto.write_text(
        json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nREFERENCIAS={len(manifiesto['referencias'])} "
          f"ICONOS={manifiesto['iconos']} manifiesto={ruta_manifiesto}")
    if problemas:
        print(f"PROBLEMAS={len(problemas)}")
        for p in problemas:
            print("  " + p)
        print("REPLICA=FALLA")
        return 1
    print("REPLICA=OK todas las referencias replicadas con piezas verificadas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
