"""El wallpaper CARGA y PINTA: la segunda mitad, medida sobre píxeles.

Fallo real medido el 2026-12-13: el escritorio in-guest salía negro mientras el
log del shell decía `wallpaper source=... status=1 size=1920x1080` (status 1 =
Ready). "Carga" y "se ve" son afirmaciones distintas, y todos los contratos por
texto verificaban sólo la primera.

`tests/qml/tst_desktop_wallpaper.qml` (qmltestrunner bajo Xvfb, dentro de WSL)
renderiza el wallpaper real y guarda el resultado en
`.jarvis/render/wallpaper-render.png`. Este test lo mide desde el host con
`tools/graphical/visual-diff.py`, que ya calcula luminancia y colorfulness.

Si este test pasa y el escritorio sigue negro, queda probado que el problema no
está en QML ni en el archivo sino en la composición (alguien pinta encima de la
capa Background). Esa distinción costó varias corridas de 13 minutos.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QML_DIR = ROOT / "tests" / "qml"
QML_TEST = QML_DIR / "tst_desktop_wallpaper.qml"
RENDER = ROOT / ".jarvis" / "render" / "wallpaper-render.png"
WALLPAPER = (
    ROOT / "desktop" / "ORION_OS_Brand_Kit" / "03_Sistema"
    / "ORION_OS_Wallpaper_1920x1080.jpg"
)


def _vd():
    spec = importlib.util.spec_from_file_location(
        "visual_diff", ROOT / "tools" / "graphical" / "visual-diff.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _correr_qml_en_wsl() -> tuple[int, str] | None:
    """Corre el test QML dentro de WSL (Qt6 + Xvfb viven ahí, no en Windows)."""
    if shutil.which("wsl") is None:
        return None
    cmd = [
        "wsl", "-e", "bash", "-lc",
        "cd /mnt/c/'ORION OS' && xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class ContratoDelTestQml(unittest.TestCase):
    """El test QML no puede volver a verificar sólo 'status == Ready'."""

    def setUp(self):
        self.src = QML_TEST.read_text(encoding="utf-8")

    def test_guarda_el_render_para_medirlo(self):
        self.assertIn("grabToImage", self.src)
        self.assertIn("saveToFile", self.src)

    def test_el_render_va_al_repo_no_a_slash_tmp(self):
        # En /tmp de WSL el host no lo ve (y el host es quien tiene Pillow).
        self.assertIn(".jarvis/render", self.src)
        self.assertNotIn("/tmp/orion-wallpaper-render", self.src)

    def test_no_manipula_buffers_binarios_en_qml(self):
        # `img.data.slice(...)` no existe en QQuickItemGrabResult y tiraba
        # "Cannot call method 'slice' of undefined" (medido 2026-12-13).
        self.assertNotIn(".data.slice", self.src)

    def test_exige_que_una_ausente_de_error(self):
        self.assertIn("Image.Error", self.src)

    def test_prueba_el_original_del_brand_kit(self):
        # En el repo el 1920x1080 vive en el Brand Kit; assets.map lo instala
        # junto a las variantes dentro de la imagen.
        self.assertIn("ORION_OS_Brand_Kit", self.src)


class RenderDelFondoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not WALLPAPER.is_file():
            raise unittest.SkipTest(f"falta el wallpaper {WALLPAPER}")
        RENDER.parent.mkdir(parents=True, exist_ok=True)
        RENDER.unlink(missing_ok=True)
        cls.antes = time.time()
        cls.corrida = _correr_qml_en_wsl()
        if cls.corrida is None:
            raise unittest.SkipTest("WSL/qmltestrunner no disponible")

    def test_el_runner_de_qml_no_reporta_fallos(self):
        """Se juzga por el resumen de qmltestrunner, no por el exit de wsl.exe.

        `wsl.exe` devuelve el codigo del shell contenedor y no el del runner, asi
        que exigir rc==0 fallaba con 11 casos en verde (medido 2026-12-13).
        """
        _rc, salida = self.corrida
        self.assertIn("0 failed", salida, salida[-1200:])
        self.assertNotIn("FAIL!", salida, salida[-1200:])

    def test_el_render_se_genero_en_el_repo(self):
        self.assertTrue(
            RENDER.is_file(),
            f"no hay render en {RENDER.relative_to(ROOT)} (¿corrió el QML?)",
        )
        self.assertGreater(RENDER.stat().st_size, 5000, "render demasiado chico")
        # Fresco: lo tiene que haber escrito esta corrida.
        self.assertGreaterEqual(RENDER.stat().st_mtime, self.antes - 2,
                                "el render es de una corrida anterior")

    def test_el_render_tiene_color_y_no_es_negro(self):
        if not RENDER.is_file():
            self.skipTest("sin render")
        m = _vd().metrics(RENDER)
        # Un lienzo negro da luminancia ~0 y colorfulness ~0; el wallpaper del
        # kit es un degradado con color.
        self.assertGreater(m["luminancia"], 0.02,
                           f"render casi negro: lum={m['luminancia']}")
        self.assertGreater(m["colorfulness"], 5.0,
                           f"render sin color: colorfulness={m['colorfulness']}")


if __name__ == "__main__":
    unittest.main()
