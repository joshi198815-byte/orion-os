"""Contrato de `visual-diff.py --resolutions` (T2.1 + T1.4).

Por que existe: T2.1 pide medir el escritorio real con un piso numerico
(bordes > 0.0581) y T1.4 pide validar el escalado a 1024x768. Sin test, el
script puede devolver OK con la captura ausente y nadie se entera; estos casos
fijan que (a) mida las dos resoluciones exigidas, (b) falle cuando falta una
captura y (c) el umbral compare el valor sin redondear.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "graphical" / "visual-diff.py"
EVIDENCE = REPO / "docs" / "evidence" / "desktop-mvp" / "menu-orion"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO,
    )


class VisualDiffResolutionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not (REPO / "real arquitectura").is_dir():
            raise unittest.SkipTest("referencias fuera de git: falta 'real arquitectura/'")

    def test_mide_las_dos_resoluciones_exigidas(self) -> None:
        out = run("--resolutions")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for res in ("1920x1080", "1024x768"):
            self.assertIn(res, out.stdout)
        self.assertIn("RESULTADO=OK", out.stdout)
        self.assertIn("ESCALADO", out.stdout)

    def test_reporta_el_umbral_declarado(self) -> None:
        out = run("--resolutions")
        self.assertIn("EDGE_TARGET=0.0581", out.stdout)

    def test_falla_si_una_resolucion_no_tiene_captura(self) -> None:
        """El contrato vive en el codigo: se cambia RESOLUTIONS y debe fallar."""
        original = SCRIPT.read_text(encoding="utf-8")
        marcador = 'RESOLUTIONS = ("1920x1080", "1024x768")'
        self.assertIn(marcador, original)
        alterado = original.replace(
            marcador, 'RESOLUTIONS = ("1920x1080", "1024x768", "3840x2160")'
        )
        tmp = REPO / "tools" / "graphical" / "_visual_diff_probe.py"
        try:
            tmp.write_text(alterado, encoding="utf-8")
            out = subprocess.run(
                [sys.executable, str(tmp), "--resolutions"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=REPO,
            )
        finally:
            tmp.unlink(missing_ok=True)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("3840x2160", out.stdout + out.stderr)

    def test_compara_bordes_sin_redondear(self) -> None:
        fuente = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"bordes_exacto"', fuente)
        self.assertIn('m["bordes_exacto"] > EDGE_TARGET', fuente)


class EvidencePresenceTest(unittest.TestCase):
    """La evidencia que sostiene los numeros tiene que estar en el repo."""

    def test_capturas_compuestas_presentes(self) -> None:
        for res in ("1920x1080", "1024x768"):
            matches = list(EVIDENCE.glob(f"{res}-*-orion-overlay.png"))
            self.assertTrue(matches, f"falta captura compuesta {res} en {EVIDENCE}")


if __name__ == "__main__":
    unittest.main()
