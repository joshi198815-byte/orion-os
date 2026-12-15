"""Ningun plasmoid referenciado en el perfil puede faltar en la imagen.

Mismo criterio que las referencias muertas del menu (discover/vlc) y del dock:
si el appletsrc nombra `org.orion.menu` y ese paquete no esta en
`usr/share/plasma/plasmoids/`, Plasma no dibuja nada en vez de fallar: el hueco
se ve recien en la captura. Aca se cruzan TODAS las referencias a plasmoids que
hacen los archivos del perfil:

  - `plugin=...` de cada containment/applet del appletsrc (skel y root)
  - los `addWidget("...")` del script que arma el escritorio
  - los ids de los metadata.json instalados (autorreferencia)

Solo se exigen los que Empiezan con `org.orion.` (los de KDE los provee
plasma-workspace / plasma-desktop y no se versionan aca).
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PLASMOIDS = AIROOT / "usr" / "share" / "plasma" / "plasmoids"
APPSRC_SKEL = AIROOT / "etc" / "skel" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
APPSRC_ROOT = AIROOT / "root" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
ESCRITORIO = AIROOT / "usr" / "local" / "bin" / "orion-escritorio"
LIVE_SETUP = AIROOT / "usr" / "local" / "bin" / "orion-live-setup"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def instalados() -> set:
    """Ids (KPlugin.Id) de los plasmoids que el perfil instala."""
    ids = set()
    for meta in PLASMOIDS.glob("*/metadata.json"):
        try:
            ids.add(json.loads(leer(meta))["KPlugin"]["Id"])
        except Exception:
            ids.add(meta.parent.name)
    return ids


def referenciados(texto_appsrc: str) -> set:
    """plugins org.orion.* declarados en el appletsrc."""
    return {
        p for p in re.findall(r"(?m)^plugin=(\S+)$", texto_appsrc)
        if p.startswith("org.orion.")
    }


class PlasmoidsReferenciadosTest(unittest.TestCase):
    def setUp(self):
        self.instalados = instalados()

    def test_hay_plasmoids_propios_instalados(self):
        self.assertGreaterEqual(len(self.instalados), 3, self.instalados)
        for esperado in ("org.orion.menu", "org.orion.asistente", "org.orion.espacios"):
            self.assertIn(esperado, self.instalados)

    def test_skel_no_referencia_plasmoids_inexistentes(self):
        refs = referenciados(leer(APPSRC_SKEL))
        self.assertTrue(refs, "el appletsrc de skel no usa ningun plasmoid de ORION")
        faltan = sorted(refs - self.instalados)
        self.assertEqual(faltan, [], f"appletsrc (skel) nombra plasmoids que no estan: {faltan}")

    def test_root_no_referencia_plasmoids_inexistentes(self):
        faltan = sorted(referenciados(leer(APPSRC_ROOT)) - self.instalados)
        self.assertEqual(faltan, [], f"appletsrc (root) nombra plasmoids que no estan: {faltan}")

    def test_el_script_del_escritorio_solo_agrega_plasmoids_instalados(self):
        """orion-escritorio hace addWidget('...'): el id tiene que existir."""
        texto = leer(ESCRITORIO)
        ids = [i for i in re.findall(r'addWidget\(\s*"([\w.\-]+)"', texto)]
        ids += re.findall(r'widgets\(\s*"([\w.\-]+)"', texto)
        self.assertTrue(ids, "orion-escritorio no agrega ningun widget")
        for i in set(ids):
            if i.startswith("org.orion."):
                self.assertIn(i, self.instalados,
                              f"orion-escritorio usa {i}, que no esta en la imagen")

    def test_cada_plasmoid_instalado_tiene_metadata_valido_y_qml(self):
        for carpeta in sorted(PLASMOIDS.glob("org.orion.*")):
            meta = carpeta / "metadata.json"
            self.assertTrue(meta.is_file(), f"{carpeta.name} sin metadata.json")
            datos = json.loads(leer(meta))
            self.assertEqual(datos["KPackageStructure"], "Plasma/Applet", carpeta.name)
            self.assertTrue((carpeta / "contents" / "ui" / "main.qml").is_file(),
                            f"{carpeta.name} sin contents/ui/main.qml")


if __name__ == "__main__":
    unittest.main()
