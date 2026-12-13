"""El escritorio (rol Background) tiene que configurarse con keyboard=false.

Evidencia in-guest registrada en `layershell_qml.h:37-43`: las superficies que se
configuran con `keyboard=1` **nunca llegan a pantalla**, mientras barra, dock y
toast —las tres con `keyboard=0`— se pintan siempre.

Síntoma medido el 2026-12-13 (frame del escritorio): el `Image` del fondo en
`status=Ready size=1920x1080`, la ventana del escritorio con `visible=true
geo=1280x800`, y el frame **negro** (lum 0.0006) salvo barra superior y dock. No
era el wallpaper: era la superficie del escritorio sin componer.

Estos casos fijan el contrato sin QML runtime.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "desktop" / "shell" / "orion-shell" / "src" / "layershell_qml.cpp"
HDR = ROOT / "desktop" / "shell" / "orion-shell" / "src" / "layershell_qml.h"


class BackgroundComposicionTest(unittest.TestCase):
    def setUp(self):
        self.src = SRC.read_text(encoding="utf-8")

    def test_background_se_configura_con_keyboard_false(self):
        m = re.search(
            r"if \(role == Background\) \{\s*"
            r"orion::layershell::configure\(quickWindow, kAnchorsFull, -1, (\w+)\);",
            self.src,
        )
        self.assertIsNotNone(m, "no hay configuración explícita para el rol Background")
        self.assertEqual(
            m.group(1),
            "false",
            "Background con keyboard=true no se compone (medición in-guest)",
        )

    def test_background_se_configura_antes_del_switch(self):
        # Debe valer para cualquier rama: si se deja al switch, una rama nueva
        # puede volver a activar el teclado y el escritorio vuelve a negro.
        pos_bg = self.src.index("if (role == Background)")
        pos_switch = self.src.index("switch (role)")
        self.assertLess(pos_bg, pos_switch)

    def test_background_sin_reserva_de_zona(self):
        bloque = self.src[self.src.index("if (role == Background)"):]
        bloque = bloque[: bloque.index("}")]
        self.assertIn("-1", bloque, "el escritorio no debe reservar zona exclusiva")

    def test_la_medicion_queda_documentada(self):
        """Sin la evidencia, alguien 'arregla' el keyboard y el bug vuelve."""
        self.assertIn("keyboard=1", self.src + HDR.read_text(encoding="utf-8"))
        self.assertIn("nunca", (self.src + HDR.read_text(encoding="utf-8")).lower())


class SuperficiesQueSiSePintanTest(unittest.TestCase):
    """Barra, dock y toast son la referencia de 'esto sí se compone'."""

    def test_paneles_siguen_sin_teclado(self):
        src = SRC.read_text(encoding="utf-8")
        for rol in ("kAnchorsTop", "kAnchorsBottom"):
            for m in re.finditer(re.escape(rol) + r",\s*[^,]+,\s*(\w+)\)", src):
                self.assertEqual(
                    m.group(1),
                    "false",
                    f"{rol} dejó de configurarse con keyboard=false",
                )


if __name__ == "__main__":
    unittest.main()
