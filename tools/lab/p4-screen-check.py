"""Verifica la evidencia P4: la captura de pantalla completa debe tener varios
colores (no un fondo plano) y la app real debe figurar en el diario del shell.

Por que existe: un PNG que existe no prueba nada. Si grabWindow(0) devolvio una
pantalla en blanco o el Dock no aparece, el archivo pesa poco y tiene un solo
color; este script lo dice con numeros en vez de "se ve bien".

Uso: python3 tools/lab/p4-screen-check.py [dir-capturas] [log-shell]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    print("PIL_FALTA")
    raise SystemExit(2)

SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/var/tmp/p4-shots")
LOG = Path(sys.argv[2] if len(sys.argv) > 2 else "/var/tmp/orion-x11.log")


def distinct_colors(path: Path) -> tuple[tuple[int, int], int]:
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        # getcolors(maxcolors) devuelve None si supera el tope: eso ya es senal
        # de imagen rica, asi que se cuenta como "muchos".
        colors = rgb.getcolors(1 << 20)
        return rgb.size, (len(colors) if colors else 1 << 20)


def main() -> int:
    if not SHOTS.is_dir():
        print(f"SHOTS_FALTA={SHOTS}")
        return 2

    pantalla = sorted(SHOTS.glob("*-pantalla.png"))
    dock = sorted(SHOTS.glob("*-orion-dock.png"))

    print(f"dir={SHOTS} pantallas={len(pantalla)} docks={len(dock)}")
    for path in pantalla:
        size, colors = distinct_colors(path)
        print(f"  {path.name} {size[0]}x{size[1]} colores={colors}")

    app = None
    if LOG.is_file():
        for line in LOG.read_text(errors="replace").splitlines():
            match = re.search(r"captura: app real=(\S+)", line)
            if match:
                app = match.group(1)
        print(f"app_real={app or 'DESCONOCIDA'}")

    verdict = "SIN_CAPTURA"
    if pantalla:
        size, colors = distinct_colors(pantalla[-1])
        if size[0] >= 1024 and colors > 64:
            verdict = "PANTALLA_REAL"
        else:
            verdict = "PANTALLA_PLANA"
    print(f"P4_SCREEN={verdict}")

    if app in (None, "DESCONOCIDA", "NINGUNA"):
        print("P4_APP=AUSENTE")
        return 1
    if verdict != "PANTALLA_REAL":
        return 1
    print(f"P4_APP={app}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
