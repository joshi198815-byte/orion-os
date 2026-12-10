"""ORION OS — contrato del Desktop MVP (P1-P3).

Estos tests no ejecutan la GUI: verifican el contrato estatico que sostiene lo
que se valida despues en QEMU (tokens derivados del output, superficies nuevas
declaradas, servidor de notificaciones D-Bus, helper PAM sin lista de usuarios).

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class ThemeScalingTest(unittest.TestCase):
    """P1: la geometria se deriva del output, no de pixeles fijos."""

    def setUp(self):
        self.theme = read(SHELL / "Theme.qml")

    def test_theme_exposes_output_and_scale(self):
        self.assertIn("property int outputWidth", self.theme)
        self.assertIn("property int outputHeight", self.theme)
        self.assertIn("uiScale", self.theme)
        self.assertIn("function applyOutput", self.theme)

    def test_geometry_tokens_are_derived(self):
        for token in ("topBarHeight", "dockHeight", "launcherWidth", "dockItemSize"):
            line = next(
                (l for l in self.theme.splitlines() if token in l and "property" in l), None
            )
            self.assertIsNotNone(line, f"{token} no esta declarado en Theme.qml")
            self.assertIn(
                "scale(",
                line,
                f"{token} debe derivarse con Theme.scale(), no ser un entero fijo: {line.strip()}",
            )

    def test_reference_resolution_is_1280x800(self):
        self.assertRegex(self.theme, r"outputWidth:\s*1280")
        self.assertRegex(self.theme, r"outputHeight:\s*800")
        self.assertIn("1280.0", self.theme)

    def test_main_applies_output_metrics(self):
        main = read(SHELL / "Main.qml")
        self.assertIn("Theme.applyOutput(outputWidth, outputHeight)", main)
        self.assertIn("onOutputHeightChanged", main)


class ShellSurfacesTest(unittest.TestCase):
    """P2/P3: las superficies nuevas existen y estan registradas."""

    def setUp(self):
        self.cmake = read(SHELL / "CMakeLists.txt")
        self.main = read(SHELL / "Main.qml")

    def test_new_qml_modules_are_bundled(self):
        for qml in ("QuickSettings.qml", "NotificationCenter.qml", "LockScreen.qml"):
            self.assertIn(qml, self.cmake, f"{qml} no esta en QML_FILES")
            self.assertTrue((SHELL / qml).exists(), f"falta {qml}")

    def test_new_cpp_units_are_bundled(self):
        for unit in ("systemstatus", "notifications", "lockmanager"):
            self.assertIn(f"src/{unit}.cpp", self.cmake)
            self.assertIn(f"src/{unit}.h", self.cmake)

    def test_lock_surface_is_layer_shell_overlay(self):
        self.assertIn("ORION Lock Screen", self.main)
        # `OverlayKeyboard` (rol 5) = overlay a pantalla completa con el teclado
        # reclamado; `Overlay` pelado deja la contrasena sin poder escribirse.
        self.assertIn("LayerShell.configure(lockWindow, OrionLayerShell.OverlayKeyboard)",
                      self.main)
        self.assertNotIn("LayerShell.configure(lockWindow, OrionLayerShell.Overlay)", self.main)

    def test_quick_settings_and_notifications_wired_to_topbar(self):
        self.assertIn("onQuickSettingsRequested", self.main)
        self.assertIn("onNotificationsRequested", self.main)
        topbar = read(SHELL / "TopBar.qml")
        self.assertIn("signal quickSettingsRequested", topbar)
        self.assertIn("signal notificationsRequested", topbar)

    def test_indicators_read_real_status(self):
        topbar = read(SHELL / "TopBar.qml")
        for prop in ("SystemStatus.networkOnline", "SystemStatus.audioAvailable",
                     "SystemStatus.batteryPresent", "Notifications.count"):
            self.assertIn(prop, topbar, f"la barra no lee {prop}")


class NotificationServerTest(unittest.TestCase):
    """P2: el servicio D-Bus es real, no una lista hardcodeada."""

    def setUp(self):
        self.header = read(SHELL / "src" / "notifications.h")
        self.impl = read(SHELL / "src" / "notifications.cpp")

    def test_registers_freedesktop_service(self):
        self.assertIn("org.freedesktop.Notifications", self.header)
        self.assertIn("registerService", self.impl)
        self.assertIn("registerObject", self.impl)

    def test_implements_spec_methods(self):
        for method in ("Notify", "CloseNotification", "GetCapabilities",
                       "GetServerInformation"):
            self.assertIn(method, self.header)
        self.assertIn("NotificationClosed", self.header)
        self.assertIn("ActionInvoked", self.header)

    def test_reports_failure_instead_of_silence(self):
        self.assertIn("m_available = false", self.impl)
        self.assertIn("m_lastError", self.impl)


class LockHelperTest(unittest.TestCase):
    """P3: la autenticacion es PAM del usuario real, sin nombres por argumento."""

    def setUp(self):
        self.source = read(REPO / "desktop" / "lock" / "orion-lock.c")
        self.pam = read(REPO / "desktop" / "lock" / "orion-lock.pam")

    def test_uses_pam(self):
        self.assertIn("pam_authenticate", self.source)
        self.assertIn("pam_start", self.source)
        self.assertIn("orion-lock", self.source)

    def test_authenticates_only_real_uid(self):
        self.assertIn("getpwuid(getuid())", self.source)
        self.assertNotIn("argv[1]", self.source, "el helper no debe aceptar usuario por argv")

    def test_password_comes_from_stdin(self):
        self.assertIn("getline(&password", self.source)

    def test_pam_service_is_hardcoded_unix(self):
        self.assertIn("pam_unix.so", self.pam)

    def test_lock_manager_requires_setuid_helper(self):
        manager = read(SHELL / "src" / "lockmanager.cpp")
        self.assertIn("S_ISUID", manager)
        self.assertIn("orion-lock", manager)


class SystemStatusTest(unittest.TestCase):
    """P2: cada indicador tiene fuente real y declara cuando no la tiene."""

    def setUp(self):
        self.impl = read(SHELL / "src" / "systemstatus.cpp")

    def test_sources_are_real(self):
        for source in ("/proc/net/route", "/sys/class/net", "/sys/class/power_supply",
                       "/sys/class/backlight"):
            self.assertIn(source, self.impl)

    def test_backends_are_detected_not_assumed(self):
        for backend in ("wpctl", "pactl", "nmcli", "brightnessctl"):
            self.assertIn(backend, self.impl)
        self.assertIn("findExecutable", self.impl)

    def test_actions_return_real_errors(self):
        self.assertIn("setLastError", self.impl)
        self.assertIn("exitCode", self.impl)

    # T7: el hardware se pide al servicio; sysfs es solo el fallback.
    def test_hardware_comes_from_the_service(self):
        self.assertIn("org.orion.Hardware1", self.impl)
        self.assertIn("systemBus", self.impl)
        self.assertIn("hardwareSource", self.impl)
        # El fallback directo debe seguir existiendo y estar declarado.
        self.assertIn("/sys/class/power_supply", self.impl)
        self.assertIn("/sys/class/backlight", self.impl)

    def test_unavailable_has_a_reason_and_no_battery_percent(self):
        self.assertIn("batteryReason", self.impl)
        self.assertIn("brightnessReason", self.impl)
        header = read(SHELL / "src" / "systemstatus.h")
        self.assertIn("Q_PROPERTY(QString batteryReason", header)
        self.assertIn("Q_PROPERTY(QString brightnessReason", header)

    def test_qml_does_not_render_a_value_without_backend(self):
        slider = read(SHELL / "OrionSliderRow.qml")
        self.assertIn("enabledControl ? Math.round(row.value) + \"%\"", slider)
        self.assertIn("no disponible", slider)


class HardwareServiceInstallTest(unittest.TestCase):
    """T7: el servicio no queda como fuente suelta; la imagen lo instala y arranca."""

    def setUp(self):
        self.svc = REPO / "services" / "hardware" / "orion-hardware"
        self.unit = read(self.svc / "data" / "orion-hardware.service")
        self.build = read(REPO / "tools" / "build" / "build-base-image.sh")

    def test_unit_exists_and_is_versioned(self):
        self.assertTrue((self.svc / "data" / "orion-hardware.service").is_file())
        self.assertTrue((self.svc / "data" / "org.orion.Hardware1.conf").is_file())

    def test_unit_starts_with_the_system_and_not_as_root(self):
        self.assertIn("WantedBy=multi-user.target", self.unit)
        self.assertIn("ExecStart=/usr/bin/orion-hardware", self.unit)
        self.assertIn("User=orion", self.unit)
        self.assertNotIn("User=root", self.unit)
        # Sin esto ProtectSystem=strict dejaria el brillo de solo lectura.
        self.assertIn("ReadWritePaths=/sys/class/backlight", self.unit)

    def test_image_installs_binary_unit_policy_and_wants(self):
        self.assertIn("services/hardware/orion-hardware", self.build)
        self.assertIn("/usr/bin/orion-hardware", self.build)
        self.assertIn("orion-hardware.service", self.build)
        self.assertIn("/usr/share/dbus-1/system.d/org.orion.Hardware1.conf", self.build)
        self.assertIn("multi-user.target.wants/orion-hardware.service", self.build)

    def test_missing_backend_does_not_break_the_image(self):
        # Sin cmake/Qt6 se instala igual unidad+politica y el shell cae al fallback.
        self.assertIn("cmake ausente", self.build)
        self.assertIn("fallback sysfs", self.build)

    def test_verify_script_named_in_the_docs_exists(self):
        # docs/desktop/orion-hardware-service.md manda a este script: si falta, la
        # verificacion documentada no es reproducible.
        script = REPO / "tools" / "build" / "build-hardware-service.sh"
        self.assertTrue(script.is_file(), "falta tools/build/build-hardware-service.sh")
        body = read(script)
        self.assertIn("test-hardware-service", body)
        self.assertIn("RESULTADO=PASS", body)


class SessionLauncherTest(unittest.TestCase):
    """T2: la sesion grafica no puede morir antes de KWin (regresion 2026-12-09).

    Los dos fallos medidos in-guest: (a) `set -u` + ORION_PIPEWIRE_PID sin
    default abortaba el lanzador en el mensaje de audio, antes de KWin; (b) KWin
    no ejecutaba `--exit-with-session=/usr/bin/orion-session-shell`, asi que el
    guest quedaba con compositor y sin shell. Evidencia:
    docs/evidence/desktop-mvp/t2-sesion/guest-t2.txt.
    """

    def setUp(self):
        self.launcher = read(REPO / "desktop" / "session" / "orion-session")
        self.build = read(REPO / "tools" / "build" / "build-base-image.sh")

    def test_no_unbound_variable_in_the_audio_message(self):
        # El patron crudo (sin :-) es exactamente el bug: con set -u aborta.
        self.assertNotIn("pid=$ORION_PIPEWIRE_PID ", self.launcher)
        self.assertIn("${ORION_PIPEWIRE_PID:-no}", self.launcher)

    def test_shell_lifecycle_does_not_depend_on_kwin_flag(self):
        invocations = [
            line for line in self.launcher.splitlines()
            if "--exit-with-session=/usr/bin/orion-session-shell" in line
            and not line.lstrip().startswith("#")
        ]
        self.assertEqual(invocations, [], "el lanzador no debe pasar el shell a KWin")
        self.assertIn("run_kwin", self.launcher)
        self.assertIn("orion-session-shell &", self.launcher)

    def test_image_installs_the_three_session_launchers(self):
        for name in ("orion-session", "orion-session-shell", "orion-session-fallback"):
            self.assertIn(name, self.build)
        self.assertIn("/usr/bin/$s", self.build)

    def test_t2_probe_and_runner_are_versioned(self):
        for rel in ("tools/lab/guest-t2-journal.sh", "tools/lab/t2-run-journal.sh"):
            path = REPO / rel
            self.assertTrue(path.is_file(), f"falta {rel}")

    def test_image_build_rejects_the_t2_regression(self):
        self.assertIn("ORION_PIPEWIRE_PID wireplumber", self.build)


class QmlNoHardcodedGeometryTest(unittest.TestCase):
    """P1: ningun panel nuevo fija tamanios absolutos grandes."""

    def test_panels_use_theme_tokens(self):
        pattern = re.compile(r"\bwidth:\s*(\d{3,})\b")
        for name in ("QuickSettings.qml", "NotificationCenter.qml", "LockScreen.qml",
                     "TopBar.qml", "Dock.qml", "Launcher.qml", "SessionMenu.qml",
                     "OrionPanel.qml", "OrionSurface.qml", "OrionIconButton.qml",
                     "OrionMenuRow.qml", "OrionChip.qml", "OrionTextField.qml"):
            text = read(SHELL / name)
            offenders = pattern.findall(text)
            self.assertEqual(offenders, [], f"{name} tiene anchos fijos: {offenders}")


if __name__ == "__main__":
    unittest.main()
