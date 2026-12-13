"""Copias de laboratorio vs artefacto de release: el runner no debe tocarlas.

`tools/lab/apply-kwinrc-and-shot.sh` modifica una COPIA (`/var/tmp/...`), nunca
`build/out`. Es la regla que este repo ya pagó caro: la imagen de release es un
artefacto versionado y una corrida de diagnóstico no puede cambiarla.

Los casos también fijan las guardas que el script necesita para no dejar una copia
inutilizable: desmontar siempre (incluso al fallar), CRLF fuera del kwinrc (KDE lee
claves INI y un `\r` deja `Enabled=true\r`) y refrescar el sidecar sha después de
tocar la imagen (`lab-boot-c.sh` aborta si no coincide).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "lab" / "apply-kwinrc-and-shot.sh"


class ApplyKwinrcTest(unittest.TestCase):
    def setUp(self):
        self.src = SCRIPT.read_text(encoding="utf-8")

    def test_el_script_existe_y_es_bash(self):
        self.assertTrue(SCRIPT.is_file())
        self.assertTrue(self.src.startswith("#!/usr/bin/env bash"))

    def test_sintaxis_valida(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with SCRIPT.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_nunca_toca_el_artefacto_de_release(self):
        # build/out es el entregable; sólo se permite la copia de laboratorio.
        # Se miran las INVOCACIONES, no los comentarios: el header
        # documenta la regla nombrando la ruta, y eso es informacion util.
        objetos = [
            ln.strip() for ln in self.src.splitlines()
            if "build/out" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(objetos, [], f"el runner apunta al release: {objetos}")
        self.assertIn("orion-os-test.img", self.src)

    def test_desmonta_en_todos_los_caminos(self):
        # Cada `exit` posterior al montaje tiene que ir precedido de umount.
        for m in re.finditer(r"(?m)^\s*exit [0-9]+$", self.src):
            contexto = self.src[: m.start()]
            ultimo_umount = contexto.rfind("umount")
            ultimo_mount = contexto.rfind("mount -o loop")
            if ultimo_mount > ultimo_umount:
                self.fail(f"hay un exit sin umount en la posición {m.start()}")

    def test_normaliza_crlf_del_kwinrc(self):
        self.assertIn("tr -d '\\r'", self.src)

    def test_refresca_el_sidecar_sha(self):
        self.assertIn("sha256sum \"$IMG\"", self.src)
        self.assertIn("$IMG.sha256", self.src)

    def test_avisa_si_hay_qemu_vivo(self):
        # Montar la imagen con un qemu usandola puede corromperla.
        self.assertRegex(self.src, r"(?i)qemu")

    def test_aplica_el_kwinrc_del_repo(self):
        self.assertIn("desktop/compositor/kwin/kwinrc", self.src)


if __name__ == "__main__":
    unittest.main()
