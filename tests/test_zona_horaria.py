"""Contrato de la zona horaria del live.

El ISO es archiso y trae UTC: en la captura del escritorio el reloj de la barra
marcaba 2:20 A.M. cuando en Argentina eran las 00:20 (UTC vs ART). ORION usa
locale es_AR y teclado latam, asi que la zona va con el mismo criterio:
America/Argentina/Buenos_Aires.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
LIVE_SETUP = AIROOT / "usr" / "local" / "bin" / "orion-live-setup"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ZonaHorariaTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(LIVE_SETUP)

    def test_el_live_fija_la_zona(self):
        self.assertIn("America/Argentina/Buenos_Aires", self.texto)

    def test_usa_timedatectl_si_esta(self):
        self.assertRegex(self.texto, r"timedatectl set-timezone")

    def test_tiene_fallback_sin_timedatectl(self):
        """Si systemd-timedated no responde, copia el zoneinfo a /etc/localtime."""
        self.assertIn("/usr/share/zoneinfo/", self.texto)
        self.assertIn("/etc/localtime", self.texto)

    def test_la_zona_acompana_al_locale_espanol(self):
        locale = leer(AIROOT / "etc" / "locale.conf")
        self.assertRegex(locale, r"(?m)^LANG=es_AR\.UTF-8$")
        self.assertIn("America/Argentina/", self.texto)

    def test_no_fija_la_zona_por_symlink_versionado(self):
        """git no versiona symlinks en este repo: /etc/localtime se toca en vivo."""
        self.assertFalse((AIROOT / "etc" / "localtime").is_symlink())


if __name__ == "__main__":
    unittest.main()
