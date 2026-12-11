"""Variantes de fondo 5.1 / T2.3: 1920x1080 sin deformar y con instalacion real.

La tarea T2.3 del plan maestro pide "variantes de fondo de 5.1 respetando
resolucion (sin estirar)" con "4 archivos + script que valide aspect ratio".
El script `tools/graphical/make-wallpapers.py` genera las variantes con recorte
centrado (cover) y tiene un modo `--check`. Este test fija el contrato sin
mocks:

* las 4 variantes existen como JPEG reales de 1920x1080 (dimensiones leidas de
  la cabecera SOF del JPEG, sin Pillow);
* la relacion de aspecto es 16:9 exacta (comprobada sobre los pixeles
  declarados, no sobre el nombre del archivo);
* `cover_box()` conserva la relacion de aspecto de la fuente: el recorte nunca
  estira, que es exactamente lo que la tarea prohibe;
* cada variante tiene camino de instalacion en `tools/graphical/assets.map`;
* `make-wallpapers.py --check` sale con 0 cuando las cuatro estan bien.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ASSETS = REPO / "desktop" / "ORION_OS_Desktop_Visual_Final" / "assets"
ASSETS_MAP = REPO / "tools" / "graphical" / "assets.map"
SCRIPT = REPO / "tools" / "graphical" / "make-wallpapers.py"
REFERENCE_DIR = REPO / "real arquitectura"

OBJETIVO = (1920, 1080)
VARIANTES = (
    "ORION_OS_Wallpaper_Espacial.jpg",
    "ORION_OS_Wallpaper_Amanecer.jpg",
    "ORION_OS_Wallpaper_Identidad.jpg",
    "ORION_OS_Wallpaper_Interfaz.jpg",
)

# Marcadores SOF (Start Of Frame) que llevan las dimensiones dentro del JPEG.
_SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3,
    0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB,
    0xCD, 0xCE, 0xCF,
}


def jpeg_size(path: Path) -> tuple[int, int]:
    """Ancho/alto de un JPEG leyendo sus segmentos hasta el primer SOF."""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        raise AssertionError(f"{path.name}: no empieza con SOI (no es JPEG)")
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        length = int.from_bytes(data[pos + 2:pos + 4], "big")
        if marker in _SOF_MARKERS:
            alto = int.from_bytes(data[pos + 5:pos + 7], "big")
            ancho = int.from_bytes(data[pos + 7:pos + 9], "big")
            return ancho, alto
        if length < 2:
            raise AssertionError(f"{path.name}: segmento JPEG invalido")
        pos += 2 + length
    raise AssertionError(f"{path.name}: no tiene marcador SOF")


def assets_map_destinos() -> dict[str, str]:
    destinos: dict[str, str] = {}
    for line in ASSETS_MAP.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        origen, destino = line.split("|", 1)
        destinos[origen.strip()] = destino.strip()
    return destinos


class WallpaperVariantTest(unittest.TestCase):
    def test_existen_las_cuatro_variantes(self) -> None:
        presentes = {p.name for p in ASSETS.glob("ORION_OS_Wallpaper_*.jpg")}
        self.assertEqual(
            set(VARIANTES), presentes, f"variantes inesperadas: {presentes}"
        )

    def test_cada_variante_es_1920x1080_real(self) -> None:
        for nombre in VARIANTES:
            path = ASSETS / nombre
            with self.subTest(variante=nombre):
                self.assertTrue(path.is_file(), f"falta {nombre}")
                self.assertGreater(path.stat().st_size, 10_000, f"{nombre} vacio")
                ancho, alto = jpeg_size(path)
                self.assertEqual((ancho, alto), OBJETIVO)

    def test_relacion_de_aspecto_16_9(self) -> None:
        esperado = OBJETIVO[0] / OBJETIVO[1]
        for nombre in VARIANTES:
            ancho, alto = jpeg_size(ASSETS / nombre)
            with self.subTest(variante=nombre):
                self.assertAlmostEqual(ancho / alto, esperado, places=6)

    def test_cover_box_no_estira(self) -> None:
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import importlib

            modulo = importlib.import_module("make-wallpapers")
        finally:
            sys.path.pop(0)
        # Fuentes reales de aspect ratio variado: 16:9, 4:3, 1:1 y vertical.
        objetivo = OBJETIVO[0] / OBJETIVO[1]
        for src_w, src_h in ((1920, 1080), (1600, 1200), (1024, 1024), (900, 1600)):
            izq, arriba, der, abajo = modulo.cover_box(src_w, src_h)
            ancho, alto = der - izq, abajo - arriba
            with self.subTest(fuente=f"{src_w}x{src_h}"):
                self.assertGreaterEqual(izq, 0)
                self.assertGreaterEqual(arriba, 0)
                self.assertLessEqual(der, src_w)
                self.assertLessEqual(abajo, src_h)
                # El recorte queda dentro de la fuente y con el aspect del
                # destino: escalar 16:9 -> 16:9 es uniforme (tolerancia de 1px
                # por el redondeo entero de cover_box).
                self.assertLessEqual(
                    abs(ancho / alto - objetivo), 1.0 / min(ancho, alto),
                    f"recorte {src_w}x{src_h} -> {ancho}x{alto} no es 16:9",
                )
                escala_x = OBJETIVO[0] / ancho
                escala_y = OBJETIVO[1] / alto
                self.assertLessEqual(
                    abs(escala_x - escala_y), 2.0 / min(ancho, alto),
                    f"cover_box deforma {src_w}x{src_h}: "
                    f"escala_x={escala_x:.4f} escala_y={escala_y:.4f}",
                )

    def test_cada_variante_se_instala(self) -> None:
        destinos = assets_map_destinos()
        for nombre in VARIANTES:
            origen = f"desktop/ORION_OS_Desktop_Visual_Final/assets/{nombre}"
            with self.subTest(variante=nombre):
                destino = destinos.get(origen)
                self.assertTrue(destino, f"{nombre} no figura en assets.map")
                self.assertTrue(
                    destino.startswith("/usr/share/orion/assets/wallpapers/"),
                    f"{nombre} se instala fuera de los fondos: {destino}",
                )

    def test_el_script_valida_su_propia_salida(self) -> None:
        resultado = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
        self.assertIn("VARIANTES=4", resultado.stdout)
        self.assertIn("FALLOS=0", resultado.stdout)


if __name__ == "__main__":
    unittest.main()
