"""Contrato del job de CI que arranca la ISO (hito H5).

El riesgo real de un E2E en CI no es que falle: es que **pase sin probar nada**
(ISO de 0 bytes, KVM ausente y emulación que nunca llega a init, `|| true` en el
paso de arranque, artefacto que no se sube). Estos tests fijan las condiciones
que hacen que el job signifique algo.

No ejecutan QEMU ni construyen la ISO: eso lo hace el runner de GitHub con KVM.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci-iso.yml"
SCRIPT = REPO / "tools" / "ci" / "iso-boot.sh"
E2E = REPO / "tools" / "build" / "e2e-iso.sh"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def code_only(text: str) -> str:
    out = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        out.append(line.split("  #", 1)[0] if "  #" in line else line)
    return "\n".join(out)


class TestWorkflowExiste(unittest.TestCase):
    def test_archivos_presentes(self):
        for path in (WORKFLOW, SCRIPT, E2E):
            self.assertTrue(path.is_file(), f"falta {path.relative_to(REPO)}")

    def test_sintaxis_shell(self):
        import subprocess

        # En Windows `bash` suele ser el de WSL, que no entiende rutas "C:\...".
        # Se intenta con ruta relativa y, si el intérprete no puede abrir el
        # archivo, se salta: en el runner Linux (que es donde corre el job) sí
        # se ejecuta, y `bash -n` se corre también a mano antes de commitear.
        result = subprocess.run(
            ["bash", "-n", "tools/ci/iso-boot.sh"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0 and "No such file" in (result.stderr or ""):
            self.skipTest("el bash local no puede leer rutas de Windows")
        self.assertEqual(result.returncode, 0, result.stderr)


class TestWorkflowNoEsDecorativo(unittest.TestCase):
    def setUp(self):
        self.text = read(WORKFLOW)
        self.code = code_only(self.text)

    def test_dispara_en_push_y_pr(self):
        self.assertIn("push:", self.code)
        self.assertIn("pull_request:", self.code)
        self.assertIn("workflow_dispatch:", self.code)

    def test_tiene_timeout(self):
        self.assertIn("timeout-minutes:", self.code)

    def test_habilita_kvm(self):
        # Sin este paso /dev/kvm es ilegible y el arranque no puede usar KVM.
        self.assertIn("udev/rules.d", self.code)
        self.assertIn("chmod 666 /dev/kvm", self.code)

    def test_instala_ovmf_para_uefi(self):
        self.assertIn("ovmf", self.code, "sin OVMF no se puede probar UEFI")

    def test_arranca_la_iso_con_el_script(self):
        self.assertIn("tools/ci/iso-boot.sh", self.code,
                      "el job no invoca el arranque real")

    def test_no_oculta_fallos(self):
        # `|| true`, `continue-on-error` o `if: success() || true` convierten el
        # job en verde siempre. Sólo se permite ignorar el paso de evidencia.
        for line in self.code.splitlines():
            if "iso-boot.sh" in line:
                self.assertNotIn("|| true", line)
                self.assertNotIn("|| :", line)
        self.assertNotIn("continue-on-error: true", self.code)

    def test_sube_evidencia_siempre(self):
        self.assertIn("upload-artifact", self.code)
        self.assertIn("if: always()", self.code)
        self.assertIn("build/ci-evidence", self.code)


class TestScriptFallaHonestamente(unittest.TestCase):
    def setUp(self):
        self.code = code_only(read(SCRIPT))

    def test_exige_kvm_antes_de_construir(self):
        pos_kvm = self.code.find("/dev/kvm")
        pos_build = self.code.find("build-iso.sh >")
        self.assertNotEqual(pos_kvm, -1, "no verifica /dev/kvm")
        self.assertNotEqual(pos_build, -1, "no construye la ISO")
        self.assertLess(pos_kvm, pos_build,
                        "construye primero y descubre la falta de KVM después")

    def test_falla_si_kvm_no_acelera(self):
        self.assertIn("failed to initialize KVM", self.code)
        self.assertIn("-accel kvm", self.code)

    def test_rechaza_iso_diminuta(self):
        # Un xorriso que muere a mitad deja un .iso de pocos KB: arrancarlo y
        # reportar PASS sería un falso verde.
        self.assertIn("10485760", self.code)

    def test_corre_los_dos_firmwares(self):
        self.assertIn('FW_LIST="bios uefi"', self.code)

    def test_exige_veredicto_del_e2e(self):
        # rc=0 no alcanza: el E2E tiene que haber impreso su PASS.
        self.assertIn("grep -q 'RESULTADO: PASS'", self.code)

    def test_propaga_el_fallo(self):
        self.assertIn('exit "$rc_total"', self.code)
        self.assertIn("ISO_BOOT=PASS", self.code)
        self.assertIn("ISO_BOOT=FAIL", self.code)

    def test_usa_el_e2e_del_repo(self):
        self.assertIn("tools/build/e2e-iso.sh --iso", self.code,
                      "el CI dejó de usar el mismo E2E que se corre a mano")

    def test_set_uo_pipefail(self):
        self.assertIn("set -uo pipefail", self.code)


class TestE2EISOSigueExigiendoLogin(unittest.TestCase):
    """El E2E del que depende el CI no puede haberse ablandado."""

    def test_busca_login(self):
        text = read(E2E)
        self.assertIn("login", text.lower())

    def test_falla_con_exit_1(self):
        self.assertIn("exit 1", code_only(read(E2E)))


if __name__ == "__main__":
    unittest.main()
