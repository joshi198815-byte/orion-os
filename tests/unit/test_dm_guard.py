"""Guard de display-manager (ADR-0007) sin QEMU ni bash obligatorio.

Fija el contrato textual del guard en `tools/build/build-base-image.sh` y, si hay
bash en el PATH, ejecuta `tools/testing/check-dm-guard.sh` completo. El objetivo
es que CI (unittest discover) detecte la desaparición del guard sin depender de
un laboratorio in-guest de 4-5 minutos.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "tools" / "build" / "build-base-image.sh"
GUARD_TEST = ROOT / "tools" / "testing" / "check-dm-guard.sh"
ADR = ROOT / "docs" / "decisions" / "ADR-0007-display-manager.md"
ADR_INDEX = ROOT / "docs" / "decisions" / "README.md"


class DmGuardContract(unittest.TestCase):
    """Contrato estático: el guard existe, corta el build y está documentado."""

    def setUp(self) -> None:
        self.assertTrue(BUILD.is_file(), f"falta {BUILD}")
        self.text = BUILD.read_text(encoding="utf-8", errors="replace")

    def test_guard_block_exists(self) -> None:
        self.assertIn('step "guard de display-manager (ADR-0007)"', self.text)
        self.assertIn('/etc/systemd/system/display-manager.service', self.text)
        self.assertIn("DM_ABSENT=SI", self.text)
        self.assertIn("DM_ABSENT=NO", self.text)

    def test_guard_fails_the_build(self) -> None:
        start = self.text.index('step "guard de display-manager (ADR-0007)"')
        block = self.text[start:]
        self.assertIn("exit 1", block, "el guard no corta el build si hay DM")
        # El exit 1 debe estar en la rama del symlink, antes del aviso.
        err = block.index("display-manager.service presente")
        exit_at = block.index("exit 1", err)
        self.assertLess(exit_at, block.index("DM_ABSENT=SI"))

    def test_guard_runs_after_session_launchers(self) -> None:
        launchers = self.text.index('step "lanzadores de sesion"')
        guard = self.text.index('step "guard de display-manager (ADR-0007)"')
        self.assertLess(launchers, guard, "el guard debe ir tras los lanzadores de sesión")

    def test_guard_check_script_present(self) -> None:
        self.assertTrue(GUARD_TEST.is_file(), f"falta {GUARD_TEST}")
        body = GUARD_TEST.read_text(encoding="utf-8", errors="replace")
        self.assertIn("RESULTADO=PASS", body)
        self.assertIn("display-manager.service", body)

    def test_adr_documents_decision(self) -> None:
        self.assertTrue(ADR.is_file(), f"falta {ADR}")
        adr = ADR.read_text(encoding="utf-8", errors="replace")
        for needle in (
            "orion-graphical.target",
            "display-manager",
            "orion-greeter",
            "## Decisión",
            "## Verificación",
        ):
            self.assertIn(needle, adr, f"el ADR no menciona {needle!r}")
        self.assertIn("ADR-0007-display-manager.md", ADR_INDEX.read_text(encoding="utf-8"))


class DmGuardBehavior(unittest.TestCase):
    """Ejecuta el test real del guard (Linux nativo, o WSL en Windows)."""

    def _cmd(self) -> list[str]:
        if sys.platform.startswith("linux"):
            return ["bash", str(GUARD_TEST)]
        wsl = shutil.which("wsl")
        if not wsl:
            self.skipTest("sin bash nativo ni wsl en PATH")
        drive = ROOT.drive.rstrip(":").lower()
        posix = ROOT.as_posix()
        # C:/ORION OS -> /mnt/c/ORION OS
        posix = f"/mnt/{drive}{posix[len(ROOT.drive):]}"
        return [wsl, "-e", "bash", f"{posix}/tools/testing/check-dm-guard.sh"]

    def test_guard_script_passes(self) -> None:
        proc = subprocess.run(
            self._cmd(),
            capture_output=True,
            text=True,
            timeout=180,
            cwd=None,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("RESULTADO=PASS (guard DM: 3/3 casos)", proc.stdout)


if __name__ == "__main__":
    unittest.main()
