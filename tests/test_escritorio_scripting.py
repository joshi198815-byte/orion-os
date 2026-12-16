"""El escritorio ORION se arma POR SCRIPTING, como MoonOS.

Por que: en el guest, Plasma descartaba el [Containments][1] del appletsrc, se
creaba su propio containment y al duplicarse los widgets la tarjeta del
asistente salia 3 veces (runs 49441135799, 49446937227). MoonOS resuelve esto
de otra forma (estilos/dock.js): crea las barras DESDE CERO con
evaluateScript, porque modificar las originales las dejaba invisibles.

Contrato:
  - /usr/share/orion/escritorio/layout.js es el layout (texto, testeable);
  - /usr/local/bin/orion-escritorio lo evalúa con qdbus6 o dbus-send;
  - el layout es idempotente: borra paneles y widgets antes de crear;
  - no usa comentarios de linea `//` (el JS se aplana a una linea para dbus);
  - crea: barra superior (menu + espacios + reloj + bandeja), dock inferior
    (menu + tareas con lanzadores + papelera), esquina con mostrar escritorio
    y la tarjeta del asistente a la derecha, UNA sola vez.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
LAYOUT = AIROOT / "usr" / "share" / "orion" / "escritorio" / "layout.js"
SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-escritorio"
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class LayoutPorScriptingTest(unittest.TestCase):
    def setUp(self):
        self.js = leer(LAYOUT)
        self.sh = leer(SCRIPT)

    def test_el_layout_existe_y_lo_aplica_el_script(self):
        self.assertTrue(LAYOUT.is_file(), "falta usr/share/orion/escritorio/layout.js")
        self.assertIn("/usr/share/orion/escritorio/layout.js", self.sh)
        self.assertIn("evaluateScript", self.sh)

    def test_el_layout_es_idempotente(self):
        """Borra lo previo antes de crear: si no, se duplica en cada login."""
        self.assertRegex(self.js, r"panels\(\)\.forEach\(function \(p\) \{ p\.remove\(\); \}\)")
        self.assertRegex(self.js, r"widgets\(t\)\.forEach\(function \(w\) \{ w\.remove\(\); \}\)")

    def test_no_usa_comentarios_de_linea(self):
        """El JS se aplana a una linea; un // comentaria el resto del script."""
        for i, l in enumerate(self.js.splitlines(), 1):
            limpia = l.strip()
            if limpia.startswith("/*") or limpia.startswith("*") or limpia.endswith("*/"):
                continue
            self.assertNotIn("//", limpia, "linea %d tiene comentario //" % i)

    def test_crea_la_barra_superior_con_la_identidad_de_orion(self):
        self.assertRegex(self.js, r"new Panel")
        self.assertIn("arriba.location = 'top'", self.js)
        for widget in ("org.orion.menu", "org.orion.espacios",
                       "org.kde.plasma.digitalclock", "org.kde.plasma.systemtray"):
            self.assertIn(widget, self.js, "la barra no agrega " + widget)

    def test_crea_el_dock_inferior_con_lanzadores(self):
        self.assertIn("abajo.location = 'bottom'", self.js)
        self.assertIn("org.kde.plasma.icontasks", self.js)
        self.assertIn("launchers", self.js)
        for app in ("firefox.desktop", "org.kde.dolphin.desktop", "vlc.desktop",
                    "org.kde.discover.desktop", "systemsettings.desktop"):
            self.assertIn(app, self.js, "el dock no tiene " + app)

    def test_el_dock_es_capsula_centrada(self):
        self.assertIn("abajo.floating = true", self.js)
        self.assertIn("abajo.lengthMode = 'fit'", self.js)
        self.assertIn("abajo.alignment = 'center'", self.js)

    def test_hay_mostrar_escritorio_en_la_esquina(self):
        self.assertIn("org.kde.plasma.showdesktop", self.js)

    def test_la_tarjeta_del_asistente_se_agrega_una_sola_vez(self):
        """Se borra primero y se agrega una vez: el bug eran 3 copias."""
        self.assertIn("org.orion.asistente", self.js)
        self.assertEqual(self.js.count("d.addWidget(ASSIST"), 1,
                         "la tarjeta del asistente se agrega mas de una vez")
        self.assertRegex(self.js, r"d\.addWidget\(ASSIST,\s*ancho\s*-\s*g\s*\*")

    def test_todo_widget_se_agrega_tras_comprobar_que_existe(self):
        """`hay()` mira knownWidgetTypes: un widget que no esta no rompe el script."""
        self.assertIn("knownWidgetTypes", self.js)
        self.assertIn("function hay(id)", self.js)
        self.assertIn("hay(ASSIST)", self.js)
        self.assertIn("hay(MENU)", self.js)

    def test_el_script_acepta_qdbus6_o_dbus_send(self):
        self.assertIn("qdbus6", self.sh)
        self.assertIn("dbus-send", self.sh)
        self.assertIn("org.kde.PlasmaShell.evaluateScript", self.sh)

    def test_el_script_converge_midiendo_el_estado(self):
        """Reintenta MIDIENDO, no buscando una marca en el log.

        `print()` de evaluateScript vuelve como respuesta de dbus, no al journal:
        antes el script reintentaba a ciegas y quedaban el panel por defecto de
        Plasma y la tarjeta del asistente repetida (run 49598054608).
        """
        self.assertIn("PANELES=3", self.sh)
        self.assertIn("ASISTENTES=1", self.sh)
        self.assertIn("CONFIGS=1", self.sh)
        self.assertIn("medir()", self.sh)
        self.assertIn('widgets("org.orion.asistente").length', self.sh)
        self.assertIn('p.widgets("org.orion.configuracion").length', self.sh)
        self.assertRegex(self.sh, r'if \[ "\$MED" = "\$PANELES;\$ASISTENTES;\$CONFIGS" \]')
        self.assertIn("LAYOUT=aplicado", self.sh)
        self.assertIn("config=$CONFIGS", self.sh)
        self.assertIn("LAYOUT_OK=", self.sh)

    def test_la_barra_lleva_el_panel_de_configuracion(self):
        """El plasmoid existe en disco pero hasta 1.0.0 no se instanciaba:
        el panel de Configuracion nunca se veia en el live. Ahora va en la
        barra superior y el script lo cuenta para converger."""
        self.assertIn("var CONFIG = 'org.orion.configuracion'", self.js)
        self.assertIn("if (hay(CONFIG)) { arriba.addWidget(CONFIG); }", self.js)
        self.assertIn("hay(CONFIG)", self.js)

    def test_el_layout_dice_ok_con_print(self):
        """El print es lo que el script lee como respuesta de dbus."""
        self.assertIn("ORION_LAYOUT=OK", self.js)

    def test_el_script_espera_a_que_plasmashell_este_listo(self):
        self.assertIn("org.kde.plasmashell", self.sh)
        self.assertIn("Ping", self.sh)

    def test_el_script_fija_el_fondo_de_identidad(self):
        self.assertIn("plasma-apply-wallpaperimage", self.sh)
        self.assertIn("ORION_OS_Wallpaper_Identidad.jpg", self.sh)
        self.assertNotIn("escritorio-futurista-orion-os-espacial.png", self.sh)

    def test_el_script_tiene_755(self):
        self.assertTrue(SCRIPT.is_file())
        self.assertIn('["/usr/local/bin/orion-escritorio"]="0:0:755"', leer(PROFILEDEF))

    def test_el_layout_viaja_al_sistema_instalado(self):
        """usr/share/orion ya esta en la lista IDENTIDAD de orion-identidad."""
        ident = leer(AIROOT / "usr" / "local" / "bin" / "orion-identidad")
        self.assertIn('"usr/share/orion"', ident)


if __name__ == "__main__":
    unittest.main()
