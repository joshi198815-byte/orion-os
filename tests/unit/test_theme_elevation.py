"""T2.2: radios y elevación salen de Theme, no de literales por panel.

Por que existe: el diff visual (T2.1) mide color/densidad sobre píxeles, pero
los radios y las sombras de los paneles flotantes no se pueden leer de forma
fiable en capturas planas y semitransparentes (ver
`docs/roadmap/T2.2-RADIOS-Y-ELEVACION.md`: el instrumento `widget-diff.py`
devuelve `no-detectado` en vez de inventar un radio). Lo que sí es
determinista es la fuente: cada `radius` sale de un token de `Theme.qml`.

Estos casos fijan ese contrato:
1. Ningún QML del shell usa un radio literal (`radius: 8`).
2. Los tokens de elevación existen y derivan de `scale()`.
3. `OrionSurface` declara el radio del panel desde Theme (no constante).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
THEME = SHELL / "Theme.qml"

# Radios permitidos sin token: los que son geometría (círculo) o cero.
ALLOWED = re.compile(r"radius:\s*(0|width\s*/\s*2|height\s*/\s*2|parent\.height\s*/\s*2)\b")

RADIUS_LITERAL = re.compile(r"radius:\s*(\d+(?:\.\d+)?)\s*$", re.MULTILINE)


class NoLiteralRadiusTest(unittest.TestCase):
    def test_shell_no_usa_radios_literales(self) -> None:
        ofensas = []
        for qml in sorted(SHELL.glob("*.qml")):
            texto = qml.read_text(encoding="utf-8")
            for m in RADIUS_LITERAL.finditer(texto):
                if ALLOWED.match(m.group(0).strip()):
                    continue
                linea = texto[: m.start()].count("\n") + 1
                ofensas.append(f"{qml.name}:{linea} radio literal {m.group(1)}")
        self.assertEqual(ofensas, [], "radios literales: " + "; ".join(ofensas))

    def test_theme_declara_radios(self) -> None:
        texto = THEME.read_text(encoding="utf-8")
        self.assertIn("cornerRadius", texto)
        self.assertIn("panelRadius", texto)


class ElevationTokensTest(unittest.TestCase):
    TOKENS = (
        "shadowBlurSmall",
        "shadowBlurLarge",
        "shadowOpacitySmall",
        "shadowOpacityLarge",
        "shadowOffsetY",
        "surfaceBorderWidth",
    )

    def setUp(self) -> None:
        self.texto = THEME.read_text(encoding="utf-8")

    def test_tokens_declarados(self) -> None:
        for token in self.TOKENS:
            self.assertRegex(
                self.texto,
                r"readonly\s+property\s+(?:int|real)\s+" + token + r"\s*:",
                f"falta el token {token} en Theme.qml",
            )

    def test_blur_deriva_de_scale(self) -> None:
        for token in ("shadowBlurSmall", "shadowBlurLarge", "shadowOffsetY"):
            m = re.search(
                r"readonly\s+property\s+int\s+" + token + r"\s*:\s*(.+)$",
                self.texto,
                re.MULTILINE,
            )
            self.assertIsNotNone(m, token)
            self.assertIn("scale(", m.group(1), f"{token} no escala con uiScale")

    def test_opacidades_en_rango(self) -> None:
        for token in ("shadowOpacitySmall", "shadowOpacityLarge"):
            m = re.search(
                r"readonly\s+property\s+real\s+" + token + r"\s*:\s*([0-9.]+)",
                self.texto,
            )
            self.assertIsNotNone(m, token)
            valor = float(m.group(1))
            self.assertGreater(valor, 0.0, f"{token} no puede ser 0")
            self.assertLessEqual(valor, 1.0, f"{token} fuera de rango")


class SurfaceUsesTokensTest(unittest.TestCase):
    def test_surface_radius_viene_de_theme(self) -> None:
        texto = (SHELL / "OrionSurface.qml").read_text(encoding="utf-8")
        self.assertIn("radius: Theme.panelRadius", texto)
        self.assertIn("border.width: Theme.surfaceBorderWidth", texto)


if __name__ == "__main__":
    unittest.main()
