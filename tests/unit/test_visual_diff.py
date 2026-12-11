"""T2.1: el diff visual se mide con numeros, no con impresiones.

`tools/graphical/visual-diff.py` reduce cada imagen a metricas estables
(colorfulness, saturacion, luminancia, bordes, paleta dominante) sobre una caja
comun de 320x180, y compara los tokens de `Theme.qml` contra la paleta de la
captura. Este test fija el contrato de ese instrumento:

* imagenes sinteticas con resultado conocido (uniforme -> sin color ni bordes;
  mitad negro/mitad blanco -> bordes altos) para probar que las metricas miden
  lo que dicen medir y no devuelven siempre el mismo numero;
* `normalized()` siempre devuelve la misma caja, sin importar el aspecto de la
  entrada (no se estira);
* la distancia de paleta es 0 contra un color exacto y crece con el error;
* la corrida real sobre las 4 referencias produce JSON parseable con las cuatro
  claves y los tokens del tema resueltos.

Las referencias PNG estan fuera de git (moodboard regenerable): si no estan, los
tests que las necesitan se saltean con motivo, no pasan en falso.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "graphical" / "visual-diff.py"
REFERENCE_DIR = REPO / "real arquitectura"

try:
    from PIL import Image  # noqa: F401

    HAY_PIL = True
except ImportError:  # pragma: no cover - depende del host
    HAY_PIL = False


def cargar_modulo():
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        return importlib.import_module("visual-diff")
    finally:
        sys.path.pop(0)


@unittest.skipUnless(HAY_PIL, "Pillow no esta instalado en este host")
class VisualDiffMetricsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = cargar_modulo()

    def _png(self, color, size=(120, 68)) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        Image.new("RGB", size, color).save(tmp.name)
        return Path(tmp.name)

    def test_normalized_siempre_devuelve_la_misma_caja(self) -> None:
        for size in ((1920, 1080), (1600, 1200), (1024, 1024), (900, 1600)):
            path = self._png((10, 20, 30), size)
            with self.subTest(size=size):
                self.assertEqual(self.mod.normalized(path).size, self.mod.BOX)

    def test_imagen_uniforme_no_tiene_bordes_ni_color(self) -> None:
        path = self._png((5, 10, 24))  # midnight exacto
        data = self.mod.metrics(path)
        self.assertEqual(data["bordes"], 0.0)
        self.assertLess(data["colorfulness"], 10.0)
        self.assertLess(data["luminancia_std"], 0.001)
        self.assertEqual(data["colores"][0]["hex"], "#080818")
        self.assertAlmostEqual(data["colores"][0]["peso"], 1.0, places=3)

    def test_mitad_y_mitad_tiene_bordes_altos(self) -> None:
        img = Image.new("RGB", (120, 68), (0, 0, 0))
        for x in range(60, 120):
            for y in range(68):
                img.putpixel((x, y), (255, 255, 255))
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        img.save(tmp.name)
        data = self.mod.metrics(Path(tmp.name))
        self.assertGreater(data["bordes"], 0.0)
        self.assertGreater(data["luminancia"], 0.1)
        # Los dos dominantes son los extremos; el resize deja algunos pixeles
        # de transicion cuantizados, que no pueden superar a los planos.
        dominantes = [c["hex"] for c in data["colores"][:2]]
        self.assertEqual(set(dominantes), {"#080808", "#F8F8F8"})

    def test_colorfulness_distingue_gris_de_color(self) -> None:
        gris = self.mod.metrics(self._png((128, 128, 128)))
        color = self.mod.metrics(self._png((255, 40, 120)))
        self.assertLess(gris["colorfulness"], color["colorfulness"])
        self.assertAlmostEqual(gris["saturacion"], 0.0, places=3)
        self.assertGreater(color["saturacion"], 0.5)

    def test_distancia_de_paleta_es_cero_contra_el_color_exacto(self) -> None:
        paleta = [{"hex": "#39A9FF", "peso": 1.0}]
        distancia = self.mod.palette_distance({"electricBlue": "#39A9FF"}, paleta)
        self.assertEqual(distancia["electricBlue"], 0.0)
        lejos = self.mod.palette_distance({"electricBlue": "#000000"}, paleta)
        self.assertGreater(lejos["electricBlue"], 100.0)

    def test_los_tokens_del_tema_se_leen_del_qml(self) -> None:
        tokens = self.mod.theme_tokens()
        self.assertEqual(tokens.get("midnight"), "#050A18")
        self.assertEqual(tokens.get("electricBlue"), "#39A9FF")
        self.assertIn("text", tokens)

    def test_desvio_se_dispara_con_una_captura_en_negro(self) -> None:
        ref = {
            "colorfulness": 70.0,
            "bordes": 0.17,
            "luminancia": 0.12,
        }
        negro = {"colorfulness": 5.0, "bordes": 0.0, "luminancia": 0.03}
        motivos = self.mod.desvios(ref, negro)
        self.assertEqual(len(motivos), 2)
        self.assertTrue(any("color" in m for m in motivos))
        self.assertTrue(any("densidad" in m for m in motivos))


@unittest.skipUnless(HAY_PIL, "Pillow no esta instalado en este host")
class VisualDiffRunTest(unittest.TestCase):
    def test_json_real_con_las_cuatro_referencias(self) -> None:
        faltantes = [
            nombre
            for nombre in (
                "Escritorio futurista ORION OS espacial.png",
                "Escritorio futurista sobre un planeta al amanecer.png",
                "Identidad cósmica de ORION OS.png",
                "Interfaz futurista de ORION OS en el espacio.png",
            )
            if not (REFERENCE_DIR / nombre).is_file()
        ]
        if faltantes:
            self.skipTest(f"referencias fuera de git ausentes: {faltantes}")
        resultado = subprocess.run(
            [sys.executable, str(SCRIPT), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        data = json.loads(resultado.stdout)
        self.assertEqual(set(data["referencias"]), {"espacial", "amanecer", "identidad", "interfaz"})
        for nombre, ref in data["referencias"].items():
            with self.subTest(referencia=nombre):
                self.assertGreater(ref["colorfulness"], 0.0)
                self.assertGreater(ref["bordes"], 0.0)
                self.assertEqual(len(ref["colores"]), 8)
                self.assertIn("midnight", ref["paleta_tema"])

    def test_una_captura_en_negro_produce_desvios_reales(self) -> None:
        # Comportamiento observable, no lectura de codigo: se le pasa una captura
        # sintetica en negro y el script debe declarar desvios con numero.
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        Image.new("RGB", (640, 360), (4, 8, 20)).save(tmp.name)
        resultado = subprocess.run(
            [sys.executable, str(SCRIPT), "--capture", tmp.name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("DESVIOS=", resultado.stdout)
        total = int(resultado.stdout.split("DESVIOS=")[1].split()[0])
        self.assertGreaterEqual(total, 1)
        self.assertIn("densidad: bordes", resultado.stdout)


if __name__ == "__main__":
    unittest.main()
