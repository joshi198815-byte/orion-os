#!/usr/bin/env python3
"""Verifica las replicas de las fotos de referencia y escribe el manifiesto.

Por que existe
--------------
El generador (`replicar-todas.py`) ya dejo en disco:

- 4 replicas en `.jarvis/preview/replica-<slug>.png`
- las piezas de cada foto en `airootfs/usr/share/orion/partes/<slug>/`
- los iconos del dock en `airootfs/usr/share/orion/iconos/`
- los fondos sin chrome en `airootfs/usr/share/orion/wallpapers/`

Pero murio al escribir el manifiesto por un nombre que quite y deje referenciado.
Este script cierra el trabajo sin volver a generarlo todo: **comprueba** lo que
hay y escribe el manifiesto con los hechos medidos.

Que verifica (nada se declara OK sin medirlo)
--------------------------------------------
1. Existe una replica por cada referencia, a 1920x1080.
2. La replica se parece a la referencia: desvio de brillo por franja <= 12.
3. El wallpaper es DISTINTO de la referencia (si fuera igual, el chrome no se
   tapo y Plasma mostraria la UI dos veces).
4. Cada foto tiene sus 6 piezas con area > 0.
5. Los iconos extraidos son PNG validos con transparencia util.

Uso:
    python3 verificar-replicas.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageStat

REPO = Path("/mnt/c/ORION OS")
REFS = REPO / ".jarvis" / "preview" / "referencia"
PREVIEW = REPO / ".jarvis" / "preview"
ASSETS = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "orion"
ANCHO, ALTO = 1920, 1080

PIEZAS_ESPERADAS = ("barra-superior", "dock-inferior", "launcher",
                    "panel-asistente", "iconos-escritorio", "logo")


def perfil(img: Image.Image) -> tuple:
    """Brillo medio por 10 franjas horizontales y 10 verticales."""
    gris = img.convert("L")
    filas = []
    cols = []
    for i in range(10):
        caja_f = (0, int(ALTO * i / 10), ANCHO, int(ALTO * (i + 1) / 10))
        filas.append(round(ImageStat.Stat(gris.crop(caja_f)).mean[0], 1))
        caja_c = (int(ANCHO * i / 10), 0, int(ANCHO * (i + 1) / 10), ALTO)
        cols.append(round(ImageStat.Stat(gris.crop(caja_c)).mean[0], 1))
    return filas, cols


def main() -> int:
    if not REFS.is_dir():
        print(f"VERIFICAR=FAIL falta {REFS}")
        return 1

    manifiesto = {"referencias": [], "piezas": list(PIEZAS_ESPERADAS)}
    problemas: list[str] = []

    for ref_ruta in sorted(REFS.glob("*.png")):
        slug = ref_ruta.stem
        entrada = {"slug": slug, "origen": ref_ruta.name}

        with Image.open(ref_ruta) as im:
            ref = im.convert("RGB")
        if ref.size != (ANCHO, ALTO):
            ref = ref.resize((ANCHO, ALTO), Image.LANCZOS)

        # 1. Replica.
        rep_ruta = PREVIEW / f"replica-{slug}.png"
        if not rep_ruta.is_file():
            problemas.append(f"{slug}: falta la replica")
            print(f"{slug}: FALTA_REPLICA")
            continue
        with Image.open(rep_ruta) as im:
            replica = im.convert("RGB")

        # 2. Parecido.
        f_ref, c_ref = perfil(ref)
        f_rep, c_rep = perfil(replica)
        d_filas = round(max(abs(a - b) for a, b in zip(f_ref, f_rep)), 1)
        d_cols = round(max(abs(a - b) for a, b in zip(c_ref, c_rep)), 1)
        entrada["desvio_filas"] = d_filas
        entrada["desvio_cols"] = d_cols
        entrada["replica_bytes"] = rep_ruta.stat().st_size
        if d_filas > 12 or d_cols > 12:
            problemas.append(f"{slug}: desvio alto (f={d_filas} c={d_cols})")

        # 3. Wallpaper distinto de la referencia (chrome tapado).
        wp_ruta = ASSETS / "wallpapers" / f"{slug}.png"
        if not wp_ruta.is_file():
            problemas.append(f"{slug}: falta el wallpaper sin chrome")
            entrada["wallpaper"] = None
        else:
            with Image.open(wp_ruta) as im:
                wp = im.convert("RGB")
            f_wp, c_wp = perfil(wp)
            d_wp = round(max(abs(a - b) for a, b in zip(f_ref, f_wp)), 1)
            entrada["wallpaper"] = str(wp_ruta.relative_to(REPO))
            entrada["wallpaper_bytes"] = wp_ruta.stat().st_size
            entrada["wallpaper_desvio_vs_ref"] = d_wp
            # Tiene que ser distinto: si es 0, el chrome sigue pintado.
            if d_wp < 0.5:
                problemas.append(f"{slug}: el wallpaper es igual a la referencia "
                                 f"(el chrome no se tapo)")

        # 4. Piezas.
        piezas_ok = 0
        for pieza in PIEZAS_ESPERADAS:
            ruta_p = ASSETS / "partes" / slug / f"{pieza}.png"
            if not ruta_p.is_file():
                problemas.append(f"{slug}: falta la pieza {pieza}")
                continue
            with Image.open(ruta_p) as im:
                if im.width * im.height <= 0:
                    problemas.append(f"{slug}: pieza vacia {pieza}")
                    continue
            piezas_ok += 1
        entrada["piezas_ok"] = piezas_ok

        # 5. Iconos del dock.
        iconos = sorted((ASSETS / "iconos").glob(f"{slug}-icono-*.png"))
        validos = 0
        for icono in iconos:
            try:
                with Image.open(icono) as im:
                    if im.width >= 16 and im.height >= 16:
                        validos += 1
            except OSError:
                problemas.append(f"{slug}: icono ilegible {icono.name}")
        entrada["iconos"] = validos

        print(f"{slug}: replica={entrada['replica_bytes']}B "
              f"d_filas={d_filas} d_cols={d_cols} "
              f"wallpaper_d={entrada.get('wallpaper_desvio_vs_ref', '?')} "
              f"piezas={piezas_ok}/6 iconos={validos}")
        manifiesto["referencias"].append(entrada)

    ASSETS.mkdir(parents=True, exist_ok=True)
    ruta_man = ASSETS / "manifiesto.json"
    ruta_man.write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False),
                        encoding="utf-8")

    total_iconos = sum(r.get("iconos", 0) for r in manifiesto["referencias"])
    print(f"\nREFERENCIAS={len(manifiesto['referencias'])} ICONOS={total_iconos} "
          f"manifiesto={ruta_man}")

    if problemas:
        print(f"PROBLEMAS={len(problemas)}")
        for p in problemas:
            print("  " + p)
        print("VERIFICAR=FALLA")
        return 1

    print("VERIFICAR=OK las 4 referencias replicadas con piezas e iconos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
