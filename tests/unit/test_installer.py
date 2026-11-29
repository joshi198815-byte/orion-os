"""Pruebas del instalador de ORION OS (Fase 3).

Verifican contratos que pueden comprobarse sin root y sin disco:
  - el instalador existe, es ejecutable y su sintaxis bash es válida;
  - rechaza discos físicos y selecciones ambiguas (guard_target);
  - exige --yes y --disk (no hay confirmación implícita);
  - no escribe contraseñas en el código ni en el log;
  - los perfiles Desktop/Server existen, son parseables y difieren;
  - las políticas de firewall tienen política drop y sólo los puertos declarados;
  - la config sysctl y la de sshd no contienen valores peligrosos obvios;
  - los scripts E2E y de verificación existen y devuelven códigos fiables.

La prueba E2E real (instalación + segundo arranque en QEMU) requiere root, QEMU
y OVMF: se ejecuta con tools/build/e2e-install.sh y se documenta aparte.
"""
from __future__ import annotations

import os
import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
INSTALLER = REPO / "installer"
PROFILES = INSTALLER / "profiles"
SECURITY = REPO / "platform" / "system-base" / "config" / "security"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def bash_available() -> str | None:
    for name in ("bash", "C:/Program Files/Git/bin/bash.exe", "/bin/bash", "/usr/bin/bash"):
        if os.path.sep in name or name.startswith("C:"):
            if Path(name).is_file():
                return name
        else:
            from shutil import which

            found = which(name)
            if found:
                return found
    return None


def bash_path(path: Path) -> str:
    """Traduce una ruta de Windows a la forma que entiende el bash detectado.

    Git Bash acepta `C:/...`; el bash de WSL necesita `/mnt/c/...`.
    """
    if os.name != "nt":
        return str(path)
    posix = path.as_posix()
    detected = (bash_available() or "").replace("\\", "/")
    if "Program Files/Git" in detected:
        return posix
    drive, _, rest = posix.partition(":")
    return f"/mnt/{drive.lower()}/{rest.lstrip('/')}"


def is_executable(path: Path) -> bool:
    """True si el archivo quedará ejecutable en un checkout Linux.

    NTFS no refleja los bits POSIX: en Windows consultamos el índice de git
    (modo 100755) y, si aun no esta trackeado, el shebang.
    """
    if os.name != "nt":
        return bool(path.stat().st_mode & 0o111)
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-s", "--", path.relative_to(REPO).as_posix()],
            cwd=str(REPO), capture_output=True, text=True,
        )
        entry = proc.stdout.strip() if proc.returncode == 0 else ""
    except OSError:
        entry = ""
    if entry:
        return entry.split()[0].endswith("755")
    lines = read(path).splitlines()
    return bool(lines) and lines[0].startswith("#!") and "bash" in lines[0]


class InstallerLayoutTest(unittest.TestCase):
    """El instalador y sus librerías existen con la estructura esperada."""

    def test_installer_entrypoint_exists(self):
        entry = INSTALLER / "orion-install.sh"
        self.assertTrue(entry.is_file(), "falta installer/orion-install.sh")
        self.assertGreater(len(read(entry)), 2000, "el instalador es demasiado pequeño para ser real")

    def test_libraries_present(self):
        for name in ("common.sh", "partition.sh", "system.sh", "hardening.sh"):
            with self.subTest(lib=name):
                self.assertTrue((INSTALLER / "lib" / name).is_file(), f"falta installer/lib/{name}")

    def test_entrypoint_is_executable(self):
        entry = INSTALLER / "orion-install.sh"
        self.assertTrue(is_executable(entry), "orion-install.sh no tiene permiso de ejecución")

    def test_bash_syntax(self):
        bash = bash_available()
        if not bash:
            self.skipTest("bash no disponible en este host")
        scripts = [INSTALLER / "orion-install.sh"] + sorted((INSTALLER / "lib").glob("*.sh"))
        scripts += [REPO / "tools" / "build" / "e2e-install.sh",
                    REPO / "tools" / "build" / "verify-installed-system.sh"]
        for script in scripts:
            if not script.is_file():
                continue
            with self.subTest(script=script.name):
                proc = subprocess.run([bash, "-n", bash_path(script)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"{script.name}: {proc.stderr}")


class DestructiveGuardTest(unittest.TestCase):
    """Reglas de FASE3 §2.2: nunca borrar un disco físico sin doble opt-in."""

    def setUp(self):
        self.common = read(INSTALLER / "lib" / "common.sh")

    def test_rejects_physical_disks(self):
        # La lista de patrones aceptados por guard_target debe excluir discos reales.
        self.assertIn("/dev/loop*)", self.common)
        self.assertIn("disco físico", self.common)
        self.assertIn("ORION_I_KNOW_THIS_ERASES_DATA", self.common)

    def test_rejects_ambiguous_selection(self):
        self.assertIn("selección ambigua", self.common)
        self.assertIn("*'?'*", self.common)

    def test_requires_explicit_confirmation(self):
        self.assertIn("--yes", read(INSTALLER / "orion-install.sh"))
        self.assertIn("operación no confirmada", self.common)
        # La confirmación interactiva exige teclear la ruta exacta.
        self.assertIn("escribí la ruta exacta", self.common)

    def test_no_automatic_disk_selection(self):
        entry = read(INSTALLER / "orion-install.sh")
        self.assertIn('falta --disk', entry)
        self.assertNotRegex(entry, r"DISK=\$\(.*lsblk")
        self.assertNotRegex(entry, r"DISK=/dev/")


class PasswordHandlingTest(unittest.TestCase):
    """La contraseña nunca se escribe en disco ni se registra en el log."""

    def setUp(self):
        self.entry = read(INSTALLER / "orion-install.sh")
        self.system = read(INSTALLER / "lib" / "system.sh")

    def test_password_via_stdin(self):
        self.assertIn("chpasswd", self.system)
        self.assertIn("printf '%s:%s\\n'", self.system)

    def test_password_not_logged(self):
        self.assertIn("no se registra en el log", self.system)
        # No debe existir un log/echo de la variable de contraseña.
        for text in (self.entry, self.system):
            self.assertNotRegex(text, r"log[^\n]*\$\{?PASSWORD")
            self.assertNotRegex(text, r"echo[^\n]*\$\{?PASSWORD\}?[^:]")

    def test_no_hardcoded_password(self):
        for path in [INSTALLER / "orion-install.sh"] + sorted((INSTALLER / "lib").glob("*.sh")):
            text = read(path)
            self.assertNotRegex(text, r"(?i)password\s*=\s*[\"'][^{$]", f"{path.name} con contraseña fija")

    def test_exports_are_cleared(self):
        self.assertIn("cleanup_secret", self.entry)


class ProfileTest(unittest.TestCase):
    """Los perfiles Desktop y Server existen y declaran políticas distintas."""

    def parse(self, name: str) -> dict[str, str]:
        path = PROFILES / f"{name}.conf"
        self.assertTrue(path.is_file(), f"falta {path}")
        data = {}
        for line in read(path).splitlines():
            if not line or line.startswith("#"):
                continue
            self.assertIn("=", line, f"línea sin '=' en {path.name}: {line}")
            key, _, value = line.partition("=")
            self.assertRegex(key, r"^[A-Z0-9_]+$", f"clave inválida en {path.name}: {key}")
            data[key] = value
        return data

    def test_both_profiles_parse(self):
        for name in ("desktop", "server"):
            with self.subTest(profile=name):
                data = self.parse(name)
                self.assertEqual(data["PROFILE_NAME"], name)
                self.assertIn(data["NETWORK_POLICY"], ("desktop", "server"))
                self.assertGreaterEqual(int(data["MIN_DISK_MIB"]), 4096)

    def test_policies_differ(self):
        desktop = self.parse("desktop")
        server = self.parse("server")
        self.assertEqual(desktop["NETWORK_POLICY"], "desktop")
        self.assertEqual(server["NETWORK_POLICY"], "server")

    def test_ssh_disabled_by_default(self):
        for name in ("desktop", "server"):
            with self.subTest(profile=name):
                self.assertEqual(self.parse(name)["ENABLE_SSH"], "0")


class FirewallPolicyTest(unittest.TestCase):
    """Las políticas nftables son de mínimo privilegio y válidas sintácticamente."""

    def test_desktop_policy_drops_input(self):
        text = read(SECURITY / "nftables-desktop.nft")
        self.assertIn("hook input priority filter; policy drop", text)
        self.assertIn('iifname "lo" accept', text)
        # Desktop no debe abrir SSH.
        self.assertNotIn("dport 22", text)

    def test_server_policy_restricts_input(self):
        text = read(SECURITY / "nftables-server.nft")
        self.assertIn("hook input priority filter; policy drop", text)
        self.assertIn("ct state established,related accept", text)

    def test_policies_are_syntactically_valid(self):
        from shutil import which

        if not which("nft"):
            self.skipTest("nft no disponible en este host (se valida en el build/instalación)")
        for name in ("nftables-desktop.nft", "nftables-server.nft"):
            with self.subTest(policy=name):
                proc = subprocess.run(["nft", "-c", "-f", str(SECURITY / name)],
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_unit_file_activates_policy(self):
        text = read(SECURITY / "nftables.service")
        self.assertIn("ExecStart=/usr/sbin/nft -f /etc/nftables/orion.nft", text)
        self.assertIn("ExecStartPost", text)
        self.assertIn("WantedBy=multi-user.target", text)


class SysctlHardeningTest(unittest.TestCase):
    """La configuración sysctl contiene los controles declarados y nada absurdo."""

    def setUp(self):
        self.text = read(SECURITY / "99-orion-hardening.conf")

    def test_key_controls_present(self):
        for key in ("kernel.dmesg_restrict", "kernel.kptr_restrict",
                    "net.ipv4.tcp_syncookies", "fs.protected_symlinks",
                    "kernel.randomize_va_space"):
            with self.subTest(key=key):
                self.assertRegex(self.text, rf"(?m)^{re.escape(key)}\s*=")

    def test_values_are_plausible(self):
        pairs = re.findall(r"(?m)^([a-z0-9_.]+)\s*=\s*(\S+)", self.text)
        self.assertGreater(len(pairs), 10)
        for key, value in pairs:
            with self.subTest(key=key):
                self.assertRegex(value, r"^[0-9]+( [0-9]+)?$", f"valor no numérico en {key}")
                self.assertLessEqual(int(value.split()[0]), 65535)


class SshPolicyTest(unittest.TestCase):
    def test_no_root_login_and_no_empty_password(self):
        text = read(SECURITY / "sshd-orion.conf")
        self.assertIn("PermitRootLogin no", text)
        self.assertIn("AllowGroups sudo", text)
        # PermitEmptyPasswords no debe quedar habilitado en ninguna forma.
        self.assertNotRegex(text, r"(?im)^\s*PermitEmptyPasswords\s+yes")


class ScriptContractsTest(unittest.TestCase):
    """Los scripts de prueba devuelven códigos fiables y distinguen estados."""

    def test_e2e_reports_all_states(self):
        text = read(REPO / "tools" / "build" / "e2e-install.sh")
        for state in ("PASS", "FAIL", "BLOCKED", "SKIPPED"):
            self.assertIn(state, text)
        self.assertIn("E2E_RESULT=PASS", text)
        self.assertIn("E2E_RESULT=FAIL", text)

    def test_verify_distinguishes_skipped_from_pass(self):
        text = read(REPO / "tools" / "build" / "verify-installed-system.sh")
        self.assertIn("SKIPPED", text)
        self.assertIn('report SKIPPED "apparmor"', text)
        # Un SKIPPED no puede satisfacer la condición de éxito.
        self.assertIn('if [ "$fail" -gt 0 ] || [ "$blocked" -gt 0 ]', text)

    def test_e2e_creates_disposable_disk(self):
        text = read(REPO / "tools" / "build" / "e2e-install.sh")
        self.assertIn("truncate -s", text)
        self.assertIn("no disco físico", text)

    def test_no_remote_script_execution(self):
        for path in [INSTALLER / "orion-install.sh"] + sorted((INSTALLER / "lib").glob("*.sh")):
            text = read(path)
            self.assertNotRegex(text, r"curl\s+[^\n]*\|\s*(bash|sh)\b", f"{path.name} ejecuta script remoto")
            self.assertNotRegex(text, r"wget\s+[^\n]*\|\s*(bash|sh)\b", f"{path.name} ejecuta script remoto")


if __name__ == "__main__":
    unittest.main()
