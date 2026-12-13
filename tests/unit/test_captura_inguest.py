"""Captura in-guest: qué protocolo habla cada compositor.

Fallo medido el 2026-12-13 (una corrida completa perdida): se instaló `grim` en el
rootfs, se inyectó una sonda y se hicieron 19 intentos de captura, todos fallidos.
La causa no era el shell ni el wallpaper: **`grim` habla
`wlr-screencopy-unstable-v1`, que es de wlroots y KWin no implementa** (su API es
`org.kde.KWin.ScreenShot2` por D-Bus).

Antes de eso hubo un error menor pero real: `runuser` reinicia el `PATH`, así que
`grim` a secas daba `env: 'grim': No such file or directory`. Con `/usr/bin/grim`
el binario arranca y el fallo que queda es de protocolo.

Estos casos fijan las dos lecciones para no repetir la corrida:

1. La doc deja escrito qué capturador sirve en cada compositor y con qué medición.
2. La sonda del guest no invoca `grim` sin ruta absoluta.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "development" / "CAPTURA-IN-GUEST.md"
PROBE = ROOT / "tools" / "lab" / "guest-shot-grim.sh"
SWAY = ROOT / "tools" / "lab" / "check-composicion-sway.sh"
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"


class DocDeCapturaTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")

    def test_el_doc_existe(self):
        self.assertTrue(DOC.is_file(), f"falta {DOC.name}")

    def test_dice_que_grim_no_aplica_a_kwin(self):
        # Lo central: sin esto, alguien vuelve a intentar grim en el guest.
        self.assertIn("wlr-screencopy", self.doc)
        self.assertIn("KWin no lo implementa", self.doc)
        self.assertIn("org.kde.KWin.ScreenShot2", self.doc)

    def test_conserva_la_evidencia_de_los_intentos(self):
        self.assertIn("grim intento 19 fallo", self.doc)
        self.assertIn("wayland=OK", self.doc)

    def test_registra_el_error_de_path(self):
        self.assertIn("No such file or directory", self.doc)
        self.assertIn("PATH", self.doc)

    def test_documenta_que_screendump_si_sirve(self):
        # La conclusión no es "no se puede capturar": es "depende de la VT".
        self.assertIn("screendump", self.doc)
        self.assertIn("ctrl alt f1", self.doc)

    def test_lista_las_vias_pendientes(self):
        for via in ("ScreenShot2", "portal", "screendump"):
            self.assertIn(via, self.doc, f"falta la vía {via}")

    def test_deja_la_regla_general(self):
        self.assertRegex(
            self.doc,
            r"(?i)verificar que el compositor\s+\*\*hable el\s+protocolo",
            "no queda la regla de verificar el protocolo antes de invertir",
        )


class SondaDelGuestTest(unittest.TestCase):
    def setUp(self):
        self.src = PROBE.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with PROBE.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_invoca_grim_por_ruta_absoluta(self):
        """`runuser` resetea el PATH: `grim` a secas no se resuelve."""
        self.assertRegex(self.src, r"/usr/bin/grim\s+\"\$OUT\"")
        self.assertNotRegex(self.src, r"\n\s*grim\s+\"\$OUT\"")

    def test_espera_el_socket_wayland(self):
        self.assertIn("wayland-0", self.src)

    def test_exige_un_png_con_contenido(self):
        # Tamaño como proxy: negro plano ~5 KB, escritorio > 60 KB.
        self.assertIn("60000", self.src)

    def test_reporta_el_resultado(self):
        self.assertIn("SHOT_RESULTADO=", self.src)


class AisladorDeSwayTest(unittest.TestCase):
    """grim sí sirve donde el compositor es wlroots: eso se conserva."""

    def test_el_aislador_usa_grim(self):
        self.assertIn("grim", SWAY.read_text(encoding="utf-8"))

    def test_el_medidor_no_depende_de_pillow(self):
        src = MEASURE.read_text(encoding="utf-8")
        self.assertIn("--check", src)
        self.assertIn("png-to-p6", src)


if __name__ == "__main__":
    unittest.main()
