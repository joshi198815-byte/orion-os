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
        self.texto = leer(SKEL)

    def test_no_se_declara_el_containment_del_escritorio(self):
        """Declararlo es letra muerta: Plasma lo descarta y crea el suyo."""
        cabeceras = re.findall(r"(?m)^\[Containments\]\[(\d+)\]$", self.texto)
        self.assertNotIn("1", cabeceras, "el containment del escritorio lo crea Plasma")
        self.assertEqual(sorted(cabeceras), ["10", "20", "30"])

    def test_el_asistente_no_vive_en_ningun_panel(self):
        """La tarjeta es un widget LIBRE del escritorio, no un applet de panel."""
        for c in (10, 20, 30):
            for a in re.findall(r"\[Containments\]\[%d\]\[Applets\]\[(\d+)\]" % c, self.texto):
                self.assertNotEqual(plugin_de(self.texto, c, int(a)), "org.orion.asistente")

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


class BarraSuperiorTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SKEL)

    def test_la_barra_es_un_panel_flotante_arriba(self):
        cuerpo = seccion(self.texto, "[Containments][10]")
        self.assertIn("plugin=org.kde.panel", cuerpo)
        self.assertIn("location=3", cuerpo)
        self.assertIn("floating=1", seccion(self.texto, "[Containments][10][General]"))

    def test_la_barra_lleva_menu_pager_bandeja_y_reloj(self):
        self.assertEqual(plugin_de(self.texto, 10, 11), "org.orion.menu")
        self.assertEqual(plugin_de(self.texto, 10, 12), "org.kde.plasma.pager")
        self.assertEqual(plugin_de(self.texto, 10, 14), "org.kde.plasma.systemtray")
        self.assertEqual(plugin_de(self.texto, 10, 15), "org.kde.plasma.digitalclock")

    def test_el_orden_de_la_barra_es_el_de_la_referencia(self):
        orden = seccion(self.texto, "[Containments][10][General]").strip().splitlines()
        self.assertIn("AppletOrder=11;12;13;14;15", orden)
        # 13 es el spacer que empuja la bandeja/reloj a la derecha
        self.assertEqual(plugin_de(self.texto, 10, 13), "org.kde.plasma.panelspacer")

    def test_el_pager_muestra_los_escritorios_como_texto(self):
        cfg = seccion(self.texto, "[Containments][10][Applets][12][Configuration][General]")
        self.assertIn("displayedText=1", cfg)

    def test_el_reloj_muestra_fecha_con_formato_custom(self):
        aspecto = seccion(self.texto, "[Containments][10][Applets][15][Configuration][Appearance]")
        self.assertIn("showDate=true", aspecto)
        self.assertIn("dateFormat=custom", aspecto)
        self.assertRegex(aspecto, r"(?m)^customDateFormat=.+")

    def test_no_hay_dos_relojes(self):
        self.assertEqual(self.texto.count("plugin=org.kde.plasma.digitalclock"), 1)


class DockTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SKEL)

    def test_el_dock_es_capsula_flotante_abajo(self):
        cuerpo = seccion(self.texto, "[Containments][20]")
        self.assertIn("location=4", cuerpo)
        self.assertIn("plugin=org.kde.panel", cuerpo)
        general = seccion(self.texto, "[Containments][20][General]")
        self.assertIn("floating=1", general)
        self.assertIn("panelLengthMode=1", general, "sin panelLengthMode=1 el dock ocupa todo el ancho")
        self.assertIn("alignment=132", general, "132 = centrado")

    def test_el_dock_abre_el_menu_orion_y_las_tareas(self):
        self.assertEqual(plugin_de(self.texto, 20, 21), "org.orion.menu")
        self.assertEqual(plugin_de(self.texto, 20, 22), "org.kde.plasma.icontasks")
        self.assertEqual(plugin_de(self.texto, 20, 23), "org.kde.plasma.trash")

    def test_el_dock_conserva_los_lanzadores_de_la_referencia(self):
        general = seccion(self.texto, "[Containments][20][Applets][22][Configuration][General]")
        for app in ("firefox.desktop", "org.kde.dolphin.desktop", "vlc.desktop",
                    "org.kde.discover.desktop", "systemsettings.desktop"):
            self.assertIn("applications:" + app, general)

    def test_las_tareas_no_filtran_por_escritorio(self):
        general = seccion(self.texto, "[Containments][20][Applets][22][Configuration][General]")
        self.assertIn("showOnlyCurrentDesktop=false", general)


class GrosorDePanelesTest(unittest.TestCase):
    """Sin `thickness` los paneles salen finos (medido en el run 49423554120)."""

    def setUp(self):
        self.texto = leer(SKEL)

    def test_los_paneles_tienen_grosor(self):
        for containment, minimo in ((10, 40), (20, 56), (30, 40)):
            general = seccion(self.texto, "[Containments][%d][General]" % containment)
            m = re.search(r"(?m)^thickness=(\d+)$", general)
            self.assertIsNotNone(m, f"el panel {containment} no declara thickness")
            self.assertGreaterEqual(int(m.group(1)), minimo,
                                    f"el panel {containment} queda fino")

    def test_el_dock_es_mas_alto_que_la_barra(self):
        def grosor(c):
            general = seccion(self.texto, "[Containments][%d][General]" % c)
            m = re.search(r"(?m)^thickness=(\d+)$", general)
            return int(m.group(1)) if m else 0
        self.assertGreater(grosor(20), grosor(10), "el dock capsula tiene que ser mas alto que la barra")


class EsquinaMostrarEscritorioTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SKEL)

    def test_hay_un_panel_con_showdesktop_en_la_esquina(self):
        self.assertEqual(plugin_de(self.texto, 30, 31), "org.kde.plasma.showdesktop")
        cuerpo = seccion(self.texto, "[Containments][30]")
        self.assertIn("location=4", cuerpo)

    def test_el_panel_de_la_esquina_esta_a_la_derecha(self):
        general = seccion(self.texto, "[Containments][30][General]")
        self.assertIn("alignment=2", general)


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


class ScreenMappingTest(unittest.TestCase):
    """La tabla de mapeo tiene que estar y con el formato correcto.

    Medido en el run 49435498680: sin [ScreenMapping] Plasma dibuja los
    containments 1, 10, 20 y 30 ENCIMADOS en la pantalla 0 (varias barras y
    docks superpuestos y la tarjeta del asistente repetida).
    Y en el run 49426977986 un screenMapping mal armado
    ("0;0;0;1;0;10;...") dejo el escritorio sin ningun panel: la clave es una
    lista PLANA de pares containment;pantalla.
    """

    def setUp(self):
        self.texto = leer(SKEL)

    def test_la_tabla_de_mapeo_existe(self):
        self.assertIn("[ScreenMapping]", self.texto)

    def test_la_tabla_mapea_los_cuatro_containments_a_la_pantalla_0(self):
        cuerpo = seccion(self.texto, "[ScreenMapping]")
        self.assertIn("screenMapping=1;0;10;0;20;0;30;0;", cuerpo)

    def test_la_tabla_tiene_pares_completos(self):
        cuerpo = seccion(self.texto, "[ScreenMapping]").strip()
        valor = [l for l in cuerpo.splitlines() if l.startswith("screenMapping=")][0]
        valor = valor.split("=", 1)[1]
        self.assertTrue(valor.endswith(";"), "la lista de pares termina en ;")
        partes = [p for p in valor.split(";") if p]
        self.assertEqual(len(partes) % 2, 0, "tiene que ser una lista de pares")
        containments = {partes[i] for i in range(0, len(partes), 2)}
        self.assertEqual(containments, {"1", "10", "20", "30"})

    def test_los_cuatro_containments_siguen_en_el_archivo(self):
        texto = leer(SKEL)
        for c in (1, 10, 20, 30):
            self.assertIn("[Containments][%d]" % c, texto)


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
    def test_skel_y_root_no_divergen(self):
        self.assertEqual(leer(SKEL), leer(ROOT),
                         "el escritorio del live (root) y del usuario nuevo deben ser el mismo")

    def test_hay_un_solo_panel_arriba(self):
        self.assertEqual(len(re.findall(r"(?m)^location=3$", leer(SKEL))), 1)

    def test_el_esquema_de_color_es_el_neon(self):
        esquema = leer(AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors")
        self.assertIn("Name=ORION Glass", esquema)
        self.assertIn("DecorationFocus=56,189,248", esquema)
        self.assertIn("BackgroundNormal=9,14,32", esquema)


if __name__ == "__main__":
    unittest.main()
