"""El escritorio tenía `Image` sin `source` y el fondo salía NEGRO.

Fallo real medido el 2026-12-13 leyendo `shell-stderr.log` del guest:

    qrc:/qt/qml/Orion/Shell/LockScreen.qml:21: ReferenceError: AssetPaths is not defined
    qrc:/qt/qml/Orion/Shell/SettingsPanel.qml:723: ReferenceError: AssetPaths is not defined

`AssetPaths` se registraba sólo como singleton de `Orion.Assets` en
`main.cpp:462-463`, y los QML del shell lo usan **sin importar ese módulo**. Qt
no resolvía el nombre, `AssetPaths.wallpaperFor(...)` fallaba y el `Image` del
fondo quedaba sin `source`: escritorio negro con Dock y barra visibles.

Estos casos atan las dos mitades del contrato, sin QML runtime:

* `main.cpp` publica `AssetPaths` como context property (resuelve sin import);
* cada QML que usa `AssetPaths` lo hace sabiendo que existe: o importa
  `Orion.Assets`, o el nombre llega por context property (que es el caso).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "desktop" / "shell" / "orion-shell"
MAIN_CPP = SHELL / "src" / "main.cpp"


class AssetPathsInjectionTest(unittest.TestCase):
    def setUp(self):
        self.src = MAIN_CPP.read_text(encoding="utf-8")

    def test_publicado_como_context_property(self):
        self.assertRegex(
            self.src,
            r'setContextProperty\(QStringLiteral\("AssetPaths"\)',
            "sin context property, los QML sin import dan ReferenceError",
        )

    def test_sigue_registrado_como_singleton(self):
        # El singleton se conserva para quien importe Orion.Assets.
        self.assertIn(
            'qmlRegisterSingletonInstance("Orion.Assets", 1, 0, "AssetPaths"',
            self.src,
        )

    def test_el_objeto_vive_lo_suficiente(self):
        # Un puntero a una variable de stack moriria al salir del bloque y el
        # context property quedaria colgando.
        m = re.search(r"AssetPaths (\w+);", self.src)
        self.assertIsNotNone(m, "no se encuentra la instancia de AssetPaths")
        nombre = m.group(1)
        self.assertIn(f"&{nombre})", self.src)


class QmlQueUsaAssetPathsTest(unittest.TestCase):
    def test_todos_los_qml_que_lo_usan_estan_cubiertos(self):
        usos = []
        for qml in sorted(SHELL.glob("*.qml")):
            texto = qml.read_text(encoding="utf-8")
            if "AssetPaths." not in texto:
                continue
            usos.append(qml.name)
            importa = "import Orion.Assets" in texto
            # Con context property no hace falta el import; sin ella, sí.
            self.assertTrue(
                importa or 'setContextProperty(QStringLiteral("AssetPaths")'
                in MAIN_CPP.read_text(encoding="utf-8"),
                f"{qml.name} usa AssetPaths sin import y sin context property",
            )
        self.assertTrue(usos, "ningun QML usa AssetPaths: el fondo no se pintaria")
        self.assertIn("Main.qml", usos)
        self.assertIn("LockScreen.qml", usos)


if __name__ == "__main__":
    unittest.main()
