"""SessionManager: detección de sesión privilegiada por euid real (sin QEMU).

Regresión de un bug real (auditoría §3, S2): `privilegedSession()` leía
`qgetenv("EUID")`/`qgetenv("UID")`, que **no** son variables de entorno en una
sesión gráfica — son variables de shell no exportadas. El resultado era
siempre `false` aunque el shell corriera como root, y el gate de acciones
privilegiadas (reboot/poweroff) quedaba mal evaluado.

El contrato es estático sobre el código fuente: la decisión debe salir del
kernel (`geteuid()` de `<unistd.h>`), nunca del entorno del proceso.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "desktop" / "shell" / "orion-shell"
SESSION_CPP = SHELL / "src" / "sessionmanager.cpp"
SESSION_H = SHELL / "src" / "sessionmanager.h"


class SessionPrivilegeContract(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(SESSION_CPP.is_file(), f"falta {SESSION_CPP}")
        self.body = SESSION_CPP.read_text(encoding="utf-8", errors="replace")

    def test_uses_kernel_euid(self) -> None:
        self.assertIn("#include <unistd.h>", self.body)
        self.assertIn("geteuid()", self.body)

    def test_does_not_read_uid_from_environment(self) -> None:
        # EUID/UID no están exportadas en la sesión: leerlas del entorno es el
        # bug original, no una optimización.
        for forbidden in ('qgetenv("EUID")', 'qgetenv("UID")'):
            self.assertNotIn(forbidden, self.body)

    def test_property_still_exposed_to_qml(self) -> None:
        header = SESSION_H.read_text(encoding="utf-8", errors="replace")
        self.assertIn("privilegedSession", header)
        self.assertRegex(header, r"Q_PROPERTY\(bool privilegedSession\b")


if __name__ == "__main__":
    unittest.main()
