"""T2.2: el instrumento de geometria de widgets se valida antes de creerle.

`tools/graphical/widget-diff.py` mide radio de esquina, ancho de borde y sombra
sobre pixeles. Este test lo contrasta contra cajas dibujadas con parametros
conocidos, sin capturas del shell y sin mocks:

* radio 0 (rectangulo) mide 0; radios 6/10/14/20 son monotonos entre si;
* el sesgo del antialias esta acotado (la medicion subestima como mucho 4 px) y
  queda documentado en el propio modulo — no se presenta como valor exacto;
* fondo liso sin caja mide 0 (no inventa un radio);
* un borde de 2 px mide 2 y un relleno pegado al fondo mide 0;
* la sombra distingue pintada de no pintada;
* `describe()` rechaza un recorte fuera de la imagen en vez de devolver ceros.
"""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "graphical" / "widget-diff.py"

try:
    from PIL import Image, ImageDraw

    HAY_PIL = True
except ImportError:  # pragma: no cover - depende del host
    HAY_PIL = False


def cargar():
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        return importlib.import_module("widget-diff")
    finally:
        sys.path.pop(0)


@unittest.skipUnless(HAY_PIL, "Pillow no esta instalado en este host")
class WidgetDiffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = cargar()

    def _caja(self, radio: int, borde: int = 0, relleno=(237, 243, 255)):
        img = Image.new("RGB", (200, 160), (5, 10, 24))
        draw = ImageDraw.Draw(img)
        if borde:
            draw.rounded_rectangle(
                [40, 40, 160, 130], radius=radio, fill=(57, 169, 255), width=borde
            )
            if radio == 0:
                draw.rectangle([40 + borde, 40 + borde, 160 - borde, 130 - borde], fill=relleno)
            else:
                draw.rounded_rectangle(
                    [40 + borde, 40 + borde, 160 - borde, 130 - borde],
                    radius=max(1, radio - borde),
                    fill=relleno,
                )
        elif radio == 0:
            draw.rectangle([40, 40, 160, 130], fill=relleno)
        else:
            draw.rounded_rectangle([40, 40, 160, 130], radius=radio, fill=relleno)
        return img

    def test_el_self_test_del_modulo_pasa(self) -> None:
        self.assertEqual(self.mod.self_test(), 0)

    def test_rectangulo_mide_radio_cero(self) -> None:
        self.assertEqual(self.mod.corner_radius(self._caja(0)), 0)

    def test_fondo_liso_no_inventa_radio(self) -> None:
        plano = Image.new("RGB", (80, 60), (5, 10, 24))
        self.assertEqual(self.mod.corner_radius(plano), 0)
        self.assertEqual(self.mod.border_width(plano, 30), 0)
        self.assertEqual(self.mod.shadow_intensity(plano), 0.0)

    def test_el_radio_medido_crece_con_el_radio_real(self) -> None:
        medidos = [self.mod.corner_radius(self._caja(r)) for r in (0, 6, 10, 14, 20)]
        self.assertEqual(medidos, sorted(medidos), f"no monotono: {medidos}")
        self.assertGreater(medidos[-1], medidos[1])

    def test_el_sesgo_del_antialias_esta_acotado(self) -> None:
        for radio in (6, 10, 14, 20):
            medido = self.mod.corner_radius(self._caja(radio))
            with self.subTest(radio=radio):
                self.assertLessEqual(medido, radio, "la medicion no puede exceder el real")
                self.assertGreaterEqual(
                    medido, radio - 4, f"sesgo mayor al documentado: {radio} -> {medido}"
                )

    def test_ancho_de_borde(self) -> None:
        self.assertEqual(self.mod.border_width(self._caja(10, borde=0), 85), 0)
        self.assertEqual(self.mod.border_width(self._caja(10, borde=2), 85), 2)

    def test_la_sombra_distingue_pintada_de_ausente(self) -> None:
        base = self._caja(12, relleno=(20, 30, 60))
        self.assertLess(self.mod.shadow_intensity(base), 2.0)

        con_sombra = base.copy()
        draw = ImageDraw.Draw(con_sombra)
        for i in range(10):
            draw.rectangle([161 + i, 42, 161 + i, 128], fill=(8, 14, 30))
        self.assertGreater(self.mod.shadow_intensity(con_sombra), 2.0)

    def test_describe_rechaza_un_recorte_fuera_de_la_imagen(self) -> None:
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        Image.new("RGB", (40, 30), (0, 0, 0)).save(tmp.name)
        with self.assertRaises(SystemExit):
            self.mod.describe(tmp.name, (10, 10, 100, 100))

    def test_describe_devuelve_las_tres_medidas(self) -> None:
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        self._caja(14).save(tmp.name)
        datos = self.mod.describe(tmp.name, (20, 20, 160, 130))
        for clave in ("radio_esquina", "ancho_borde", "sombra"):
            self.assertIn(clave, datos)
        self.assertGreater(datos["radio_esquina"], 0)
        self.assertEqual(datos["recorte"], [20, 20, 160, 130])


if __name__ == "__main__":
    unittest.main()
