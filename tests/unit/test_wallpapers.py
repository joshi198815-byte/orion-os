"""Fondos de escritorio: existen, no estan deformados y llegan a la imagen.

Gap 5.1 del plan maestro pide "variantes de fondo derivadas de los PNG de
referencia sin deformar". Hasta ahora el shell enumeraba la carpeta de fondos
(`AssetPaths::wallpapers`), pero la carpeta tenia un solo archivo: la funcion
devolvia una lista de un elemento y el selector no tenia nada que elegir.

Este test fija el resultado real, sin mocks y sin Pillow:

* cada variante existe en disco, es un JPEG legible y mide 1920x1080 (16:9 exacto);
* el recorte de origen conserva la relacion de aspecto (no hay estiramiento),
  verificado sobre la funcion `cover_box` del generador con las medidas reales;
* cada variante entra en la imagen por `tools/graphical/assets.map`;
* la lista de variantes del generador coincide con los archivos del disco, asi
  que no hay variantes fantasma ni archivos huerfanos.

El parser de cabecera JPEG es propio a proposito: el CI no tiene Pillow y un
test que saltea el caso cuando falta una dependencia no verifica nada.
"""

from __future__ import annotations

import importlib.util
import re
import struct
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ASSET_DIR = REPO / "desktop" / "ORION_OS_Desktop_Visual_Final" / "assets"
ASSETS_MAP = REPO / "tools" / "graphical" / "assets.map"
GENERATOR = REPO / "tools" / "graphical" / "make-wallpapers.py"

TARGET = (1920, 1080)
# Variantes derivadas de las 4 referencias visuales (nombre del archivo sin
# extension). El fondo base SVG y la copia del Brand Kit quedan fuera de esta
# lista porque no son recortes de una referencia.
VARIANTES = (
    "ORION_OS_Wallpaper_Espacial",
    "ORION_OS_Wallpaper_Amanecer",
    "ORION_OS_Wallpaper_Identidad",
    "ORION_OS_Wallpaper_Interfaz",
)
# Medidas reales de los PNG de `real arquitectura/`, leidas con Pillow al
# generar. Estan fijadas aca para poder comprobar el recorte sin el archivo
# original (que no se versiona).
MEDIDAS_ORIGEN = {
    "ORION_OS_Wallpaper_Espacial": (1672, 941),
    "ORION_OS_Wallpaper_Amanecer": (1672, 941),
    "ORION_OS_Wallpaper_Identidad": (1536, 1024),
    "ORION_OS_Wallpaper_Interfaz": (1672, 941),
}

# Un fondo real de 1920x1080 pesa cientos de KB. El umbral descarta el caso
# "hay un archivo" sin contenido (una imagen plana de 2 KB).
MIN_BYTES = 100_000


def load_generator():
    """Carga `make-wallpapers.py` (el guion tiene guion en el nombre)."""
    spec = importlib.util.spec_from_file_location("orion_make_wallpapers", GENERATOR)
    if spec is None or spec.loader is None:  # pragma: no cover - defensivo
        raise AssertionError(f"no se pudo cargar {GENERATOR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def jpeg_size(path: Path) -> tuple[int, int]:
    """Ancho y alto de un JPEG leyendo la cabecera SOFn (sin dependencias)."""
    with path.open("rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            raise AssertionError(f"{path.name}: no empieza con SOI")
        while True:
            marker = fh.read(2)
            if len(marker) < 2:
                break
            if marker[0] != 0xFF:
                raise AssertionError(f"{path.name}: marcador invalido {marker!r}")
            code = marker[1]
            if code in (0xD8, 0xD9) or 0xD0 <= code <= 0xD7:
                continue
            raw_length = fh.read(2)
            if len(raw_length) < 2:
                break
            length = struct.unpack(">H", raw_length)[0]
            if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                payload = fh.read(5)
                if len(payload) < 5:
                    break
                height, width = struct.unpack(">HH", payload[1:5])
                return width, height
            fh.seek(length - 2, 1)
    raise AssertionError(f"{path.name}: no tiene cabecera SOFn")


def assets_map_entries() -> dict[str, str]:
    """origen -> destino instalado, leyendo el mapa real (sin comentarios)."""
    entries: dict[str, str] = {}
    for line in ASSETS_MAP.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        origin, destination = line.split("|", 1)
        entries[origin.strip()] = destination.strip()
    return entries


class WallpaperAssetsTest(unittest.TestCase):
    def test_las_variantes_existen_y_son_jpeg_1920x1080(self) -> None:
        for stem in VARIANTES:
            path = ASSET_DIR / f"{stem}.jpg"
            self.assertTrue(path.is_file(), f"falta {path}")
            width, height = jpeg_size(path)
            self.assertEqual(
                (width, height), TARGET, f"{path.name} mide {width}x{height}"
            )
            self.assertAlmostEqual(
                width / height,
                16 / 9,
                places=6,
                msg=f"{path.name} no tiene relacion 16:9",
            )

    def test_las_variantes_tienen_contenido_real(self) -> None:
        for stem in VARIANTES:
            path = ASSET_DIR / f"{stem}.jpg"
            self.assertGreaterEqual(
                path.stat().st_size,
                MIN_BYTES,
                f"{path.name} pesa {path.stat().st_size} bytes: parece un relleno",
            )

    def test_el_recorte_conserva_la_relacion_de_aspecto(self) -> None:
        """El recorte no puede estirar: la caja elegida ya es 16:9."""
        generator = load_generator()
        target_ratio = TARGET[0] / TARGET[1]
        for stem, (src_w, src_h) in MEDIDAS_ORIGEN.items():
            left, top, right, bottom = generator.cover_box(src_w, src_h)
            self.assertGreaterEqual(left, 0, stem)
            self.assertGreaterEqual(top, 0, stem)
            self.assertLessEqual(right, src_w, stem)
            self.assertLessEqual(bottom, src_h, stem)
            crop_w, crop_h = right - left, bottom - top
            self.assertLessEqual(crop_w, src_w, f"{stem}: recorta fuera de la imagen")
            self.assertLessEqual(crop_h, src_h, f"{stem}: recorta fuera de la imagen")
            self.assertAlmostEqual(
                crop_w / crop_h,
                target_ratio,
                places=2,
                msg=f"{stem}: el recorte {crop_w}x{crop_h} no es 16:9",
            )
            # Area maxima: la caja 16:9 mas grande que entra en la fuente. Si el
            # recorte se queda corto, se pierde imagen de mas; el margen cubre
            # solo el redondeo a pixel entero.
            if src_w / src_h > target_ratio:
                area_maxima = src_h * (src_h * target_ratio)
            else:
                area_maxima = src_w * (src_w / target_ratio)
            self.assertGreaterEqual(
                crop_w * crop_h,
                area_maxima - 2 * max(src_w, src_h),
                f"{stem}: la caja {crop_w}x{crop_h} recorta mas de lo necesario",
            )

    def test_el_recorte_no_toca_una_imagen_que_ya_es_16_9(self) -> None:
        generator = load_generator()
        self.assertEqual(generator.cover_box(1920, 1080), (0, 0, 1920, 1080))

    def test_el_generador_y_el_disco_listan_lo_mismo(self) -> None:
        generator = load_generator()
        declaradas = set(generator.SOURCES.values())
        self.assertEqual(declaradas, set(VARIANTES))

        en_disco = {
            path.stem
            for path in ASSET_DIR.glob("ORION_OS_Wallpaper_*.jpg")
            if path.stem != "ORION_OS_Wallpaper_1920x1080"
        }
        self.assertEqual(
            en_disco,
            declaradas,
            "hay variantes en disco sin receta o recetas sin archivo",
        )

    def test_cada_fondo_entra_en_la_imagen(self) -> None:
        entries = assets_map_entries()
        for path in ASSET_DIR.glob("ORION_OS_Wallpaper_*"):
            relative = path.relative_to(REPO).as_posix()
            with self.subTest(asset=relative):
                self.assertIn(relative, entries, f"{relative} no esta en assets.map")
                self.assertEqual(
                    entries[relative],
                    f"/usr/share/orion/assets/wallpapers/{path.name}",
                    "el destino instalado tiene que ser la carpeta que enumera el shell",
                )
                self.assertTrue(path.is_file(), f"{relative} no existe")

    def test_el_destino_instalado_es_la_carpeta_que_enumera_el_shell(self) -> None:
        """`AssetPaths` deduce la carpeta del fondo base: mismos nombres."""
        base = "desktop/ORION_OS_Desktop_Visual_Final/assets/ORION_OS_Wallpaper_Base.svg"
        entries = assets_map_entries()
        self.assertIn(base, entries)
        destino_base = Path(entries[base]).parent
        for path in ASSET_DIR.glob("ORION_OS_Wallpaper_*.jpg"):
            self.assertEqual(
                Path(entries[path.relative_to(REPO).as_posix()]).parent,
                destino_base,
                f"{path.name} se instala fuera de {destino_base}",
            )


class WallpaperPanelTest(unittest.TestCase):
    """El panel ofrece lo que hay en disco, sin lista escrita a mano."""

    QML = REPO / "desktop" / "shell" / "orion-shell" / "SettingsPanel.qml"
    MAIN = REPO / "desktop" / "shell" / "orion-shell" / "Main.qml"
    LOCK = REPO / "desktop" / "shell" / "orion-shell" / "LockScreen.qml"

    def test_el_panel_recorre_los_fondos_del_disco(self) -> None:
        text = self.QML.read_text(encoding="utf-8")
        self.assertIn("AssetPaths.wallpapers", text)
        self.assertIn("setWallpaper", text)
        # Si alguien escribe la lista a mano, esta comprobacion lo delata: los
        # nombres de variante no pueden aparecer en el QML.
        for stem in VARIANTES:
            self.assertNotIn(
                stem,
                text,
                f"{stem} esta escrito en el QML: la lista tiene que salir del disco",
            )

    def test_el_escritorio_y_el_bloqueo_usan_la_variante_elegida(self) -> None:
        for path in (self.MAIN, self.LOCK):
            text = path.read_text(encoding="utf-8")
            self.assertIn(
                "AssetPaths.wallpaperFor(Settings.wallpaper)",
                text,
                f"{path.name} no aplica la variante guardada",
            )
            self.assertIsNone(
                re.search(r"source:\s*Theme\.wallpaper\b", text),
                f"{path.name} sigue con el fondo fijo de Theme",
            )


if __name__ == "__main__":
    unittest.main()
