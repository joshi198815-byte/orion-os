"""Contrato de tools/build/build-disk-image.sh.

Fallo real que este test congela (corrida del 2026-12-10 sobre un rootfs
incompleto, sin /lib/modules):

`kver=$(ls ... | sort -V | tail -n1)` bajo `set -euo pipefail` abortaba en la
asignacion (pipefail propaga el 2 del `ls`), asi que el `die` de la linea
siguiente -el que explica el motivo- nunca se ejecutaba: el script moria con
rc=2 despues del step de GRUB sin imprimir nada. El operador no tenia forma de
saber que el rootfs estaba incompleto.

Sobre el trap `cleanup`: se comprobo empiricamente que bash YA conserva el
status previo a traves de un trap EXIT (`return 0` no lo pisa), asi que el
`rc=$?` + `exit "$rc"` es propagacion explicita, no un bugfix. Los tests fijan
la forma; no afirman que sin ella el status se pierda.

Se comparan lineas de codigo (sin comentarios): los comentarios citan a proposito
lo eliminado y romperian los assertNotIn.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "build" / "build-disk-image.sh"


def code_only(text: str) -> str:
    """Lineas que no son comentario ni estan vacias."""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        out.append(line)
    return "\n".join(out)


class BuildDiskImageContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = SCRIPT.read_text(encoding="utf-8")
        cls.code = code_only(cls.raw)

    def test_script_exists(self) -> None:
        self.assertTrue(SCRIPT.is_file(), f"falta {SCRIPT}")

    def test_cleanup_preserves_exit_status(self) -> None:
        """El trap captura el status y sale con el (propagacion explicita).

        Nota medida: bash YA conserva el status previo a traves de un trap EXIT,
        asi que `return 0` no producia el rc=0 que se le atribuyo. Se mantiene la
        captura explicita porque es inequivoca y no depende de esa sutileza, pero
        este test fija la FORMA, no afirma que sin ella el status se pierda.
        """
        match = re.search(r"^cleanup\(\) \{.*?^\}", self.code, re.M | re.S)
        self.assertIsNotNone(match, "no se encontro la funcion cleanup()")
        body = match.group(0)

        self.assertIn("rc=$?", body,
                      "cleanup debe capturar $? en su primera linea")
        self.assertIn('exit "$rc"', body,
                      "cleanup debe salir con el status capturado")

    def test_kver_assignment_cannot_abort_before_die(self) -> None:
        """Sin `|| kver=` el die de rootfs incompleto es codigo muerto."""
        self.assertIn("|| kver=", self.code,
                      "la asignacion de kver debe tolerar el fallo del ls")
        self.assertIn('die "no hay kernel instalado', self.code,
                      "falta el diagnostico de rootfs sin kernel")

    def test_missing_kernel_points_to_base_image_build(self) -> None:
        """El mensaje debe decir que hacer, no solo que falta."""
        self.assertIn("build-base-image.sh", self.code,
                      "el die debe indicar build-base-image.sh como salida")

    def test_rootfs_precondition_checked(self) -> None:
        self.assertIn("build-base-image.sh", self.code)
        self.assertIn("[ -d \"$ORION_ROOTFS\" ]", self.code,
                      "debe validar que exista el rootfs antes de empaquetar")

    def test_no_rsync_in_toolchain(self) -> None:
        """El rootfs se escribe con mkfs.ext4 -d en un solo pase.

        `rsync` quedo prohibido en las DOS herramientas del pipeline: en
        build-disk-image.sh porque montar+rsync desde WSL2 reiniciaba la VM a
        mitad del copiado, y en build-base-image.sh porque era una dependencia
        fantasma (require_cmd abortaba si faltaba, y ya nadie lo invocaba).
        """
        self.assertIn("mkfs.ext4 -q -F", self.code)
        requires = [line for line in self.code.splitlines() if "require_cmd" in line]
        self.assertTrue(requires, "falta la linea require_cmd")
        for line in requires:
            self.assertNotIn("rsync", line,
                             "rsync no debe volver a la toolchain (reinicia WSL2)")

    def test_base_image_does_not_require_rsync(self) -> None:
        """build-base-image.sh no debe exigir una herramienta que no usa."""
        base = ROOT / "tools" / "build" / "build-base-image.sh"
        self.assertTrue(base.is_file(), f"falta {base}")
        base_code = code_only(base.read_text(encoding="utf-8"))
        for line in base_code.splitlines():
            if "require_cmd" in line:
                self.assertNotIn("rsync", line,
                                 "rsync no se usa: exigirlo rompe el build sin motivo")
        self.assertNotIn("rsync ", base_code,
                         "build-base-image.sh invoca rsync y no deberia")

    def test_lab_env_does_not_probe_rsync(self) -> None:
        """El chequeo de toolchain del lab no debe pedir rsync."""
        lab = ROOT / "tools" / "lab" / "lab-env.sh"
        self.assertTrue(lab.is_file(), f"falta {lab}")
        lab_code = code_only(lab.read_text(encoding="utf-8"))
        probes = [line for line in lab_code.splitlines() if "for t in " in line]
        self.assertTrue(probes, "no se encontro el bucle de toolchain del lab")
        for line in probes:
            self.assertNotIn("rsync", line,
                             "el lab ya no necesita rsync en el pipeline")


if __name__ == "__main__":
    unittest.main()
