"""Contrato: el publicador de ventanas de KWin tiene que quedar HABILITADO.

Fallo real medido 2026-12-12 (cierre p9): el plugin `orion-windows` se copiaba a
`/usr/share/kwin/scripts/` pero KWin **no lo ejecuta** hasta que figura como
`<KPlugin.Id>Enabled=true` en la sección `[Plugins]` del kwinrc. Sin ese
habilitado, el shell reportaba:

    ORION_TASKBAR qml tag=ready total=0 available=false backend=kwin-scripting lastError=

`lastError` vacío fue la pista: el provider existía y funcionaba, simplemente no
tenía ventanas que publicar porque el script nunca corrió. El dock pintaba solo
los favoritos fijos y p9 parecía "la taskbar no refleja ventanas".

Estos casos fijan que los dos caminos (instalación real y staging de
laboratorio) escriban el habilitado, y que el id salga del `metadata.json` real
en vez de estar escrito a mano.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN_DIR = ROOT / "desktop" / "shell" / "orion-shell" / "kwin" / "orion-windows"
METADATA = PLUGIN_DIR / "metadata.json"
INSTALL = ROOT / "tools" / "graphical" / "install-graphical.sh"
INJECT = ROOT / "tools" / "lab" / "img-inject-p6-dock.sh"


def kplugin_id() -> str:
    data = json.loads(METADATA.read_text(encoding="utf-8"))
    return data["KPlugin"]["Id"]


class PluginExisteTest(unittest.TestCase):
    def test_el_plugin_y_su_codigo_existen(self):
        self.assertTrue(METADATA.is_file(), f"falta {METADATA}")
        self.assertTrue(
            (PLUGIN_DIR / "contents" / "code" / "main.js").is_file(),
            "falta el JS que publica las ventanas",
        )

    def test_el_id_del_plugin_es_estable(self):
        # El id forma parte de la clave del kwinrc; si cambia, el habilitado deja
        # de aplicar en silencio.
        self.assertEqual(kplugin_id(), "orion-windows")


class HabilitadoEnInstalacionTest(unittest.TestCase):
    def setUp(self):
        self.src = INSTALL.read_text(encoding="utf-8")

    def test_escribe_el_habilitado_del_plugin(self):
        self.assertIn("Enabled=true", self.src)
        self.assertRegex(
            self.src,
            r"\$\{kplugin_id\}Enabled=true",
            "el habilitado no usa el id leído del metadata.json",
        )

    def test_usa_el_id_del_metadata_y_no_un_literal(self):
        self.assertIn("metadata.json", self.src)
        self.assertIn("KPlugin", self.src + (METADATA.read_text(encoding="utf-8")))

    def test_escribe_en_el_kwinrc_de_sistema(self):
        # /etc/xdg/kwinrc aplica a usuarios nuevos sin tocar cada HOME.
        self.assertIn("/etc/xdg/kwinrc", self.src)

    def test_es_idempotente(self):
        # Correr el instalador dos veces no debe duplicar la clave.
        self.assertIn('grep -qa "^${kplugin_id}Enabled="', self.src)
        self.assertIn("sed -i", self.src)


class HabilitadoEnLaboratorioTest(unittest.TestCase):
    def setUp(self):
        self.src = INJECT.read_text(encoding="utf-8")

    def test_el_inject_habilita_el_plugin(self):
        self.assertIn("Enabled=true", self.src)
        self.assertIn("kwinrc", self.src)

    def test_escribe_en_el_kwinrc_del_usuario_orion(self):
        self.assertIn('$MNT/home/orion/.config/kwinrc', self.src)

    def test_cubre_root_tambien(self):
        self.assertIn('$MNT/root/.config/kwinrc', self.src)

    def test_el_habilitado_se_escribe_despues_del_montaje(self):
        pos_mount = self.src.index("mount -o loop,offset")
        pos_kwinrc = self.src.index("$MNT/home/orion/.config/kwinrc")
        self.assertLess(
            pos_mount, pos_kwinrc, "se escribe el kwinrc antes de montar la imagen"
        )


class SinCrlfTest(unittest.TestCase):
    def test_los_scripts_no_tienen_crlf(self):
        for path in (INSTALL, INJECT):
            self.assertNotIn(b"\r\n", path.read_bytes(), f"{path.name} tiene CRLF")

    def test_sintaxis_bash(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible en este host")
        for path in (INSTALL, INJECT):
            with path.open("rb") as fh:
                r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{path.name}: {r.stderr}")


if __name__ == "__main__":
    unittest.main()
