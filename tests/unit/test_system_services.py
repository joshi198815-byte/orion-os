"""ORION OS — contrato de Servicios del sistema (PARTE 2 de Configuración).

Regla ejecutable del brief: la sección de servicios no existe porque haya filas
en el panel, sino porque cada fila sale de una fuente real del host y cada
acción corre el comando real.

  * `src/systemservices.{h,cpp}` publica red (NetworkManager/`nmcli` + sysfs),
    audio (`wpctl`/`pactl`), energía y sesión (`/sys/class/power_supply` +
    `loginctl`) y hardware (`/sys/class/backlight`, `/sys/class/thermal`).
  * Cuando la fuente no está, se publica `available=false` con el motivo: nunca
    un cero que parezca medición.
  * Las acciones devuelven false y exponen el stderr REAL del comando.
  * `SettingsPanel.qml` consume `SystemServices`, no constantes.

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"

HEADER = SHELL / "src" / "systemservices.h"
SOURCE = SHELL / "src" / "systemservices.cpp"
PANEL = SHELL / "SettingsPanel.qml"
CMAKE = SHELL / "CMakeLists.txt"
MAIN_CPP = SHELL / "src" / "main.cpp"

PROPERTIES = [
    "networkState",
    "audioState",
    "powerState",
    "hardwareState",
    "capabilities",
    "lastError",
    "lastAction",
]

INVOKABLES = [
    "refresh",
    "setNetworkEnabled",
    "toggleAudioMute",
    "adjustAudioVolume",
    "setBrightness",
]

# Fuentes reales que el backend tiene que consultar.
SOURCES = [
    "nmcli",
    "wpctl",
    "pactl",
    "loginctl",
    "/sys/class/net",
    "/sys/class/power_supply",
    "/sys/class/backlight",
    "/sys/class/thermal",
]


class SystemServicesBackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = HEADER.read_text(encoding="utf-8")
        cls.source = SOURCE.read_text(encoding="utf-8")

    def test_files_exist_and_built(self):
        self.assertTrue(HEADER.is_file(), "falta src/systemservices.h")
        self.assertTrue(SOURCE.is_file(), "falta src/systemservices.cpp")
        cmake = CMAKE.read_text(encoding="utf-8")
        self.assertIn("src/systemservices.h", cmake)
        self.assertIn("src/systemservices.cpp", cmake)

    def test_exported_properties(self):
        types = {
            "networkState": "QVariantMap",
            "audioState": "QVariantMap",
            "powerState": "QVariantMap",
            "hardwareState": "QVariantMap",
            "capabilities": "QStringList",
            "lastError": "QString",
            "lastAction": "QString",
        }
        for prop, kind in types.items():
            self.assertIn(
                f"Q_PROPERTY({kind} {prop}",
                self.header,
                f"{prop} no está declarada como Q_PROPERTY {kind}",
            )

    def test_invokables_from_qml(self):
        for method in INVOKABLES:
            self.assertRegex(
                self.header,
                rf"Q_INVOKABLE\s+[A-Za-z:<>&\s*]+{method}\s*\(",
                f"{method} no es Q_INVOKABLE",
            )

    def test_reads_real_sources(self):
        for src in SOURCES:
            self.assertIn(src, self.source, f"el backend no consulta {src}")

    def test_no_shell_interpolation(self):
        # Los comandos van con lista de argumentos: nada de bash -c con el texto
        # del usuario dentro.
        self.assertNotIn('"-c"', self.source)
        self.assertNotRegex(self.source, r"QStringLiteral\(\"bash\"\)|QStringLiteral\(\"sh\"\)")

    def test_absent_sources_are_reported_not_faked(self):
        # Cada lector arranca declarando indisponibilidad con motivo.
        self.assertIn('state.insert(QStringLiteral("available"), false)', self.source)
        self.assertIn("NetworkManager no está instalado", self.source)
        self.assertIn("sin /sys/class/backlight", self.source)
        self.assertIn("sin batería en este host", self.source)
        self.assertIn("sin servidor de audio en este host", self.source)

    def test_write_failures_carry_real_stderr(self):
        for action in ("setNetworkEnabled", "toggleAudioMute", "adjustAudioVolume", "setBrightness"):
            match = re.search(
                rf"bool SystemServices::{action}\(.*?\n\}}", self.source, re.S
            )
            self.assertIsNotNone(match, f"falta la implementación de {action}")
            body = match.group(0)
            self.assertIn("fail(", body, f"{action} no reporta el fallo")
            self.assertRegex(body, r"err|errorString", f"{action} no propaga el stderr real")

    def test_refresh_rereads_every_domain(self):
        match = re.search(r"void SystemServices::refresh\(\)(.*?)\n\}", self.source, re.S)
        self.assertIsNotNone(match)
        body = match.group(1)
        for reader in ("readNetwork", "readAudio", "readPower", "readHardware"):
            self.assertIn(reader, body, f"refresh() no relee {reader}")

    def test_capabilities_are_derived_from_the_host(self):
        match = re.search(r"QStringList SystemServices::buildCapabilities\(\) const(.*?)\n\}", self.source, re.S)
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn("QStandardPaths::findExecutable", self.source)
        self.assertIn("brillo", body)


class SystemServicesWiringTest(unittest.TestCase):
    def test_registered_in_main(self):
        main = MAIN_CPP.read_text(encoding="utf-8")
        self.assertIn('#include "systemservices.h"', main)
        self.assertIn("SystemServices services;", main)
        self.assertIn('setContextProperty(QStringLiteral("SystemServices"), &services)', main)

    def test_panel_consumes_the_service(self):
        panel = PANEL.read_text(encoding="utf-8")
        for prop in ("networkState", "audioState", "powerState", "hardwareState"):
            self.assertIn(f"SystemServices.{prop}", panel, f"el panel no muestra {prop}")
        for call in ("setNetworkEnabled", "toggleAudioMute", "adjustAudioVolume", "setBrightness"):
            self.assertIn(f"SystemServices.{call}(", panel, f"el panel no invoca {call}")

    def test_panel_does_not_hardcode_service_values(self):
        panel = PANEL.read_text(encoding="utf-8")
        section = panel.split("Servicios del sistema", 1)[-1]
        # Valores inventados típicos de un mock: volumen/brillo/batería fijos.
        for fake in ('"volumen 50%"', '"brillo 100%"', '"batería 87%"'):
            self.assertNotIn(fake, section)

    def test_panel_uses_shared_design_system(self):
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn("Theme.", panel)
        self.assertIn("OrionMenuRow", panel)
        self.assertIn("OrionButton", panel)


if __name__ == "__main__":
    unittest.main()
