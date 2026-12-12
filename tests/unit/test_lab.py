"""Pruebas del laboratorio WSL2: runner grafico (TCG) y monitor de diagnostico.

Cubre lo que se puede verificar SIN una maquina virtual real: contrato del
runner (checks, TCG, rechazo de KVM, no destruccion), su comportamiento con
QEMU/imagen/entorno grafico ausentes o simulados, y la logica del monitor con
sesiones sinteticas y con procesos reales.

Lo que estas pruebas NO hacen: no arrancan la imagen de ORION OS, no abren una
ventana WSLg y no validan el arranque grafico. Esa validacion queda como
BLOCKED/UNVERIFIED en docs/roadmap/PHASE4-WSL2-LAB-REPORT.md; una prueba con
mocks no se reporta como sesion grafica real.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LAB_DIR = REPO_ROOT / "tools" / "lab"
RUNNER = LAB_DIR / "lab-run-gui.sh"
MONITOR = LAB_DIR / "lab-monitor.py"

FAKE_QEMU = """#!/usr/bin/env bash
# QEMU simulado para las pruebas: no arranca ninguna VM.
if [ "${1:-}" = "--version" ]; then echo "QEMU emulator version 8.2.2 (fake-orion-test)"; exit 0; fi
if [ "${1:-}" = "-accel" ]; then echo "tcg"; exit 0; fi
if [ "${1:-}" = "-display" ]; then echo "gtk"; echo "sdl"; echo "none"; exit 0; fi
if [ -n "${FAKE_QEMU_ARGV:-}" ]; then printf '%s\\n' "$@" > "$FAKE_QEMU_ARGV"; fi
if [ -n "${FAKE_QEMU_STDERR:-}" ]; then printf '%s\\n' "$FAKE_QEMU_STDERR" >&2; fi
if [ -n "${FAKE_QEMU_SLEEP:-}" ]; then sleep "$FAKE_QEMU_SLEEP"; fi
exit "${FAKE_QEMU_EXIT:-0}"
"""


# --- helpers ----------------------------------------------------------------
def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sh_available() -> str | None:
    for name in ("bash", "/bin/bash", "/usr/bin/bash", "sh"):
        found = shutil.which(name)
        if found:
            return found
    return None


def posix_path(path: Path) -> str:
    """Ruta en forma que el bash encontrado entiende (cygpath en Windows)."""
    sh = sh_available()
    if sh and os.name == "nt":
        try:
            proc = subprocess.run(
                [sh, "-c", 'cygpath -u "$1" 2>/dev/null', "bash", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return str(path).replace("\\", "/")


LAB_ENV_KEYS = (
    "ORION_LAB_ASSUME_WSL", "ORION_LAB_QEMU_BIN", "ORION_LAB_SESSIONS",
    "ORION_LAB_IMAGE", "ORION_LAB_ACCEL", "ORION_LAB_SMP", "ORION_LAB_MEM_MB",
    "ORION_LAB_DISPLAY", "ORION_LAB_OVMF_CODE", "ORION_LAB_OVMF_VARS",
    "ORION_LAB_X11_SOCKET", "ORION_LAB_STARTUP_GRACE",
    "ORION_OUT", "ORION_ARCH",
)


def run_sh(script: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Ejecuta un script con bash, desde su propio directorio (rutas POSIX).

    El entorno se exporta desde el propio shell (`export K=V`) en lugar de
    pasarse por `env=` de subprocess: cuando el host es Windows y `bash` es el
    de WSL, las variables de `env=` no llegan al proceso Linux y el script
    correria con sus defaults (falso verde/rojo). Con stdin cerrado, para que
    ningun script quede esperando entrada.
    """
    sh = sh_available()
    if not sh:
        raise unittest.SkipTest("sin shell bash disponible")
    common = dict(cwd=str(script.parent), capture_output=True, text=True,
                  stdin=subprocess.DEVNULL, timeout=120)
    if not env:
        return subprocess.run([sh, script.name, *args], **common)
    import re
    import shlex
    # Solo se propagan las variables del contrato del runner: el resto del
    # entorno del host (nombres con espacios o parentesis en Windows) rompe el
    # `export` de bash.
    relevant = {k: v for k, v in env.items()
                if k.startswith("ORION_") and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k)}
    lines = ["unset %s" % key for key in LAB_ENV_KEYS if key not in relevant]
    lines += ["export %s=%s" % (k, shlex.quote(str(v))) for k, v in relevant.items()]
    # Los argumentos se incrustan en el wrapper: el `bash` de Windows (WSL
    # launcher) no siempre propaga bien los posicionales tras `-c`, y el script
    # recibia un unico argumento vacio en lugar de las opciones pedidas.
    quoted_args = " ".join(shlex.quote(str(a)) for a in args)
    lines.append("exec ./%s %s" % (shlex.quote(script.name), quoted_args))
    wrapper = "\n".join(lines) + "\n"
    return subprocess.run([sh, "-c", wrapper, "bash", *args], **common)


def sh_true(sh: str, expr_args: list[str]) -> bool:
    proc = subprocess.run([sh, "-c", 'test "$1" "$2"', "bash", *expr_args],
                          capture_output=True, text=True, timeout=30)
    return proc.returncode == 0


def is_executable_for_bash(path: Path) -> bool:
    sh = sh_available()
    if not sh:
        return False
    proc = subprocess.run([sh, "-c", 'test -x "$1"', "bash", posix_path(path)],
                          capture_output=True, text=True, timeout=30)
    return proc.returncode == 0


def has_cmd(name: str) -> bool:
    sh = sh_available()
    if not sh:
        return False
    proc = subprocess.run([sh, "-c", 'command -v "$1" >/dev/null 2>&1', "bash", name],
                          capture_output=True, text=True, timeout=30)
    return proc.returncode == 0


def host_kernel_is_wsl() -> bool:
    sh = sh_available()
    if not sh:
        return False
    proc = subprocess.run([sh, "-c", "uname -r"], capture_output=True, text=True, timeout=30)
    return "microsoft" in proc.stdout.lower()


def run_monitor(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(MONITOR), *args],
        capture_output=True, text=True, timeout=120, cwd=str(REPO_ROOT),
    )


def kill_pid(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def make_session(root: Path, sid: str, *, qemu_log: str = "", serial_log: str = "",
                 mark_latest: bool = True, **fields) -> Path:
    """Sesion sintetica con el mismo layout que produce el runner."""
    session_dir = root / sid
    session_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "schema": 1,
        "session_id": sid,
        "status": "started",
        "pid": 999999,
        "started_at_utc": "2026-01-01T00:00:00Z",
        "accel": "tcg",
        "smp": 2,
        "mem_mb": 2048,
        "display_backend": "gtk",
        "display_env": ":0",
        "image": "/tmp/orion-os-test-amd64.img",
        "image_sha256": "0" * 64,
        "qemu_version": "QEMU fake (test)",
        "qemu_log": str(session_dir / "qemu.log"),
        "serial_log": str(session_dir / "serial.log"),
        "run_log": str(session_dir / "run.log"),
    }
    data.update(fields)
    (session_dir / "qemu.log").write_text(qemu_log, encoding="utf-8")
    (session_dir / "serial.log").write_text(serial_log, encoding="utf-8")
    (session_dir / "session.json").write_text(json.dumps(data), encoding="utf-8")
    if mark_latest:
        (root / "latest.session").write_text(sid + "\n", encoding="utf-8")
    return session_dir


# --- runner: contrato estatico ---------------------------------------------
class RunnerStaticTests(unittest.TestCase):
    def setUp(self):
        if not RUNNER.is_file():
            self.fail("falta tools/lab/lab-run-gui.sh")
        self.body = read(RUNNER)

    def test_es_script_bash_con_shebang(self):
        self.assertEqual(self.body.splitlines()[0], "#!/usr/bin/env bash")

    def test_sintaxis_valida(self):
        if not sh_available():
            self.skipTest("bash no disponible")
        proc = run_sh(RUNNER, "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("lab-run-gui", proc.stdout)

    def test_usa_tcg_exclusivamente(self):
        self.assertIn("accel=tcg", self.body)
        self.assertIn("q35,accel=tcg", self.body)

    def test_rechaza_kvm(self):
        # No debe existir ninguna invocacion con KVM: solo el rechazo explicito.
        self.assertNotIn("accel=kvm", self.body)
        self.assertNotIn("-accel kvm", self.body)
        self.assertIn("rechazado", self.body)
        self.assertIn("exclusivamente TCG", self.body)

    def test_imagen_no_se_modifica(self):
        self.assertIn("snapshot=on", self.body)
        for destructive in ("rm -rf", "rm -f", "mkfs", "qemu-img create",
                            "sgdisk --zap", "dd if="):
            with self.subTest(pattern=destructive):
                self.assertNotIn(destructive, self.body,
                                 "el runner no debe ejecutar operaciones destructivas")

    def test_captura_logs_de_qemu_y_serie(self):
        self.assertIn("qemu.log", self.body)
        self.assertIn("serial.log", self.body)
        self.assertIn('-serial "file:${SERIAL_LOG}"', self.body)
        self.assertIn('-no-reboot', self.body)

    def test_documenta_codigos_de_salida(self):
        for token in ("2  uso", "3  no se ejecuta dentro de WSL", "4  QEMU ausente",
                      "5  entorno grafico WSLg ausente", "6  imagen ausente",
                      "7  firmware OVMF ausente", "8  QEMU no quedo en ejecucion"):
            with self.subTest(token=token):
                self.assertIn(token, self.body)

    def test_registra_sesion_para_el_monitor(self):
        self.assertIn("session.json", self.body)
        self.assertIn("latest.session", self.body)
        for field in ('"pid"', '"session_id"', '"accel"', '"image_sha256"',
                      '"qemu_version"', '"started_at_utc"', '"qemu_log"'):
            with self.subTest(field=field):
                self.assertIn(field, self.body)

    def test_recursos_conservadores_y_configurables(self):
        self.assertIn("ORION_LAB_SMP:-2", self.body)
        self.assertIn("ORION_LAB_MEM_MB:-2048", self.body)
        self.assertIn("--mem debe ser >= 512", self.body)


# --- runner: codigos de salida con QEMU real ausente ------------------------
class RunnerNoQemuTests(unittest.TestCase):
    def test_ausencia_de_qemu_devuelve_4(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env["ORION_LAB_ASSUME_WSL"] = "1"
            env["ORION_LAB_QEMU_BIN"] = "/nonexistent/qemu-system-x86_64-orion"
            env["ORION_LAB_SESSIONS"] = posix_path(Path(tmp))
            proc = run_sh(RUNNER, env=env)
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn("QEMU", proc.stderr)

    def test_fuera_de_wsl_devuelve_3(self):
        if host_kernel_is_wsl():
            self.skipTest("el host ES WSL: no se puede probar el rechazo")
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env.pop("ORION_LAB_ASSUME_WSL", None)
            env["ORION_LAB_SESSIONS"] = posix_path(Path(tmp))
            proc = run_sh(RUNNER, env=env)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("WSL", proc.stderr)


# --- runner: argumentos -----------------------------------------------------
class RunnerArgumentTests(unittest.TestCase):
    def _env(self, tmp: str, **overrides) -> dict:
        env = dict(os.environ)
        env["ORION_LAB_ASSUME_WSL"] = "1"
        env["ORION_LAB_SESSIONS"] = posix_path(Path(tmp))
        env["ORION_LAB_STARTUP_GRACE"] = "1"
        for key, value in overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def test_flag_desconocida_devuelve_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, "--bogus", env=self._env(tmp))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("flag desconocida", proc.stderr)

    def test_valor_faltante_devuelve_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, "--image", env=self._env(tmp))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("falta el valor", proc.stderr)

    def test_smp_y_mem_invalidos_devuelven_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, "--smp", "dos", env=self._env(tmp))
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--smp invalido", proc.stderr)
            proc = run_sh(RUNNER, "--mem", "1", env=self._env(tmp))
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--mem debe ser", proc.stderr)

    def test_rechazo_de_kvm(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, "--accel", "kvm", env=self._env(tmp, ORION_LAB_ACCEL=None))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("rechazado", proc.stderr)
        self.assertIn("TCG", proc.stderr)

    def test_kvm_por_entorno_tambien_se_rechaza(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, env=self._env(tmp, ORION_LAB_ACCEL="kvm"))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("rechazado", proc.stderr)

    def test_display_backend_invalido_devuelve_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(RUNNER, "--display", "vnc", env=self._env(tmp))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("backend de display invalido", proc.stderr)

    def test_display_invalido_se_rechaza_antes_de_tocar_la_imagen(self):
        """El error de uso no puede depender del estado del host.

        Con una imagen inexistente, una validacion tardia fallaria con
        EX_IMAGE ("no existe la imagen"). El rechazo por argumento tiene que
        ganarle, sin checksum ni parted de por medio: antes de este fix, el
        test anterior tardaba >120s porque hasheaba la imagen real antes de
        rechazar el backend.
        """
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_sh(
                RUNNER,
                "--display", "vnc",
                env=self._env(tmp, ORION_LAB_IMAGE=str(Path(tmp) / "no-existe.img")),
            )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("backend de display invalido", proc.stderr)
        self.assertNotIn("no existe la imagen", proc.stderr)

    def test_help_devuelve_0(self):
        proc = run_sh(RUNNER, "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--sessions-dir", proc.stdout)
        self.assertIn("Codigos de salida", proc.stdout)


# --- runner: con QEMU simulado ---------------------------------------------
class RunnerSimulatedTests(unittest.TestCase):
    """QEMU simulado: prueba la logica del runner, nunca el arranque real."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.fake_qemu = cls.tmp / "fake-qemu.sh"
        cls.fake_qemu.write_text(FAKE_QEMU, encoding="utf-8")
        try:
            os.chmod(cls.fake_qemu, 0o755)
        except OSError:
            pass
        cls.fake_ok = is_executable_for_bash(cls.fake_qemu)
        cls.fake_ovmf = cls.tmp / "OVMF_CODE.fd"
        cls.fake_ovmf.write_bytes(b"\0" * 4096)
        cls.image = cls.tmp / "orion-test.img"
        cls.image.write_bytes(b"\0" * 65536)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        if not sh_available():
            self.skipTest("bash no disponible")
        if not self.fake_ok:
            self.skipTest("el bash del host no marca ejecutable qemu simulado "
                          "(sin QEMU no se puede ejercitar la logica posterior)")

    def _env(self, sessions: Path, **overrides) -> dict:
        env = dict(os.environ)
        env["ORION_LAB_ASSUME_WSL"] = "1"
        env["ORION_LAB_SESSIONS"] = posix_path(sessions)
        env["ORION_LAB_QEMU_BIN"] = posix_path(self.fake_qemu)
        env["ORION_LAB_OVMF_CODE"] = posix_path(self.fake_ovmf)
        env["ORION_LAB_OVMF_VARS"] = posix_path(self.tmp / "no-existe-vars.fd")
        env["ORION_LAB_STARTUP_GRACE"] = "1"
        for key, value in overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def test_ausencia_de_imagen_devuelve_6(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no-existe.img"
            proc = run_sh(RUNNER, "--image", posix_path(missing),
                          env=self._env(Path(tmp), ORION_LAB_IMAGE=None))
            self.assertEqual(proc.returncode, 6, proc.stdout + proc.stderr)
            self.assertIn("no existe la imagen", proc.stderr)

    def test_imagen_vacia_devuelve_6(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "vacia.img"
            empty.write_bytes(b"")
            proc = run_sh(RUNNER, "--image", posix_path(empty),
                          env=self._env(Path(tmp), ORION_LAB_IMAGE=None))
            self.assertEqual(proc.returncode, 6, proc.stdout + proc.stderr)
            self.assertIn("vacia", proc.stderr)

    def test_sin_entorno_grafico_devuelve_5(self):
        if has_cmd("parted"):
            self.skipTest("parted presente: la imagen sintetica no es GPT valida")
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(Path(tmp), ORION_LAB_IMAGE=posix_path(self.image),
                            DISPLAY=None,
                            ORION_LAB_X11_SOCKET=posix_path(Path(tmp) / "no-socket"))
            proc = run_sh(RUNNER, env=env)
            self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)
            self.assertIn("DISPLAY vacio", proc.stderr)

    def test_sin_socket_x11_devuelve_5(self):
        if has_cmd("parted"):
            self.skipTest("parted presente: la imagen sintetica no es GPT valida")
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(Path(tmp), ORION_LAB_IMAGE=posix_path(self.image),
                            DISPLAY=":0",
                            ORION_LAB_X11_SOCKET=posix_path(Path(tmp) / "no-socket"))
            proc = run_sh(RUNNER, env=env)
            self.assertEqual(proc.returncode, 5, proc.stdout + proc.stderr)
            self.assertIn("socket X11 ausente", proc.stderr)

    def test_sin_ovmf_devuelve_7(self):
        if has_cmd("parted"):
            self.skipTest("parted presente: la imagen sintetica no es GPT valida")
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(Path(tmp), ORION_LAB_IMAGE=posix_path(self.image),
                            ORION_LAB_OVMF_CODE=posix_path(Path(tmp) / "no-ovmf.fd"),
                            DISPLAY=":0")
            proc = run_sh(RUNNER, env=env)
            self.assertEqual(proc.returncode, 7, proc.stdout + proc.stderr)
            self.assertIn("OVMF", proc.stderr)

    def test_arranque_registra_sesion_y_qemu_muere_devuelve_8(self):
        if has_cmd("parted"):
            self.skipTest("parted presente: la imagen sintetica no es GPT valida")
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / "sessions"
            argv_file = Path(tmp) / "argv.txt"
            env = self._env(sessions, ORION_LAB_IMAGE=posix_path(self.image),
                            DISPLAY=":0",
                            ORION_LAB_X11_SOCKET=posix_path(Path(tmp)),
                            FAKE_QEMU_ARGV=posix_path(argv_file),
                            FAKE_QEMU_STDERR="qemu-system-x86_64: -display gtk: cannot open display",
                            FAKE_QEMU_EXIT="1")
            proc = run_sh(RUNNER, env=env)
            self.assertEqual(proc.returncode, 8, proc.stdout + proc.stderr)
            self.assertIn("failed_to_start", proc.stdout + proc.stderr)

            argv = argv_file.read_text(encoding="utf-8") if argv_file.is_file() else ""
            self.assertIn("q35,accel=tcg", argv)
            self.assertIn("snapshot=on", argv)
            self.assertIn("-no-reboot", argv)

            marker = sessions / "latest.session"
            self.assertTrue(marker.is_file(), "el runner debe marcar la ultima sesion")
            sid = marker.read_text(encoding="utf-8").strip()
            session_json = sessions / sid / "session.json"
            self.assertTrue(session_json.is_file())
            data = json.loads(session_json.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "failed_to_start")
            self.assertEqual(data["accel"], "tcg")
            self.assertEqual(data["display_backend"], "gtk")
            self.assertIn("q35,accel=tcg", data["cmdline"])
            self.assertTrue((sessions / sid / "qemu.log").is_file())
            self.assertTrue((sessions / sid / "serial.log").is_file())
            self.assertTrue((sessions / sid / "run.log").is_file())

            report = run_monitor("--sessions-dir", str(sessions), "--json")
            self.assertEqual(report.returncode, 0, report.stderr)
            payload = json.loads(report.stdout)
            self.assertEqual(payload["status"], "FAILED")
            self.assertEqual(payload["evidence"]["qemu_started"]["state"], "FAILED")
            self.assertEqual(payload["evidence"]["graphics_window"]["state"], "FAILED")
            self.assertFalse(payload["orion_working"])


# --- monitor: sesiones sinteticas ------------------------------------------
class MonitorSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sin_sesiones_es_unknown_y_sale_0(self):
        empty = self.root / "nada"
        proc = run_monitor("--sessions-dir", str(empty))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("UNKNOWN", proc.stdout)
        self.assertIn("no existe el directorio de sesiones", proc.stdout)

    def test_sesion_inexistente_es_unknown_y_sale_0(self):
        (self.root / "sessions").mkdir()
        proc = run_monitor("--sessions-dir", str(self.root / "sessions"),
                           "--session", "20260101T000000Z-999")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("UNKNOWN", proc.stdout)
        self.assertIn("no existe la sesion", proc.stdout)

    def test_json_sin_sesion_es_parseable(self):
        proc = run_monitor("--sessions-dir", str(self.root / "nada"), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "UNKNOWN")
        self.assertFalse(payload["orion_working"])

    def test_qemu_detenido_sin_errores_es_stopped(self):
        make_session(self.root, "s1")
        proc = run_monitor("--sessions-dir", str(self.root), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "STOPPED", payload["reasons"])
        self.assertEqual(payload["evidence"]["qemu_started"]["state"], "FAILED")
        self.assertFalse(payload["orion_working"])

    def test_qemu_finalizado_inesperadamente_es_failed(self):
        make_session(self.root, "s2",
                     qemu_log="qemu-system-x86_64: -accel tcg: invalid accelerator\n"
                              "qemu-system-x86_64: could not open disk image\n")
        proc = run_monitor("--sessions-dir", str(self.root), "--json")
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "FAILED", payload["reasons"])
        self.assertTrue(payload["qemu_errors"])
        self.assertIn("failed_to_start", "".join(payload["reasons"]) + "FAILED")

    def test_fallo_de_conexion_grafica_es_failed(self):
        make_session(self.root, "s3",
                     qemu_log="gtk initialization failed\nUnable to init server: Could not connect\n")
        payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        self.assertEqual(payload["status"], "FAILED", payload["reasons"])
        self.assertTrue(payload["graphics_errors"])
        self.assertEqual(payload["evidence"]["graphics_window"]["state"], "FAILED")

    def test_sesion_marcada_failed_to_start_es_failed(self):
        make_session(self.root, "s4", status="failed_to_start")
        payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        self.assertEqual(payload["status"], "FAILED")

    def test_niveles_de_evidencia_son_independientes(self):
        serial = (
            "EFI stub: Booting Linux Kernel...\n"
            "Linux version 6.11.0-9-generic (buildd@lcy02) #9-Ubuntu\n"
            "systemd[1]: Reached target local-fs.target - Local File Systems.\n"
            "orion login: \n"
        )
        make_session(self.root, "s5", serial_log=serial)
        payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        ev = payload["evidence"]
        self.assertEqual(ev["kernel_booted"]["state"], "VERIFIED")
        self.assertEqual(ev["base_system"]["state"], "VERIFIED")
        self.assertEqual(ev["compositor"]["state"], "UNVERIFIED")
        self.assertEqual(ev["orion_shell"]["state"], "UNVERIFIED")
        self.assertEqual(ev["graphics_window"]["state"], "UNVERIFIED")
        self.assertFalse(payload["orion_working"])

    def test_no_declara_orion_por_qemu_vivo(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.5)
            make_session(self.root, "s6", pid=proc.pid, serial_log="")
            payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
            self.assertEqual(payload["status"], "RUNNING", payload["reasons"])
            self.assertEqual(payload["evidence"]["qemu_started"]["state"], "VERIFIED")
            self.assertEqual(payload["evidence"]["kernel_booted"]["state"], "UNVERIFIED")
            self.assertFalse(payload["orion_working"])
        finally:
            kill_pid(proc.pid)
            proc.wait(timeout=30)

    def test_lee_ultimas_lineas_de_log(self):
        serial = "".join("linea %02d\n" % i for i in range(40))
        make_session(self.root, "s7", qemu_log="boot ok\n", serial_log=serial)
        proc = run_monitor("--sessions-dir", str(self.root), "--tail", "5")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("linea 39", proc.stdout)
        self.assertNotIn("linea 30", proc.stdout)
        self.assertIn("qemu.log", proc.stdout)
        self.assertIn("serial.log", proc.stdout)

    def test_sesion_anterior_no_se_confunde_con_la_nueva(self):
        make_session(self.root, "vieja", mark_latest=False, qemu_log="vieja\n")
        make_session(self.root, "nueva", qemu_log="nueva\n")
        latest = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        self.assertEqual(latest["session_id"], "nueva")
        explicit = json.loads(run_monitor("--sessions-dir", str(self.root),
                                          "--session", "vieja", "--json").stdout)
        self.assertEqual(explicit["session_id"], "vieja")

    def test_latest_apuntando_a_sesion_borrada_es_unknown(self):
        (self.root / "latest.session").write_text("20260101T000000Z-borrada\n", encoding="utf-8")
        payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        self.assertEqual(payload["status"], "UNKNOWN")
        self.assertIn("no existe", " ".join(payload["reasons"]))

    def test_session_json_corrupto_es_unknown(self):
        broken = self.root / "rota"
        broken.mkdir()
        (broken / "session.json").write_text("{no es json", encoding="utf-8")
        (self.root / "latest.session").write_text("rota\n", encoding="utf-8")
        payload = json.loads(run_monitor("--sessions-dir", str(self.root), "--json").stdout)
        self.assertEqual(payload["status"], "UNKNOWN")
        self.assertEqual(payload["evidence"], {})

    def test_no_modifica_la_sesion(self):
        make_session(self.root, "s8", serial_log="Linux version 6.11\n")
        before = {p.name: p.read_bytes() for p in (self.root / "s8").iterdir()}
        run_monitor("--sessions-dir", str(self.root))
        after = {p.name: p.read_bytes() for p in (self.root / "s8").iterdir()}
        self.assertEqual(before, after)

    def test_list_muestra_sesiones(self):
        make_session(self.root, "s9")
        proc = run_monitor("--sessions-dir", str(self.root), "--list")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("s9", proc.stdout)

    def test_argumentos_invalidos_salen_2(self):
        for args in (("--bogus",), ("--tail", "-3"), ("--tail", "abc")):
            with self.subTest(args=args):
                proc = run_monitor(*args)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)


# --- monitor: contrato estatico -------------------------------------------
class MonitorStaticTests(unittest.TestCase):
    def test_existe_y_es_python(self):
        self.assertTrue(MONITOR.is_file())
        self.assertIn("python3", read(MONITOR).splitlines()[0])

    def test_compila(self):
        proc = subprocess.run([sys.executable, "-m", "py_compile", str(MONITOR)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_solo_lectura(self):
        body = read(MONITOR)
        for forbidden in ("os.remove", "shutil.rmtree", "os.kill(pid, signal.SIG",
                          "subprocess.Popen", "os.unlink", ".write_text(", ".write_bytes("):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, body,
                                 "el monitor no debe modificar nada ni lanzar procesos")
        self.assertIn("orion_working", body)

    def test_documenta_estados(self):
        body = read(MONITOR)
        for state in ("RUNNING", "STOPPED", "FAILED", "UNKNOWN"):
            self.assertIn(state, body)


# --- desktop-prove: veredicto de sesion (T2) -------------------------------
PROVE = LAB_DIR / "desktop-prove.sh"


class ProveSessionVerdictStaticTests(unittest.TestCase):
    """T2: el veredicto de sesion no puede confundir el getty con una caida.

    El prompt `orion login:` lo imprime `serial-getty@ttyS0` en todo arranque y
    comparte el puerto del serial con las marcas de las sondas
    (`docs/evidence/desktop-mvp/p6-dock/in-guest/serial-c.log:761` y `:778`). La
    version anterior marcaba `SESSION=DOWN` al ver ese prompt sin marcas P5, así
    que una corrida sin sonda P5 se reportaba como "el guest volvió a fbcon".
    """

    def setUp(self):
        if not PROVE.is_file():
            self.fail("falta tools/lab/desktop-prove.sh")
        self.body = read(PROVE)

    def test_down_exige_parada_real(self):
        self.assertIn("SESSION_STOP", self.body)
        self.assertIn("Stopped .*orion-session", self.body)
        # El prompt de getty no puede decidir el veredicto por sí solo.
        self.assertNotIn("if grep -aq 'orion login:' \"$SER\"", self.body)
        self.assertIn("SESSION_VERDICT=UP_POR_SERVICIO", self.body)

    def test_cuenta_arranque_y_parada(self):
        self.assertIn("Started orion-session@", self.body)
        self.assertIn("SESSION_START", self.body)
        # La evidencia del serial se reporta con sus tres números.
        self.assertIn("start=${SESSION_START:-0} stop=${SESSION_STOP:-0}", self.body)


if __name__ == "__main__":
    unittest.main()
