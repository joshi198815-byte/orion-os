"""Compone una vista de ORION como se ve en pantalla.

Cada PNG de docs/evidence/live/ es UNA superficie capturada por separado
(grabSurfaces en main.cpp): el escritorio no incluye barra ni dock porque son
ventanas distintas. Esta vista los apila en el orden real de un escritorio
1280x800 para que se pueda ver el conjunto.

Uso: python tools/development/compose-live-view.py
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("PIL_FALTA")
    raise SystemExit(1)

LIVE = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "live"
W, H = 1280, 800


def open_png(name: str) -> Image.Image | None:
    path = LIVE / name
    if not path.is_file():
        print(f"  falta {name}")
        return None
    return Image.open(path).convert("RGBA")


def compose(base_name: str, out_name: str) -> bool:
    desktop = open_png(base_name)
    if desktop is None:
        return False
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    canvas.alpha_composite(desktop.resize((W, H)))

    top = open_png("01-escritorio-orion-top-bar.png")
    if top is not None:
        canvas.alpha_composite(top.resize((W, top.height)))

    dock = open_png("01-escritorio-orion-dock.png")
    if dock is not None:
        # El dock va centrado abajo, a 16px del borde como en Dock.qml.
        dw, dh = dock.width, dock.height
        canvas.alpha_composite(dock, ((W - dw) // 2, H - dh - 16))

    canvas.convert("RGB").save(LIVE / out_name)
    print(f"  {out_name}")
    return True


def main() -> int:
    print("componiendo:")
    ok = compose("01-escritorio-orion-desktop.png", "escritorio-completo.png")
    ok &= compose("02-menu-orion-orion-desktop.png",
                  "escritorio-con-menu.png")
    print("COMPOSE=" + ("OK" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
