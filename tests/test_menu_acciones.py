"""Contrato de las acciones del menu ORION (org.orion.menu).

Tres MouseArea del menu estaban VACIOS (solo cursorShape): el usuario hacia
click y no pasaba nada. Ahora:

  1. las 8 categorias filtran la grilla de destacadas (menu.categoriaActiva +
     menu.filtradas) y resaltan la activa;
  2. "Apagar / Reiniciar" lanza orion-energia.desktop -> /usr/local/bin/orion-energia,
     que abre un kdialog con Apagar / Reiniciar / Cancelar (nada de apagar directo);
  3. las tarjetas de "Espacios de Trabajo" cambian de escritorio con
     menu.irAEspacio(nombre) contra el objeto global `workspace` de Plasma.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
MENU = (AIROOT / "usr" / "share" / "plasma" / "plasmoids" /
        "org.orion.menu" / "contents" / "ui" / "main.qml")
ENERGIA = AIROOT / "usr" / "local" / "bin" / "orion-energia"
ENERGIA_DESKTOP = AIROOT / "usr" / "share" / "applications" / "orion-energia.desktop"
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"
BASH = shutil.which("bash")


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class MenuAccionesTest(unittest.TestCase):
    def setUp(self):
        self.qml = leer(MENU)

    def test_las_categorias_tienen_estado_activo(self):
        self.assertIn("property string categoriaActiva", self.qml)
        self.assertRegex(self.qml, r'categoriaActiva:\s*"Inicio"')
        self.assertIn("readonly property bool activa: modelData.nombre === menu.categoriaActiva",
                      self.qml)

    def test_click_en_categoria_cambia_la_activa(self):
        self.assertRegex(self.qml, r"onClicked:\s*menu\.categoriaActiva\s*=\s*modelData\.nombre")

    def test_la_grilla_filtra_por_categoria(self):
        self.assertIn("readonly property var filtradas", self.qml)
        self.assertIn("model: menu.filtradas", self.qml)
        self.assertIn("d.categoria === menu.categoriaActiva", self.qml)

    def test_cada_destacada_declara_su_categoria(self):
        m = re.search(r"(?ms)^    readonly property var destacadas: \[(.*?)\n    \]", self.qml)
        self.assertIsNotNone(m, "no encontre la lista destacadas")
        categorias = re.findall(r'categoria:\s*"([^"]+)"', m.group(1))
        self.assertEqual(len(categorias), 6, "las 6 destacadas tienen que tener categoria")
        # y esas categorias existen en el panel izquierdo
        panel = re.search(r"(?ms)^    readonly property var categorias: \[(.*?)\n    \]", self.qml)
        izquierda = set(re.findall(r'nombre:\s*"([^"]+)"', panel.group(1)))
        for c in categorias:
            self.assertIn(c, izquierda, "la categoria %s no esta en el panel izquierdo" % c)

    def test_apagar_reiniciar_lanza_su_desktop(self):
        self.assertIn('menu.lanzar("orion-energia.desktop")', self.qml)
        self.assertTrue(ENERGIA_DESKTOP.is_file(), "falta orion-energia.desktop")
        self.assertIn("Exec=/usr/local/bin/orion-energia", leer(ENERGIA_DESKTOP))
        self.assertTrue(ENERGIA.is_file(), "falta /usr/local/bin/orion-energia")
        self.assertIn('["/usr/local/bin/orion-energia"]="0:0:755"', leer(PROFILEDEF))

    def test_energia_pregunta_antes_de_apagar(self):
        """Un click accidental no debe apagar el equipo: hay un kdialog."""
        texto = leer(ENERGIA)
        self.assertIn("kdialog", texto)
        self.assertIn("--menu", texto)
        for etiqueta in ('apagar "Apagar el equipo"', 'reiniciar "Reiniciar el equipo"'):
            self.assertIn(etiqueta, texto)
        self.assertRegex(texto, r"systemctl poweroff")
        self.assertRegex(texto, r"systemctl reboot")

    def test_energia_acepta_la_accion_por_argumento(self):
        """Sin display (SSH) o desde una terminal: orion-energia poweroff|reboot."""
        texto = leer(ENERGIA)
        self.assertIn("poweroff|apagar)", texto)
        self.assertIn("reboot|reiniciar)", texto)
        self.assertIn("sin_display", texto)

    def test_espacios_de_trabajo_llaman_a_ir_a_espacio(self):
        self.assertIn("function irAEspacio(nombre)", self.qml)
        self.assertIn("menu.irAEspacio(modelData.nombre)", self.qml)
        self.assertIn("workspace.desktops", self.qml)
        self.assertIn("workspace.currentDesktop", self.qml)

    def test_ir_a_espacio_es_defensivo(self):
        """Sin `workspace` (o sin escritorios virtuales) el menu no debe romper."""
        i = self.qml.index("function irAEspacio")
        bloque = self.qml[i:i + 500]
        self.assertIn('typeof workspace === "undefined"', bloque)


@unittest.skipUnless(BASH, "hace falta bash")
class EnergiaFuncionalTest(unittest.TestCase):
    """Ejecuta orion-energia con argumentos invalidos: no apaga nada."""

    def setUp(self):
        import os
        if os.name == "nt":
            self.skipTest("el bash de Windows es el lanzador de WSL")

    def test_accion_desconocida_sale_con_error_y_no_toca_systemctl(self):
        r = subprocess.run([BASH, str(ENERGIA), "borrar-todo"],
                           capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("accion_desconocida", r.stdout + r.stderr)

    def test_sin_display_y_sin_accion_avisa_y_sale(self):
        r = subprocess.run([BASH, str(ENERGIA)], capture_output=True, text=True,
                           timeout=30, env={"PATH": "/usr/bin:/bin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sin_display", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
