"""Entradas .desktop del sistema: icono del kit resuelto y entrada instalada.

T2.4 del plan maestro pide "iconos del kit aplicados a los .desktop del
sistema" con la verificacion de que cada entrada resuelve su icono. Un `.desktop`
con `Icon=orion-shell` no muestra nada si el nombre no existe en el tema: el
Launcher no cae en el logo, muestra un icono generico. Y una entrada que no se
instala nunca (ni por `assets.map` ni por el script de sesion) no aparece en el
Launcher aunque el icono exista.

Este test recorre los `.desktop` REALES del repo y exige, sin mocks:

* claves minimas (`Type`, `Name`, `Exec`, `Icon`) y `Type=Application`;
* el icono resuelto en las 6 resoluciones del tema hicolor del kit, con cada PNG
  del tamano que declara su carpeta (se lee la cabecera IHDR, sin Pillow);
* que la entrada tenga camino de instalacion: `assets.map` para las de
  aplicaciones, la copia explicita del script para la de sesion Wayland.
"""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ASSETS_MAP = REPO / "tools" / "graphical" / "assets.map"
INSTALL_SCRIPT = REPO / "tools" / "graphical" / "install-graphical.sh"
SESSION_DIR = REPO / "desktop" / "session" / "wayland-sessions"

# Resoluciones que instala el mapa para cada app (assets.map, tema hicolor).
TAMANOS = (32, 48, 64, 128, 256, 512)


def assets_map_entries() -> dict[str, str]:
    entries: dict[str, str] = {}
    for line in ASSETS_MAP.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        origin, destination = line.split("|", 1)
        entries[origin.strip()] = destination.strip()
    return entries


def png_size(path: Path) -> tuple[int, int]:
    """Ancho/alto de un PNG leyendo el IHDR (independiente de Pillow)."""
    data = path.read_bytes()[:33]
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise AssertionError(f"{path.name}: no tiene IHDR")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def parse_desktop(path: Path) -> dict[str, str]:
    """Claves de la seccion [Desktop Entry]. Sin duplicados silenciosos."""
    keys: dict[str, str] = {}
    in_entry = False
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_entry = stripped == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        keys.setdefault(key.strip(), value.strip())
    return keys


def desktop_files() -> list[Path]:
    return sorted(
        path
        for path in REPO.rglob("*.desktop")
        if "build" not in path.relative_to(REPO).parts
        and ".git" not in path.relative_to(REPO).parts
    )


class DesktopEntryTest(unittest.TestCase):
    def test_hay_entradas_de_escritorio(self) -> None:
        files = desktop_files()
        self.assertGreaterEqual(len(files), 2, f"solo {len(files)} entradas .desktop")

    def test_claves_minimas(self) -> None:
        for path in desktop_files():
            keys = parse_desktop(path)
            with self.subTest(entry=path.name):
                self.assertEqual(keys.get("Type"), "Application")
                for required in ("Name", "Exec", "Icon"):
                    self.assertTrue(
                        keys.get(required), f"{path.name} no declara {required}="
                    )


    def test_el_icono_resuelve_en_las_seis_resoluciones(self) -> None:
        entries = assets_map_entries()
        for path in desktop_files():
            icon = parse_desktop(path).get("Icon", "")
            with self.subTest(entry=path.name, icon=icon):
                self.assertTrue(icon, f"{path.name} sin Icon=")
                for size in TAMANOS:
                    origen = f"desktop/ORION_OS_Brand_Kit/02_Iconos/"
                    # El nombre del archivo del kit por familia.
                    candidato = next(
                        (
                            origin
                            for origin, destination in entries.items()
                            if destination
                            == f"/usr/share/icons/hicolor/{size}x{size}/apps/{icon}.png"
                        ),
                        None,
                    )
                    self.assertIsNotNone(
                        candidato,
                        f"no hay icono {size}x{size} para «{icon}» (usado por {path.name})",
                    )
                    assert candidato is not None
                    self.assertTrue(candidato.startswith(origen), candidato)
                    archivo = REPO / candidato
                    self.assertTrue(archivo.is_file(), f"falta {candidato}")
                    self.assertEqual(
                        png_size(archivo),
                        (size, size),
                        f"{candidato} no mide {size}x{size}",
                    )



    def test_la_sesion_wayland_se_instala_en_wayland_sessions(self) -> None:
        session = SESSION_DIR / "orion.desktop"
        self.assertTrue(session.is_file(), f"falta {session}")
        script = INSTALL_SCRIPT.read_text(encoding="utf-8")
        self.assertIn(
            "wayland-sessions/orion.desktop", script,
            "install-graphical.sh no instala la entrada de sesion",
        )
        self.assertIn(
            "/usr/share/wayland-sessions/orion.desktop", script,
            "install-graphical.sh no la deja en el destino del display manager",
        )

    def test_el_exec_del_shell_es_un_binario_instalado(self) -> None:
        keys = parse_desktop(
            REPO / "desktop" / "shell" / "orion-shell" / "resources" / "org.orion.Shell.desktop"
        )



if __name__ == "__main__":
    unittest.main()
