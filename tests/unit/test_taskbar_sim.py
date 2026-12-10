"""P7: contrato del modo `--simulate-windows` y del script de prueba.

La taskbar solo se puede ver con ventanas abiertas y en el lab eso exige una
corrida QEMU de ~6 min. `--simulate-windows N` permite probar el camino de
datos real (backend -> WindowTracker -> Taskbar.qml -> grabWindow) sin
compositor, y `tools/testing/t7-taskbar-sim.sh` lo empaqueta con veredicto.

Estos tests son estaticos a proposito: el script necesita xvfb y un build del
shell, asi que su ejecucion se verifica en el pipeline
(`T7_TASKBAR_SIM=PASS`) y aca se verifica que no se rompa el contrato.
"""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
MAIN = SHELL / "src" / "main.cpp"
TRACKER = SHELL / "src" / "windowtracker.cpp"
TRACKER_H = SHELL / "src" / "windowtracker.h"
SIM = REPO / "tools" / "testing" / "t7-taskbar-sim.sh"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class SimulateWindowsTest(unittest.TestCase):
    def test_main_parses_the_flag(self):
        body = read(MAIN)
        self.assertIn('--simulate-windows', body)
        self.assertIn("simulatedWindows", body)

    def test_backend_emits_the_same_events_as_the_real_one(self):
        body = read(MAIN)
        block = body.split("class SimulatedBackend", 1)[1].split("} // namespace", 1)[0]
        # Misma interfaz que el backend de D-Bus: si el simulado inventara un
        # camino propio, la prueba no diria nada de la taskbar real.
        self.assertIn("public WindowBackend", body.split("class SimulatedBackend", 1)[0]
                      + body.split("class SimulatedBackend", 1)[1][:200])
        self.assertIn("availabilityChanged(true", block)
        self.assertIn("windowOpened(info)", block)
        # El id y el titulo salen del backend, no del QML.
        self.assertIn("info.id =", block)
        self.assertIn("info.title =", block)

    def test_simulation_is_off_by_default(self):
        body = read(MAIN)
        self.assertIn("int simulatedWindows = 0;", body)
        self.assertIn("if (simulatedWindows > 0)", body)

    def test_backend_is_not_installed_without_the_flag(self):
        # Un solo dueno del tracker: el simulado entra en lugar del de D-Bus,
        # nunca como segunda llamada a setBackend() (el tracker toma propiedad
        # del puntero y un backend de stack se liberaria dos veces).
        body = read(MAIN)
        self.assertEqual(body.count("windows.setBackend("), 2)
        self.assertIn("if (simulatedWindows > 0)", body)
        self.assertIn("windows.setBackend(&windowBackend);", body)
        self.assertIn("windows.setBackend(simulatedBackend);", body)


class TrackerDiagnosticsTest(unittest.TestCase):
    """El diagnostico in-guest sale del backend, no de un timer en QML."""

    def test_tracker_logs_each_event(self):
        body = read(TRACKER)
        for event in ("event=opened", "event=closed", "event=available",
                      "event=unavailable"):
            self.assertIn(event, body)
        self.assertIn("ORION_TRACKER", body)

    def test_tracker_still_has_no_polling(self):
        # `QTimer` puede aparecer nombrado en un comentario ("no hay ningun
        # QTimer asociado"); lo que no puede haber es el include ni una
        # instancia real.
        import re
        for body in (read(TRACKER_H), read(TRACKER)):
            self.assertNotIn("#include <QTimer>", body)
            code = re.sub(r"//[^\n]*", "", body)
            self.assertNotRegex(code, r"\bQTimer\s*[(\s*&a-zA-Z]", "QTimer en código")


class SimScriptTest(unittest.TestCase):
    def test_script_exists_and_is_strict(self):
        self.assertTrue(SIM.is_file(), f"falta {SIM}")
        body = read(SIM)
        self.assertIn("set -uo pipefail", body)
        self.assertIn("--simulate-windows", body)

    def test_script_fails_loudly_without_build(self):
        body = read(SIM)
        self.assertIn('[ -x "$BIN" ] || die', body)
        self.assertIn('T7_TASKBAR_SIM=PASS', body)
        self.assertIn('T7_TASKBAR_SIM=FAIL', body)

    def test_script_rejects_bad_count(self):
        body = read(SIM)
        self.assertIn("*[!0-9]*", body)

    def test_script_leaves_evidence(self):
        body = read(SIM)
        self.assertIn("docs/evidence/desktop-mvp/p7-taskbar", body)
        self.assertIn("sim-measure.txt", body)


if __name__ == "__main__":
    unittest.main()
