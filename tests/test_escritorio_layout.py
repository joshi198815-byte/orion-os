"""Contrato del escritorio ORION en Plasma 6 (rediseno neon "Guided by Intelligence").

Lo que fija: fondo espacial + tarjeta del asistente, barra superior flotante con
menu/pager/bandeja/reloj, dock inferior tipo capsula con lanzadores, boton de
mostrar escritorio en la esquina, y los dos plasmoids propios (org.orion.menu y
org.orion.asistente) como KPackage `Plasma/Applet` validos.

No verifica solo que los archivos existan: verifica el REGISTRO (que applet va en
que containment y con que plugin), igual que los tests de KWin del repo.
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SKEL = AIROOT / "etc" / "skel" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
ROOT = AIROOT / "root" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
KWINRC = AIROOT / "etc" / "skel" / ".config" / "kwinrc"
PLASMOIDS = AIROOT / "usr" / "share" / "plasma" / "plasmoids"
WALLPAPERS = AIROOT / "usr" / "share" / "orion" / "wallpapers"
LIVE_SETUP = AIROOT / "usr" / "local" / "bin" / "orion-live-setup"
LAYOUT_JS = AIROOT / "usr" / "share" / "orion" / "escritorio" / "layout.js"
SKEL_DESKTOP = AIROOT / "etc" / "skel" / "Desktop"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def seccion(texto: str, cabecera: str) -> str:
    """Cuerpo de una seccion INI (hasta la proxima cabecera)."""
    dentro = False
    cuerpo = []
    for linea in texto.splitlines():
        if linea.startswith("["):
            if dentro:
                break
            dentro = linea.strip() == cabecera
            continue
        if dentro:
            cuerpo.append(linea)
    return "\n".join(cuerpo)


def bloque_applet(texto: str, containmente: int, applet: int) -> str:
    return seccion(texto, "[Containments][%d][Applets][%d]" % (containmente, applet))


def plugin_de(texto: str, containmente: int, applet: int) -> str:
    m = re.search(r"(?m)^plugin=(\S+)$",
                  bloque_applet(texto, containmente, applet))
    return m.group(1) if m else ""


class EscritorioPorScriptingTest(unittest.TestCase):
    """El escritorio se arma en la sesion, no por archivo.

    Medido en el guest (run 49446937227): Plasma BORRA el [Containments][1] del
    perfil, crea su propio containment de escritorio (solo wallpaper) y
    reescribe [ScreenMapping] con su formato (desktop:/x.desktop,0,<uuid>).
    Los paneles 10/20/30 si sobreviven. Por eso el fondo y la tarjeta del
    asistente los pone /usr/local/bin/orion-escritorio con la API oficial de
    scripting de Plasma (qdbus6 ... evaluateScript).
    """

    SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-escritorio"
    AUTOSTART = AIROOT / "etc" / "skel" / ".config" / "autostart" / "orion-escritorio.desktop"

    def setUp(self):
        self.js = leer(LAYOUT_JS)

    def test_no_hay_appletsrc_versionado_en_el_perfil(self):
        """MoonOS tampoco lo versiona: su escritorio se arma por scripting.

        El appletsrc del perfil se SUMABA a los paneles de layout.js y todo
        salia duplicado (captura del run 49589215348: 3 tarjetas del asistente).
        """
        self.assertFalse(SKEL.exists(), "no se versiona el appletsrc: lo arma layout.js")
        self.assertFalse(ROOT.exists(), "root tampoco lleva appletsrc")

    def test_el_asistente_no_vive_en_ningun_panel(self):
        """La tarjeta es un widget LIBRE del escritorio, no un applet de panel."""
        self.assertIn("d.addWidget(ASSIST", self.js)
        # los paneles (arriba/abajo/esquina) agregan MENU/ESPACIOS/tareas, no
        # ASSIST: la tarjeta se agrega recien en la seccion del escritorio.
        corte = self.js.index("/* 5.")
        paneles = self.js[:corte]
        self.assertIn("new Panel", paneles)
        self.assertNotIn("addWidget(ASSIST", paneles,
                         "la tarjeta no puede agregarse desde un panel")

    def test_el_script_usa_la_api_de_scripting_de_plasma(self):
        """El escritorio se arma por evaluateScript con el layout de un archivo.

        Antes el JS vivia dentro de orion-escritorio; ahora esta en
        usr/share/orion/escritorio/layout.js (texto testeable, y se aplana a una
        linea para pasarlo por qdbus6 o dbus-send).
        """
        self.assertTrue(self.SCRIPT.is_file(), "falta /usr/local/bin/orion-escritorio")
        self.assertTrue(LAYOUT_JS.is_file(), "falta el layout.js del escritorio")
        texto = leer(self.SCRIPT)
        self.assertIn("org.kde.PlasmaShell.evaluateScript", texto)
        self.assertIn("/usr/share/orion/escritorio/layout.js", texto)
        js = leer(LAYOUT_JS)
        self.assertIn("addWidget", js)
        self.assertIn("org.orion.asistente", js)

    def test_el_script_fija_tambien_el_fondo(self):
        texto = leer(self.SCRIPT)
        self.assertIn("plasma-apply-wallpaperimage", texto)
        self.assertIn("escritorio-futurista-orion-os-espacial.png", texto)

    def test_hay_autostart_que_lanza_el_script(self):
        self.assertTrue(self.AUTOSTART.is_file(), "falta el autostart de orion-escritorio")
        texto = leer(self.AUTOSTART)
        self.assertIn("Exec=/usr/local/bin/orion-escritorio", texto)
        self.assertIn("Type=Application", texto)

    def test_el_live_copia_los_autostart_de_orion(self):
        texto = leer(LIVE_SETUP)
        self.assertIn(".config/autostart", texto)
        self.assertIn("orion-*.desktop", texto)

    def test_profiledef_le_da_permiso_de_ejecucion(self):
        texto = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-escritorio"]="0:0:755"', texto)


class BarraSuperiorLayoutTest(unittest.TestCase):
    """La barra superior se crea por scripting (layout.js), no por appletsrc."""

    def setUp(self):
        self.js = leer(LAYOUT_JS)

    def test_la_barra_es_un_panel_flotante_arriba(self):
        self.assertIn("arriba.location = 'top'", self.js)
        self.assertIn("arriba.floating = true", self.js)
        self.assertIn("arriba.opacity = 'translucent'", self.js)

    def test_la_barra_lleva_menu_espacios_reloj_y_bandeja(self):
        for widget in ("MENU", "ESPACIOS", "'org.kde.plasma.digitalclock'",
                       "'org.kde.plasma.systemtray'"):
            self.assertIn(widget, self.js, "la barra no agrega " + widget)

    def test_la_barra_gasta_44px(self):
        self.assertRegex(self.js, r"arriba\.height = Math\.round\(gridUnit \* 2\.75\)")

    def test_el_reloj_muestra_la_fecha_con_formato_custom(self):
        self.assertIn("writeConfig('showDate', 'true')", self.js)
        self.assertIn("writeConfig('dateFormat', 'custom')", self.js)
        self.assertIn("customDateFormat", self.js)

    def test_hay_un_solo_reloj(self):
        self.assertEqual(self.js.count("org.kde.plasma.digitalclock"), 1)


class DockLayoutTest(unittest.TestCase):
    def setUp(self):
        self.js = leer(LAYOUT_JS)

    def test_el_dock_es_capsula_flotante_abajo_centrada(self):
        self.assertIn("abajo.location = 'bottom'", self.js)
        self.assertIn("abajo.floating = true", self.js)
        self.assertIn("abajo.lengthMode = 'fit'", self.js)
        self.assertIn("abajo.alignment = 'center'", self.js)

    def test_el_dock_abre_el_menu_orion_y_las_tareas(self):
        bloque = self.js.split("abajo.location = 'bottom'")[1].split("var esquina")[0]
        self.assertIn("MENU", bloque)
        self.assertIn("'org.kde.plasma.icontasks'", bloque)
        self.assertIn("'org.kde.plasma.trash'", bloque)

    def test_el_dock_conserva_los_lanzadores_de_la_referencia(self):
        for app in ("firefox.desktop", "org.kde.dolphin.desktop", "vlc.desktop",
                    "org.kde.discover.desktop", "systemsettings.desktop"):
            self.assertIn(app, self.js, "el dock no tiene " + app)

    def test_las_tareas_no_filtran_por_escritorio(self):
        self.assertIn("showOnlyCurrentDesktop', 'false'", self.js)


class GrosorDePanelesTest(unittest.TestCase):
    def setUp(self):
        self.js = leer(LAYOUT_JS)

    def test_hay_tres_paneles(self):
        self.assertEqual(self.js.count("new Panel"), 3,
                         "barra, dock y esquina: uno de cada uno")

    def test_el_dock_es_mas_alto_que_la_barra(self):
        import re as _re
        alturas = [float(m) for m in _re.findall(r"height = Math\.round\(gridUnit \* ([\d.]+)\)", self.js)]
        self.assertEqual(len(alturas), 3, alturas)
        self.assertGreater(alturas[1], alturas[0], "el dock tiene que ser mas alto que la barra")


class EsquinaMostrarEscritorioTest(unittest.TestCase):
    def test_hay_un_panel_con_showdesktop_en_la_esquina(self):
        js = leer(LAYOUT_JS)
        self.assertIn("'org.kde.plasma.showdesktop'", js)
        self.assertIn("esquina.location = 'bottom'", js)
        self.assertIn("esquina.alignment = 'right'", js)



class PlasmoidMenuTest(unittest.TestCase):
    RAIZ = PLASMOIDS / "org.orion.menu"

    def setUp(self):
        self.texto = leer(self.RAIZ / "contents" / "ui" / "main.qml")

    def test_metadata_es_kplugin_plasma_valido(self):
        datos = json.loads(leer(self.RAIZ / "metadata.json"))
        self.assertEqual(datos["KPlugin"]["Id"], "org.orion.menu")
        self.assertEqual(datos["KPackageStructure"], "Plasma/Applet")
        self.assertIn("X-Plasma-API-Minimum-Version", datos)

    def test_es_un_plasmoid_con_compact_y_full(self):
        """Va en la barra y en el dock: sin compactRepresentation no dibuja nada."""
        self.assertIn("PlasmoidItem", self.texto)
        self.assertIn("compactRepresentation:", self.texto)
        self.assertIn("fullRepresentation:", self.texto)
        self.assertIn("NoBackground", self.texto)

    def test_tiene_las_categorias_del_panel_izquierdo(self):
        for categoria in ("Inicio", "Aplicaciones", "Productividad", "Internet",
                          "Multimedia", "Juegos", "Sistema", "Configuración"):
            self.assertIn('"%s"' % categoria, self.texto, f"falta la categoria {categoria}")
        self.assertIn("Apagar / Reiniciar", self.texto)

    def test_tiene_el_panel_derecho_de_la_referencia(self):
        self.assertIn("Hola, ¿en qué puedo ayudarte?", self.texto)
        self.assertIn("Buscar aplicaciones...", self.texto)
        self.assertIn("Ctrl + K", self.texto)
        self.assertIn("Aplicaciones Destacadas", self.texto)
        self.assertIn("Espacios de Trabajo", self.texto)

    def test_las_aplicaciones_destacadas_son_las_de_la_referencia(self):
        for nombre in ("Navegador ORIÓN", "Asistente ORIÓN", "Tienda ORIÓN",
                       "Terminal", "Archivos", "Centro de Control"):
            self.assertIn(nombre, self.texto)

    def test_los_espacios_de_trabajo_son_tres(self):
        for nombre in ("Trabajo", "Entretenimiento", "Estudio"):
            self.assertIn(nombre, self.texto)

    def test_el_menu_solo_se_pinta_cuando_esta_desplegado(self):
        """Si el applet se instancia en linea, el menu tapaba el escritorio.

        Medido en la captura del run 49444055394: el menu aparecia desplegado
        solo al iniciar la sesion. `visible: menu.expanded` lo ata al popup.
        """
        self.assertRegex(self.texto, r"visible:\s*menu\.expanded")

    def test_la_tarjeta_del_asistente_cabe_a_la_derecha(self):
        """260 px de ancho: con 280 quedaba pegada al borde y recortada."""
        main = leer(PLASMOIDS / "org.orion.asistente" / "contents" / "ui" / "main.qml")
        m = re.search(r"(?m)^\s*implicitWidth:\s*(\d+)", main)
        self.assertIsNotNone(m)
        self.assertLessEqual(int(m.group(1)), 280, "la tarjeta no entra a la derecha")

    def test_tiene_la_estetica_neon(self):
        self.assertIn("#38BDF8", self.texto, "falta el borde cian")
        self.assertIn("#A855F7", self.texto, "falta el borde violeta")


class PlasmoidAsistenteTest(unittest.TestCase):
    RAIZ = PLASMOIDS / "org.orion.asistente"

    def test_metadata_es_kplugin_plasma_valido(self):
        datos = json.loads(leer(self.RAIZ / "metadata.json"))
        self.assertEqual(datos["KPlugin"]["Id"], "org.orion.asistente")
        self.assertEqual(datos["KPackageStructure"], "Plasma/Applet")

    def test_la_tarjeta_no_tiene_fondo_de_plasma(self):
        main = leer(self.RAIZ / "contents" / "ui" / "main.qml")
        self.assertIn("NoBackground", main)
        self.assertIn("PlasmoidItem", main)

    def test_la_tarjeta_tiene_orbe_consulta_y_onda(self):
        card = leer(self.RAIZ / "contents" / "ui" / "Card.qml")
        self.assertIn("✦", card, "falta el orbe")
        self.assertIn("¿En qué puedo ayudarte?", card, "falta el campo de consulta")
        self.assertIn("audio-input-microphone", card, "falta el boton de microfono")
        self.assertIn("listening", card, "falta el estado de la onda de audio")
        self.assertRegex(card, r"Repeater\s*\{", "la onda son las barras animadas")

    def test_la_tarjeta_declara_su_tamano_implicito(self):
        """Sin tamano implicito el applet de escritorio recibe una caja chica."""
        main = leer(self.RAIZ / "contents" / "ui" / "main.qml")
        card = leer(self.RAIZ / "contents" / "ui" / "Card.qml")
        self.assertRegex(main, r"(?m)^\s*implicitWidth:\s*\d+")
        self.assertRegex(main, r"(?m)^\s*implicitHeight:\s*\d+")
        self.assertRegex(card, r"(?m)^\s*implicitWidth:\s*\d+")
        self.assertRegex(card, r"(?m)^\s*implicitHeight:\s*\d+")

    def test_la_tarjeta_se_puede_cerrar(self):
        card = leer(self.RAIZ / "contents" / "ui" / "Card.qml")
        self.assertIn("visible = false", card)


class EscritoriosVirtualesTest(unittest.TestCase):
    def setUp(self):
        self.kwinrc = leer(KWINRC)

    def test_kwin_declara_cuatro_escritorios(self):
        desktops = seccion(self.kwinrc, "[Desktops]")
        self.assertIn("Number=4", desktops)
        self.assertIn("Rows=1", desktops)
        for nombre in ("Escritorio", "Trabajo", "Entretenimiento", "Estudio"):
            self.assertIn("Name_", desktops)
            self.assertRegex(desktops, r"(?m)^Name_\d=%s$" % nombre)

    def test_el_orden_de_los_escritorios_coincide_con_los_nombres(self):
        desktops = seccion(self.kwinrc, "[Desktops]")
        nombres = dict(re.findall(r"(?m)^Name_(\d)=(.+)$", desktops))
        ids = dict(re.findall(r"(?m)^Id_(\d)=(.+)$", desktops))
        self.assertEqual(nombres.get("1"), "Escritorio")
        self.assertEqual(nombres.get("2"), "Trabajo")
        self.assertEqual(nombres.get("3"), "Entretenimiento")
        self.assertEqual(nombres.get("4"), "Estudio")
        self.assertEqual(len(ids), 4, "cada escritorio necesita un Id estable")
        self.assertEqual(len(set(ids.values())), 4, "los Id no se repiten")

    def test_el_efecto_cristal_esta_activo(self):
        plugins = seccion(self.kwinrc, "[Plugins]")
        self.assertIn("blurEnabled=true", plugins)
        self.assertIn("contrastEnabled=true", plugins)
        self.assertIn("slidingpopupsEnabled=true", plugins)
        blur = seccion(self.kwinrc, "[Effect-blur]")
        self.assertRegex(blur, r"(?m)^BlurStrength=\d+$")

    def test_no_se_vuelve_a_escribir_backend_obsoleto(self):
        """KWin 6 no tiene Backend= (con KWIN_COMPOSE=Q daba segfault)."""
        self.assertNotRegex(leer(KWINRC), r"(?m)^Backend=")


class AccesosDelEscritorioTest(unittest.TestCase):
    def test_las_cinco_tarjetas_estan_en_skel(self):
        self.assertTrue(SKEL_DESKTOP.is_dir(), "falta etc/skel/Desktop")
        nombres = {p.name for p in SKEL_DESKTOP.glob("*.desktop")}
        for archivo in ("mis-archivos.desktop", "imagenes.desktop",
                        "videos.desktop", "musica.desktop", "descargas.desktop"):
            self.assertIn(archivo, nombres)

    def test_no_hay_accesos_con_extension_directory(self):
        """Medido (run 49420882472): con *.dir.directory Plasma los lista como
        archivos planos y la etiqueta es el nombre del archivo."""
        self.assertEqual(list(SKEL_DESKTOP.glob("*.directory")), [])

    TARJETAS = ("mis-archivos.desktop", "imagenes.desktop", "videos.desktop",
                "musica.desktop", "descargas.desktop")

    def test_cada_tarjeta_es_un_link_valido(self):
        for nombre in self.TARJETAS:
            texto = leer(SKEL_DESKTOP / nombre)
            self.assertIn("Type=Link", texto, nombre)
            self.assertRegex(texto, r"(?m)^URL=file:///home/orion/", nombre)
            self.assertRegex(texto, r"(?m)^Name=.+$", nombre)
            self.assertRegex(texto, r"(?m)^Icon=.+$", nombre)

    def test_los_lanzadores_del_escritorio_apuntan_a_algo_real(self):
        """El escritorio tambien trae lanzadores (Type=Application), no solo
        links: `instalar-orion.desktop` ya existia en skel y su Exec apuntaba a
        `orion-instalar`, que NO estaba en el perfil (referencia muerta)."""
        tarjetas = set(self.TARJETAS)
        lanzadores = [p for p in SKEL_DESKTOP.glob("*.desktop")
                      if p.name not in tarjetas]
        self.assertTrue(lanzadores, "no hay ningun lanzador en el escritorio")
        for ruta in sorted(lanzadores):
            texto = leer(ruta)
            self.assertIn("Type=Application", texto, ruta.name)
            m = re.search(r"(?m)^Exec=(.+)$", texto)
            self.assertIsNotNone(m, "%s sin Exec=" % ruta.name)
            # el ejecutable va despues de las opciones de konsole (-e <cmd>)
            cmd = m.group(1).split()[-1]
            if cmd.startswith("/"):
                ruta_bin = AIROOT / cmd.lstrip("/")
            else:
                ruta_bin = AIROOT / "usr" / "local" / "bin" / cmd
            self.assertTrue(ruta_bin.is_file(),
                            f"{ruta.name}: Exec apunta a {cmd}, que no existe")

    def test_el_live_crea_las_carpetas_y_los_accesos(self):
        texto = leer(LIVE_SETUP)
        for carpeta in ("Imágenes", "Videos", "Música", "Descargas"):
            self.assertIn(carpeta, texto)
        self.assertIn("Desktop", texto)
        self.assertIn("mis-archivos.desktop", texto)


class SinAppletsrcTest(unittest.TestCase):
    """Ya no hay tabla de mapeo ni containments que mantener en un appletsrc.

    Medido: Plasma descartaba el [Containments][1] del perfil (run 49446937227)
    y un [ScreenMapping] escrito a mano dejaba los 4 containments apuntando al 0
    (run 49426977986: escritorio sin paneles). Al armarlo por scripting con
    layout.js esto desaparece: los paneles los crea `new Panel` y Plasma los
    ubica solo.
    """

    def test_no_hay_appletsrc_que_mantener(self):
        self.assertFalse(SKEL.exists())
        self.assertFalse(ROOT.exists())

    def test_los_paneles_los_crea_el_layout(self):
        js = leer(LAYOUT_JS)
        self.assertIn("panels().forEach(function (p) { p.remove(); })", js)
        self.assertEqual(js.count("new Panel"), 3)


class FondoPorAutostartTest(unittest.TestCase):
    """El [Wallpaper] del appletsrc no se aplico en el live (run 49429821085):
    los paneles montaron y el escritorio quedo con el fondo por defecto. El fondo
    se fija con la herramienta oficial de Plasma desde el autostart."""

    AUTOSTART = AIROOT / "etc" / "skel" / ".config" / "autostart" / "orion-wallpaper.desktop"
    SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-wallpaper"

    def test_hay_autostart_que_lanza_el_script(self):
        self.assertTrue(self.AUTOSTART.is_file(), "falta el autostart del fondo")
        texto = leer(self.AUTOSTART)
        self.assertIn("Exec=/usr/local/bin/orion-wallpaper", texto)
        self.assertIn("Type=Application", texto)

    def test_el_script_usa_la_herramienta_de_plasma(self):
        self.assertTrue(self.SCRIPT.is_file(), "falta /usr/local/bin/orion-wallpaper")
        texto = leer(self.SCRIPT)
        self.assertIn("plasma-apply-wallpaperimage", texto)
        self.assertIn("escritorio-futurista-orion-os-espacial.png", texto)

    def test_el_live_copia_los_autostart_de_orion(self):
        """El live copia TODOS los orion-*.desktop de skel (fondo y escritorio)."""
        texto = leer(LIVE_SETUP)
        self.assertIn(".config/autostart", texto)
        self.assertIn("orion-*.desktop", texto)

    def test_profiledef_le_da_permiso_de_ejecucion(self):
        texto = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-wallpaper"]="0:0:755"', texto)


    def test_el_live_copia_el_lanzador_del_instalador(self):
        """El live no pasa por etc/skel: si no copia el lanzador, el usuario del
        live se queda sin el icono de instalar en el escritorio."""
        texto = leer(LIVE_SETUP)
        self.assertIn("instalar-orion.desktop", texto)
        self.assertIn("/etc/skel/Desktop", texto)


class PerfilCoherenteTest(unittest.TestCase):
    def test_los_archivos_de_config_de_skel_estan_en_root(self):
        """root y skel comparten config (ya no hay appletsrc: lo arma layout.js)."""
        skel = SKEL.parent
        root = ROOT.parent
        for nombre in ("kwinrc", "kdeglobals", "kxkbrc"):
            a = skel / nombre
            b = root / nombre
            if a.is_file():
                self.assertTrue(b.is_file(), "falta root/.config/" + nombre)
                self.assertEqual(leer(a), leer(b), "skel y root divergen en " + nombre)

    def test_hay_un_solo_panel_arriba(self):
        js = leer(LAYOUT_JS)
        self.assertEqual(js.count("location = 'top'"), 1, "una sola barra superior")

    def test_el_esquema_de_color_es_el_neon(self):
        esquema = leer(AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors")
        self.assertIn("Name=ORION Glass", esquema)
        self.assertIn("DecorationFocus=56,189,248", esquema)
        self.assertIn("BackgroundNormal=9,14,32", esquema)


if __name__ == "__main__":
    unittest.main()
