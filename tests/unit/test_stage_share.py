"""El staging del share 9p tiene que ser angosto y reconocible.

Contexto medido el 2026-12-13: exportar `C:\\ORION OS` completo por `-virtfs`
congela el guest en `Starting orion-share.service` (el serial deja de crecer en
63047 B). La causa es drvfs/NTFS + `build/` con GB: 9p recorre archivo por archivo.

`tools/lab/stage-share.sh` prepara un directorio de 8.2 MB con copias reales (9p
no siempre sigue symlinks) y el contrato de estos casos es que siga siendo chico y
completo: si alguien copia el repo entero, el mount vuelve a colgarse.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "tools" / "lab" / "stage-share.sh"
BOOT = ROOT / "tools" / "testing" / "lab-boot-c.sh"
SHELL_DIR = ROOT / "desktop" / "shell" / "orion-shell"
KIT_WALL = (
    ROOT / "desktop" / "ORION_OS_Brand_Kit" / "03_Sistema"
    / "ORION_OS_Wallpaper_1920x1080.jpg"
)


class StageShareTest(unittest.TestCase):
    def setUp(self):
        self.src = STAGE.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with STAGE.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_copia_real_no_symlinks(self):
        # 9p no siempre sigue symlinks y el guest montaría enlaces roscos.
        self.assertIn("cp -f", self.src)
        self.assertNotIn("ln -s", self.src)

    def test_copia_los_qml_del_shell(self):
        # El script usa "$SHELL_DIR"/*.qml (entrecomillado por la ruta con espacio).
        self.assertRegex(self.src, r'"\$SHELL_DIR"/\*\.qml')
        self.assertIn('"$OUT/qml/"', self.src)

    def test_copia_el_wallpaper_del_kit(self):
        # En el monorepo el 1920x1080 vive en el Brand Kit, no en assets/.
        self.assertIn("ORION_OS_Wallpaper_1920x1080.jpg", self.src)

    def test_exige_un_limite_de_tamano(self):
        """Sin tope, alguien copia el repo entero y el mount se cuelga otra vez."""
        self.assertIn("SIZE_MB", self.src)
        self.assertRegex(self.src, r"-gt \d+")

    def test_toma_el_binario_si_existe(self):
        self.assertIn("ORION_SHELL_BIN", self.src)
        self.assertIn("orion-shell", self.src)

    def test_avisa_si_falta_el_binario(self):
        self.assertIn("sin binario", self.src)

    def test_reporta_la_ruta_y_el_resultado(self):
        self.assertIn("STAGE_RESULTADO=OK", self.src)
        self.assertIn("SHARE_PATH=", self.src)


class BootExportaElStagingTest(unittest.TestCase):
    def setUp(self):
        self.src = BOOT.read_text(encoding="utf-8")

    def test_exporta_el_staging_por_defecto(self):
        # Si vuelve a exportar la raíz del repo, el guest se cuelga.
        self.assertIn(".jarvis/share", self.src)

    def test_prepara_el_staging_si_falta(self):
        self.assertIn("stage-share.sh", self.src)


class ContenidoEsperadoTest(unittest.TestCase):
    """El staging tiene que alcanzar para arrancar el shell desde él."""

    def test_hay_un_main_qml_para_copiar(self):
        self.assertTrue((SHELL_DIR / "Main.qml").is_file())

    def test_el_wallpaper_del_kit_existe(self):
        self.assertTrue(KIT_WALL.is_file(), f"falta {KIT_WALL}")


if __name__ == "__main__":
    unittest.main()
