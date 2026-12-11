"""T3.2 — matriz por sección del panel de Configuración (7.1–7.14).

El panel creció en `d3e0f44` / `f58dd76` / `e078ec7` sin una matriz que dijera,
sección por sección, contra qué backend está cableada. Este test fija ese
contrato y falla cuando una sección:

* se lee de una propiedad que el backend no expone (el binding queda en
  `undefined` en silencio, como pasó con `zoneIndex` en la captura 07);
* es decorativa: muestra un valor pero no llama a ningún setter;
* trae dato mock (placeholder, TODO, "dummy", valor fijo copiado a mano).

Se verifica por texto porque el panel es QML y no hay runtime Qt en el host de
CI (misma decisión que `test_settings_service.py`).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
PANEL = SHELL / "SettingsPanel.qml"
SERVICE_H = SHELL / "src" / "settingsservice.h"
SERVICE_CPP = SHELL / "src" / "settingsservice.cpp"

# Matriz vigente: cada fila es (sección, propiedad leída, setter invocado).
# Si se agrega una sección al panel, entra acá con su setter real.
SECTION_CONTRACT: tuple[tuple[str, str, str], ...] = (
    ("7.1 identidad del equipo", "staticHostname", "setHostname"),
    ("7.2 zona horaria", "timezone", "setTimezone"),
    ("7.3 hora automática (NTP)", "ntpEnabled", "setNtp"),
    ("7.4 formato de hora", "time24h", "setTime24h"),
    ("7.5 animaciones", "animationsEnabled", "setAnimationsEnabled"),
    ("7.6 dock autooculto", "dockAutohide", "setDockAutohide"),
    ("7.7 tamaño del dock", "dockScale", "setDockScale"),
    ("7.8 espaciado del dock", "dockSpacing", "setDockSpacing"),
)

# Marcadores de dato inventado dentro del panel.
MOCK_MARKERS = ("TODO", "FIXME", "placeholder", "dummy", '"mock', "'mock", "lorem")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def code_without_comments(text: str) -> str:
    """QML: saca `//` y comentarios de bloque para no auditar documentación."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("//")
    )


class SettingsSectionsTest(unittest.TestCase):
    """Matriz por sección: lectura real, escritura real, sin mock."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.panel_raw = read(PANEL)
        cls.panel = code_without_comments(cls.panel_raw)
        cls.header = read(SERVICE_H)
        cls.service_impl = read(SERVICE_CPP)
        cls.backend = cls.header + "\n" + cls.service_impl
        cls.properties = set(
            re.findall(r"Q_PROPERTY\(\s*[\w:<>, *]+?\b(\w+)\s+READ", cls.header)
        )

    def test_el_panel_y_el_backend_existen(self) -> None:
        for path in (PANEL, SERVICE_H, SERVICE_CPP):
            with self.subTest(path=str(path.relative_to(REPO))):
                self.assertTrue(path.is_file(), f"falta {path}")

    def test_cada_seccion_lee_una_propiedad_que_el_backend_expone(self) -> None:
        """Una propiedad inexistente deja el binding en undefined sin error visible."""
        for section, prop, _setter in SECTION_CONTRACT:
            with self.subTest(section=section, prop=prop):
                self.assertIn(
                    prop,
                    self.properties,
                    f"{prop} se lee en el panel pero no es Q_PROPERTY del backend",
                )
                self.assertRegex(
                    self.panel,
                    rf"Settings\.{prop}\b",
                    f"la sección {section} no lee Settings.{prop}",
                )

    def test_cada_seccion_escribe_con_un_setter_real(self) -> None:
        """Sin setter la sección es decoración: muestra el valor y no lo cambia."""
        for section, _prop, setter in SECTION_CONTRACT:
            with self.subTest(section=section, setter=setter):
                self.assertRegex(
                    self.panel,
                    rf"Settings\.{setter}\s*\(",
                    f"{section}: el panel no invoca Settings.{setter}()",
                )
                self.assertRegex(
                    self.backend,
                    rf"\b{setter}\s*\(",
                    f"{setter} no existe en el backend",
                )

    def test_los_setters_del_contrato_quedan_invocables(self) -> None:
        """Q_INVOKABLE (o slot público): si no, QML no puede llamarlo."""
        for section, _prop, setter in SECTION_CONTRACT:
            with self.subTest(section=section, setter=setter):
                declaration = re.search(
                    rf"((?:Q_INVOKABLE|public\s+slots)[^\n]*\b{setter}\s*\()", self.header
                )
                self.assertIsNotNone(
                    declaration,
                    f"{setter} no está declarado Q_INVOKABLE/public slots en settingsservice.h",
                )

    def test_todo_identificador_settings_del_panel_resuelve(self) -> None:
        """Red de seguridad general: ningún `Settings.foo` queda colgado."""
        used = set(re.findall(r"Settings\.(\w+)(\s*\()?", self.panel))
        unknown: list[str] = []
        for name, call in sorted(used):
            if name in self.properties:
                continue
            if re.search(rf"\b{name}\s*\(", self.backend):
                continue
            unknown.append(name + ("()" if call else ""))
        self.assertEqual(
            unknown,
            [],
            "el panel usa miembros que el backend no tiene: " + ", ".join(unknown),
        )

    def test_el_panel_no_usa_datos_mock(self) -> None:
        for marker in MOCK_MARKERS:
            with self.subTest(marker=marker):
                self.assertNotIn(
                    marker,
                    self.panel,
                    f"SettingsPanel.qml contiene '{marker}': dato inventado en un panel real",
                )

    def test_cada_seccion_del_contrato_aparece_en_el_panel(self) -> None:
        """La matriz no puede crecer con filas fantasma: cada una vive en el QML."""
        for section, prop, setter in SECTION_CONTRACT:
            with self.subTest(section=section):
                self.assertRegex(
                    self.panel,
                    rf"({prop}|{setter})",
                    f"{section} no referencia ni {prop} ni {setter}",
                )


if __name__ == "__main__":
    unittest.main()
