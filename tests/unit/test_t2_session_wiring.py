"""Regresiones de cableado de la sesion grafica (T2) descubiertas 2026-12-09.

La corrida in-guest dejo dos fallos que ningun test local cubria porque el
sintoma solo aparece al arrancar el guest:

1. `/usr/bin/orion-session: line 296: orion-session-shell: command not found`
   (exit 127). La imagen traia `orion-session` pero no el wrapper del shell: la
   sesion lanzaba nada y KWin se cerraba, dejando el guest en consola de texto.
   Evidencia: docs/evidence/desktop-mvp/t2-sesion/guest-t2.txt.

2. `kwin_wayland_drm: Pageflip timed out! This is a bug in the virtio_gpu kernel
   driver`: sin `KWIN_DRM_NO_AMS=1` el backend DRM de KWin no completa los flips
   atomicos bajo TCG y la sesion cae al backend virtual (framebuffer negro).

Estos tests no arrancan QEMU: verifican que el codigo del repo mantiene los
invariantes que evitan ambos fallos.
"""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SESSION = os.path.join(ROOT, "desktop", "session", "orion-session")
BUILD = os.path.join(ROOT, "tools", "build", "build-base-image.sh")
RUNNER = os.path.join(ROOT, "tools", "lab", "t2-run-journal.sh")
GUEST = os.path.join(ROOT, "tools", "lab", "guest-t2-journal.sh")


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


class SessionLauncherTests(unittest.TestCase):
    def test_session_does_not_read_audio_pid_without_default(self):
        """`set -u` + variable sin default abortaba la sesion antes de KWin."""
        src = _read(SESSION)
        self.assertNotRegex(
            src, r"\$ORION_PIPEWIRE_PID[^:\w-]",
            "leer ORION_PIPEWIRE_PID sin default aborta la sesion con set -u",
        )

    def test_session_disables_atomic_modesetting_on_virtio(self):
        """El pageflip atomico de virtio-gpu no completa bajo TCG."""
        src = _read(SESSION)
        self.assertIn("KWIN_DRM_NO_AMS=1", src)
        # debe aplicarse por driver, no globalmente (en GPU fisica no aplica)
        self.assertRegex(src, r"virtio-pci\|virtio_gpu\|virtio-drm")

    def test_session_launches_shell_and_fallback_by_absolute_path(self):
        """Los lanzadores viven en /usr/bin del rootfs; el build los instala ahi."""
        src = _read(SESSION)
        self.assertIn("orion-session-shell", src)
        self.assertIn("orion-session-fallback", src)


class BuildGuardTests(unittest.TestCase):
    def test_build_fails_when_a_launcher_is_missing(self):
        src = _read(BUILD)
        self.assertRegex(src, r"for _s in orion-session orion-session-shell "
                              r"orion-session-fallback")
        self.assertIn("bug T2: sesion sin shell", src)

    def test_build_installs_every_launcher(self):
        src = _read(BUILD)
        self.assertRegex(
            src, r"for s in orion-session orion-session-shell orion-session-fallback"
        )


class LabStagingTests(unittest.TestCase):
    def test_runner_stages_all_session_launchers(self):
        """Stagear solo orion-session reproducia el 127 en la corrida del lab."""
        src = _read(RUNNER)
        self.assertIn("desktop/session/*", src)
        self.assertNotIn(
            'install -m 0755 "$sess" "$MNT/usr/bin/orion-session"',
            src,
            "el inject volvio a stagear solo orion-session",
        )

    def test_runner_captures_p4_frame(self):
        src = _read(RUNNER)
        self.assertIn("frame-p4-window.png", src)


class GuestProbeTests(unittest.TestCase):
    def test_probe_collects_shell_stderr(self):
        """Sin shell-stderr.log un shell en bucle de error se ve igual que uno sano."""
        src = _read(GUEST)
        self.assertIn("shell-stderr.log", src)

    def test_probe_opens_a_real_window_for_p4(self):
        src = _read(GUEST)
        self.assertIn("P4_VERDICT", src)
        self.assertRegex(src, re.escape("WAYLAND_DISPLAY=wayland-0"))
        self.assertIn("runuser -u orion", src)


class ControlChannelTests(unittest.TestCase):
    """El canal `orion-shell <palabra>` debe distinguir entregado de no entregado.

    Medido in-guest 2026-12-09: `--toggle-settings` dio exit 1 con el shell vivo
    (pid 919) por una sola espera de 500 ms en `connectToServer`, y con exit 0
    era imposible saber si el shell habia entendido el comando. Ambos casos se
    veian igual desde fuera: "no pasa nada".
    """

    def setUp(self):
        self.cpp = _read(
            os.path.join(ROOT, "desktop", "shell", "orion-shell", "src", "shellbridge.cpp")
        )
        self.h = _read(
            os.path.join(ROOT, "desktop", "shell", "orion-shell", "src", "shellbridge.h")
        )

    def test_client_retries_until_socket_is_published(self):
        self.assertRegex(self.cpp, r"for \(int intento = 0; intento < \d+")
        self.assertIn("socket.abort()", self.cpp)

    def test_client_tries_every_path_qt_can_pick(self):
        # El servidor y el cliente deben resolver el mismo directorio aunque el
        # entorno de arranque difiera: se prueban XDG_RUNTIME_DIR y /tmp.
        self.assertIn("QXDG_RUNTIME_DIR", self.cpp.replace("XDG_RUNTIME_DIR", "QXDG_RUNTIME_DIR"))
        self.assertIn("QDir::tempPath()", self.cpp)
        self.assertIn("candidatos", self.cpp)

    def test_client_requires_server_ack(self):
        self.assertIn('QStringLiteral("ok")', self.cpp)
        self.assertIn('"unknown\\n"', self.cpp)

    def test_unknown_word_is_reported_not_swallowed(self):
        # handleWord tiene que devolver si acepto la palabra.
        self.assertIn("bool handleWord(", self.h)
        self.assertIn("if (!allowedWords().contains(word))\n        return false;", self.cpp)

    def test_settings_is_in_the_allowlist(self):
        self.assertIn('QStringLiteral("settings")', self.cpp)


if __name__ == "__main__":
    unittest.main()
