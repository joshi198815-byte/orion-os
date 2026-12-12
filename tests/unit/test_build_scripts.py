"""Pruebas de los scripts de build de Fase 2.

Verifican sintaxis, contrato de variables y coherencia entre los manifiestos de
paquetes y los scripts. No requieren root ni construyen la imagen.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_DIR = REPO_ROOT / "tools" / "build"
CONFIG_DIR = REPO_ROOT / "platform" / "system-base" / "config"

SCRIPTS = [
    BUILD_DIR / "build.sh",
    BUILD_DIR / "build-base-image.sh",
    BUILD_DIR / "build-disk-image.sh",
    BUILD_DIR / "run-qemu.sh",
    BUILD_DIR / "lib" / "common.sh",
]

BASH = shutil.which("bash")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def bash_candidates(path: Path) -> list[str]:
    """Rutas posibles para que el `bash` encontrado pueda abrir `path`.

    En Windows `shutil.which("bash")` puede ser Git Bash (`/c/...`) o el stub de
    WSL (`/mnt/c/...`): no se puede adivinar, se prueban ambas.
    """
    text = str(path)
    if os.name != "nt":
        return [text]
    drive = path.drive.rstrip(":").lower()
    rest = text[len(path.drive):].replace("\\", "/")
    cands = [text, f"{path.drive}{rest}"]
    if len(drive) == 1:
        cands += [f"/c{rest}", f"/mnt/{drive}{rest}", f"/{drive}{rest}"]
    seen, out = set(), []
    for c in cands:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def bash_path(path: Path) -> str | None:
    """Primera forma de la ruta que el bash encontrado reconoce, o None."""
    if not BASH:
        return None
    for cand in bash_candidates(path):
        proc = subprocess.run(
            [BASH, "-c", f'test -f "{cand}"'], capture_output=True, text=True
        )
        if proc.returncode == 0:
            return cand
    return None


class BuildScriptsExistTest(unittest.TestCase):
    def test_scripts_present(self):
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                self.assertTrue(script.is_file(), f"falta {script}")
                self.assertIn("#!/usr/bin/env bash", read(script).splitlines()[0])

    def test_package_manifests_present(self):
        for name in ("packages-base.txt", "packages-optional.txt", "packages-diagnostics.txt"):
            self.assertTrue((CONFIG_DIR / name).is_file(), f"falta {name}")

    def test_os_release_template(self):
        tmpl = CONFIG_DIR / "os-release.in" / "orion-os-release"
        self.assertTrue(tmpl.is_file())
        body = read(tmpl)
        for key in ("NAME=", "ID=orion", "ID_LIKE=ubuntu", "VERSION_ID=", "BASE_CODENAME="):
            self.assertIn(key, body)


class PackageManifestTest(unittest.TestCase):
    REQUIRED = [
        "systemd-sysv",
        "linux-image-virtual",
        "grub-efi-amd64-bin",
        "grub-common",
        "network-manager",
        "initramfs-tools",
        "e2fsprogs",
        "dosfstools",
    ]

    def parsed(self, name: str) -> list[str]:
        out = []
        for raw in read(CONFIG_DIR / name).splitlines():
            line = raw.split("#", 1)[0].strip()
            if line:
                out.append(line)
        return out

    def test_entries_are_valid_package_names(self):
        pattern = re.compile(r"^[a-z0-9][a-z0-9+.-]+$")
        for name in ("packages-base.txt", "packages-optional.txt", "packages-diagnostics.txt"):
            for pkg in self.parsed(name):
                with self.subTest(file=name, pkg=pkg):
                    self.assertRegex(pkg, pattern, f"nombre de paquete inválido: {pkg}")

    def test_base_contains_required_packages(self):
        base = set(self.parsed("packages-base.txt"))
        for pkg in self.REQUIRED:
            self.assertIn(pkg, base, f"{pkg} falta en packages-base.txt")

    def test_no_duplicates_in_base(self):
        base = self.parsed("packages-base.txt")
        self.assertEqual(len(base), len(set(base)), "hay paquetes duplicados en packages-base.txt")


class ShellSyntaxTest(unittest.TestCase):
    def test_bash_n(self):
        if not BASH:
            self.skipTest("bash no disponible")
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                target = bash_path(script)
                if target is None:
                    self.skipTest(f"bash no puede abrir rutas del repo ({script.name})")
                proc = subprocess.run(
                    [BASH, "-n", target], capture_output=True, text=True
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)


class BuildContractTest(unittest.TestCase):
    """Los scripts deben respetar el contrato de rutas, etiquetas y versiones."""

    def test_common_defines_contract(self):
        body = read(BUILD_DIR / "lib" / "common.sh")
        for token in (
            "ORION_ROOTFS",
            "ORION_OUT",
            "ORION_LABEL_ESP",
            "ORION_LABEL_ROOT",
            "ORION_SUITE",
            "ORION_VERSION",
        ):
            self.assertIn(token, body, f"common.sh no define {token}")

    def test_mmdebstrap_reintenta_los_indices(self):
        """Un espejo del pool sin la suite da 404 puntual: apt debe reintentar."""
        body = read(BUILD_DIR / "build-base-image.sh")
        self.assertIn('Acquire::Retries "3";', body)
        self.assertIn('Acquire::By-Hash "yes";', body)

    def test_version_read_from_canonical_file(self):
        version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertIn("VERSION", read(BUILD_DIR / "lib" / "common.sh"))

    def test_disk_image_layout_contract(self):
        body = read(BUILD_DIR / "build-disk-image.sh")
        self.assertIn("mklabel gpt", body)
        self.assertIn("set 1 esp on", body)
        self.assertIn("x86_64-efi", body)
        self.assertIn("BOOTX64.EFI", body)
        self.assertIn("ORION_LABEL_ESP", body)
        self.assertIn("ORION_LABEL_ROOT", body)
        self.assertIn("sha256", body, "la imagen debe publicar checksum")

    def test_fstab_mounts_by_label(self):
        body = read(BUILD_DIR / "build-base-image.sh")
        self.assertIn("LABEL=${ORION_LABEL_ROOT}", body)
        self.assertIn("LABEL=${ORION_LABEL_ESP}", body)

    def test_rootfs_builder_writes_identity(self):
        body = read(BUILD_DIR / "build-base-image.sh")
        self.assertIn("os-release", body)
        self.assertIn("/etc/fstab", body)
        self.assertIn("machine-id", body)
        self.assertIn("sources.list", body)

    def test_qemu_runner_uses_uefi(self):
        body = read(BUILD_DIR / "run-qemu.sh")
        self.assertIn("if=pflash", body)
        self.assertIn("OVMF", body)
        self.assertIn("-nographic", body)

    def test_scripts_are_executable_or_sourced(self):
        if os.name == "nt":
            self.skipTest("permisos POSIX no aplican en Windows")
        for script in SCRIPTS:
            self.assertTrue(os.access(script, os.R_OK))


if __name__ == "__main__":
    unittest.main()
