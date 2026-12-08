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


class TypographyAndControlStyleTest(unittest.TestCase):
    """T6: la fuente Inter y el estilo de QtQuick.Controls no se improvisan.

    Tres cosas tienen que ser ciertas para que la tipografia sea la misma en la
    imagen y en el laboratorio:

      1. el manifiesto de paquetes pide `fonts-inter` (paquete de la distro, no
         una copia vendorizada sin licencia);
      2. una regla fontconfig promueve `Inter` como familia por defecto, porque
         `fc-match sans-serif` devolvia Noto/DejaVu aunque Inter estuviera
         instalada (medido: ver docs/evidence/desktop-mvp/t6-fuente/);
      3. el proceso del shell fija el estilo de QtQuick.Controls, porque el
         estilo se resuelve por entorno y cambia metricas entre imagen y host.

    Y una cuarta, de no-regresion: si aparece un control nuevo sin pintar, este
    test lo delata antes de que se vea distinto en el guest.
    """

    def setUp(self):
        self.manifest = read(
            REPO / "platform" / "system-base" / "config" / "packages-graphical.txt")
        self.rule = REPO / "platform" / "system-base" / "config" / "fontconfig" \
            / "60-orion-inter.conf"
        self.build = read(REPO / "tools" / "build" / "build-base-image.sh")
        self.theme = read(SHELL / "Theme.qml")
        self.main_cpp = read(SHELL / "src" / "main.cpp")

    def test_manifest_declares_inter_font_package(self):
        # Paquete de la distro: `fonts-inter` es el nombre real (dpkg lo confirma
        # en el rootfs). Una linea comentada no cuenta.
        active = [l.strip() for l in self.manifest.splitlines()
                  if l.strip() and not l.strip().startswith("#")]
        self.assertIn("fonts-inter", active,
                      "packages-graphical.txt debe listar fonts-inter como paquete activo")
        self.assertIn("fontconfig", active,
                      "fontconfig debe ser paquete activo: sin el no hay regla que aplicar")

    def test_fontconfig_rule_promotes_inter_for_generic_sans(self):
        self.assertTrue(self.rule.is_file(),
                        "falta platform/system-base/config/fontconfig/60-orion-inter.conf")
        text = read(self.rule)
        # La familia generica tiene que empujar Inter, y con binding strong para
        # ganarle a 49-sansserif.conf.
        for generic in ("sans-serif", "sans"):
            self.assertRegex(
                text,
                r'<alias binding="strong">\s*\n\s*<family>%s</family>\s*\n\s*<prefer>\s*\n\s*<family>Inter</family>'
                % re.escape(generic),
                f"{generic} debe preferir Inter con binding=strong")
        # Fallback explicito: si Inter no esta, no se rompe la pila del brand kit.
        self.assertIn("<family>Noto Sans</family>", text)

    def test_build_installs_fontconfig_rule(self):
        self.assertIn("60-orion-inter.conf", self.build,
                      "build-base-image.sh debe instalar la regla de tipografia")
        self.assertIn("/etc/fonts/conf.d", self.build,
                      "la regla debe instalarse en /etc/fonts/conf.d del rootfs")
        # El destino del install tiene que ser el conf.d del rootfs, no el del host.
        self.assertRegex(self.build, r'ORION_FONTCONF_D="\$\{ORION_ROOTFS\}/etc/fonts/conf\.d"')
        self.assertIn('"${ORION_FONTCONF_D}/60-orion-inter.conf"', self.build)

    def test_theme_family_stack_starts_with_inter(self):
        m = re.search(r'property string fontFamily:\s*"([^"]+)"', self.theme)
        self.assertIsNotNone(m, "Theme.qml no expone fontFamily")
        stack = [s.strip() for s in m.group(1).split(",")]
        self.assertEqual(stack[0], "Inter",
                         "la primera familia de Theme.fontFamily debe ser Inter")
        self.assertIn("sans-serif", stack,
                      "la pila debe cerrar en una generica para no quedar sin fuente")

    def test_shell_pins_quick_controls_style(self):
        self.assertIn("QT_QUICK_CONTROLS_STYLE", self.main_cpp,
                      "main.cpp debe fijar el estilo de QtQuick.Controls")
        # El env se lee al crear la aplicacion: qputenv tiene que ir ANTES.
        i_env = self.main_cpp.index("QT_QUICK_CONTROLS_STYLE")
        i_app = self.main_cpp.index("QGuiApplication app(")
        self.assertLess(i_env, i_app,
                        "QT_QUICK_CONTROLS_STYLE debe fijarse antes de QGuiApplication")
        self.assertIn('QByteArrayLiteral("Basic")', self.main_cpp)

    def test_every_controls_control_paints_itself(self):
        """Los controles de QtQuick.Controls no deben aportar aspecto propio.

        El shell usa un puñado de controles y todos los pinta con tokens de
        Theme.qml. Si alguien agrega uno sin `background`/`contentItem`/`handle`,
        el estilo (Basic o el que sea) decide el aspecto y el escritorio pierde
        consistencia. Este test fija el inventario.
        """
        painted = {
            "OrionSliderRow.qml": ("Slider", "handle"),
            "OrionTextField.qml": ("TextField", "background"),
            "OrionButton.qml": ("Button", "background"),
        }
        for filename, (control, marker) in painted.items():
            text = read(SHELL / filename)
            self.assertRegex(text, r"(?m)^\s*%s\s*\{" % control,
                             f"{filename} deberia instanciar {control}")
            self.assertIn(marker, text,
                          f"{filename}: {control} sin `{marker}` propio")

    def test_no_new_unstyled_controls_appear(self):
        # Inventario de controles de QtQuick.Controls en el shell. Si aparece uno
        # nuevo, hay que pintarlo con tokens y sumarlo a la lista de arriba.
        found = {}
        for qml in sorted(SHELL.glob("*.qml")):
            if "import QtQuick.Controls" not in read(qml):
                continue
            text = read(qml)
            for control in ("Button", "Slider", "TextField", "ComboBox",
                            "Switch", "CheckBox", "Menu", "ToolButton",
                            "ProgressBar", "ItemDelegate", "SpinBox"):
                if re.search(r"(?m)^\s*%s\s*\{" % control, text):
                    found.setdefault(control, []).append(qml.name)
        # Nada de `Button` suelto: el boton de texto es OrionButton, que pinta su
        # background con tokens. Los otros dos viven en sus componentes compartidos.
        self.assertEqual(found, {
            "Button": ["OrionButton.qml"],
            "Slider": ["OrionSliderRow.qml"],
            "TextField": ["OrionTextField.qml"],
        }, f"inventario de controles cambiado: {found}")
        lock = read(SHELL / "LockScreen.qml")
        self.assertEqual(lock.count("OrionButton {"), 2,
                         "LockScreen debe usar OrionButton, no Button de QtQuick.Controls")
        self.assertNotRegex(lock, r"(?m)^\s*Button\s*\{")


if __name__ == "__main__":
    unittest.main()

