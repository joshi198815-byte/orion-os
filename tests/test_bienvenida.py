"""Contrato de la bienvenida de primer arranque (equivalente a moonos-bienvenida).

MoonOS trae `moonos-bienvenida` + `moonos-user-setup`; ORION no tenia nada: el
usuario del live entraba al escritorio sin ninguna pista de como se usa ni de
como instalar. Esta app da eso el dia 1, UNA sola vez, y por las vias oficiales
de KDE (kdialog + kwriteconfig), sin tocar archivos a mano.
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-bienvenida"
ENTRY = AIROOT / "usr" / "share" / "applications" / "orion-bienvenida.desktop"
AUTOSTART = AIROOT / "etc" / "skel" / ".config" / "autostart" / "orion-bienvenida.desktop"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class BienvenidaTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SCRIPT)

    def test_existe_y_tiene_permiso_de_ejecucion(self):
        self.assertTrue(SCRIPT.is_file(), "falta /usr/local/bin/orion-bienvenida")
        profiledef = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-bienvenida"]="0:0:755"', profiledef)

    def test_usa_kdialog_y_kwriteconfig_de_kde(self):
        self.assertIn("kdialog", self.texto)
        self.assertIn("kwriteconfig6", self.texto)
        self.assertIn("kwriteconfig5", self.texto, "fallback si solo hay KDE 5")

    def test_se_muestra_una_sola_vez(self):
        """Sin la marca, la bienvenida aparece en cada login."""
        self.assertIn("orion-bienvenida-done", self.texto)
        self.assertRegex(self.texto, r"ya_mostrada")

    def test_no_rompe_sin_display(self):
        """Corre tambien desde SSH/consola: sin WAYLAND_DISPLAY ni DISPLAY sale."""
        self.assertIn("WAYLAND_DISPLAY", self.texto)
        self.assertIn("DISPLAY", self.texto)
        self.assertIn("sin_display", self.texto)

    def test_no_rompe_si_falta_kdialog(self):
        self.assertRegex(self.texto, r"command -v kdialog")

    def test_respeta_la_cancelacion(self):
        """Si el usuario cierra el dialogo no se marca como vista ni se aplica."""
        self.assertIn("checklist_cancelado", self.texto)
        self.assertIn("msgbox_cancelado", self.texto)

    def test_ofrece_los_ajustes_que_mas_se_cambian(self):
        for clave in ("AnimationDurationFactor", "ButtonsOnLeft", "Papirus-Dark"):
            self.assertIn(clave, self.texto, f"falta el ajuste {clave}")

    def test_el_dialogo_dice_como_instalar(self):
        self.assertIn("orion-instalar", self.texto)

    def test_tiene_entry_y_autostart(self):
        self.assertTrue(ENTRY.is_file(), "falta el .desktop de la bienvenida")
        self.assertIn("Exec=orion-bienvenida", leer(ENTRY))
        self.assertTrue(AUTOSTART.is_file(), "falta el autostart de la bienvenida")
        self.assertIn("Exec=/usr/local/bin/orion-bienvenida", leer(AUTOSTART))

    def test_el_live_la_copia_por_el_glob_de_autostart(self):
        """orion-live-setup copia etc/skel/.config/autostart/orion-*.desktop."""
        live = leer(AIROOT / "usr" / "local" / "bin" / "orion-live-setup")
        self.assertIn("orion-*.desktop", live)


if __name__ == "__main__":
    unittest.main()
