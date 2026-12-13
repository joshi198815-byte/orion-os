"""Contrato de la sonda de dos ventanas (`tools/lab/guest-p6-dock.sh`).

Fallo real medido 2026-12-12 (cierre p9): la sonda lanzaba kate y konsole apenas
arrancaba la sesión, cuando el tracker todavía reportaba
`available=false backend=kwin-scripting lastError=` (vacío). El host esperaba
`P6MARK windows_tracked`, recibía `windows_missing` y lo leía como "el dock no
refleja ventanas", cuando la causa era que KWin aún no tenía cargado el script
publicador. Dos estados distintos con la misma marca es un diagnóstico perdido.

Estos casos fijan, sobre el script real y sin guest:

* la sonda espera `available=true` ANTES de abrir ventanas;
* si el tracker nunca aparece, emite una marca propia (`tracker_unavailable`) y
  sale != 0 en vez de mentir con `windows_missing`;
* `windows_tracked` solo se emite con un conteo >= 1 (nunca por haber abierto
  procesos).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / "tools" / "lab" / "guest-p6-dock.sh"
RUNNER = ROOT / "tools" / "lab" / "p9-taskbar-evidence.sh"


class EsperaDelTrackerTest(unittest.TestCase):
    def setUp(self):
        self.src = PROBE.read_text(encoding="utf-8")

    def test_espera_available_true_antes_de_abrir_ventanas(self):
        pos_espera = self.src.index("available=true")
        pos_kate = self.src.index("kate /etc/os-release")
        self.assertLess(
            pos_espera,
            pos_kate,
            "la sonda abre ventanas antes de esperar a que el tracker esté disponible",
        )

    def test_la_espera_tiene_limite(self):
        m = re.search(r"for _ in \$\(seq 1 (\d+)\); do", self.src)
        self.assertIsNotNone(m, "la espera no tiene tope de intentos")
        self.assertGreater(int(m.group(1)), 5)
        self.assertLessEqual(int(m.group(1)), 120, "una espera sin fin no es un diagnóstico")

    def test_tracker_ausente_es_una_marca_propia(self):
        self.assertIn("marker_unavailable", self.src.replace("tracker_unavailable", "marker_unavailable"))
        self.assertIn('mark tracker_unavailable', self.src)
        self.assertIn("P6_DOCK=TRACKER_UNAVAILABLE", self.src)

    def test_sale_con_error_si_no_hay_tracker(self):
        bloque = self.src[self.src.index("if [ \"$TRACKER_OK\" != si ]"):]
        bloque = bloque[: bloque.index("fi")]
        self.assertIn("exit 1", bloque, "sin tracker no puede terminar como éxito")

    def test_windows_tracked_exige_conteo_mayor_a_cero(self):
        idx = self.src.index("mark windows_tracked")
        contexto = self.src[max(0, idx - 260):idx]
        self.assertRegex(
            contexto,
            r'\[ "\$\{COUNT:-0\}" -ge 1 \]',
            "windows_tracked no está condicionado a un conteo >= 1",
        )

    def test_windows_tracked_no_es_incondicional(self):
        # Regresión de 2026-12-10: la marca se emitía siempre y el host la leía
        # como éxito aunque no hubiera ni una ventana.
        self.assertNotRegex(
            self.src,
            r"mark windows_opened\n\s*mark windows_tracked",
        )


class SintaxisTest(unittest.TestCase):
    def test_scripts_validos(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible en este host")
        for path in (PROBE, RUNNER):
            with path.open("rb") as fh:
                r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{path.name}: {r.stderr}")

    def test_sin_crlf(self):
        """Un CRLF rompe el shebang y cada sentencia dentro del guest."""
        for path in (PROBE, RUNNER):
            self.assertNotIn(b"\r\n", path.read_bytes(), f"{path.name} tiene CRLF")


if __name__ == "__main__":
    unittest.main()
