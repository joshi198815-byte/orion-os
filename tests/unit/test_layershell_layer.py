"""La capa del escritorio: default y por qué es configurable.

Fallo medido el 2026-12-13, con el propio log del shell en el guest:

```
win=... visible=1 expuesta=0 geo=1280x800+0+0 pantalla=Virtual-1 titulo=ORION Desktop
qml: wallpaper source=.../ORION_OS_Wallpaper_1920x1080.jpg status=1 size=1920x1080
```

El wallpaper carga (`status=1`, 1920x1080), la ventana está en el output correcto
(`Virtual-1`, 1280x800), y aun así el frame sale negro puro (`lum=0.0006`). La
diferencia entre ese caso y sway (donde sí se compone) es `expuesta=0`: un
`QQuickWindow` que no está expuesta **no renderiza**.

Para separar "capa equivocada" de "el compositor no expone", la capa pasa a ser
configurable por entorno. Así una sola imagen prueba las tres variantes en vez de
reconstruir 13 min por cada hipótesis:

    ORION_DESKTOP_LAYER=bottom      (default)
    ORION_DESKTOP_LAYER=top
    ORION_DESKTOP_LAYER=background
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

    def test_el_default_es_bottom(self):
        m = re.search(
            r"LayerShellQt::Window::Layer desktopLayer\s*=\s*"
            r"LayerShellQt::Window::(\w+);",
            self.src,
        )
        self.assertIsNotNone(m, "no se declara la capa del escritorio")
        self.assertEqual(
            m.group(1),
            "LayerBottom",
            "el default volvió a Background: el compositor pinta encima y el "
            "wallpaper no se ve (medido: frame negro in-guest)",
        )

    def test_los_paneles_siguen_en_top(self):
        self.assertRegex(
            self.src,
            r"layer->setLayer\(isBackground\s*\?\s*desktopLayer\s*:\s*"
            r"LayerShellQt::Window::LayerTop\)",
            "barra y dock deben quedar en LayerTop",
        )

    def test_la_capa_es_configurable_por_entorno(self):
        # Una imagen, tres mediciones: sin esto cada hipótesis cuesta 13 min.
        self.assertIn("ORION_DESKTOP_LAYER", self.src)
        for valor in ('"top"', '"background"'):
            self.assertIn(valor, self.src, f"falta la variante {valor}")

    def test_la_medicion_queda_documentada(self):
        """Sin el número, alguien revierte a Background 'porque es lo canónico'."""
        self.assertIn("expuesta=0", self.src)
        self.assertIn("lum=0.0006", self.src)

    def test_solo_el_rol_de_escritorio_usa_la_variable(self):
        # exclusiveZone < 0 identifica al escritorio; el resto es LayerTop fijo.
        self.assertIn("const bool isBackground = (exclusiveZone < 0);", self.src)


class ContrasteConElMedidorTest(unittest.TestCase):
    """El aislador de sway es lo que prueba que el shell pinta."""

    def test_existe_el_aislador_de_composicion(self):
        script = ROOT / "tools" / "lab" / "check-composicion-sway.sh"
        self.assertTrue(script.is_file(), "falta el aislador de composición")
        src = script.read_text(encoding="utf-8")
        self.assertIn("measure-frame.py", src)
        self.assertIn("grim", src)


if __name__ == "__main__":
    unittest.main()
