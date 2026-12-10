"""Medidor de la taskbar (tools/lab/taskbar-activity.py): contrato y anti falso positivo.

El medidor trabaja sobre un frame PPM real del guest: cuenta tramos de pixeles que
se separan del fondo de la barra superior. No "lee" titulos (es un raster).

El caso que motivo estos tests: sobre un frame real con la barra vacia el medidor
informaba `TASKBAR_CHIPS=1` con un tramo `0-1280` — estaba contando el degradado
del fondo como si fuera un chip. Un chip nunca ocupa casi todo el ancho, asi que
los tramos demasiado anchos se descartan (`--max-chip-ratio`, 45% por defecto).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "lab" / "taskbar-activity.py"

W, H = 1280, 200
BAR_H = 40
BG = (8, 15, 35)
CHIP = (34, 40, 70)


def write_ppm(path: Path, rows: list[list[tuple[int, int, int]]]) -> None:
    height = len(rows)
    width = len(rows[0])
    with path.open("wb") as fh:
        fh.write(f"P6\n{width} {height}\n255\n".encode("ascii"))
        for row in rows:
            fh.write(bytes(bytearray([c for px in row for c in px])))


def base_rows() -> list[list[tuple[int, int, int]]]:
    return [[BG] * W for _ in range(H)]


def paint(rows: list[list[tuple[int, int, int]]], y: int, x0: int, x1: int, color) -> None:
    for x in range(x0, x1):
        rows[y][x] = color


class TaskbarActivity(unittest.TestCase):
    def run_measure(self, rows) -> tuple[int, str]:
        with tempfile.NamedTemporaryFile(suffix=".ppm", delete=False) as tmp:
            path = Path(tmp.name)
        try:
            write_ppm(path, rows)
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--bar-height", str(BAR_H)],
                capture_output=True, text=True, timeout=120,
            )
            return proc.returncode, proc.stdout
        finally:
            path.unlink(missing_ok=True)

    def test_barra_vacia_no_inventa_chips(self):
        rows = base_rows()
        rc, out = self.run_measure(rows)
        self.assertEqual(rc, 0, out)
        self.assertIn("TASKBAR_CHIPS=0", out)
        self.assertIn("TASKBAR_VERDICT=NO_CHIPS", out)

    def test_banda_de_ancho_completo_no_es_un_chip(self):
        # El falso positivo medido: una banda que cruza toda la barra.
        rows = base_rows()
        for y in range(2, BAR_H - 2):
            paint(rows, y, 0, W, CHIP)
        rc, out = self.run_measure(rows)
        self.assertEqual(rc, 0, out)
        self.assertIn("TASKBAR_CHIPS=0", out)
        self.assertIn("TASKBAR_VERDICT=NO_CHIPS", out)

    def test_dos_chips_se_cuentan(self):
        rows = base_rows()
        for y in range(8, BAR_H - 8):
            paint(rows, y, 560, 680, CHIP)
            paint(rows, y, 700, 820, CHIP)
        rc, out = self.run_measure(rows)
        self.assertEqual(rc, 0, out)
        self.assertIn("TASKBAR_CHIPS=2", out)
        self.assertIn("TASKBAR_VERDICT=CHIPS", out)

    def test_ppm_invalido_sale_2(self):
        with tempfile.NamedTemporaryFile(suffix=".ppm", delete=False) as tmp:
            path = Path(tmp.name)
            tmp.write(b"P3\n1 1\n255\n0 0 0\n")
        try:
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                capture_output=True, text=True, timeout=120,
            )
        finally:
            path.unlink(missing_ok=True)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("TASKBAR_VERDICT=ERROR", proc.stdout)


if __name__ == "__main__":
    unittest.main()
