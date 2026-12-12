#!/usr/bin/env python3
"""Contrato del refresco del sidecar sha256 de la copia de laboratorio.

Raíz del fallo que estos casos fijan (2026-12-11 03:48Z, pendientes p9 y p10
bloqueados): `lab-refresh-image-sha.sh` exigía `/usr/local/bin/orion-p6-dock.sh`
como única prueba de identidad de la imagen. Al restagear otra evidencia
(p8/t2/t4/t6) esa capa desaparece, el script salía 2, `desktop-prove.sh`
descartaba el error con `>/dev/null 2>&1 || true`, el sidecar quedaba viejo y
`lab-boot-c.sh` abortaba con "la copia no coincide con el sha esperado".

Lo que se verifica acá es el contrato del script, no su salida en una corrida
QEMU: identidad por conjunto de marcas, rechazo de imagen ajena y visibilidad
del fallo en el runner.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFRESH = ROOT / "tools" / "lab" / "lab-refresh-image-sha.sh"
PROVE = ROOT / "tools" / "lab" / "desktop-prove.sh"


class RefreshScriptContract(unittest.TestCase):
    def setUp(self):
        self.src = REFRESH.read_text(encoding="utf-8")

    def test_script_existe_y_es_bash(self):
        self.assertTrue(REFRESH.is_file())
        self.assertTrue(self.src.startswith("#!/usr/bin/env bash"))

    def test_sintaxis_valida(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible en este host")
        # bash -n lee de stdin: pasar la ruta absoluta de Windows rompe en bash
        # ("No such file or directory") y el contrato es sobre el script, no sobre
        # la traducción de rutas del host.
        with REFRESH.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_identidad_no_depende_de_un_solo_artefacto(self):
        # El gate viejo era exactamente: si no está el probe p6, no refrescar.
        self.assertNotIn(
            'if [ "$PROBE" != si ]',
            self.src,
            "el gate volvió a atarse al artefacto de la tarea p6",
        )

    def test_marcas_incluyen_varias_capas(self):
        marcas = re.search(r"^MARKERS=\"(.*?)\"\s*$", self.src, re.S | re.M)
        self.assertIsNotNone(marcas, "no se declara la lista MARKERS")
        lista = marcas.group(1)
        for marca in (
            "/usr/bin/orion-shell",
            "/usr/local/bin/orion-p8-selector.sh",
            "/usr/local/bin/orion-t2-journal.sh",
        ):
            self.assertIn(marca, lista, f"falta la marca {marca}")

    def test_rechaza_imagen_ajena_por_conteo_de_marcas(self):
        # El motivo del rechazo tiene que ser "no hay ninguna marca", no "no está p6".
        self.assertRegex(
            self.src,
            r'if \[ "\$MARK_HITS" -eq 0 \]; then',
            "el rechazo no se decide por el conteo de marcas",
        )
        self.assertIn("no se refresca el sidecar", self.src)

    def test_no_escribe_sidecar_antes_de_validar(self):
        # El sidecar se escribe después del chequeo de identidad y del desmontaje.
        pos_check = self.src.index('if [ "$MARK_HITS" -eq 0 ]')
        pos_write = self.src.index('> "$IMG.sha256"')
        self.assertLess(pos_check, pos_write)

    def test_reporta_las_marcas_encontradas(self):
        # Sin esta línea, un rechazo no dice qué encontró la sonda.
        self.assertIn("marcas_orion=", self.src)


class DesktopProveVisibility(unittest.TestCase):
    def setUp(self):
        self.src = PROVE.read_text(encoding="utf-8")

    def test_no_descarta_el_error_del_refresco(self):
        self.assertNotIn(
            "lab-refresh-image-sha.sh >/dev/null 2>&1 || true",
            self.src,
            "el runner volvió a tragarse el fallo del refresco",
        )

    def test_reporta_sidecar_refresh(self):
        self.assertIn("SIDECAR_REFRESH=OK", self.src)
        self.assertIn("SIDECAR_REFRESH=FAIL", self.src)

    def test_refresco_ocurre_antes_del_arranque(self):
        pos_refresh = self.src.index("lab-refresh-image-sha.sh")
        pos_boot = self.src.index("tools/testing/lab-boot-c.sh ||")
        self.assertLess(pos_refresh, pos_boot)

    def test_sintaxis_valida(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible en este host")
        with PROVE.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
