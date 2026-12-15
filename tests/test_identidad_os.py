"""Contrato de la identidad del sistema (/etc/os-release, hostname, issue).

Hueco medido: el perfil NO tenia `etc/os-release`, ni `etc/issue`, ni
`etc/hostname`. Como el ISO es archiso, `cat /etc/os-release` dentro del live
decia "Arch Linux" (lo provee el paquete `filesystem`), el login de consola
mostraba "Arch Linux" y el host se llamaba `archiso`: nada del sistema decia
ORION OS. Los tests existentes solo cubrian la identidad VISUAL (colores,
wallpapers), no la del sistema.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
OS_RELEASE = AIROOT / "etc" / "os-release"
ISSUE = AIROOT / "etc" / "issue"
HOSTNAME = AIROOT / "etc" / "hostname"
MACHINE_INFO = AIROOT / "etc" / "machine-info"
VERSION = REPO / "VERSION"
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def campos(texto: str) -> dict:
    """Lee un os-release (KEY=valor, con comillas opcionales)."""
    d = {}
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, _, v = linea.partition("=")
        d[k.strip()] = v.strip().strip('"')
    return d


class IdentidadDelSistemaTest(unittest.TestCase):
    def setUp(self):
        self.os_release = campos(leer(OS_RELEASE))
        self.version = leer(VERSION).strip()
        self.profiledef = leer(PROFILEDEF)

    def test_existe_os_release(self):
        self.assertTrue(OS_RELEASE.is_file(), "falta etc/os-release")

    def test_el_sistema_se_llama_orion_y_no_arch(self):
        self.assertEqual(self.os_release.get("NAME"), "ORION OS")
        self.assertEqual(self.os_release.get("ID"), "orion")
        self.assertNotIn("Arch", self.os_release.get("PRETTY_NAME", ""))

    def test_hereda_de_arch_sin_fingir_ser_arch(self):
        """ID_LIKE=arch es lo que hacen las derivadas: paquetes y tools de Arch."""
        self.assertEqual(self.os_release.get("ID_LIKE"), "arch")

    def test_la_version_coincide_con_el_repo_y_el_iso(self):
        self.assertEqual(self.os_release.get("VERSION_ID"), self.version)
        self.assertIn('iso_version="%s"' % self.version, self.profiledef)
        self.assertIn(self.version, self.os_release.get("PRETTY_NAME", ""))

    def test_os_release_es_freedesktop_valido(self):
        for clave in ("NAME", "PRETTY_NAME", "ID", "VERSION_ID", "HOME_URL",
                      "BUG_REPORT_URL"):
            self.assertIn(clave, self.os_release, f"falta la clave {clave}")
        # el spec pide que ID sea minusculas sin espacios
        self.assertRegex(self.os_release["ID"], r"^[a-z][a-z0-9_.-]*$")

    def test_el_issue_de_consola_dice_orion(self):
        self.assertTrue(ISSUE.is_file(), "falta etc/issue")
        texto = leer(ISSUE)
        self.assertIn("ORION OS", texto)

    def test_el_hostname_del_live(self):
        self.assertTrue(HOSTNAME.is_file(), "falta etc/hostname")
        self.assertEqual(leer(HOSTNAME).strip(), "orion")

    def test_machine_info_pretty_hostname(self):
        if MACHINE_INFO.is_file():
            self.assertIn("ORION OS", leer(MACHINE_INFO))


if __name__ == "__main__":
    unittest.main()
