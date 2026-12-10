"""Regresion del error que tumbaba la sesion grafica completa.

KWin cierra la conexion Wayland del cliente cuando recibe una layer surface con
un eje en 0 y el anclaje de ese eje incompleto:

    zwlr_layer_surface_v1: error 1: the layer surface has a width of 0
    but its anchor doesn't include the left and the right screen edge

Consecuencia observada en el guest (docs/evidence/phase4-desktop/guest-state/
session.log): `orion-shell` salia con 255, KWin terminaba con 255 y el usuario
caia a `orion login:` sin escritorio. Estas pruebas fijan las dos mitades del
arreglo para que no se pierdan:

  1. Main.qml no enlaza width/height de una superficie layer-shell directamente
     a Screen.width/height (ese binding se re-resuelve a 0 y reescribe el tamano
     que layershell::configure() acaba de fijar en >0);
  2. la capa C++ garantiza un tamano > 0 antes de anunciar la superficie.

Se ejecutan sin GPU, sin root y sin QEMU.
"""
from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class LayerSurfaceSizeTest(unittest.TestCase):
    """Ninguna superficie layer-shell puede anunciar un eje en 0."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.main_qml = read(SHELL / "Main.qml")
        cls.qml_cfg = read(SHELL / "src" / "layershell_qml.cpp")
        cls.cpp_cfg = read(SHELL / "src" / "layershell.cpp")

    def test_main_qml_define_tamano_a_prueba_de_cero(self):
        """outputWidth/outputHeight existen y nunca valen 0."""
        self.assertIn("readonly property int outputWidth", self.main_qml)
        self.assertIn("readonly property int outputHeight", self.main_qml)
        self.assertRegex(
            self.main_qml,
            r"readonly property int outputWidth:\s*Screen\.width\s*>\s*0\s*\?\s*Screen\.width\s*:",
            "outputWidth debe caer a un ancho valido cuando Screen.width es 0",
        )
        self.assertRegex(
            self.main_qml,
            r"readonly property int outputHeight:\s*Screen\.height\s*>\s*0\s*\?\s*Screen\.height\s*:",
            "outputHeight debe caer a un alto valido cuando Screen.height es 0",
        )

    def test_windows_layer_shell_no_enlazan_a_screen_crudo(self):
        """width/height de las superficies usan outputWidth/outputHeight."""
        for prop, value in (
            ("width", "root.outputWidth"),
            ("height", "root.outputHeight"),
        ):
            self.assertNotRegex(
                self.main_qml,
                r"(?m)^\s*%s:\s*Screen\.%s\s*$" % (prop, prop),
                "%s no puede enlazarse crudo a Screen.%s: se re-resuelve a 0 "
                "y KWin cierra la sesion" % (prop, prop),
            )
        # Las cuatro superficies (fondo, barra, dock, overlay) enlazan al par
        # a prueba de cero.
        self.assertGreaterEqual(self.main_qml.count("width: root.outputWidth"), 4)

    def test_capas_cpp_fuerzan_tamano_positivo(self):
        """El puente QML y el configurador C++ nunca anuncian 0."""
        # El ancho sale del output, salvo el toast: es el unico rol que toma el
        # tamano de su propio QWindow (un rectangulo en la esquina). La excepcion
        # solo aplica si ese tamano ya es > 0; si no, se usa el del output.
        self.assertIn("const int targetWidth", self.qml_cfg)
        self.assertIn(": out.width();", self.qml_cfg)
        self.assertIn("quickWindow->width() > 0 ? quickWindow->width() : out.width()",
                      self.qml_cfg)
        self.assertIn("const bool ownSize = (role == ToastPanel);", self.qml_cfg)
        self.assertIn("if (quickWindow->width() != targetWidth)", self.qml_cfg)
        self.assertIn("if (quickWindow->height() != targetHeight)", self.qml_cfg)
        self.assertIn("if (window->width() <= 0)", self.cpp_cfg)
        # Un eje en 0 solo es legal con los dos bordes opuestos anclados.
        self.assertIn("completeAnchors", self.cpp_cfg)
        self.assertIn("anchors |= kLeft | kRight", self.cpp_cfg)

    def test_superficies_se_configuran_antes_de_mostrarse(self):
        """visible:false + configure() + show(): orden obligatorio."""
        # Las seis superficies layer-shell: fondo, barra, dock, overlay, bloqueo
        # y el toast de notificaciones.
        windows = ("desktopWindow", "topBarWindow", "dockWindow",
                   "overlayWindow", "lockWindow", "toastWindow")
        for name in windows:
            self.assertRegex(self.main_qml, rf"LayerShell\.configure\(\s*{name},")
        # Cada bloque Component.onCompleted que configura una superficie debe
        # configurarla ANTES de show(): show() con anclaje sin tamano es
        # exactamente la carrera que produjo el `width of 0`.
        # configure() antes de show() para cada superficie: show() con anclaje
        # sin tamano es exactamente la carrera que produjo el `width of 0`.
        for name in windows:
            self.assertRegex(
                self.main_qml,
                rf"LayerShell\.configure\(\s*{name}\b[\s\S]{{0,200}}?{name}\.show\(\)",
                f"{name} debe mostrar() depues de configure()",
            )
        # Y las seis ventanas layer-shell nacen ocultas.
        self.assertGreaterEqual(self.main_qml.count("visible: false"), 6,
                                "una superficie layer-shell visible antes de configure() "
                                "sale con anclaje 0")
        self.assertIn("overlayWindow.show();", self.main_qml,
                      "el overlay se muestra recien despues de configure()")
        self.assertEqual(self.main_qml.count("visible: false"), 6,
                                "una superficie layer-shell visible antes de configure() "
                                "sale con anclaje 0")


class OutputResizeGeometryTest(unittest.TestCase):
    """P1: cuando KWin cambia el modo del output, las bandas se reconfiguran.

    Medido in-guest: KWin crea la salida en el modo del firmware (640x480) y
    despues aplica el EDID (1280x800). Sin reconfigurar, la barra y el dock se
    quedaban en 640 de ancho sobre una pantalla de 1280
    (docs/evidence/desktop-mvp/dock-favs-1280/guest-probe.txt). Con el fix, la
    misma corrida (docs/evidence/desktop-mvp/geo-1280) reporta 1280x34 y
    1280x72 con expuesta=1.
    """

    def setUp(self):
        self.main = read(SHELL / "Main.qml")
        self.qml_cfg = read(SHELL / "src" / "layershell_qml.cpp")

    def test_reconfigura_las_cinco_superficies_al_cambiar_el_output(self):
        self.assertIn("function reconfigureSurfaces()", self.main)
        body = self.main.split("function reconfigureSurfaces()", 1)[1].split("\n    }", 1)[0]
        # Seis superficies: la del toast se sumo despues del primer fix de
        # geometria, y el lock usa `OverlayKeyboard` (no `Overlay`) porque la
        # pantalla de bloqueo necesita el teclado para la contrasena.
        for role, window in (
            ("Background", "desktopWindow"),
            ("TopPanel", "topBarWindow"),
            ("DockPanel", "dockWindow"),
            ("Overlay", "overlayWindow"),
            ("ToastPanel", "toastWindow"),
            ("OverlayKeyboard", "lockWindow"),
        ):
            self.assertIn(f"LayerShell.configure({window}, OrionLayerShell.{role})", body)

    def test_handlers_de_output_llaman_a_reconfigurar(self):
        for handler in ("onOutputWidthChanged", "onOutputHeightChanged"):
            block = self.main.split(handler + ": {", 1)[1].split("}", 1)[0]
            self.assertIn("Theme.applyOutput", block)
            self.assertIn("reconfigureSurfaces", block)

    def test_lock_reclama_el_teclado_al_mostrarse(self):
        # Regresion: el lock reaparecia configurado como `Overlay` (sin teclado)
        # al completarse su componente, aunque el arranque usaba OverlayKeyboard.
        # Sin el teclado reclamado la contrasena no se puede escribir.
        block = self.main.split("id: lockWindow", 1)[1].split("Connections", 1)[0]
        self.assertIn("OrionLayerShell.OverlayKeyboard", block)
        self.assertNotIn("OrionLayerShell.Overlay)", block)
        cpp = self.qml_cfg.split("case OverlayKeyboard:", 1)[1].split("case TopPanel:", 1)[0]
        self.assertIn("kAnchorsFull, -1, true", cpp)

    def test_cpp_iguala_el_ancho_al_output_siempre(self):
        # No alcanza con `<= 0`: el ancho debe seguir al output en cada configure,
        # salvo el toast, que conserva el ancho de su propio rectangulo.
        self.assertIn("if (quickWindow->width() != targetWidth)", self.qml_cfg)
        self.assertIn(": out.width();", self.qml_cfg)
        self.assertIn("const bool fullSurface = (role == Background || role == Overlay);", self.qml_cfg)


if __name__ == "__main__":
    unittest.main()
