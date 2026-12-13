"""El capturador no puede aceptar un frame sin componer.

Fallo medido el 2026-12-13 (falso negativo que costó varias corridas):
`tools/lab/desktop-shot.sh` aceptaba el frame en cuanto contaba `TASKBAR_CHIPS>=1`,
que se cumple **con el Dock ya pintado y el escritorio todavía sin exponer**. En
`shell-stderr.log` del guest, la MISMA ventana aparece:

    línea 28: ... expuesta=0 ... titulo=ORION Desktop
    línea 76: ... expuesta=1 ... titulo=ORION Desktop

O sea: KWin sí expone el Desktop, pero más tarde; los frames negros se tomaron en
esa ventana previa. El criterio correcto es "el frame está compuesto"
(`lum>0.02` y `color>5` medidos sobre los píxeles), no "hay dock".
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOT = ROOT / "tools" / "lab" / "desktop-shot.sh"
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"
LAYERS = ROOT / "tools" / "lab" / "try-desktop-layer.sh"


class CriterioDeCapturaTest(unittest.TestCase):
    def setUp(self):
        self.src = SHOT.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with SHOT.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_corta_con_frame_compuesto(self):
        """El corte no puede ser 'hay chips': eso pasa antes de que se pinte."""
        self.assertIn("COMPUESTO=SI", self.src)
        self.assertRegex(
            self.src,
            r'compuesto=si\s*\n\s*break',
            "el bucle no corta cuando el frame está compuesto",
        )

    def test_mide_con_measure_frame(self):
        self.assertIn("measure-frame.py", self.src)

    def test_reintenta_mas_de_doce_veces(self):
        # La exposición del Desktop llega tarde: 12 intentos no alcanzaban.
        m = re.search(r"for _try in \$\(seq 1 (\d+)\)", self.src)
        self.assertIsNotNone(m, "no hay bucle de reintentos")
        self.assertGreaterEqual(int(m.group(1)), 15)

    def test_falla_si_nunca_se_compone(self):
        self.assertRegex(
            self.src,
            r"(?i)NO compuesto|no compuesto",
            "no reporta el caso de un frame que nunca se compone",
        )

    def test_todavia_exige_el_dock(self):
        # Composición y Dock son dos afirmaciones: la barra puede faltar y el
        # escritorio estar bien; se reportan por separado.
        self.assertIn("TASKBAR_CHIPS", self.src)


class RunnerDeCapasTest(unittest.TestCase):
    def setUp(self):
        self.src = LAYERS.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with LAYERS.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_acepta_las_tres_capas(self):
        for capa in ("bottom", "top", "background"):
            self.assertIn(capa, self.src, f"no acepta la capa {capa}")

    def test_inyecta_la_variable_de_entorno(self):
        self.assertIn("ORION_DESKTOP_LAYER", self.src)

    def test_juzga_por_el_log_del_shell(self):
        # El veredicto pasó a los píxeles (`FONDO=SI`, medido con
        # measure-frame.py) porque `expuesta=1` se cumple con el fondo vacío:
        # medido el 2026-12-13, el guest figura expuesta y el frame sale sin
        # wallpaper. `expuesta=` sigue leyéndose como diagnóstico.
        self.assertRegex(self.src, r"grep -qa 'FONDO=SI'")
        self.assertIn("titulo=ORION Desktop", self.src)

    def test_no_toca_el_release(self):
        objetos = [
            ln.strip() for ln in self.src.splitlines()
            if "build/out" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(objetos, [])


class MedidorTest(unittest.TestCase):
    def test_el_medidor_tiene_autotest(self):
        with MEASURE.open("rb") as fh:
            src = fh.read().decode("utf-8")
        self.assertIn("--check", src)
        self.assertIn("COMPUESTO=", src)


if __name__ == "__main__":
    unittest.main()
