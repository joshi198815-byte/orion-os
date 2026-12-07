"""ORION OS — contrato del §8 (notificaciones) sin bus ni GUI.

El comportamiento real lo verifica ``tests/cpp/test_notifications.cpp`` contra
el ``NotificationServer`` de verdad dentro de un bus privado. Este módulo cubre
lo que un test C++ no ve: que el toast y los botones de acción estén realmente
en el árbol QML del shell, que las superficies layer-shell se configuren, y que
el modelo distinga la acción implícita ("default") de las etiquetadas.

Se apoya en el mismo estilo que ``test_desktop_mvp.py`` / ``test_orion_menu.py``:
lee el fuente y exige la evidencia concreta, sin simular Qt.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"


def read(path):
    return path.read_text(encoding="utf-8")


class ToastSurfaceTest(unittest.TestCase):
    """El popup transitorio existe, se dibuja y no inventa una ventana modal."""

    @classmethod
    def setUpClass(cls):
        cls.main = read(SHELL / "Main.qml")
        cls.toast = read(SHELL / "NotificationToast.qml")
        cls.cmake = read(SHELL / "CMakeLists.txt")

    def test_toast_is_bundled_in_the_qml_module(self):
        self.assertIn("NotificationToast.qml", self.cmake)
        self.assertIn("OrionActionButton.qml", self.cmake)

    def test_toast_has_its_own_layer_shell_surface(self):
        # Superficie propia: el overlay solo existe mientras hay un panel abierto
        # y su scrim tapa los clics. El rol ToastPanel ancla bottom+right y toma
        # el tamaño del aviso, no el del output.
        self.assertIn("OrionLayerShell.ToastPanel", self.main)
        self.assertIn("id: toastWindow", self.main)
        self.assertGreaterEqual(self.main.count("OrionLayerShell.ToastPanel"), 2,
                                "el rol debe configurarse al crear y al reconfigurar")

    def test_toast_does_not_run_its_own_timer(self):
        # La expiración la decide el servidor (resolveTimeout); un Timer en QML
        # podría cerrar el aviso con una razón distinta a la que viaja por D-Bus.
        self.assertNotIn("Timer {", self.toast)

    def test_toast_reuses_the_design_system(self):
        self.assertTrue(self.toast.lstrip().startswith("import QtQuick"))
        self.assertIn("OrionSurface", self.toast)
        self.assertIn("OrionIconButton", self.toast)
        self.assertIn("OrionActionButton", self.toast)
        self.assertNotIn("Notify()", self.toast)

    def test_toast_appears_without_opening_the_center(self):
        self.assertIn("Notifications.toastVisible", self.main)
        self.assertIn("root.toastOpen = true", self.main)

    def test_toast_click_opens_the_center(self):
        self.assertIn("Notifications.invokeDefaultAction", self.main)
        self.assertIn("root.notificationsOpen = true", self.main)

    def test_toast_hides_when_a_panel_or_lock_is_up(self):
        self.assertIn("root.notificationsOpen || LockManager.locked", self.main)


class ActionButtonsTest(unittest.TestCase):
    """Las acciones del Notify se vuelven botones, con la clave real."""

    @classmethod
    def setUpClass(cls):
        cls.center = read(SHELL / "NotificationCenter.qml")
        cls.header = read(SHELL / "src" / "notifications.h")
        cls.impl = read(SHELL / "src" / "notifications.cpp")

    def test_center_renders_action_buttons_from_roles(self):
        self.assertIn("required property var actions", self.center)
        self.assertIn("OrionActionButton", self.center)
        self.assertIn("Notifications.invokeAction(index, modelData.key)", self.center)

    def test_center_skips_the_default_action_as_a_button(self):
        # "default" es la acción del clic sobre el cuerpo: si se dibujara como
        # botón aparecería un botón sin etiqueta.
        self.assertIn("isDefault", self.center)

    def test_rows_without_actions_show_no_buttons(self):
        self.assertRegex(
            self.center,
            r"visible:\s*actionButtons\.count > 0|visible:\s*toast\.buttons\.length > 0",
        )

    def test_model_exposes_actions_and_the_implicit_one(self):
        for role in ("ActionsRole", "HasActionsRole", "DefaultActionRole"):
            self.assertIn(role, self.header)
        self.assertIn('action.insert(QStringLiteral("isDefault"), isDefault)', self.impl)

    def test_action_keys_are_validated_against_the_notification(self):
        self.assertIn("if (!found)", self.impl,
                      "una clave inventada no debe emitir ActionInvoked")

    def test_capabilities_advertise_actions(self):
        capabilities = self.impl.split("QStringList NotificationServer::GetCapabilities()", 1)[1]
        capabilities = capabilities.split("};", 1)[0]
        self.assertIn('QStringLiteral("actions")', capabilities)
        self.assertIn('QStringLiteral("body")', capabilities)


class CloseReasonTest(unittest.TestCase):
    """Cada camino de salida declara la razón de la spec."""

    @classmethod
    def setUpClass(cls):
        cls.header = read(SHELL / "src" / "notifications.h")
        cls.impl = read(SHELL / "src" / "notifications.cpp")

    def test_reasons_match_the_specification(self):
        self.assertRegex(self.header, r"Expired = 1")
        self.assertRegex(self.header, r"DismissedByUser = 2")
        self.assertRegex(self.header, r"ClosedByCall = 3")

    def test_timeout_expires_with_reason_one(self):
        self.assertIn("removeRow(row, Expired); // 1 = expirada", self.impl)
        self.assertIn("broadcastClosed(id, Expired)", self.impl)

    def test_manual_dismiss_uses_reason_two(self):
        self.assertIn("removeRow(current, DismissedByUser);", self.impl)
        self.assertIn("broadcastClosed(id, DismissedByUser)", self.impl)

    def test_close_notification_uses_reason_three(self):
        self.assertIn("broadcastClosed(id, ClosedByCall)", self.impl)

    def test_each_notification_owns_its_timer(self):
        # Un único timer reprogramable dejaba viva para siempre a la notificación
        # anterior cuando llegaba otra (lo detectó el test C++).
        self.assertIn("QTimer *expiry = nullptr;", self.header)
        self.assertIn("item.expiry = new QTimer(this);", self.impl)

    def test_signals_are_published_without_relaying_the_item_model(self):
        # Relaying QAbstractItemModel hacia QtDBus falla en cada cambio de fila;
        # las dos señales de la spec se publican a mano.
        self.assertNotIn("ExportAllSignals", self.impl)
        self.assertIn("QDBusMessage::createSignal", self.impl)
        self.assertIn('QStringLiteral("NotificationClosed")', self.impl)
        self.assertIn('QStringLiteral("ActionInvoked")', self.impl)


class TimeoutPolicyTest(unittest.TestCase):
    """La política de tiempo está en un solo lugar y es explícita."""

    @classmethod
    def setUpClass(cls):
        cls.impl = read(SHELL / "src" / "notifications.cpp")

    def test_defaults_are_named_constants(self):
        for name in ("kLifetimeNormalMs", "kLifetimeCriticalMs",
                     "kToastPersistentMs", "kToastMaxMs"):
            self.assertIn("constexpr int " + name, self.impl)

    def test_server_decides_when_the_application_says_minus_one(self):
        self.assertIn("resolveTimeout(-1, urgency)", self.impl)


if __name__ == "__main__":
    unittest.main()
