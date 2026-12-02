"""ORION OS — contrato del sistema de diseño compartido (P2).

La identidad visual no puede vivir copiada en cada panel: antes cada archivo
repetia su propio `IconButton`, `DockButton`, `StatusPill`, `SliderRow` y
`MenuAction`, con radios, paddings y glifos que podian divergir. Contrato:

  * `Theme.qml` publica paleta, tipografia, medidas derivadas del output y la
    iconografia semantica (`Theme.glyph.*`).
  * Los componentes compartidos existen, se empaquetan en el modulo y son los
    que usan los paneles.
  * Ningun panel vuelve a declarar un componente local que ya es compartido.
  * Ningun panel escribe un glifo de estado suelto: usa Theme.glyph.

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"

# Componentes del sistema de diseno y quien los usa.
SHARED = [
    "OrionSurface.qml",
    "OrionIcon.qml",
    "OrionIconButton.qml",
    "OrionStatusPill.qml",
    "OrionTextField.qml",
    "OrionMenuRow.qml",
    "OrionSliderRow.qml",
    "OrionChip.qml",
]

PANELS = [
    "Main.qml",
    "TopBar.qml",
    "Dock.qml",
    "Launcher.qml",
    "SessionMenu.qml",
    "QuickSettings.qml",
    "NotificationCenter.qml",
    "LockScreen.qml",
    "OrionPanel.qml",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class ThemeTokensTest(unittest.TestCase):
    """Paleta, tipografia, medidas e iconografia viven en Theme.qml."""

    def setUp(self):
        self.theme = read(SHELL / "Theme.qml")

    def test_palette_and_font_are_tokens(self):
        for token in ("midnight", "deepSpace", "electricBlue", "iceCyan",
                      "orionViolet", "text", "muted", "danger", "panelBackground",
                      "hoverFill", "activeFill", "divider", "fontFamily",
                      "fontSizeXs", "fontSizeM", "fontSizeL"):
            self.assertIn(token, self.theme, f"falta el token {token} en Theme.qml")

    def test_semantic_iconography(self):
        self.assertIn("readonly property QtObject glyph: QtObject", self.theme)
        for name in ("apps", "menu", "network", "audio", "muted", "battery",
                     "charging", "bell", "power", "orion", "favorite", "close",
                     "workspace", "brightness"):
            self.assertRegex(
                self.theme,
                r"readonly property string %s:\s*\"" % name,
                f"falta Theme.glyph.{name}",
            )

    def test_semantic_measures_derive_from_scale(self):
        for token in ("rowHeight", "titleSize"):
            line = next((l for l in self.theme.splitlines()
                         if "property int %s" % token in l), None)
            self.assertIsNotNone(line, f"{token} no esta en Theme.qml")
            self.assertIn("scale(", line, f"{token} debe derivarse con scale()")


class SharedComponentsTest(unittest.TestCase):
    """Los componentes existen, estan empaquetados y usan tokens."""

    def setUp(self):
        self.cmake = read(SHELL / "CMakeLists.txt")

    def test_components_exist_and_are_bundled(self):
        for name in SHARED:
            self.assertTrue((SHELL / name).exists(), f"falta {name}")
            self.assertIn(name, self.cmake, f"{name} no esta en QML_FILES")

    def test_components_use_theme_tokens(self):
        pattern = re.compile(r"\bwidth:\s*(\d{3,})\b")
        for name in SHARED:
            text = read(SHELL / name)
            self.assertIn("import Orion.Shell", text, f"{name} no importa el modulo")
            self.assertEqual(pattern.findall(text), [],
                             f"{name} fija anchos absolutos")

    def test_surface_is_the_single_panel_background(self):
        surface = read(SHELL / "OrionSurface.qml")
        self.assertIn("radius: Theme.panelRadius", surface)
        self.assertIn("color: Theme.panelBackground", surface)
        self.assertIn("border.color: Theme.divider", surface)
        for panel in ("Launcher.qml", "SessionMenu.qml", "QuickSettings.qml",
                      "NotificationCenter.qml", "OrionPanel.qml", "Dock.qml"):
            text = read(SHELL / panel)
            self.assertIsNotNone(
                re.search(r"(?m)^OrionSurface\s*\{", text),
                f"{panel} no usa OrionSurface como raiz",
            )


class NoLocalDuplicatesTest(unittest.TestCase):
    """Ningun panel redefine un componente que ya es compartido."""

    def test_no_local_component_copies(self):
        forbidden = {
            "TopBar.qml": ("component IconButton", "component StatusPill"),
            "Dock.qml": ("component DockButton",),
            "QuickSettings.qml": ("component SliderRow",),
            "SessionMenu.qml": ("component MenuAction",),
        }
        for panel, markers in forbidden.items():
            text = read(SHELL / panel)
            for marker in markers:
                self.assertNotIn(marker, text,
                                 f"{panel} todavia declara {marker} en lugar de usar el compartido")

    def test_panels_use_shared_buttons(self):
        self.assertIn("OrionIconButton", read(SHELL / "TopBar.qml"))
        self.assertIn("OrionStatusPill", read(SHELL / "TopBar.qml"))
        self.assertIn("OrionIconButton", read(SHELL / "Dock.qml"))
        self.assertIn("OrionSliderRow", read(SHELL / "QuickSettings.qml"))
        self.assertIn("OrionMenuRow", read(SHELL / "SessionMenu.qml"))
        self.assertIn("OrionTextField", read(SHELL / "Launcher.qml"))
        self.assertIn("OrionTextField", read(SHELL / "LockScreen.qml"))
        self.assertIn("OrionChip", read(SHELL / "Launcher.qml"))

    def test_no_raw_status_glyphs_in_panels(self):
        # Los glifos de estado se escriben una sola vez (Theme.qml). Un panel que
        # vuelve a pegar "\u25B2" se desincroniza del sistema de diseno.
        for panel in ("TopBar.qml", "Dock.qml", "QuickSettings.qml"):
            text = read(SHELL / panel)
            self.assertNotIn('\\u25B2', text, f"{panel} escribe el glifo de red a mano")
            self.assertNotIn('\\u23FB', text, f"{panel} escribe el glifo de sesion a mano")


if __name__ == "__main__":
    unittest.main()
