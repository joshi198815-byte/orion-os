"""Contrato del runner de capturas del shell (T0.4).

Fija en un test lo que el review encontro roto a mano: el gate no puede dar PASS
con menos frames de los declarados, ni con un exit distinto de 0, ni publicando
sobre un prefijo que conserva frames viejos. Y las resoluciones tienen una sola
fuente: el propio runner, que el verificador consulta.
"""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tools" / "testing" / "orion-shell-screenshots-res.sh"
VERIFIER = ROOT / ".jarvis" / "scripts" / "png-dims.py"

EXPECTED_PER_RES = "30"


class ScreenshotRunnerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.src = RUNNER.read_text(encoding="utf-8")
        cls.verifier = VERIFIER.read_text(encoding="utf-8")

    def test_el_conteo_exigido_es_el_del_contrato_no_un_minimo(self) -> None:
        self.assertIn("EXPECTED_PER_RES=30", self.src)
        self.assertIn('"$COUNT" -ne "$EXPECTED_PER_RES"', self.src)
        self.assertNotIn('"$COUNT" -lt 3', self.src)

    def test_un_exit_no_cero_falla_la_resolucion(self) -> None:
        self.assertIn('if [ "$RC" -ne 0 ]', self.src)
        self.assertIn("FAIL=1", self.src)

    def test_limpia_el_prefijo_antes_de_publicar(self) -> None:
        rm = 'rm -f "$OUT_WIN/$RES-"*.png'
        self.assertIn(rm, self.src)
        # el borrado tiene que ocurrir antes del cp, no despues
        self.assertLess(self.src.index(rm), self.src.index('cp -f "$f"'))

    def test_resoluciones_se_publican_desde_una_sola_fuente(self) -> None:
        # En Windows el `bash` del PATH no puede abrir rutas con letra de unidad:
        # el runner vive en el repo montado en WSL, asi que se invoca por wsl.
        out = subprocess.run(
            ["wsl", "bash", "tools/testing/orion-shell-screenshots-res.sh", "--print-resolutions"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if out.returncode != 0 and "wsl" in (out.stderr or "").lower():
            self.skipTest(f"sin wsl disponible: {out.stderr.strip()}")
        self.assertEqual(out.returncode, 0, out.stderr)
        declared = out.stdout.split()
        self.assertEqual(declared, ["1280x800", "1024x768", "1920x1080"])
        # el verificador no repite la lista: la pide
        self.assertIn("--print-resolutions", self.verifier)
        self.assertNotIn("PREFIXES = {", self.verifier)

    def test_verificador_exige_el_total_exacto(self) -> None:
        self.assertIn('EXPECTED_PER_RES = 30', self.verifier)
        self.assertIn("!= EXPECTED_PER_RES", self.verifier)
        self.assertNotIn("< 28", self.verifier)

    def test_verificador_mide_todos_los_frames(self) -> None:
        # mide cada PNG del prefijo, no solo un frame representativo
        self.assertIn('EVID.glob(f"{prefix}-*.png")', self.verifier)
        self.assertIn("for frame in frames", self.verifier)


if __name__ == "__main__":
    unittest.main()
