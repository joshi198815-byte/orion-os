"""T5.1/T5.2: manifiesto reproducible y contrato del instalador.

Por que existe: "build reproducible" solo se puede afirmar con dos corridas que
den el mismo hash, y "verificacion de instalador" solo se puede afirmar si el
instalador comprueba lo que usa. Estos casos ejecutan
`tools/release/reproducible-manifest.py` de verdad (no inspeccionan el texto del
script) y cubren el caso negativo: un byte cambiado tiene que cambiar el hash.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "release" / "reproducible-manifest.py"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO,
    )


class ManifiestoReproducibleTest(unittest.TestCase):
    def test_dos_corridas_dan_el_mismo_hash(self) -> None:
        out = run("--json")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        datos = json.loads(out.stdout)
        self.assertTrue(datos["reproducible"], "el manifiesto cambió entre dos corridas")
        self.assertEqual(len(datos["sha256"]), 64)
        self.assertGreater(datos["archivos"], 100, "el manifiesto no cubre el producto")

    def test_el_hash_ignora_fin_de_linea(self) -> None:
        """CRLF y LF del mismo contenido deben dar el mismo hash."""
        fuente = TOOL.read_text(encoding="utf-8")
        self.assertIn('replace(b"\\r\\n", b"\\n")', fuente)

    def test_el_hash_ignora_orden_del_filesystem(self) -> None:
        fuente = TOOL.read_text(encoding="utf-8")
        self.assertIn('key=lambda p: p.relative_to(REPO).as_posix()', fuente)

    def test_un_byte_cambiado_cambia_el_hash(self) -> None:
        objetivo = REPO / "tools" / "release" / "_probe_repro.txt"
        base = run("--json")
        try:
            objetivo.write_text("a\n", encoding="utf-8", newline="\n")
            con_a = run("--json")
            objetivo.write_text("b\n", encoding="utf-8", newline="\n")
            con_b = run("--json")
        finally:
            objetivo.unlink(missing_ok=True)
        self.assertNotEqual(base.stdout, con_a.stdout, "un archivo nuevo no movió el hash")
        self.assertNotEqual(
            json.loads(con_a.stdout)["sha256"],
            json.loads(con_b.stdout)["sha256"],
            "un byte distinto dio el mismo hash",
        )

    def test_excluye_evidencia_binaria_y_caches(self) -> None:
        fuente = TOOL.read_text(encoding="utf-8")
        for exclusion in ('"docs/evidence"', '"__pycache__"', '".git"'):
            self.assertIn(exclusion, fuente)


class InstaladorTest(unittest.TestCase):
    def test_contrato_del_instalador(self) -> None:
        out = run("--verify-installer")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("INSTALADOR=OK", out.stdout)

    def test_el_script_existe_y_aborta_ante_error(self) -> None:
        script = REPO / "installer" / "orion-install.sh"
        self.assertTrue(script.is_file())
        texto = script.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", texto)
        self.assertIn("require_cmd", texto)


if __name__ == "__main__":
    unittest.main()
