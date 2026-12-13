"""Decisión de diseño: el shell es la ÚNICA fuente del fondo del escritorio.

Fallo medido el 2026-12-13: en el guest (KWin) el escritorio salía **negro**
aunque el `Image` del fondo estaba en `status=Ready` con la imagen de 1920x1080 y
la ventana `ORION Desktop` mapeada (`visible=1 expuesta=1`). Con el mismo binario
y los mismos assets, sway/pixman compone el escritorio completo.

La causa: el rol de escritorio se configuraba en la capa `Background`, que es la
que el compositor reserva para pintar **su propio** relleno. Como ORION no corre
plasmashell, KWin pinta ahí su color de limpieza y tapa el wallpaper.

Decisión (esta pasada): el escritorio del shell va a `LayerBottom`, por encima de
ese relleno y por debajo de barra, dock y ventanas. Una sola fuente de fondo: la
del shell. Estos casos fijan la decisión para que no vuelva a `Background`.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAYERSHELL = ROOT / "desktop" / "shell" / "orion-shell" / "src" / "layershell.cpp"


class CapaDelEscritorioTest(unittest.TestCase):
    def setUp(self):
        self.src = LAYERSHELL.read_text(encoding="utf-8")

    def test_el_escritorio_usa_layer_bottom(self):
        m = re.search(
            r"layer->setLayer\(isBackground\s*\?\s*LayerShellQt::Window::(\w+)\s*:\s*"
            r"LayerShellQt::Window::(\w+)\)",
            self.src,
        )
        self.assertIsNotNone(m, "no se encuentra la elección de capa")
        self.assertEqual(
            m.group(1),
            "LayerBottom",
            "el escritorio volvió a LayerBackground: el compositor pinta encima "
            "y el wallpaper no se ve (medido: frame negro in-guest)",
        )
        self.assertEqual(m.group(2), "LayerTop", "los paneles deben seguir en LayerTop")

    def test_la_decision_queda_documentada(self):
        # Sin el porqué y el número, alguien "corrige" a Background y el bug vuelve.
        self.assertIn("unica fuente de fondo", self.src)
        self.assertIn("LayerBottom", self.src)
        self.assertIn("plasmashell", self.src)

    def test_barra_y_dock_siguen_sin_reservar_fondo(self):
        # Sólo el rol con exclusiveZone<0 es el escritorio; el resto es LayerTop.
        self.assertIn("const bool isBackground = (exclusiveZone < 0);", self.src)


class ContrasteConElMedidorTest(unittest.TestCase):
    """El medidor de sway es la prueba de que el shell pinta (no el compositor)."""

    def test_existe_el_aislador_de_composicion(self):
        script = ROOT / "tools" / "lab" / "check-composicion-sway.sh"
        self.assertTrue(script.is_file(), "falta el aislador de composición")
        src = script.read_text(encoding="utf-8")
        # El veredicto lo calcula measure-frame.py (sin Pillow) sobre los píxeles;
        # el aislador sólo lo invoca tras capturar con grim.
        self.assertIn("measure-frame.py", src)
        self.assertIn("grim", src)


if __name__ == "__main__":
    unittest.main()
