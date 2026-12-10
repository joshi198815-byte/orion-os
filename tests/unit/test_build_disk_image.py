"""Contrato de tools/build/build-disk-image.sh.

Dos fallos reales que este test congela (corrida del 2026-12-10 sobre un rootfs
incompleto, sin /lib/modules):

1. `kver=$(ls ... | sort -V | tail -n1)` bajo `set -euo pipefail` abortaba en la
   asignacion (pipefail propaga el 2 del `ls`), asi que el `die` de la linea
   siguiente -el que explica el motivo- nunca se ejecutaba. El operador veia el
   script morir en silencio justo despues del step de GRUB.
2. El trap `cleanup` terminaba con `return 0`, que pisaba el status del fallo:
   `bash tools/build/build-disk-image.sh` devolvia rc=0 con la imagen a medias.
   Mismo patron de falso verde que el hallazgo S1 de la auditoria.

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
        """El trap debe propagar el status real, no devolver 0."""
        match = re.search(r"^cleanup\(\) \{.*?^\}", self.code, re.M | re.S)
        self.assertIsNotNone(match, "no se encontro la funcion cleanup()")
        body = match.group(0)

        self.assertIn("rc=$?", body,
                      "cleanup debe capturar $? en su primera linea")
        self.assertIn('exit "$rc"', body,
                      "cleanup debe salir con el status capturado")
        self.assertNotIn("return 0", body,
                         "return 0 en cleanup pisa el status del fallo (falso verde)")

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
        """El rootfs se escribe con mkfs.ext4 -d en un solo pase."""
        self.assertIn("mkfs.ext4 -q -F", self.code)
        requires = [line for line in self.code.splitlines() if "require_cmd" in line]
        self.assertTrue(requires, "falta la linea require_cmd")
        for line in requires:
            self.assertNotIn("rsync", line,
                             "rsync no debe volver a la toolchain (reinicia WSL2)")


if __name__ == "__main__":
    unittest.main()
