"""Contrato de paridad visual de la barra superior (V2 y V4).

Referencia del usuario: `real arquitectura/Interfaz futurista de ORION OS en el
espacio.png`. En esa referencia la barra superior muestra el logotipo con el
nombre "ORION OS" a la izquierda y el reloj en dos lineas (hora grande + fecha
tenue) a la derecha.

Estos tests fijan el contrato por texto del QML, sin runtime de Qt: es el mismo
criterio que usa `test_settings_service.py` para el panel. No valida como se ve,
valida que los elementos existen y que la identidad sigue viviendo en Theme.

Medido antes del cambio (2026-12-13): `TopBar.qml` no tenia el nombre de la
marca en ningun lado y el reloj era un solo `Text` con la fecha concatenada.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
TOP_BAR = SHELL / "TopBar.qml"

# Color literal: `color: "#123456"`, `color: Qt.rgba(1,2,3,...)` esta permitido
# solo dentro de Theme.qml; la barra debe referenciar tokens.
HEX_COLOR = re.compile(r'color\s*:\s*"#')
BRAND = re.compile(r'qsTr\("ORION OS"\)')


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class MarcaEnLaBarraTest(unittest.TestCase):
    """V2: la barra muestra el nombre de la marca, no solo el simbolo."""

    def setUp(self):
        self.qml = read(TOP_BAR)

    def test_la_barra_declara_el_nombre_de_la_marca(self):
        self.assertRegex(self.qml, BRAND)
        self.assertIn('id: brandLabel', self.qml)

    def test_la_marca_usa_tokens_y_no_colores_literales(self):
        self.assertNotRegex(self.qml, HEX_COLOR)
        # El nombre debe colgar de un token del tema, no de un color suelto.
        self.assertRegex(self.qml, r"id:\s*brandLabel[\s\S]{0,200}color:\s*Theme\.\w+")

    def test_la_marca_se_oculta_en_salidas_angostas(self):
        # La barra ya tiene un umbral `compact`; la marca no puede comerse el
        # estado del sistema en 640x480.
        self.assertIn("topBar.compact", self.qml)
        self.assertRegex(self.qml, r"id:\s*brandLabel[\s\S]{0,400}visible:\s*!topBar\.compact")


class RelojEnDosLineasTest(unittest.TestCase):
    """V4: hora y fecha separadas, con la fecha en token tenue."""

    def setUp(self):
        self.qml = read(TOP_BAR)

    def test_hay_dos_etiquetas_de_reloj(self):
        self.assertIn("id: clockLabel", self.qml)
        self.assertIn("id: clockDate", self.qml)

    def test_la_hora_respeta_la_preferencia_24h(self):
        self.assertIn("Settings.time24h", self.qml)
        self.assertRegex(self.qml, r'"HH:mm"\s*:\s*"h:mm AP"')

    def test_la_fecha_no_va_concatenada_a_la_hora(self):
        # El defecto medido: `"ddd d MMM  " + fmt` dentro del mismo Text.
        self.assertNotRegex(self.qml, r'"ddd d MMM\s+"\s*\+')

    def test_la_fecha_usa_el_token_tenue(self):
        self.assertRegex(self.qml, r"id:\s*clockDate[\s\S]{0,400}color:\s*Theme\.muted")


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos de arriba tienen que poder fallar."""

    def test_el_patron_de_marca_no_matchea_texto_ajeno(self):
        self.assertIsNone(BRAND.search('text: qsTr("ORION Desktop")'))
        self.assertIsNotNone(BRAND.search('text: qsTr("ORION OS")'))

    def test_el_patron_de_color_literal_detecta_un_defecto(self):
        self.assertIsNotNone(HEX_COLOR.search('color: "#050A18"'))
        self.assertIsNone(HEX_COLOR.search("color: Theme.text"))

    def test_el_patron_de_fecha_concatenada_detecta_el_defecto_original(self):
        original = 'Qt.formatDateTime(clockTick.now, "ddd d MMM  " + fmt)'
        self.assertIsNotNone(re.search(r'"ddd d MMM\s+"\s*\+', original))


if __name__ == "__main__":
    unittest.main()
