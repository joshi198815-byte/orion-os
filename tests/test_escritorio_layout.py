"""Contrato del escritorio de ORION en Plasma (el de la referencia visual).

La captura que aprobo el usuario tiene: barra superior con «Espacios de Trabajo»
a la izquierda, reloj al centro y bandeja a la derecha; dock inferior flotante
con lanzadores; y el panel del asistente («¡Hola! ¿En qué puedo ayudarte?») a la
derecha. Todo eso se define en el appletsrc del perfil + plasmoids propios; NO
hay shell QML aparte (el `orion-shell` viejo quedo en `legacy-pre-rebuild`).

Estos tests fijan el registro (que applet va en cada panel y con que plugin),
no la mera presencia de archivos.
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SKEL = AIROOT / "etc" / "skel" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
ROOT = AIROOT / "root" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
PLASMOIDS = AIROOT / "usr" / "share" / "plasma" / "plasmoids"
ESPACIOS = PLASMOIDS / "org.orion.espacios"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def seccion(texto: str, cabecera: str) -> str:
    """Cuerpo de una seccion INI (hasta la proxima cabecera)."""
    lineas = texto.splitlines()
    dentro = False
    cuerpo = []
    for linea in lineas:
        if linea.startswith("["):
            if dentro:
                break
            dentro = linea.strip() == cabecera
            continue
        if dentro:
            cuerpo.append(linea)
    return "\n".join(cuerpo)


class BarraSuperiorTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SKEL)

    def test_la_barra_arranca_con_espacios_de_trabajo(self):
        self.assertEqual(seccion(self.texto, "[Containments][3][Applets][4]").strip(),
                         "immutability=1\nplugin=org.orion.espacios")

    def test_la_barra_ya_no_lleva_kickoff(self):
        """El kickoff vive en el dock (applet 18); la barra superior no lo lleva."""
        barra = self.texto.split("[Containments][3][Applets]")[1]
        barra = barra.split("[ScreenMapping]")[0]
        self.assertNotIn("plugin=org.kde.plasma.kickoff", barra,
                         "el kickoff vive en el dock, no en la barra superior")
        self.assertIn("plugin=org.kde.plasma.kickoff",
                      seccion(self.texto, "[Containments][17][Applets][18]"))

    def test_la_barra_tiene_reloj_y_bandeja(self):
        for plugin in ("org.kde.plasma.digitalclock", "org.kde.plasma.systemtray"):
            self.assertIn(plugin, self.texto)

    def test_el_orden_centra_el_reloj(self):
        orden = seccion(self.texto, "[Containments][3][General]").strip()
        self.assertEqual(orden, "AppletOrder=4;5;16;23;6")
        # 4=espacios, 5=spacer, 16=reloj, 23=spacer, 6=bandeja
        self.assertIn("plugin=org.kde.plasma.panelspacer",
                      seccion(self.texto, "[Containments][3][Applets][23]"))

    def test_hay_un_solo_reloj_en_la_barra(self):
        """El appletsrc ya traia un digitalclock (16): agregar otro duplicaba."""
        barra = self.texto.split("[Containments][3][Applets]")[1].split("[ScreenMapping]")[0]
        self.assertEqual(barra.count("plugin=org.kde.plasma.digitalclock"), 1)
        self.assertNotIn("[Containments][3][Applets][22]", self.texto)

    def test_el_reloj_muestra_la_fecha(self):
        cuerpo = seccion(self.texto, "[Containments][3][Applets][16][Configuration][Appearance]")
        self.assertIn("showDate=true", cuerpo)


class DockTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SKEL)

    def test_el_dock_es_flotante(self):
        cuerpo = seccion(self.texto, "[Containments][17]")
        self.assertIn("floating=true", cuerpo)

    def test_el_dock_tiene_grosor_de_dock(self):
        cuerpo = seccion(self.texto, "[Containments][17][General]")
        self.assertIn("thickness=64", cuerpo)

    def test_el_dock_conserva_los_lanzadores(self):
        general = seccion(self.texto, "[Containments][17][Applets][19][Configuration][General]")
        for app in ("org.kde.dolphin", "firefox", "org.kde.konsole",
                    "systemsettings", "orion-asistente"):
            self.assertIn(app, general)


class PanelAsistenteTest(unittest.TestCase):
    def test_el_panel_derecho_sigue_siendo_el_asistente(self):
        texto = leer(SKEL)
        self.assertEqual(seccion(texto, "[Containments][20][Applets][21]").strip(),
                         "immutability=1\nplugin=org.orion.asistente")


class PlasmoidEspaciosTest(unittest.TestCase):
    def test_metadata_es_kplugin_valido(self):
        ruta = ESPACIOS / "metadata.json"
        self.assertTrue(ruta.is_file(), "falta metadata.json del plasmoid")
        datos = json.loads(leer(ruta))
        self.assertEqual(datos["KPlugin"]["Id"], "org.orion.espacios")
        self.assertEqual(datos["KPackageStructure"], "Plasma/Applet")
        self.assertIn("X-Plasma-API-Minimum-Version", datos)

    def test_el_qml_es_un_plasmoid_con_la_etiqueta(self):
        texto = leer(ESPACIOS / "contents" / "ui" / "main.qml")
        self.assertIn("import org.kde.plasma.plasmoid", texto)
        self.assertIn("PlasmoidItem", texto)
        self.assertIn("Espacios de Trabajo", texto)

    def test_el_qml_no_asume_que_hay_escritorios_virtuales(self):
        """Sin workspace (o sin desktops) el plasmoid no debe romper la barra."""
        texto = leer(ESPACIOS / "contents" / "ui" / "main.qml")
        self.assertRegex(texto, r"typeof workspace !== \"undefined\"")
        self.assertIn("workspace.desktops", texto)

    def test_el_plugin_existe_en_la_imagen(self):
        self.assertTrue((ESPACIOS / "contents" / "ui" / "main.qml").is_file())


class PerfilCoherenteTest(unittest.TestCase):
    def test_skel_y_root_no_divergen(self):
        self.assertEqual(leer(SKEL), leer(ROOT),
                         "el escritorio del live (root) y del usuario nuevo deben ser el mismo")

    def test_el_fondo_es_el_de_la_referencia(self):
        self.assertIn("/usr/share/orion/wallpapers/escritorio-futurista-orion-os-espacial.png",
                      leer(SKEL))

    def test_queda_un_solo_panel_superior(self):
        self.assertEqual(len(re.findall(r"(?m)^location=3$", leer(SKEL))), 1)


if __name__ == "__main__":
    unittest.main()
