"""T2.5: el widget ORIÓN responde con servicios reales, no con texto de ejemplo.

Por que existe: el maestro marca 5.5 como inexistente y `OrionPanel.qml` decía
"Asistente no conectado". Convertirlo en un widget que *parece* responder es
trivial y sería exactamente el tipo de mentira que este repositorio no acepta.
Estos casos atan cada propiedad que usa `responder()` a un `Q_PROPERTY` real del
servicio C++ inyectado en `main.cpp`, y verifican que no quedó texto de relleno.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
PANEL = SHELL / "OrionPanel.qml"
MAIN = SHELL / "src" / "main.cpp"

# context property inyectado -> archivo que declara el tipo.
SERVICES = {
    "SystemStatus": SHELL / "src" / "systemstatus.h",
    "WindowTracker": SHELL / "src" / "windowtracker.h",
    "VirtualDesktops": SHELL / "src" / "virtualdesktops.h",
    "Settings": SHELL / "src" / "settingsservice.h",
}

# Consultas que el catálogo declara y la rama que las cumple.
CONSULTAS = ("red", "volumen", "batería", "brillo", "ventanas", "escritorio", "equipo", "hora")


def declaradas(header: Path) -> set[str]:
    texto = header.read_text(encoding="utf-8")
    return set(re.findall(r"Q_PROPERTY\(\s*[\w:<>]+\s+(\w+)\s", texto))


class CatalogoTest(unittest.TestCase):
    def setUp(self) -> None:
        self.texto = PANEL.read_text(encoding="utf-8")

    def test_el_catalogo_declara_las_consultas(self) -> None:
        for consulta in CONSULTAS:
            self.assertIn(f'clave: "{consulta}"', self.texto)

    def test_cada_consulta_tiene_rama(self) -> None:
        # Las claves del catálogo llevan tilde ("batería") y las ramas comparan la
        # raíz sin tilde: se cuenta la raíz, que aparece en ambos lados.
        for consulta in CONSULTAS:
            raiz = "bater" if consulta.startswith("bater") else consulta
            self.assertGreaterEqual(
                self.texto.count(raiz),
                2,
                f'la consulta "{consulta}" está en el catálogo pero no en responder()',
            )

    def test_no_queda_texto_de_asistente_desconectado(self) -> None:
        self.assertNotIn("Asistente no conectado", self.texto)
        self.assertNotIn("envío deshabilitado", self.texto)
        self.assertIn("function responder(", self.texto)

    def test_la_entrada_esta_habilitada(self) -> None:
        self.assertNotIn("enabled: false", self.texto)
        self.assertIn("onAccepted: orionPanel.enviar()", self.texto)


class PropiedadesRealesTest(unittest.TestCase):
    """Toda propiedad usada en `responder()` existe en el header del servicio."""

    def test_propiedades_en_headers(self) -> None:
        texto = PANEL.read_text(encoding="utf-8")
        usos = re.findall(r"\b(SystemStatus|WindowTracker|VirtualDesktops|Settings)\.(\w+)", texto)
        self.assertGreater(len(usos), 10, "responder() no lee servicios reales")
        faltantes = []
        for servicio, prop in set(usos):
            header = SERVICES[servicio]
            if prop == "windows":  # rol de la lista QVariantList, no Q_PROPERTY propio
                self.assertIn("windows", declaradas(header))
                continue
            if prop not in declaradas(header):
                faltantes.append(f"{servicio}.{prop}")
        self.assertEqual(faltantes, [], "propiedades inexistentes: " + ", ".join(faltantes))

    def test_los_servicios_estan_inyectados_en_main(self) -> None:
        main = MAIN.read_text(encoding="utf-8")
        for servicio in SERVICES:
            self.assertIn(
                f'setContextProperty(QStringLiteral("{servicio}")',
                main,
                f"{servicio} no está inyectado: la rama leería undefined",
            )


class SinMockTest(unittest.TestCase):
    def test_no_hay_respuestas_constantes_de_demostracion(self) -> None:
        texto = PANEL.read_text(encoding="utf-8")
        for sospechoso in ("lorem", "TODO", "mock", "fake", "ejemplo de respuesta", "simulado"):
            self.assertNotIn(sospechoso.lower(), texto.lower())


if __name__ == "__main__":
    unittest.main()
