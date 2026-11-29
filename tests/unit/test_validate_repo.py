"""Pruebas del validador del repositorio (Fase 1).

No compilan el sistema operativo: verifican que la validación de estructura,
documentación, secretos y versión detecta correctamente fallos reales.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATOR_PATH = REPO_ROOT / "tools" / "testing" / "validate_repo.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_repo", str(VALIDATOR_PATH))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"no se pudo cargar el validador desde {VALIDATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    # dataclasses resuelve el modulo del dataclass via sys.modules: sin registro
    # previo, _process_class revienta con AttributeError sobre None.
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


class RepositoryHealthTest(unittest.TestCase):
    """El repositorio real debe pasar las categorías que no dependen de unittest."""

    @classmethod
    def setUpClass(cls):
        cls.v = load_validator()

    def test_validator_exists(self):
        self.assertTrue(VALIDATOR_PATH.is_file(), "falta tools/testing/validate_repo.py")

    def test_structure_passes_on_repo(self):
        check = self.v.check_structure(REPO_ROOT)
        self.assertTrue(check.passed, f"estructura inválida: {check.errors}")

    def test_docs_pass_on_repo(self):
        check = self.v.check_docs(REPO_ROOT)
        self.assertTrue(check.passed, f"documentación inválida: {check.errors}")

    def test_no_secrets_in_repo(self):
        check = self.v.check_secrets(REPO_ROOT, VALIDATOR_PATH)
        self.assertTrue(check.passed, f"secretos detectados: {check.errors}")

    def test_version_consistent(self):
        check = self.v.check_version(REPO_ROOT)
        self.assertTrue(check.passed, f"versión inconsistente: {check.errors}")

    def test_version_is_initial_development_version(self):
        self.assertEqual((REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip(), "0.1.0")

    def test_forbidden_artifacts_not_tracked(self):
        """Ningún binario/ISO/artefacto debe estar versionado.

        Se mira el índice de git, no el working tree: `build/out` y `build/work`
        son salidas locales del pipeline (ignoradas por .gitignore) y no deben
        romper la suite después de un build.
        """
        forbidden = {".iso", ".img", ".deb", ".vmdk", ".vdi"}
        try:
            out = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
                capture_output=True, check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            # sin git no hay "árbol versionable" que auditar: no es un fallo.
            self.skipTest("git no disponible: no se puede auditar el índice")
        tracked = [p for p in out.decode("utf-8", "replace").split("\0") if p]
        found = [p for p in tracked if Path(p).suffix.lower() in forbidden]
        self.assertEqual(found, [], f"artefactos de build versionados: {found}")


class StructureDetectionTest(unittest.TestCase):
    """La validación debe fallar cuando falta algo obligatorio."""

    def setUp(self):
        self.v = load_validator()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_directories_fail(self):
        check = self.v.check_structure(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("docs/architecture" in e for e in check.errors))

    def test_directory_without_readme_fails(self):
        for rel in self.v.REQUIRED_DIRS:
            (self.root / rel).mkdir(parents=True, exist_ok=True)
        for rel in self.v.REQUIRED_DIRS:
            (self.root / rel / "README.md").write_text("# placeholder\n", encoding="utf-8")
        (self.root / "desktop/shell/README.md").unlink()
        check = self.v.check_structure(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("desktop/shell" in e for e in check.errors))


class DocumentationDetectionTest(unittest.TestCase):
    def setUp(self):
        self.v = load_validator()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_doc_fails(self):
        check = self.v.check_docs(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("MASTER-ARCHITECTURE.md" in e for e in check.errors))

    def test_superficial_doc_fails(self):
        target = self.root / "docs/architecture/MASTER-ARCHITECTURE.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Título\n\nContenido vacío.\n", encoding="utf-8")
        check = self.v.check_docs(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("superficial" in e for e in check.errors))


class SecretDetectionTest(unittest.TestCase):
    def setUp(self):
        self.v = load_validator()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_detects_aws_key(self):
        sample = "AKIA" + "ABCDEFGHIJKLMNOP"
        (self.root / "config.txt").write_text(f"aws = {sample}\n", encoding="utf-8")
        check = self.v.check_secrets(self.root, self.root / "validate_repo.py")
        self.assertFalse(check.passed)
        self.assertTrue(any("AWS" in e for e in check.errors))

    def test_detects_private_key_block(self):
        block = "-----BEGIN " + "RSA PRIVATE KEY-----"
        (self.root / "id.txt").write_text(block + "\n", encoding="utf-8")
        check = self.v.check_secrets(self.root, self.root / "validate_repo.py")
        self.assertFalse(check.passed)
        self.assertTrue(any("clave privada" in e for e in check.errors))

    def test_clean_tree_passes(self):
        (self.root / "notes.md").write_text("# notas\n\nsin secretos\n", encoding="utf-8")
        check = self.v.check_secrets(self.root, self.root / "validate_repo.py")
        self.assertTrue(check.passed, check.errors)


class VersionDetectionTest(unittest.TestCase):
    def setUp(self):
        self.v = load_validator()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_invalid_semver_fails(self):
        (self.root / "VERSION").write_text("v1.0\n", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
        check = self.v.check_version(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("semver" in e for e in check.errors))

    def test_changelog_without_version_fails(self):
        (self.root / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n", encoding="utf-8")
        check = self.v.check_version(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("CHANGELOG" in e for e in check.errors))

    def test_valid_version_passes(self):
        (self.root / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 0.1.0\n", encoding="utf-8")
        check = self.v.check_version(self.root)
        self.assertTrue(check.passed, check.errors)


class ConfigDetectionTest(unittest.TestCase):
    def setUp(self):
        self.v = load_validator()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_invalid_json_fails(self):
        (self.root / "broken.json").write_text("{ not json", encoding="utf-8")
        check = self.v.check_configs(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any("broken.json" in e for e in check.errors))

    def test_missing_ci_workflow_fails(self):
        (self.root / "ok.json").write_text(json.dumps({"a": 1}), encoding="utf-8")
        check = self.v.check_configs(self.root)
        self.assertFalse(check.passed)
        self.assertTrue(any(".github/workflows" in e for e in check.errors))


if __name__ == "__main__":
    unittest.main()
