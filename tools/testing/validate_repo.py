#!/usr/bin/env python3
"""Validación del repositorio ORION OS (Fase 1).

Comprueba lo que la especificación exige como verificable sin compilar nada:

1. Estructura obligatoria del monorepositorio.
2. Presencia de la documentación obligatoria.
3. Formato y validez de archivos de configuración (JSON de `.github`, `.jarvis` excluido).
4. Ausencia de secretos detectables.
5. Consistencia del archivo VERSION.
6. Ejecución de las pruebas disponibles (delegada a unittest).

Uso:
    python tools/testing/validate_repo.py           # valida el repo actual
    python tools/testing/validate_repo.py --root .  # raíz explícita
    python tools/testing/validate_repo.py --no-tests

Salida: un bloque por categoría y un resumen final. Exit code 0 sólo si todo pasa.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------- #
# Contrato de la Fase 1 (FASE1.md §3, §4 y §7)
# --------------------------------------------------------------------------- #

REQUIRED_DIRS = [
    "docs/architecture",
    "docs/development",
    "docs/decisions",
    "docs/roadmap",
    "platform/kernel",
    "platform/boot",
    "platform/system-base",
    "platform/packages",
    "platform/configuration",
    "desktop/compositor",
    "desktop/shell",
    "desktop/applications",
    "desktop/themes",
    "services/hardware",
    "services/networking",
    "services/power",
    "services/updates",
    "services/security",
    "ai/core",
    "ai/interfaces",
    "ai/permissions",
    "server",
    "installer",
    "tools/build",
    "tools/testing",
    "tools/development",
    "tests/unit",
    "tests/integration",
    "tests/system",
    "packaging",
    ".github/workflows",
]

REQUIRED_ROOT_FILES = [
    "README.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "VERSION",
    ".gitignore",
]

REQUIRED_DOCS = [
    "docs/architecture/MASTER-ARCHITECTURE.md",
    "docs/architecture/SYSTEM-DESIGN.md",
    "docs/architecture/SECURITY-ARCHITECTURE.md",
    "docs/architecture/HARDWARE-COMPATIBILITY.md",
    "docs/development/DEVELOPMENT-ENVIRONMENT.md",
    "docs/development/CODING-STANDARDS.md",
    "docs/development/GIT-WORKFLOW.md",
    "docs/development/BUILD-GUIDE.md",
    "docs/decisions/ADR-0001-monorepo.md",
    "docs/decisions/ADR-TEMPLATE.md",
    "docs/roadmap/IMPLEMENTATION-ROADMAP.md",
]

# Directorios que nunca se escanean (VCS, venv, cachés, metadatos del agente).
SKIP_DIRS = {".git", ".jarvis", "__pycache__", "node_modules", ".venv", "venv", "build", "dist"}

# Profundidad mínima para consider un documento "no genérico": un documento
# obligatorio con menos líneas no puede cubrir lo que la especificación pide.
# Las plantillas (ADR-TEMPLATE) son por naturaleza más cortas.
MIN_DOC_LINES = 30
MIN_TEMPLATE_LINES = 15

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")

# Patrones de secretos construidos por concatenación: así este archivo no se
# auto-detecta al escanearse a sí mismo.
SECRET_PATTERNS = [
    ("clave AWS", re.compile(r"AKIA" + r"[0-9A-Z]{16}")),
    ("token GitHub", re.compile(r"gh" + r"[pous]_[A-Za-z0-9]{36,}")),
    ("clave privada", re.compile(r"-----BEGIN " + r"(?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("token Slack", re.compile(r"xo" + r"x[bap]-[A-Za-z0-9-]{10,}")),
    ("API key genérica", re.compile(r"(?i)\bapi[_-]?key\s*[:=]\s*['\"][A-Za-z0-9]{24,}['\"]")),
]


@dataclass
class Check:
    """Resultado de una categoría de validación."""

    name: str
    passed: bool = True
    errors: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)

    def fail(self, message: str) -> None:
        self.passed = False
        self.errors.append(message)

    def ok(self, message: str) -> None:
        self.details.append(message)


def iter_files(root: Path, skip_dirs: set[str] = SKIP_DIRS) -> list[Path]:
    """Archivos del árbol, saltando directorios ignorados."""
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        for name in sorted(filenames):
            files.append(Path(dirpath) / name)
    return files


# --------------------------------------------------------------------------- #
# Chequeos
# --------------------------------------------------------------------------- #


def check_structure(root: Path) -> Check:
    check = Check("estructura")
    for rel in REQUIRED_DIRS:
        path = root / rel
        if not path.is_dir():
            check.fail(f"falta el directorio obligatorio: {rel}")
            continue
        readme = path / "README.md"
        if not readme.is_file():
            check.fail(f"directorio sin README.md: {rel}")
        elif not readme.read_text(encoding="utf-8", errors="replace").strip():
            check.fail(f"README.md vacío: {rel}")
        else:
            check.ok(rel)

    for rel in REQUIRED_ROOT_FILES:
        if not (root / rel).is_file():
            check.fail(f"falta el archivo raíz obligatorio: {rel}")

    stray = [d for d in (root / "ORION-OS").iterdir()] if (root / "ORION-OS").is_dir() else []
    if stray:
        check.fail("existe un directorio anidado ORION-OS/: la raíz del repo debe ser el monorepo")
    return check


def check_docs(root: Path) -> Check:
    check = Check("documentación")
    for rel in REQUIRED_DOCS:
        path = root / rel
        if not path.is_file():
            check.fail(f"falta el documento obligatorio: {rel}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = [ln for ln in text.splitlines() if ln.strip()]
        minimum = MIN_TEMPLATE_LINES if "TEMPLATE" in path.name else MIN_DOC_LINES
        if len(lines) < minimum:
            check.fail(f"documento demasiado superficial ({len(lines)} lineas): {rel}")
            continue
        if not re.search(r"^#\s+\S", text, re.MULTILINE):
            check.fail(f"documento sin título de nivel 1: {rel}")
            continue
        check.ok(f"{rel} ({len(lines)} líneas)")

    adrs = sorted((root / "docs/decisions").glob("ADR-[0-9][0-9][0-9][0-9]-*.md"))
    if not adrs:
        check.fail("no hay ningún ADR numerado en docs/decisions")
    else:
        check.ok(f"{len(adrs)} ADR numerado(s)")
    return check


def check_configs(root: Path) -> Check:
    check = Check("configuración")
    json_count = 0
    for path in iter_files(root, SKIP_DIRS | {"tests"}):
        if path.suffix != ".json":
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            check.fail(f"JSON inválido en {path.relative_to(root)}: {exc}")
        else:
            json_count += 1
    check.ok(f"{json_count} archivo(s) JSON válidos" if json_count else "sin archivos JSON en el árbol")

    workflows = sorted((root / ".github/workflows").glob("*.y*ml"))
    if not workflows:
        check.fail("no hay workflow de CI en .github/workflows")
    else:
        for wf in workflows:
            text = wf.read_text(encoding="utf-8", errors="replace")
            if "jobs:" not in text or "on:" not in text:
                check.fail(f"workflow incompleto (falta 'on:' o 'jobs:'): {wf.name}")
            else:
                check.ok(f"workflow {wf.name}")

    gitignore = root / ".gitignore"
    if gitignore.is_file():
        content = gitignore.read_text(encoding="utf-8", errors="replace")
        if not any(line.strip() and not line.strip().startswith("#") for line in content.splitlines()):
            check.fail(".gitignore sin reglas efectivas")
        else:
            check.ok(".gitignore con reglas")
    return check


def check_secrets(root: Path, self_path: Path) -> Check:
    check = Check("secretos")
    scanned = 0
    for path in iter_files(root):
        if path.resolve() == self_path.resolve():
            continue
        if path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for label, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                line_no = text.count("\n", 0, match.start()) + 1
                check.fail(
                    f"posible secreto ({label}) en {path.relative_to(root)}:{line_no}"
                )
    check.ok(f"{scanned} archivo(s) escaneados")
    return check


def check_version(root: Path) -> Check:
    check = Check("versión")
    version_file = root / "VERSION"
    if not version_file.is_file():
        check.fail("falta VERSION")
        return check
    version = version_file.read_text(encoding="utf-8").strip()
    if not VERSION_RE.match(version):
        check.fail(f"VERSION no es semver X.Y.Z: '{version}'")
        return check
    check.ok(f"VERSION = {version}")

    changelog = root / "CHANGELOG.md"
    if not changelog.is_file():
        check.fail("falta CHANGELOG.md")
    else:
        text = changelog.read_text(encoding="utf-8", errors="replace")
        if version not in text:
            check.fail(f"CHANGELOG.md no menciona la versión {version}")
        else:
            check.ok(f"CHANGELOG.md menciona {version}")

    readme = root / "README.md"
    if readme.is_file() and not readme.read_text(encoding="utf-8", errors="replace").strip():
        check.fail("README.md raíz vacío")
    return check


def check_tests(root: Path) -> Check:
    check = Check("pruebas")
    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        check.fail("falta el directorio tests/")
        return check
    test_files = sorted(tests_dir.rglob("test_*.py"))
    if not test_files:
        check.fail("no hay pruebas (tests/**/test_*.py)")
        return check
    check.ok(f"{len(test_files)} archivo(s) de prueba encontrados")
    return check


def check_adr_guard(root: Path) -> Check:
    """ADR-0007 y su guard de display-manager (sin bash, sin QEMU)."""
    check = Check("ADR/guard display-manager")
    adr = root / "docs/decisions/ADR-0007-display-manager.md"
    build = root / "tools/build/build-base-image.sh"
    probe = root / "tools/testing/check-dm-guard.sh"
    if not adr.is_file():
        check.fail("falta docs/decisions/ADR-0007-display-manager.md")
    elif "orion-graphical.target" not in adr.read_text(encoding="utf-8", errors="replace"):
        check.fail("ADR-0007 no documenta el modelo orion-graphical.target")
    else:
        check.ok("ADR-0007 presente y con el modelo de arranque declarado")
    if not build.is_file():
        check.fail("falta tools/build/build-base-image.sh")
    else:
        text = build.read_text(encoding="utf-8", errors="replace")
        if "DM_ABSENT=SI" not in text or "/etc/systemd/system/display-manager.service" not in text:
            check.fail("build-base-image.sh perdió el guard DM_ABSENT (ADR-0007)")
        else:
            check.ok("guard DM_ABSENT en el build")
    if not probe.is_file():
        check.fail("falta tools/testing/check-dm-guard.sh")
    else:
        check.ok("prueba del guard versionada")
    return check


def run_unittest(root: Path) -> Check:
    check = Check("unittest")
    import subprocess

    proc = subprocess.run(
        # `-t .` fija el top-level dir en la raíz del repo: sin él, discover usa
        # `tests/` como raíz y los módulos se importan como `test_x`, rompiendo
        # `from tests.unit...` (33 import errors). Debe coincidir con run-checks.sh.
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    last = [ln for ln in output.strip().splitlines() if ln.strip()]
    for line in last[-3:]:
        check.ok(line.strip())
    if proc.returncode != 0:
        check.fail(f"unittest terminó con exit code {proc.returncode}")
    return check


# --------------------------------------------------------------------------- #
# Runner
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validación del repositorio ORION OS")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--no-tests", action="store_true", help="no ejecutar unittest discover")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if not (root / "VERSION").is_file():
        print(f"ERROR: {root} no parece la raíz del repositorio (falta VERSION)")
        return 2

    print(f"ORION OS - validacion del repositorio\nRaiz: {root}\n")

    checks = [
        check_structure(root),
        check_docs(root),
        check_configs(root),
        check_secrets(root, Path(__file__).resolve()),
        check_version(root),
        check_tests(root),
        check_adr_guard(root),
    ]
    if not args.no_tests:
        checks.append(run_unittest(root))

    total = len(checks)
    passed = 0
    for check in checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"[{status}] {check.name}")
        for detail in check.details:
            print(f"       - {detail}")
        for error in check.errors:
            print(f"       X {error}")
        passed += 1 if check.passed else 0
        print()

    print(f"RESUMEN {passed}/{total} categorias PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
