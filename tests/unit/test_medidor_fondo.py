"""El medidor tiene que distinguir "hay UI" de "está el wallpaper".

Falso positivo real medido el 2026-12-13: el frame del guest tenía barra superior
y dock perfectamente pintados, con el fondo en un degradado plano del tema. El
medidor decía `COMPUESTO=SI` (color=7.2 promedio) porque el color de la barra
salvaba el promedio del frame. Con eso, cualquier frame con dock "pasaba".

Dos correcciones, ambas con número:

1. **Banda central (20%..80%)**: excluye barra y dock, así el promedio mide el
   fondo y no la UI que lo tapa.
2. **Dos veredictos separados**: `UI` (hay algo pintado) y `FONDO` (el wallpaper),
   con `COMPUESTO` exigiendo ambos.

Calibración con los dos frames reales del mismo día:

| Frame | central lum | central color | FONDO |
|---|---|---|---|
| sway con wallpaper espacial | 0.0634 | 15.0 | **SI** |
| guest con degradado plano | 0.0356 | 7.0 | **NO** |
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"
SWAY_FRAME = ROOT / ".jarvis" / "render" / "sway-desktop.png"
GUEST_FRAME = ROOT / "docs" / "evidence" / "cierre" / "shots" / "vt2.png"


def _mod():
    spec = importlib.util.spec_from_file_location("measure_frame", MEASURE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _correr(png: Path) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(MEASURE), str(png)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class BandaCentralTest(unittest.TestCase):
    def test_el_medidor_reporta_la_banda_central(self):
        r = subprocess.run(
            [sys.executable, str(MEASURE), "--check"],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        src = MEASURE.read_text(encoding="utf-8")
        self.assertIn("central", src)
        self.assertIn("CENTRAL ", src, "no imprime la medición central")

    def test_la_banda_excluye_barra_y_dock(self):
        """20%..80% deja fuera la barra (arriba) y el dock (abajo)."""
        src = MEASURE.read_text(encoding="utf-8")
        self.assertIn("alto * 0.20", src)
        self.assertIn("alto * 0.80", src)
        self.assertIn("ancho * 0.20", src)
        self.assertIn("ancho * 0.80", src)

    def test_ui_y_fondo_son_veredictos_separados(self):
        src = MEASURE.read_text(encoding="utf-8")
        self.assertIn('print(f"UI=', src)
        self.assertIn('print(f"FONDO=', src)
        # COMPUESTO exige los dos, no uno.
        self.assertRegex(src, r"compuesto\s*=\s*ui\s+and\s+fondo")


class DiscriminacionConFramesRealesTest(unittest.TestCase):
    """Los dos frames del 2026-12-13 son el ground truth de los umbrales."""

    def test_el_escritorio_de_sway_tiene_fondo(self):
        if not SWAY_FRAME.is_file():
            self.skipTest(f"sin frame de sway ({SWAY_FRAME.relative_to(ROOT)})")
        rc, salida = _correr(SWAY_FRAME)
        self.assertIn("FONDO=SI", salida, salida)
        self.assertIn("COMPUESTO=SI", salida, salida)
        self.assertEqual(rc, 0, salida)

    def test_el_guest_sin_wallpaper_no_cuenta_como_compuesto(self):
        """Barra + dock con degradado plano NO es un escritorio terminado."""
        if not GUEST_FRAME.is_file():
            self.skipTest(f"sin frame del guest ({GUEST_FRAME.relative_to(ROOT)})")
        rc, salida = _correr(GUEST_FRAME)
        self.assertIn("UI=SI", salida, "la barra y el dock sí están pintados")
        self.assertIn("FONDO=NO", salida, salida)
        self.assertIn("COMPUESTO=NO", salida, salida)
        self.assertEqual(rc, 1, "el veredicto debe ser negativo sin wallpaper")

    def test_los_umbrales_quedan_escritos_junto_al_codigo(self):
        # Sin la tabla de calibración, alguien baja el umbral y el falso positivo
        # vuelve. Los números tienen que estar en el archivo.
        src = MEASURE.read_text(encoding="utf-8")
        for valor in ("11.0", "0.05", "color=7.0"):
            self.assertIn(valor, src, f"falta la calibración {valor} en el código")


class SinDependenciasTest(unittest.TestCase):
    def test_no_usa_pillow(self):
        src = MEASURE.read_text(encoding="utf-8")
        self.assertNotIn("from PIL", src)
        self.assertIn("png-to-p6", src)


class EscritorioPublicadoTest(unittest.TestCase):
    """Gate de FASE 0: la evidencia publicada tiene que estar compuesta.

    El frame del 2026-12-13 17:42Z es el primero con el wallpaper visible:
    `lum=0.0602`, banda central `color=15.0`. Antes de la corrección del
    repintado, el mismo guest daba `FONDO=NO` (degradado plano).
    """

    EV = ROOT / "docs" / "evidence" / "desktop-mvp" / "escritorio" / "in-guest" / "escritorio.png"

    def test_el_escritorio_publicado_esta_compuesto(self):
        if not self.EV.is_file():
            self.skipTest(f"sin evidencia publicada ({self.EV.relative_to(ROOT)})")
        rc, salida = _correr(self.EV)
        self.assertIn("UI=SI", salida, salida)
        self.assertIn("FONDO=SI", salida, salida)
        self.assertIn("COMPUESTO=SI", salida, salida)
        self.assertEqual(rc, 0, salida)

    def test_el_escritorio_publicado_pesa_como_un_escritorio(self):
        # Un frame vacío de 1280x800 pesa 3-20 KB; con wallpaper, >150 KB.
        if not self.EV.is_file():
            self.skipTest("sin evidencia publicada")
        self.assertGreater(self.EV.stat().st_size, 150_000)


if __name__ == "__main__":
    unittest.main()
