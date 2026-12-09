"""Regresiones de la superficie overlay (paneles y Configuración).

Sintoma medido in-guest el 2026-12-09 (`docs/evidence/desktop-mvp/settings/
in-guest/guest-settings.txt`, corrida previa al arreglo):

    qml: orion-shell: syncOverlay wanted=true visible=false settings=true

con el canal de control confirmando la entrega (`TOGGLE_OK=1`, ACK `ok`) y el
frame de la sesion sin el panel. Las tres superficies que si se pintaban
—barra (`anchors=13`), dock (`anchors=14`) y toast (`anchors=10`)— compartian
dos propiedades: anclajes explicitos y `keyboard=0`. El overlay anunciaba el rol
con anclajes 0 y `keyboard=1` y el compositor no lo componia.

Estos tests no arrancan QEMU: fijan los invariantes que hacen que el overlay se
pinte, que es lo que ahorra otra corrida de 4 minutos por cada intento.
"""
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LAYERSHELL_CPP = os.path.join(ROOT, "desktop", "shell", "orion-shell", "src",
                              "layershell_qml.cpp")
LAYERSHELL_H = os.path.join(ROOT, "desktop", "shell", "orion-shell", "src",
                            "layershell_qml.h")
MAIN_QML = os.path.join(ROOT, "desktop", "shell", "orion-shell", "Main.qml")


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


class OverlaySurfaceTests(unittest.TestCase):
    def setUp(self):
        self.cpp = _read(LAYERSHELL_CPP)
        self.h = _read(LAYERSHELL_H)
        self.qml = _read(MAIN_QML)

    def test_overlay_anchors_all_edges(self):
        """Rol sin anclajes = superficie que el compositor no compone."""
        body = self.cpp.split("case Overlay:", 1)[1].split("break;", 1)[0]
        self.assertIn("kAnchorsFull", body)

    def test_overlay_does_not_grab_the_keyboard(self):
        """Un panel que reclama teclado deja de pintarse (medido in-guest)."""
        body = self.cpp.split("case Overlay:", 1)[1].split("break;", 1)[0]
        self.assertIn("false", body)
        self.assertNotIn("true)", body)

    def test_keyboard_grab_is_a_separate_role(self):
        """La pantalla de bloqueo si necesita teclado: rol propio."""
        self.assertIn("OverlayKeyboard", self.h)
        body = self.cpp.split("case OverlayKeyboard:", 1)[1].split("break;", 1)[0]
        self.assertIn("true", body)
        self.assertIn("OverlayKeyboard", self.qml)

    def test_panels_reconfigure_before_being_shown(self):
        """La superficie se re-configura antes del show, no solo al crearse."""
        fn = self.qml.split("function syncOverlay()", 1)[1].split("onLauncherOpenChanged", 1)[0]
        idx_configure = fn.index("LayerShell.configure(overlayWindow")
        idx_show = fn.index("overlayWindow.show()")
        self.assertLess(idx_configure, idx_show)

    def test_overlay_visibility_is_traced(self):
        """Sin rastro, un panel invisible y un panel abierto se ven igual."""
        fn = self.qml.split("function syncOverlay()", 1)[1].split("onLauncherOpenChanged", 1)[0]
        self.assertIn("console.info", fn)
        self.assertIn("settingsOpen", fn)

    def test_settings_panel_is_declared_in_the_overlay(self):
        overlay = self.qml.split("id: overlayWindow", 1)[1]
        self.assertIn("SettingsPanel", overlay.split("Shortcut {", 1)[0])
        self.assertIn("visible: root.settingsOpen", overlay)


if __name__ == "__main__":
    unittest.main()
