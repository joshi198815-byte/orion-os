"""Taskbar: contrato de la lista completa de ventanas (sin QEMU).

Fija lo que el bloqueo nº1 del STATUS declaraba pendiente: el shell ya tiene la
fuente real (`WindowTracker`), y la taskbar consume una entrada por ventana sin
agrupar ni sondear. Los checks son estáticos sobre el código; el
comportamiento lo cubre `tests/cpp/test_windowtracker.cpp` (windows()) y el
smoke QML del build.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "desktop" / "shell" / "orion-shell"
TASKBAR = SHELL / "Taskbar.qml"
TOP_BAR = SHELL / "TopBar.qml"
CMAKE = SHELL / "CMakeLists.txt"
TRACKER_H = SHELL / "src" / "windowtracker.h"
TRACKER_CPP = SHELL / "src" / "windowtracker.cpp"


class TaskbarContract(unittest.TestCase):
    def test_component_exists_and_is_packaged(self) -> None:
        self.assertTrue(TASKBAR.is_file(), f"falta {TASKBAR}")
        cmake = CMAKE.read_text(encoding="utf-8", errors="replace")
        block = cmake.split("qt_add_qml_module", 1)[-1]
        self.assertIn("Taskbar.qml", block, "Taskbar.qml no está en qt_add_qml_module")

    def test_consumes_tracker_without_polling(self) -> None:
        body = TASKBAR.read_text(encoding="utf-8", errors="replace")
        self.assertIn("WindowTracker.windows", body)
        self.assertIn("activateWindow", body)
        # La fuente es por eventos: un Timer reintroduciría el sondeo que el
        # diseño prohíbe (windowtracker.h: "el shell no sondea").
        self.assertNotIn("Timer", body)

    def test_chip_menu_offers_window_actions(self) -> None:
        body = TASKBAR.read_text(encoding="utf-8", errors="replace")
        # El menu del chip NO es `Menu` de QtQuick.Controls: se pinta con
        # `Popup` + `OrionMenuRow` para no meter un control de Controls sin
        # tokens (Taskbar.qml, comentario junto a `id: chipMenu`). El contrato
        # que importa son las tres acciones y que se abran por clic derecho.
        for needle in ("Popup {", "OrionMenuRow", "Minimizar", "Cerrar", "Activar"):
            self.assertIn(needle, body, f"el menu del chip no ofrece {needle}")
        # Clic derecho abre el menu; izquierdo activa (comportamiento previo).
        self.assertIn("Qt.RightButton", body)
        self.assertIn("chipMenu.popup()", body)
        self.assertIn("activateWindow(chip.entry.id)", body)

    def test_actions_go_through_the_tracker(self) -> None:
        body = TASKBAR.read_text(encoding="utf-8", errors="replace")
        self.assertIn("WindowTracker.minimizeWindow", body)
        self.assertIn("WindowTracker.closeWindow", body)
        # Un fallo se muestra: no se da por hecha la accion.
        self.assertIn("reportFailure", body)
        self.assertIn("failureText", body)

    def test_tracker_exposes_action_invokables(self) -> None:
        header = TRACKER_H.read_text(encoding="utf-8", errors="replace")
        self.assertIn("Q_INVOKABLE bool minimizeWindow(const QString &id);", header)
        self.assertIn("Q_INVOKABLE bool closeWindow(const QString &id);", header)
        self.assertIn("virtual bool minimize(const QString &id, QString *error);", header)
        self.assertIn("virtual bool close(const QString &id, QString *error);", header)

    def test_failure_text_is_cleared_before_each_action(self) -> None:
        # Un mensaje de fallo no puede quedar pegado en la barra: cada accion
        # (exitosa o no) limpia el anterior antes de intentarla.
        body = TASKBAR.read_text(encoding="utf-8", errors="replace")
        menu = body[body.index("id: chipMenu"):]
        clears = menu.count('taskbar.failureText = ""')
        self.assertEqual(clears, 3, "Activar/Minimizar/Cerrar deben limpiar failureText")

    def test_tracker_renders_only_when_tracker_available(self) -> None:
        body = TASKBAR.read_text(encoding="utf-8", errors="replace")
        self.assertIn("WindowTracker.available", body)
        self.assertIn("visible:", body)

    def test_mounted_in_top_bar_center(self) -> None:
        body = TOP_BAR.read_text(encoding="utf-8", errors="replace")
        self.assertIn("id: centerCluster", body)
        cluster = body[body.index("id: centerCluster"):]
        cluster = cluster[: cluster.index("\n    Row {")]
        self.assertIn("Taskbar {", cluster, "la taskbar no se instancia en el centro de la barra")

    def test_tracker_exposes_flat_window_list(self) -> None:
        header = TRACKER_H.read_text(encoding="utf-8", errors="replace")
        self.assertIn("Q_PROPERTY(QVariantList windows READ windows NOTIFY changed)", header)
        self.assertIn("QVariantList windows() const;", header)
        cpp = TRACKER_CPP.read_text(encoding="utf-8", errors="replace")
        body = cpp[cpp.index("QVariantList WindowTracker::windows() const"):]
        body = body[: body.index("QVariantList WindowTracker::groupedApps")]
        for key in ("id", "appId", "title", "active", "minimized", "desktopName"):
            self.assertIn(f'QStringLiteral("{key}")', body, f"windows() no expone {key}")


if __name__ == "__main__":
    unittest.main()
