"""Contrato de la prueba UEFI del CI.

profiledef.sh declara bootmodes=('bios.syslinux' 'uefi.systemd-boot') pero el
workflow solo arrancaba por BIOS: el bootmode UEFI nunca se habia probado.
Estos tests fijan que el CI bootea la ISO con OVMF y con el MISMO criterio de
verdad (ESCRITORIO=OK del medidor, no otro mas laxo).
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "iso-vm-test.yml"
VERIFICADOR = REPO / "tools" / "ci" / "verificar-escritorio.py"
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class PruebaUefiTest(unittest.TestCase):
    def setUp(self):
        self.wf = leer(WORKFLOW)

    def test_el_perfil_declara_uefi(self):
        self.assertIn("uefi.systemd-boot", leer(PROFILEDEF))

    def test_el_runner_tiene_ovmf(self):
        self.assertRegex(self.wf, r"apt-get install[^\n]*\bovmf\b")

    def test_hay_un_paso_que_arranca_en_uefi(self):
        self.assertIn("ORION_FIRMWARE: uefi", self.wf)
        self.assertIn("Arrancar la ISO en UEFI", self.wf)

    def test_el_paso_uefi_usa_el_mismo_veredicto(self):
        """No vale un OK mas laxo: tiene que exigir ESCRITORIO=OK del medidor."""
        bloque = self.wf.split("Arrancar la ISO en UEFI", 1)[1].split("\n      - ", 1)[0]
        self.assertIn("ESCRITORIO=OK", bloque)
        self.assertIn("verificar-escritorio.py", bloque)

    def test_el_verificador_soporta_uefi(self):
        texto = leer(VERIFICADOR)
        self.assertIn("ORION_FIRMWARE", texto)
        self.assertIn("OVMF", texto)
        self.assertRegex(texto, r"pflash|bios")
        self.assertIn("sin_ovmf", texto)

    def test_la_evidencia_uefi_se_sube(self):
        self.assertIn("evidencia-uefi/escritorio.png", self.wf)


if __name__ == "__main__":
    unittest.main()
