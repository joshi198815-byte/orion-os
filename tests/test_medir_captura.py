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
        self.assertIn("COBERTURA=", out)

    def test_el_splash_no_es_escritorio(self):
        """Logo centrado sobre negro: 220 colores pero 0.7% de pixeles claros.

        Es lo que paso en el run 49396205294: ESCRITORIO=OK con el splash de
        Plasma (medido COBERTURA=0.71%). Los wallpapers de ORION tienen 74-91%.
        """
        ancho, alto = 1280, 800
        negro = bytes((0, 0, 0)) * ancho
        filas = [negro] * alto
        # logo de 200x120 en el centro, con degradado (muchos colores)
        for y in range(340, 460):
            fila = bytearray(negro)
            for x in range(540, 740):
                c = ((x - 540) % 200, (y - 340) % 120, 128)
                fila[x * 3:x * 3 + 3] = bytes(c)
            filas[y] = bytes(fila)
        datos = b"P6\n%d %d\n255\n" % (ancho, alto) + b"".join(filas)
        rc, out = correr(datos)
        self.assertNotEqual(rc, 0, "el splash no puede aprobar como escritorio: " + out)
        self.assertIn("VEREDICTO=UNIFORME_O_NEGRA", out)
        self.assertIn("MOTIVO=sin_cobertura", out)

    def test_ambiente_permite_mover_el_umbral_de_cobertura(self):
        datos = p6(1280, 800, paleta(64))
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "frame.ppm"
            ruta.write_bytes(datos)
            r = subprocess.run([sys.executable, str(MEDIDOR), str(ruta)],
                               capture_output=True, text=True,
                               env={"ORION_COBERTURA_MIN": "99", "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("COBERTURA=", r.stdout)

    def test_archivo_que_no_es_imagen_no_aprueba(self):
        rc, out = correr(b"no soy una imagen")
        self.assertNotEqual(rc, 0)
        self.assertIn("MOTIVO=formato_desconocido", out)


def cargar_medidor():
    import importlib.util
    spec = importlib.util.spec_from_file_location("orion_medir_mod", str(MEDIDOR))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def con_rectangulo(ancho, alto, caja, color=(0, 0, 0)):
    datos = bytearray(p6(ancho, alto, paleta(64)))
    cabecera = b"P6\n%d %d\n255\n" % (ancho, alto)
    x0, y0, x1, y1 = caja
    for y in range(y0, y1):
        for x in range(x0, x1):
            i = len(cabecera) + (y * ancho + x) * 3
            datos[i:i + 3] = bytes(color)
    return bytes(datos)


class DiferenciaCapturasTest(unittest.TestCase):
    """El click en Configuracion solo cuenta si la pantalla cambio de verdad."""

    def setUp(self):
        self.mod = cargar_medidor()

    def test_identicas_dan_cero(self):
        a = p6(320, 200, paleta(64))
        self.assertEqual(self.mod.diferencia_fraccion(a, a), 0.0)

    def test_un_popup_cambia_una_fraccion_apreciable(self):
        base = p6(320, 200, paleta(64))
        # panel de ~20% de la pantalla arriba a la derecha
        popup = con_rectangulo(320, 200, (160, 10, 300, 90))
        frac = self.mod.diferencia_fraccion(base, popup)
        self.assertIsNotNone(frac)
        self.assertGreater(frac, 0.04)
        self.assertGreaterEqual(frac, 0.05, "el umbral del verificador lo detecta")

    def test_un_tooltip_de_135px_no_alcanza_el_umbral_del_panel(self):
        """Un tooltip (bbox medido 379x135 = ~2.2% de la pantalla, 1% real de
        pixeles cambiados) no puede pasar por el panel abierto."""
        base = p6(1280, 800, paleta(64))
        tooltip = con_rectangulo(1280, 800, (896, 60, 1275, 147))
        frac = self.mod.diferencia_fraccion(base, tooltip)
        self.assertLess(frac, 0.05)

    def test_tamanos_distintos_no_son_comparables(self):
        a = p6(320, 200, paleta(64))
        b = p6(320, 240, paleta(64))
        self.assertIsNone(self.mod.diferencia_fraccion(a, b))

    def test_basura_no_es_comparable(self):
        a = p6(320, 200, paleta(64))
        self.assertIsNone(self.mod.diferencia_fraccion(a, b"no es imagen"))


if __name__ == "__main__":
    unittest.main()
