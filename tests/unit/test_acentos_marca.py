"""Los acentos de marca se miden a resolución completa, no sobre la reducida.

Fallo real del instrumento (2026-12-13): `visual-diff.py --accents` informaba los
tres acentos como ausentes (`electricBlue` distancia 96.6, **0 píxeles**) mientras
el gradiente de marca estaba pintado en la barra. La causa: `accent_presence()`
medía sobre `normalized()`, que reduce a 320x180. Una línea de acento de 3 px sobre
1280x800 queda en 0.75 px al reescalar y se mezcla con el fondo oscuro: el color
desaparece del histograma.

Para la pregunta "¿existe este color en pantalla?" hay que mirar los píxeles
reales. Con la corrección:

| Token | distancia | píxeles | fracción |
|---|---|---|---|
| electricBlue | 0.0 | 493 | 0.00048 |
| orionViolet | 0.0 | 927 | 0.00090 |
| iceCyan | 0.0 | 445 | 0.00044 |

Y el criterio de T2.1 (antes inalcanzable) pasa a `RESULTADO=OK`.

Además: el criterio de "8 colores dominantes" no sirve para acentos, porque ordena
por ÁREA. Un acento puntual nunca entra ahí. Son dos preguntas distintas y el
instrumento ahora responde las dos por separado.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VV = ROOT / "tools" / "graphical" / "visual-diff.py"
FRAME = ROOT / ".jarvis" / "render" / "sway-desktop.png"


def _mod():
    spec = importlib.util.spec_from_file_location("visual_diff", VV)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MedicionAResolucionCompletaTest(unittest.TestCase):
    def test_la_funcion_no_usa_normalized(self):
        """Si vuelve a `normalized()`, los acentos finos desaparecen otra vez.

        Se juzga el CÓDIGO, no los comentarios: el cuerpo documenta justamente que
        no se usa `normalized()` y por qué (una línea de 3 px desaparece al
        reescalar a 320x180).
        """
        src = VV.read_text(encoding="utf-8")
        cuerpo = src[src.index("def accent_presence"): src.index("def accent_report")]
        codigo = "\n".join(
            ln for ln in cuerpo.splitlines() if not ln.strip().startswith("#")
        )
        self.assertNotIn("normalized(", codigo,
                         "accent_presence volvió a medir sobre la imagen reducida")
        self.assertIn("Image.open(path)", codigo)

    def test_el_criterio_queda_documentado(self):
        src = VV.read_text(encoding="utf-8")
        self.assertIn("A RESOLUCION COMPLETA", src)
        self.assertRegex(src, r"(?i)0\.75\s*px")

    def test_hay_dos_preguntas_separadas(self):
        src = VV.read_text(encoding="utf-8")
        # Área dominante (top_colors) vs presencia (accent_presence).
        self.assertIn("def top_colors", src)
        self.assertIn("def accent_presence", src)
        self.assertIn("ordena por frecuencia", src)


class AcentosEnElFrameRealTest(unittest.TestCase):
    def test_los_tres_acentos_estan_presentes(self):
        if not FRAME.is_file():
            self.skipTest(f"sin frame de sway ({FRAME.relative_to(ROOT)})")
        datos, fallas = _mod().accent_report(FRAME)
        self.assertEqual(fallas, [], "\n".join(fallas))
        for nombre, d in datos.items():
            with self.subTest(acento=nombre):
                self.assertTrue(d["presente"], f"{nombre} ausente")
                self.assertGreater(d["pixeles"], 50, f"{nombre} con {d['pixeles']} px")
                self.assertLessEqual(d["distancia_min"], 26.0)

    def test_el_criterio_no_es_vacuo(self):
        """Un frame sin acentos tiene que fallar: el test de arriba no puede pasar solo."""
        mod = _mod()
        if not FRAME.is_file():
            self.skipTest("sin frame")
        # Con una tolerancia imposible, los tres deben dar ausentes.
        original = mod.ACCENT_TOL
        try:
            mod.ACCENT_TOL = 0.0
            datos, fallas = mod.accent_report(FRAME)
        finally:
            mod.ACCENT_TOL = original
        self.assertEqual(len(fallas), 3, fallas)


if __name__ == "__main__":
    unittest.main()
