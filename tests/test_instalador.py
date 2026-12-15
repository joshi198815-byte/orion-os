"""Contrato del instalador de ORION OS y de las referencias de lanzadores.

Dos cosas que estaban rotas y fija este archivo:

1. No habia forma de instalar desde el menu: archinstall esta en
   packages.x86_64 (TUI, necesita root) pero el live entra como usuario normal
   `orion`. Ahora hay `orion-instalar` + su .desktop.
2. Referencias muertas: el menu ORION y los lanzadores del dock apuntaban a
   org.kde.discover.desktop y vlc.desktop, y ni `discover` ni `vlc` estaban en
   packages.x86_64. El icono aparecia y no abria nada. El test recorre TODAS
   las apps que nombra el menu y exige que resuelvan.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
INSTALAR = AIROOT / "usr" / "local" / "bin" / "orion-instalar"
DESKTOP = AIROOT / "usr" / "share" / "applications" / "orion-instalar.desktop"
MOTD = AIROOT / "etc" / "motd"
MENU = (AIROOT / "usr" / "share" / "plasma" / "plasmoids" /
        "org.orion.menu" / "contents" / "ui" / "main.qml")

# .desktop -> paquete de Arch que lo provee (o None si lo trae el perfil)
PROVEEDOR = {
    "firefox.desktop": "firefox",
    "org.kde.discover.desktop": "discover",
    "org.kde.konsole.desktop": "konsole",
    "org.kde.dolphin.desktop": "dolphin",
    "systemsettings.desktop": "plasma-desktop",
    "vlc.desktop": "vlc",
    "orion-asistente.desktop": None,
    "org.kde.plasma.emojier.desktop": "plasma-desktop",
}


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def paquetes() -> set:
    return {
        l.strip()
        for l in leer(PAQUETES).splitlines()
        if l.strip() and not l.strip().startswith("#")
    }


class InstaladorTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(INSTALAR)

    def test_existe_y_declara_permiso_de_ejecucion(self):
        self.assertTrue(INSTALAR.is_file(), "falta /usr/local/bin/orion-instalar")
        profiledef = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-instalar"]="0:0:755"', profiledef)

    def test_lanza_archinstall(self):
        self.assertIn("archinstall", self.texto)
        self.assertRegex(self.texto, r"(?m)^exec archinstall")

    def test_no_falla_si_archinstall_no_esta(self):
        """Sin el paquete tiene que decir el motivo, no romper el escritorio."""
        self.assertRegex(self.texto, r"command -v archinstall")

    def test_se_eleva_con_sudo_sin_clave_en_el_live(self):
        """El live entra como `orion`; archinstall necesita root."""
        self.assertIn("sudo -n", self.texto)
        self.assertRegex(self.texto, r'sudo -n /usr/local/bin/orion-instalar')

    def test_se_niega_fuera_del_live(self):
        """En un sistema ya instalado archinstall partiria el disco en uso."""
        self.assertIn("archisobasedir", self.texto)
        self.assertIn("no_es_live", self.texto)

    def test_avisa_si_no_hay_red_antes_de_empezar(self):
        self.assertIn("sin_red", self.texto)
        self.assertRegex(self.texto, r"ip route")

    def test_el_entry_abre_una_terminal_porque_es_tui(self):
        self.assertTrue(DESKTOP.is_file(), "falta orion-instalar.desktop")
        texto = leer(DESKTOP)
        self.assertIn("Exec=", texto)
        self.assertIn("orion-instalar", texto)
        self.assertIn("konsole", texto, "archinstall es TUI: necesita terminal")
        self.assertIn("Icon=", texto)

    def test_el_motd_dice_como_instalar(self):
        self.assertTrue(MOTD.is_file(), "falta /etc/motd")
        texto = leer(MOTD)
        self.assertIn("orion-instalar", texto)
        self.assertIn("ORION OS", texto)


class ReferenciasDeLanzadoresTest(unittest.TestCase):
    """Ningun lanzador puede apuntar a una app que no existe en la imagen."""

    def _apps_del_menu(self):
        texto = leer(MENU)
        return set(re.findall(r'app:\s*"([\w.\-]+\.desktop)"', texto))

    def test_el_menu_nombra_aplicaciones(self):
        apps = self._apps_del_menu()
        self.assertGreaterEqual(len(apps), 4, "no se encontraron apps en el menu")

    def test_cada_app_del_menu_resuelve_en_la_imagen(self):
        paq = paquetes()
        faltan = []
        for app in sorted(self._apps_del_menu()):
            propio = AIROOT / "usr" / "share" / "applications" / app
            if propio.is_file():
                continue
            proveedor = PROVEEDOR.get(app)
            if proveedor is None or proveedor not in paq:
                faltan.append(app)
        self.assertEqual(faltan, [], "apps del menu sin paquete ni .desktop en el perfil")

    def test_los_lanzadores_del_dock_estan_cubiertos_por_paquetes(self):
        appsrc = leer(AIROOT / "etc" / "skel" / ".config" /
                      "plasma-org.kde.plasma.desktop-appletsrc")
        m = re.search(r"(?m)^launchers=(.+)$", appsrc)
        self.assertIsNotNone(m, "el dock no declara launchers")
        paq = paquetes()
        faltan = []
        for item in m.group(1).split(","):
            app = item.split(":", 1)[-1].strip()
            if not app:
                continue
            if (AIROOT / "usr" / "share" / "applications" / app).is_file():
                continue
            proveedor = PROVEEDOR.get(app)
            if proveedor is None or proveedor not in paq:
                faltan.append(app)
        self.assertEqual(faltan, [], "lanzadores del dock sin respaldo en la imagen")


if __name__ == "__main__":
    unittest.main()
