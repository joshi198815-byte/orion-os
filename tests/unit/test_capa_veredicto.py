"""El veredicto de capa se juzga por píxeles, no por `expuesta=`.

Falso positivo real medido el 2026-12-13: en el guest, `ORION Desktop` figura
`expuesta=1` en el log del shell **y** el frame sale con barra y dock pero sin
wallpaper. Juzgar la capa por `expuesta=1` marcaba OK un escritorio vacío.

El veredicto correcto lo da `measure-frame.py` con su banda central:

    UI=SI  FONDO=NO   -> hay UI, no hay wallpaper  (el caso del guest)
    UI=SI  FONDO=SI   -> escritorio compuesto       (el caso de sway)

Estos casos fijan que `tools/lab/try-desktop-layer.sh` use `FONDO=SI` y que la
medición quede escrita en la evidencia, no sólo impresa en pantalla.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tools" / "lab" / "try-desktop-layer.sh"
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"


class VeredictoTest(unittest.TestCase):
    def setUp(self):
        self.src = RUNNER.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with RUNNER.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_exige_fondo_si(self):
        # `expuesta=1` no alcanza: se comprobó que se cumple con el fondo vacío.
        self.assertRegex(self.src, r"grep -qa 'FONDO=SI'")

    def test_ya_no_juzga_por_expuesta(self):
        lineas = [
            ln.strip() for ln in self.src.splitlines()
            if "expuesta=1" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(lineas, [], f"el veredicto volvió a expuesta: {lineas}")

    def test_la_medicion_se_persiste(self):
        # Sin esto, el veredicto no queda en el archivo de evidencia.
        self.assertRegex(self.src, r"measure-frame\.py \"\$PNG\".*tee -a \"\$OUT\"")

    def test_sigue_reportando_la_linea_del_desktop(self):
        # Aunque no sea el veredicto, `expuesta=` sigue siendo diagnóstico útil.
        self.assertIn("titulo=ORION Desktop", self.src)

    def test_no_toca_el_release(self):
        objetos = [
            ln.strip() for ln in self.src.splitlines()
            if "build/out" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(objetos, [])


class MedidorCoherenteTest(unittest.TestCase):
    def test_el_medidor_imprime_fondo(self):
        src = MEASURE.read_text(encoding="utf-8")
        self.assertIn('print(f"FONDO=', src)
        self.assertIn("CENTRAL ", src)


if __name__ == "__main__":
    unittest.main()
