"""Contrato del teclado latinoamericano en la sesion grafica.

Hueco medido: `etc/vconsole.conf` fijaba la consola (`KEYMAP=la-latin1`) pero
no habia `etc/X11/xorg.conf.d/00-keyboard.conf` ni `kxkbrc`, asi que la sesion
Wayland (KWin lee el layout del sistema / de kxkbrc) arrancaba en `us`: el
usuario escribia en espanol con teclado ingles. Los tests existentes solo
miraban vconsole.conf.
"""

import configparser
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
KEYBOARD = AIROOT / "etc" / "X11" / "xorg.conf.d" / "00-keyboard.conf"
KXKB_SKEL = AIROOT / "etc" / "skel" / ".config" / "kxkbrc"
KXKB_ROOT = AIROOT / "root" / ".config" / "kxkbrc"
VCONSOLE = AIROOT / "etc" / "vconsole.conf"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TecladoGraficoTest(unittest.TestCase):
    def test_x11_keyboard_conf_existe_y_es_latam(self):
        self.assertTrue(KEYBOARD.is_file(), "falta etc/X11/xorg.conf.d/00-keyboard.conf")
        texto = leer(KEYBOARD)
        self.assertRegex(texto, r'Option\s+"XkbLayout"\s+"latam"')
        self.assertRegex(texto, r'Section\s+"InputClass"')
        self.assertRegex(texto, r'MatchIsKeyboard\s+"on"')

    def test_kxkbrc_usa_el_mismo_layout_que_la_consola(self):
        self.assertTrue(KXKB_SKEL.is_file(), "falta etc/skel/.config/kxkbrc")
        texto = leer(KXKB_SKEL)
        self.assertRegex(texto, r"(?m)^LayoutList=latam$")
        self.assertRegex(texto, r"(?m)^Use=true$")
        self.assertRegex(texto, r"(?m)^Model=pc105$")

    def test_consola_y_sesion_no_se_contradicen(self):
        """vconsole dice la-latin1: el layout grafico equivalente es `latam`."""
        consola = leer(VCONSOLE)
        self.assertRegex(consola, r"(?m)^KEYMAP=la-latin1$")
        self.assertIn('"latam"', leer(KEYBOARD))
        self.assertIn("LayoutList=latam", leer(KXKB_SKEL))

    def test_root_tiene_el_mismo_kxkbrc_que_skel(self):
        self.assertTrue(KXKB_ROOT.is_file(), "falta root/.config/kxkbrc")
        self.assertEqual(leer(KXKB_ROOT), leer(KXKB_SKEL),
                         "el live (root) y el usuario nuevo deben escribir igual")

    def test_kxkbrc_es_ini_valido(self):
        parser = configparser.ConfigParser(strict=False)
        parser.optionxform = str
        parser.read_string(leer(KXKB_SKEL))
        self.assertTrue(parser.has_section("Layout"))
        self.assertEqual(parser.get("Layout", "LayoutList"), "latam")


if __name__ == "__main__":
    unittest.main()
