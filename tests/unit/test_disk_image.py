"""Pruebas de la imagen de disco GPT/UEFI generada por build-disk-image.sh.

Se saltan si la imagen no existe todavía: así `python -m unittest discover` sigue
siendo válido en cualquier host, y en CI (o tras un build) validan el artefacto real.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "build" / "out"


def find_image() -> Path | None:
    if not OUT_DIR.is_dir():
        return None
    images = sorted(OUT_DIR.glob("orion-os-*.img"))
    return images[0] if images else None


IMG = find_image()
HAVE_IMG = IMG is not None


@unittest.skipUnless(HAVE_IMG, "imagen no construida (corré tools/build/build.sh)")
class DiskImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = IMG
        cls.layout = cls.run_tool(["parted", "-s", str(cls.img), "unit", "MiB", "print"])

    @staticmethod
    def run_tool(cmd: list[str]) -> str:
        if not shutil.which(cmd[0]):
            raise unittest.SkipTest(f"{cmd[0]} no disponible")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise AssertionError(f"{cmd} falló: {proc.stdout}{proc.stderr}")
        return proc.stdout

    def test_label_is_gpt(self):
        self.assertIn("gpt", self.layout.lower())

    def test_two_partitions(self):
        self.assertIn("Number", self.layout)
        self.assertRegex(self.layout, r"\s1\s")
        self.assertRegex(self.layout, r"\s2\s")

    def test_partition_one_is_esp(self):
        self.assertIn("esp", self.layout.lower())
        self.assertIn("fat32", self.layout.lower())

    def test_partition_names(self):
        names = self.run_tool(["sgdisk", "-p", str(self.img)])
        self.assertIn("ORIONESP", names)
        self.assertIn("ORIONROOT", names)

    def test_alignment(self):
        first = re.search(r"^\s*1\s+(\d+(?:\.\d+)?)MiB", self.layout, re.MULTILINE)
        self.assertIsNotNone(first, "no pude leer el inicio de la partición 1")
        self.assertAlmostEqual(float(first.group(1)), 1.0, delta=0.01)

    def test_uefi_fallback_loader_present(self):
        listing = self.run_tool(["parted", "-s", str(self.img), "unit", "MiB", "print"])
        self.assertIn("boot", listing.lower())

    def test_checksum_file(self):
        sha = Path(str(self.img) + ".sha256")
        self.assertTrue(sha.is_file(), "falta el .sha256 junto a la imagen")
        line = sha.read_text(encoding="utf-8").split()
        self.assertEqual(len(line), 2)
        self.assertRegex(line[0], r"^[0-9a-f]{64}$")
        self.assertEqual(line[1].lstrip("*"), self.img.name)

    def test_manifest_present(self):
        manifest = OUT_DIR / f"{self.img.stem}.manifest"
        self.assertTrue(manifest.is_file(), "falta el manifiesto de build")
        body = manifest.read_text(encoding="utf-8")
        for key in ("version=", "arch=", "suite=", "image_bytes=", "sha256="):
            self.assertIn(key, body)


if __name__ == "__main__":
    unittest.main()
