"""Contrato del runner de checks: sin '-q' en pytest.ini el resumen sigue parsing.

Historia: pytest.ini traia addopts = -q. Cualquier invocacion que agregara su
propio -q (addopts -q + -q = -qq) hacia que pytest NO imprimiera la linea de
resumen, solo los puntos. Eso rompia tanto a run-checks como a cualquier harness
que espere "N passed". La causa se saca de raiz: pytest.ini no fija -q y los
parsers no anclan al inicio de linea (la salida normal trae '=====' delante).
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTEST_INI = REPO_ROOT / "pytest.ini"
RUN_CHECKS_SH = REPO_ROOT / "tools" / "testing" / "run-checks.sh"
RUN_CHECKS_CMD = REPO_ROOT / "tools" / "testing" / "run-checks.cmd"

# Linea real de pytest sin -q.
LINEA_RESUMEN = "============================= 27 passed in 3.41s =============================="


def code_only(text: str) -> str:
    """Sin comentarios: citan a proposito lo que se elimino."""
    return "\n".join(
        line for line in text.splitlines() if not line.strip().startswith(("#", "rem ", ";"))
    )


class PytestIniTest(unittest.TestCase):
    def test_no_fija_verbosidad(self):
        """-q en addopts + -q del invocador = -qq: pytest calla el resumen."""
        text = PYTEST_INI.read_text(encoding="utf-8")
        addopts = ""
        for line in code_only(text).splitlines():
            if line.strip().startswith("addopts"):
                addopts = line.split("=", 1)[1]
        opciones = addopts.split()
        for prohibida in ("-q", "--quiet", "-qq"):
            self.assertNotIn(
                prohibida,
                opciones,
                "pytest.ini no debe fijar verbosidad: la decide quien invoca",
            )

    def test_conserva_trazas_cortas(self):
        text = PYTEST_INI.read_text(encoding="utf-8")
        self.assertIn("--tb=short", text)
        self.assertIn("testpaths", text)


class RunChecksParserTest(unittest.TestCase):
    def test_sh_no_ancla_el_resumen_al_inicio_de_linea(self):
        """Sin -q la linea empieza con '=====', no con el numero."""
        code = code_only(RUN_CHECKS_SH.read_text(encoding="utf-8"))
        self.assertNotIn(
            "'^[0-9]+ (passed|failed|error)'",
            code,
            "el patron anclado ya no matchea la salida con prefijo '====='",
        )
        self.assertRegex(code, r"grep -aE '[^']*\[0-9\]\+ \(passed\|failed\|error\)")

    def test_cmd_no_ancla_el_resumen_al_inicio_de_linea(self):
        code = code_only(RUN_CHECKS_CMD.read_text(encoding="utf-8"))
        self.assertNotIn(
            '/B /R "[0-9][0-9]* passed"',
            code,
            "findstr /B ancla al inicio y falla con el prefijo '====='",
        )

    def test_findstr_del_cmd_acepta_la_linea_real(self):
        """findstr no ancla: tiene que encontrar el conteo tras '====='.

        Replica en Python el patron /C:"[0-9][0-9]* passed" de run-checks.cmd.
        Si alguien vuelve a meter /B, la linea real de pytest (que empieza con
        '=====') deja de matchear y el runner reporta "sin resumen".
        """
        code = code_only(RUN_CHECKS_CMD.read_text(encoding="utf-8"))
        patrones = re.findall(r'findstr\s+/R\s+/C:"([^"]+)"', code)
        self.assertTrue(patrones, "no encuentro los findstr del runner")
        conteo = [p for p in patrones if "passed" in p]
        self.assertTrue(conteo, "falta el patron de conteo de passed")
        for patron in conteo:
            self.assertIsNotNone(
                re.search(patron, LINEA_RESUMEN), f"no matchea la linea real: {patron}"
            )

    def test_no_matchea_un_conteo_citado_dentro_de_un_test(self):
        """La salida completa va al log: '3 failed' puede aparecer en un docstring."""
        code = code_only(RUN_CHECKS_SH.read_text(encoding="utf-8"))
        match = re.search(r"grep -aE '([^']*(?:passed\|failed\|error)[^']*)'", code)
        self.assertIsNotNone(match, "no encuentro el patron de grep")
        patron = match.group(1).replace("\\", "")
        ruido = "el caso 3 failed asi aparece cuando un test cita un fallo"
        self.assertIsNone(re.search(patron, ruido), patron)
        self.assertIsNotNone(re.search(patron, LINEA_RESUMEN), patron)
        self.assertIsNotNone(re.search(patron, "3 failed, 24 passed in 1.0s"), patron)

    def test_el_patron_acepta_la_linea_real_de_pytest(self):
        """El regex de run-checks.sh tiene que matchear la salida real."""
        code = code_only(RUN_CHECKS_SH.read_text(encoding="utf-8"))
        match = re.search(r"grep -aE '([^']*(?:passed\|failed\|error)[^']*)'", code)
        self.assertIsNotNone(match, "no encuentro el patron de grep")
        patron = match.group(1).replace("\\", "")
        self.assertIsNotNone(re.search(patron, LINEA_RESUMEN), patron)
        self.assertIsNotNone(re.search(patron, "3 failed, 24 passed in 1.0s"), patron)


if __name__ == "__main__":
    unittest.main()
