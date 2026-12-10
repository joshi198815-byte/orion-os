"""Contrato de la regla de higiene de disco (docs/development/DISK-HYGIENE.md).

Fija el comportamiento real de tools/development/clean-artifacts.py: qué
considera basura, qué conserva y qué se niega a borrar.
"""
from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "development" / "clean-artifacts.py"
DOC = REPO_ROOT / "docs" / "development" / "DISK-HYGIENE.md"


def load_module():
    spec = importlib.util.spec_from_file_location("clean_artifacts", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class DiskHygieneNameTest(unittest.TestCase):
    def setUp(self):
        self.m = load_module()

    def test_junk_patterns(self):
        for name in (
            "orion-os-0.1.0-amd64.img.pristine.7b4a01d1",
            "orion-os-0.1.0-amd64.img.pristine.7b4a01d1.sha256",
            "orion-os-0.1.0-amd64.img.pristine.7b4a01d1.truncated-1796098906",
            "image-graphical.log.run",
            "image-graphical.log.prev",
            "artifact-hash.pid",
            "virgl-run.tmp",
        ):
            self.assertTrue(self.m.is_junk_name(name), name)

    def test_entregable_no_es_basura(self):
        for name in (
            "orion-os-0.1.0-amd64.img",
            "orion-os-0.1.0-amd64.img.sha256",
            "orion-os-0.1.0-amd64.img.layout.txt",
        ):
            self.assertFalse(self.m.is_junk_name(name), name)


class DiskHygieneSafetyTest(unittest.TestCase):
    def setUp(self):
        self.m = load_module()
        self.tmp = Path(self._tmpdir())
        self.root = self.tmp / "repo"
        (self.root / ".git").mkdir(parents=True)

    def _tmpdir(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        return self._tmp.name

    def test_rechaza_rutas_fuera_de_la_raiz(self):
        outside = self.tmp / "afuera"
        outside.mkdir()
        self.assertFalse(self.m.is_inside(outside, self.root))
        self.assertFalse(self.m.is_inside(self.root / ".." / "afuera", self.root))

    def test_rechaza_dot_git(self):
        (self.root / ".git" / "config").write_text("x", encoding="utf-8")
        self.assertFalse(self.m.is_inside(self.root / ".git", self.root))
        self.assertFalse(self.m.is_inside(self.root / ".git" / "config", self.root))

    def test_acepta_rutas_internas(self):
        target = self.root / "build" / "work"
        target.mkdir(parents=True)
        self.assertTrue(self.m.is_inside(target, self.root))

    def test_plan_no_incluye_nada_del_exterior(self):
        fuera = self.tmp / "fuera.img"
        fuera.write_bytes(b"x")
        (self.root / ".git" / "HEAD").write_text("ref", encoding="utf-8")
        plan, warnings = self.m.build_plan(self.root)
        for path in plan:
            self.assertTrue(self.m.is_inside(path, self.root), path)
            self.assertNotIn(".git", path.parts)
        self.assertFalse(any("fuera.img" in str(p) for p in plan))
        self.assertEqual(warnings, [])


class DiskHygienePlanTest(unittest.TestCase):
    def setUp(self):
        self.m = load_module()
        self._tmp = __import__("tempfile").TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _make(self, rel: str, size: int = 1, mtime: float | None = None) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def test_conserva_la_imagen_mas_reciente_y_borra_las_viejas(self):
        old = self._make("build/out/img-0.1.0.img", 10, mtime=1_000_000)
        new = self._make("build/out/img-0.2.0.img", 10, mtime=2_000_000)
        old_side = self._make("build/out/img-0.1.0.img.sha256", 2, mtime=1_000_000)
        new_side = self._make("build/out/img-0.2.0.img.sha256", 2, mtime=2_000_000)

        junk = self.m.plan_output_dir(self.root / "build" / "out")

        self.assertIn(old, junk)
        self.assertIn(old_side, junk)
        self.assertNotIn(new, junk)
        self.assertNotIn(new_side, junk)

    def test_pristine_y_truncated_siempre_son_basura(self):
        live = self._make("build/out-orion/img.img", 5, mtime=2_000_000)
        pristine = self._make("build/out-orion/img.img.pristine.abc", 5, mtime=3_000_000)
        truncated = self._make("build/out-orion/img.img.pristine.abc.truncated-1", 5, mtime=3_000_000)

        junk = self.m.plan_output_dir(self.root / "build" / "out-orion")

        self.assertNotIn(live, junk)
        self.assertIn(pristine, junk)
        self.assertIn(truncated, junk)

    def test_dry_run_no_borra(self):
        target = self._make("build/work/rootfs/usr/bin/x", 10)
        self.m.main(["--root", str(self.root)])
        self.assertTrue(target.exists(), "el modo sin --apply no debe borrar")

    def test_apply_borra_y_reporta_ok(self):
        target = self._make("build/work/rootfs/usr/bin/x", 10)
        rc = self.m.main(["--root", str(self.root), "--apply"])
        self.assertEqual(rc, 0)
        self.assertFalse(target.exists())


class DiskHygieneDocTest(unittest.TestCase):
    def test_doc_existe_y_fija_las_reglas(self):
        text = DOC.read_text(encoding="utf-8")
        for needle in (
            "Regla única",
            "clean-artifacts.py",
            "--apply",
            "Presupuesto",
            "Prohibido `rm -rf",
        ):
            self.assertIn(needle, text)

    def test_gitignore_cubre_la_basura_de_la_raiz(self):
        ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".pytest_cache/", "$M", "$LOG"):
            self.assertIn(entry, ignored)


if __name__ == "__main__":
    unittest.main()
