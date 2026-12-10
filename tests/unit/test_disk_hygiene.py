"""Contrato de la regla de higiene de disco (docs/development/DISK-HYGIENE.md).

Fija el comportamiento real de tools/development/clean-artifacts.py: que
considera basura, que conserva, que se niega a borrar y como reporta.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "development" / "clean-artifacts.py"
DOC = REPO_ROOT / "docs" / "development" / "DISK-HYGIENE.md"


def load_module(name: str = "clean_artifacts"):
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class TmpRepoTest(unittest.TestCase):
    """Raiz temporal con .git/ para ejercitar las guardas."""

    def setUp(self):
        self.m = load_module(f"clean_artifacts_{self._testMethodName}")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        (self.root / ".git").mkdir(parents=True)

    def _make(self, rel: str, size: int = 1, mtime: float | None = None) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def _run(self, *extra: str) -> tuple[int, str]:
        """Corre main sobre la raiz temporal (externa al repo: --force-root)."""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rc = self.m.main(["--root", str(self.root), "--force-root", *extra])
        return rc, buffer.getvalue()


class DiskHygieneNameTest(TmpRepoTest):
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


class DiskHygieneSafetyTest(TmpRepoTest):
    def test_rechaza_rutas_fuera_de_la_raiz(self):
        outside = Path(self._tmp.name) / "afuera"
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
        fuera = Path(self._tmp.name) / "fuera.img"
        fuera.write_bytes(b"x")
        (self.root / ".git" / "HEAD").write_text("ref", encoding="utf-8")
        plan, warnings = self.m.build_plan(self.root)
        for path in plan:
            self.assertTrue(self.m.is_inside(path, self.root), path)
            self.assertNotIn(".git", path.parts)
        self.assertFalse(any("fuera.img" in str(p) for p in plan))
        self.assertEqual(warnings, [])

    def test_root_fuera_del_repo_aborta_sin_borrar(self):
        fuera = Path(self._tmp.name) / "ajeno"
        victima = fuera / "build" / "work" / "x"
        victima.parent.mkdir(parents=True, exist_ok=True)
        victima.write_bytes(b"x" * 10)

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rc = self.m.main(["--root", str(fuera), "--apply"])

        self.assertEqual(rc, 2, buffer.getvalue())
        self.assertIn("fuera del repo", buffer.getvalue())
        self.assertTrue(victima.exists(), "no debe borrar nada sin --force-root")

    def test_force_root_permite_raiz_externa(self):
        fuera = Path(self._tmp.name) / "ajeno2"
        victima = fuera / "build" / "work" / "x"
        victima.parent.mkdir(parents=True, exist_ok=True)
        victima.write_bytes(b"x" * 10)

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            rc = self.m.main(["--root", str(fuera), "--apply", "--force-root"])

        self.assertEqual(rc, 0, buffer.getvalue())
        self.assertFalse(victima.exists())


class DiskHygienePlanTest(TmpRepoTest):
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
        truncated = self._make(
            "build/out-orion/img.img.pristine.abc.truncated-1", 5, mtime=3_000_000
        )

        junk = self.m.plan_output_dir(self.root / "build" / "out-orion")

        self.assertNotIn(live, junk)
        self.assertIn(pristine, junk)
        self.assertIn(truncated, junk)

    def test_sidecar_huerfano_es_basura(self):
        live = self._make("build/out/img-a.img", 10, mtime=2_000_000)
        huerfano = self._make("build/out/img-viejo.img.sha256", 2, mtime=2_000_000)

        junk = self.m.plan_output_dir(self.root / "build" / "out")

        self.assertNotIn(live, junk)
        self.assertIn(huerfano, junk)

    def test_dry_run_no_borra(self):
        target = self._make("build/work/rootfs/usr/bin/x", 10)
        rc, out = self._run()
        self.assertEqual(rc, 0, out)
        self.assertTrue(target.exists(), "el modo sin --apply no debe borrar")

    def test_apply_borra_y_reporta_ok(self):
        target = self._make("build/work/rootfs/usr/bin/x", 10)
        rc, out = self._run("--apply")
        self.assertEqual(rc, 0, out)
        self.assertIn("RESULTADO=OK", out)
        self.assertFalse(target.exists())

    def test_directorios_regenerables_anidados(self):
        cache = self._make("tools/x/__pycache__/a.pyc", 10)
        virgl = self._make("docs/evidence/phase4-virgl/VIRGL-2026/qemu.log", 10)
        prev = self._make("docs/evidence/desktop-mvp/prev-run-1/shot.png", 10)

        plan, _warnings = self.m.build_plan(self.root)

        for expected in (cache.parent, virgl.parents[0], prev.parents[0]):
            self.assertTrue(
                any(p == expected or p in expected.parents for p in plan), expected
            )

    def test_fallo_parcial_no_reporta_todo_como_liberado(self):
        self._make("build/work/a", 1000)
        self._make("out/b", 1000)
        original = self.m.remove

        def falla_en_work(path):
            if "work" in str(path):
                raise OSError("simulado")
            original(path)

        self.m.remove = falla_en_work
        try:
            rc, out = self._run("--apply")
        finally:
            self.m.remove = original

        self.assertEqual(rc, 1, out)
        self.assertIn("RESULTADO=FALLO", out)
        self.assertIn("fallos=1", out)
        liberado = out.split("liberado=")[1].split(" ")[0]
        self.assertEqual(liberado, "1000.0", "sólo debe contar lo que se borró")

    def test_symlink_roto_no_rompe_el_conteo(self):
        link = self.root / "build" / "work" / "colgado.pid"
        link.parent.mkdir(parents=True)
        try:
            os.symlink(self.root / "no-existe", link)
        except (OSError, NotImplementedError):
            self.skipTest("sin privilegios de symlink en esta plataforma")

        rc, out = self._run()
        self.assertEqual(rc, 0, out)
        self.assertIn("recuperables", out)


class DiskHygieneGitGuardTest(TmpRepoTest):
    """Lo versionado se conserva aunque un .gitignore lo ignore."""

    def setUp(self):
        super().setUp()
        r = subprocess.run(
            ["git", "-C", str(self.root), "init", "-q"],
            capture_output=True,
        )
        if r.returncode != 0:
            self.skipTest("git no disponible")

    def test_no_borra_evidencia_versionada(self):
        tracked = self._make("docs/evidence/phase4-virgl/VIRGL-1/report.txt", 10)
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "add",
                "-f",
                "docs/evidence/phase4-virgl/VIRGL-1/report.txt",
            ],
            check=True,
            capture_output=True,
        )
        (self.root / ".gitignore").write_text(
            "docs/evidence/**/VIRGL-*\n", encoding="utf-8"
        )

        rc, out = self._run("--apply")

        self.assertEqual(rc, 0, out)
        self.assertTrue(
            tracked.exists(), "el archivo versionado no debe borrarse"
        )

    def test_borra_lo_no_versionado_del_mismo_arbol(self):
        huerfano = self._make("docs/evidence/phase4-virgl/VIRGL-2/dump.log", 10)
        subprocess.run(
            ["git", "-C", str(self.root), "add", "-f", ".gitignore"],
            capture_output=True,
        )

        rc, out = self._run("--apply")

        self.assertEqual(rc, 0, out)
        self.assertFalse(huerfano.exists())


class DiskHygieneDocTest(unittest.TestCase):
    def test_doc_existe_y_fija_las_reglas(self):
        text = DOC.read_text(encoding="utf-8")
        for needle in (
            "Regla única",
            "clean-artifacts.py",
            "--apply",
            "--force-root",
            "Presupuesto",
            "1 imagen viva",
            "Prohibido `rm -rf",
        ):
            self.assertIn(needle, text)

    def test_doc_y_codigo_declaran_la_misma_basura(self):
        """El doc no puede prometer limpieza que el script no hace."""
        module = load_module("clean_artifacts_doc")
        doc = DOC.read_text(encoding="utf-8")
        patrones = list(module.JUNK_FILE_GLOBS) + list(module.JUNK_DIR_GLOBS)
        patrones += list(module.JUNK_DIRS) + list(module.ROOT_JUNK_NAMES)
        faltantes = []
        for patron in patrones:
            base = patron.replace("**/", "").split("/")[-1]
            clave = base.replace("*", "")
            if clave and clave not in doc:
                faltantes.append((patron, clave))
        self.assertEqual(faltantes, [], "el doc no menciona estos patrones")

    def test_gitignore_cubre_la_basura_de_la_raiz(self):
        ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".pytest_cache/", "$M", "$LOG"):
            self.assertIn(entry, ignored)


if __name__ == "__main__":
    unittest.main()
