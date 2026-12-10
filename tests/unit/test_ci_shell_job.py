"""CI: el shell C++/QML se compila y se prueba (hallazgo S1 de la auditoría).

Regresión de un hueco real de verificación: el único job del CI (`validate`)
corría `validate_repo.py` y `unittest discover tests`, nada más. Los 53
archivos de `desktop/shell/orion-shell/` y los 8 binarios de `tests/cpp/`
podían estar rotos —o el QML inválido— y el CI seguía en verde
(`docs/audit/AUDITORIA-END-TO-END.md` §3, S1).

El contrato que estos tests fijan es mínimo y estable:
- existe un job de CI que invoca `tools/ci/build-shell.sh`;
- ese script compila el target de producción y ejecuta los tests C++;
- falla (exit != 0) si algún test falla, en vez de imprimir y seguir.

No verifica que el YAML *funcione* en GitHub: eso lo dice la corrida real.
"""

from __future__ import annotations

import unittest
from pathlib import Path

try:  # PyYAML es opcional: si falta, el check estructural se saltea.
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None  # type: ignore

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"
SCRIPT = ROOT / "tools" / "ci" / "build-shell.sh"
VERIFY = ROOT / "tools" / "testing" / "orion-verify.sh"


def code_only(path: Path) -> str:
    """Texto sin lineas de comentario.

    Los comentarios de estos scripts CITAN a proposito lo que se quito
    ("se omite", "orion-desktop-cpp-tests.sh", el bug de rc=0). Comparar el
    archivo crudo haria que explicar el fix rompiera su propio test.
    """
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(ln for ln in lines if not ln.lstrip().startswith("#"))

CPP_TESTS = (
    "test-applauncher",
    "test-virtualdesktops",
    "test-windowtracker",
    "test-virtualdesktops-dbus",
    "test-kwinwindows-dbus",
    "test-notifications",
    "test-hardware-service",
    "test-kwin-script-provider",
)


class CiShellJobContract(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(CI.is_file(), f"falta {CI}")
        self.assertTrue(SCRIPT.is_file(), f"falta {SCRIPT}")
        self.ci_body = CI.read_text(encoding="utf-8", errors="replace")
        self.script = code_only(SCRIPT)

    def test_workflow_invokes_the_script(self) -> None:
        self.assertIn("tools/ci/build-shell.sh", self.ci_body)

    def test_toolchain_dependencies_are_installed(self) -> None:
        # Sin estos paquetes el job fallaría por entorno y no por el código;
        # se exige que estén declarados en el workflow.
        for pkg in ("qt6-base-dev", "qt6-declarative-dev", "qt6-wayland-dev", "cmake"):
            self.assertIn(pkg, self.ci_body, f"el CI no instala {pkg}")

    def test_script_builds_shell_and_runs_every_cpp_test(self) -> None:
        # Se asserta el hecho (configura el directoria del shell), no un literal
        # de formato que un refactor cosmetico romperia sin cambiar nada real.
        self.assertIn('cmake -S "$SHELL_DIR"', self.script)
        for name in CPP_TESTS:
            self.assertIn(f"check {name}", self.script, f"el script no corre {name}")

    def test_missing_binary_is_a_failure_not_a_skip(self) -> None:
        # Hallazgo de review: run_bin() devolvia 0 cuando el binario no existia,
        # asi que 7 binarios de 8 daban "8/8 OK". Un target ausente debe fallar.
        self.assertNotIn("se omite", self.script)
        self.assertIn("no se compilo", self.script)

    def test_reports_real_exit_code(self) -> None:
        # rc=$? despues de FAILED=$((FAILED + 1)) reportaba siempre rc=0.
        self.assertIn("rc=$?", self.script)
        self.assertNotIn('FAIL $name (rc=$?)', self.script)

    def test_work_dir_is_validated_before_removal(self) -> None:
        self.assertIn("ORION_CI_WORK inseguro", self.script)

    def test_script_fails_on_test_failure(self) -> None:
        self.assertIn("exit 1", self.script)
        self.assertIn("RESULTADO=FALLO", self.script)

    def test_local_verify_delegates_to_the_same_path(self) -> None:
        # Hallazgo de review: orion-verify.sh llamaba a orion-desktop-cpp-tests.sh,
        # que nunca compila el shell -> verde en casa, rojo en el CI.
        self.assertTrue(VERIFY.is_file(), f"falta {VERIFY}")
        body = code_only(VERIFY)
        self.assertIn("../ci/build-shell.sh", body)
        self.assertNotIn("orion-desktop-cpp-tests.sh", body)

    def test_workflow_parses_as_yaml(self) -> None:
        if yaml is None:  # pragma: no cover
            self.skipTest("PyYAML no instalado")
        doc = yaml.safe_load(self.ci_body)
        jobs = doc.get("jobs") or {}
        self.assertIn("shell", jobs, "no hay job 'shell' en el workflow")
        steps = jobs["shell"].get("steps") or []
        runs = [s.get("run", "") for s in steps]
        self.assertTrue(
            any("tools/ci/build-shell.sh" in r for r in runs),
            "el job shell no ejecuta tools/ci/build-shell.sh",
        )


if __name__ == "__main__":
    unittest.main()
