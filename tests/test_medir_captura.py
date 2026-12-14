"""Contrato de tools/ci/medir-captura.py: el medidor no puede aprobar un menu.

Historia real (run 49346244122 en GitHub Actions): la primera captura del live
fue el menu de arranque de syslinux, 640x480 con degradado (248 colores). El
criterio "mas de 12 colores" lo aprobo como ESCRITORIO=OK y el job paso verde
sin escritorio. Ahora la resolucion tambien se exige.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MEDIDOR = REPO / "tools" / "ci" / "medir-captura.py"


def p6(ancho, alto, colores):
    """P6 plano con `colores` bandas verticales distintas."""
    filas = []
    for _ in range(alto):
        fila = bytearray()
        for x in range(ancho):
            r, g, b = colores[x % len(colores)]
            fila += bytes((r, g, b))
        filas.append(bytes(fila))
    return b"P6\n%d %d\n255\n" % (ancho, alto) + b"".join(filas)


def correr(datos):
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "frame.ppm"
        ruta.write_bytes(datos)
        r = subprocess.run([sys.executable, str(MEDIDOR), str(ruta)],
                           capture_output=True, text=True)
    return r.returncode, r.stdout


def paleta(n):
    return [((i * 37) % 256, (i * 91) % 256, (i * 17) % 256) for i in range(n)]


class MedidorTest(unittest.TestCase):
    def test_menu_de_arranque_640x480_no_es_escritorio(self):
        """El caso que paso verde sin escritorio: muchos colores pero 640x480."""
        rc, out = correr(p6(640, 480, paleta(40)))
        self.assertNotEqual(rc, 0, "el menu de arranque no puede aprobar")
        self.assertIn("VEREDICTO=UNIFORME_O_NEGRA", out)
        self.assertIn("MOTIVO=resolucion_baja", out)
        self.assertIn("DIM=640x480", out)

    def test_pantalla_negro_uniforme_a_resolucion_de_escritorio_no_aprueba(self):
        rc, out = correr(p6(1280, 800, [(0, 0, 0)]))
        self.assertNotEqual(rc, 0)
        self.assertIn("VEREDICTO=UNIFORME_O_NEGRA", out)
        self.assertIn("MOTIVO=pocos_colores", out)
        self.assertIn("COLORES=1", out)

    def test_escritorio_dibujado_aprueba(self):
        rc, out = correr(p6(1280, 800, paleta(64)))
        self.assertEqual(rc, 0, out)
        self.assertIn("VEREDICTO=IMAGEN_CON_CONTENIDO", out)
        self.assertNotIn("MOTIVO=", out)
        self.assertIn("DIM=1280x800", out)

    def test_archivo_que_no_es_imagen_no_aprueba(self):
        rc, out = correr(b"no soy una imagen")
        self.assertNotEqual(rc, 0)
        self.assertIn("MOTIVO=formato_desconocido", out)


if __name__ == "__main__":
    unittest.main()
