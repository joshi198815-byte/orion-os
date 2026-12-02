"""ORION OS — contrato del dock de favoritos (P2).

El dock flotante no puede listar el catalogo entero de .desktop: eso lo
convertia en "las N primeras entradas alfabeticas del sistema". Contrato:

  * AppLauncher expone `dockEntries` (favoritos fijados, en orden) y las
    operaciones pin/unpin persistidas en `dock.json`.
  * Solo se fijan entradas ya cargadas por el modelo (allowlist por
    construccion, igual que launchExec).
  * Dock.qml consume `AppLauncherModel.dockEntries`, no el modelo completo.
  * El launcher y el dock permiten fijar y quitar favoritos con clic derecho.

Ejecutar: python -m unittest discover tests
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class AppLauncherDockApiTest(unittest.TestCase):
    """El API de favoritos vive en C++ y persiste en el perfil del usuario."""

    def setUp(self):
        self.header = read(SHELL / "src" / "applauncher.h")
        self.impl = read(SHELL / "src" / "applauncher.cpp")

    def test_expone_dock_entries_notificable(self):
        self.assertRegex(
            self.header,
            r"Q_PROPERTY\(QVariantList dockEntries READ dockEntries NOTIFY dockEntriesChanged\)",
        )
        self.assertIn("void dockEntriesChanged();", self.header)

    def test_operaciones_de_fijado(self):
        for method in (
            "Q_INVOKABLE bool pinToDock(const QString &id);",
            "Q_INVOKABLE bool unpinFromDock(const QString &id);",
            "Q_INVOKABLE bool isPinned(const QString &id) const;",
        ):
            self.assertIn(method, self.header)

    def test_solo_fija_entradas_instaladas(self):
        # pinToDock resuelve el id contra el modelo y sale si no existe.
        body = self.impl.split("bool AppLauncher::pinToDock", 1)[1].split("\n}", 1)[0]
        self.assertIn("rowForId(id) < 0", body)
        self.assertIn("return false;", body)

    def test_persistencia_atomica(self):
        self.assertIn("dock.json", self.impl)
        self.assertIn("QSaveFile", self.impl)
        # La escritura se confirma, no se deja a medio escribir.
        self.assertIn("file.commit()", self.impl)

    def test_config_corrupta_no_rompe_el_dock(self):
        # Un dock.json ilegible cae al conjunto de referencia y no lanza.
        body = self.impl.split("void AppLauncher::loadPinned()", 1)[1].split("\n}", 1)[0]
        self.assertIn("!file.open(QIODevice::ReadOnly)", body)
        self.assertIn("for (const QString &candidate : candidates)", body)

    def test_tope_de_favoritos(self):
        self.assertIn("kMaxPinned", self.impl)


class DockQmlTest(unittest.TestCase):
    """Dock.qml pinta los fijados; no vuelca el catalogo."""

    def setUp(self):
        self.dock = read(SHELL / "Dock.qml")

    def test_no_usa_el_modelo_completo(self):
        self.assertNotRegex(
            self.dock,
            r"(?m)^\s*model:\s*AppLauncherModel\s*$",
            "el dock debe listar favoritos, no todas las apps instaladas",
        )
        self.assertIn("AppLauncherModel.dockEntries", self.dock)

    def test_fijado_y_desfijado_con_mouse(self):
        self.assertIn("AppLauncherModel.unpinFromDock(", self.dock)
        self.assertIn("onSecondaryActivated", self.dock)
        # El area que separa clic izquierdo (lanzar) de derecho (quitar) vive en
        # el componente compartido OrionIconButton; antes era un DockButton
        # copiado dentro de Dock.qml.
        button = read(SHELL / "OrionIconButton.qml")
        self.assertIn("acceptedButtons: Qt.LeftButton | Qt.RightButton", button)

    def test_ancho_nunca_cero(self):
        # Sigue vigente: una superficie layer-shell con ancho 0 cierra la sesion.
        self.assertIn("Math.max(Theme.scale(240)", self.dock)
        self.assertNotIn("width: 0", self.dock)


class LauncherPinningTest(unittest.TestCase):
    """El launcher permite fijar resultados al dock."""

    def test_clic_derecho_fija(self):
        launcher = read(SHELL / "Launcher.qml")
        self.assertIn("AppLauncherModel.pinToDock(parent.modelData.id)", launcher)
        self.assertIn("acceptedButtons: Qt.LeftButton | Qt.RightButton", launcher)

    def test_resultados_llevan_id(self):
        impl = read(SHELL / "src" / "applauncher.cpp")
        body = impl.split("QVariantList AppLauncher::searchEntries", 1)[1]
        body = body.split("\n}", 1)[0]
        self.assertIn('QStringLiteral("id"), entry.id', body)


if __name__ == "__main__":
    unittest.main()
