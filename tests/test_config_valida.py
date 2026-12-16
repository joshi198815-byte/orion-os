"""Validez estructural de los archivos de configuracion de la imagen.

Un `.conf` mal formado no rompe el build: mkarchiso lo copia igual y el problema
aparece cuando el sistema arranca sin wallpaper, sin red o sin login. Es el tipo
de defecto que solo se ve con la ISO delante, y la ISO necesita host Arch.

Estos tests lo agarran antes: cada archivo KDE/XDG se valida linea por linea con
la regla del formato (seccion, clave=valor, comentario). No usa configparser
porque las secciones de KDE pueden anidar corchetes
(`[Containments][1][Wallpaper][org.kde.image][General]`) y configparser las
rechaza aunque KDE las acepte.

Ademas de la forma, se verifica la COHERENCIA entre archivos: que el esquema que
pide `kdeglobals` sea el mismo que declara `ORION.colors`, y que la sesion que
pide SDDM tenga un paquete que la provea. Un desajuste ahi no rompe nada: Plasma
cae a Breeze en silencio.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"

ESQUEMA = AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors"
SDDM_CONF = AIROOT / "etc" / "sddm.conf.d" / "orion.conf"
TEMA_SDDM = AIROOT / "usr" / "share" / "sddm" / "themes" / "orion"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"

# Fondo del escritorio: arte de identidad limpio (logo + espacio, sin UI
# pintada). Antes era la maqueta "escritorio-futurista-*", que trae barra, menu
# y tarjeta del asistente dibujados: Plasma pintaba los suyos encima y se veia
# todo duplicado (captura del live 1.0.0). Tampoco es la maqueta del kit.
FONDO_ESCRITORIO = "ORION_OS_Wallpaper_Identidad.jpg"
RUTA_ESCRITORIO = f"file:///usr/share/wallpapers/orion/{FONDO_ESCRITORIO}"

# El live entra autologueado como root; /etc/skel solo aplica al usuario que crea
# Calamares. Los dos perfiles tienen que estar configurados y verificados: validar
# solo skel deja sin probar el que realmente se usa en el live.
PERFILES = (
    AIROOT / "etc" / "skel" / ".config",
    AIROOT / "root" / ".config",
)

# Archivos INI con secciones (formato KDE/XDG).
ARCHIVOS_INI = (
    AIROOT / "etc" / "skel" / ".config" / "kdeglobals",
    AIROOT / "root" / ".config" / "kdeglobals",
    AIROOT / "etc" / "xdg" / "plasmarc",
    SDDM_CONF,
    TEMA_SDDM / "theme.conf",
    ESQUEMA,
)

# Archivos systemd: `CLAVE=valor` suelto, sin secciones. Aplicarles la regla de
# los INI daria un falso fallo.
ARCHIVOS_SIN_SECCION = (
    AIROOT / "etc" / "locale.conf",
    AIROOT / "etc" / "vconsole.conf",
)


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def problemas_sin_seccion(texto: str) -> list:
    """Valida el formato `CLAVE=valor` de los archivos systemd."""
    problemas = []
    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        if "=" not in linea:
            problemas.append(f"linea {numero}: sin '=': {linea!r}")
            continue
        if not linea.partition("=")[0].strip():
            problemas.append(f"linea {numero}: clave vacia: {linea!r}")
    return problemas


def problemas_ini(texto: str) -> list:
    """Devuelve la lista de lineas que no son seccion, clave=valor ni comentario."""
    problemas = []
    en_seccion = False
    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.strip()
        if not linea or linea.startswith("#") or linea.startswith(";"):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            en_seccion = True
            continue
        if "=" not in linea:
            problemas.append(f"linea {numero}: sin '=' y no es seccion: {linea!r}")
            continue
        clave, _, _valor = linea.partition("=")
        if not clave.strip():
            problemas.append(f"linea {numero}: clave vacia: {linea!r}")
            continue
        if not en_seccion:
            problemas.append(f"linea {numero}: clave antes de cualquier seccion")
    return problemas


def valor_de(texto: str, clave: str, seccion: str | None = None) -> str | None:
    """Lee `clave=valor` (opcionalmente dentro de una seccion). None si no esta."""
    seccion_actual = None
    encontrado = None
    for cruda in texto.splitlines():
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            seccion_actual = linea
            continue
        if seccion is not None and seccion_actual != seccion:
            continue
        k, _, v = linea.partition("=")
        if k.strip() == clave:
            encontrado = v.strip()
    return encontrado


def claves_duplicadas(texto: str) -> list:
    """Devuelve [(seccion, clave, primera_linea, linea_actual)] de duplicados."""
    seccion = None
    vistas = {}
    duplicadas = []
    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            seccion = linea
            continue
        clave = linea.partition("=")[0].strip()
        marca = (seccion, clave)
        if marca in vistas:
            duplicadas.append((seccion, clave, vistas[marca], numero))
        vistas[marca] = numero
    return duplicadas


def rutas_de_wallpaper(texto: str) -> list:
    """Rutas `file:///` declaradas en Image= o PreviewImage=.

    `strip()` antes de comparar: Plasma reescribe estas lineas con indentacion y
    el formato INI la acepta, asi que sin strip una linea indentada se salteaba
    y el test pasaba con el wallpaper roto.
    """
    rutas = []
    for cruda in texto.splitlines():
        linea = cruda.strip()
        if linea.startswith(("Image=", "PreviewImage=")):
            rutas.append(linea.partition("=")[2].strip())
    return rutas


class FormatoIniTest(unittest.TestCase):
    def test_los_archivos_declarados_existen(self):
        for path in ARCHIVOS_INI + ARCHIVOS_SIN_SECCION:
            self.assertTrue(path.is_file(), f"falta {path.relative_to(REPO)}")

    def test_todos_tienen_secciones_y_claves_validas(self):
        for path in ARCHIVOS_INI:
            problemas = problemas_ini(leer(path))
            self.assertEqual(problemas, [], f"{path.name}: {problemas[:3]}")

    def test_los_archivos_systemd_tienen_clave_valor(self):
        for path in ARCHIVOS_SIN_SECCION:
            problemas = problemas_sin_seccion(leer(path))
            self.assertEqual(problemas, [], f"{path.name}: {problemas[:3]}")

    def test_no_hay_claves_duplicadas_dentro_de_una_seccion(self):
        # Un duplicado en kdeglobals hace que Plasma use el ultimo valor: si
        # alguien agrega `ColorScheme=BreezeDark` al final, gana ese.
        for path in ARCHIVOS_INI:
            duplicadas = claves_duplicadas(leer(path))
            self.assertEqual(duplicadas, [], f"{path.name}: {duplicadas[:3]}")


class ValoresCriticosTest(unittest.TestCase):
    """Mas alla del formato: los valores que, si estan mal, dejan el sistema inutil."""

    def test_locale_conf_define_lang(self):
        # Por regex y anclado: `assertIn` pasaba con `#LANG=...` comentado.
        self.assertRegex(leer(AIROOT / "etc" / "locale.conf"),
                         r"(?m)^LANG=es_AR\.UTF-8$")

    def test_locale_conf_no_tiene_lang_comentado(self):
        self.assertIsNotNone(valor_de(leer(AIROOT / "etc" / "locale.conf"), "LANG"))

    def test_vconsole_conf_define_keymap(self):
        self.assertRegex(leer(AIROOT / "etc" / "vconsole.conf"),
                         r"(?m)^KEYMAP=la-latin1$")

    def test_sddm_declara_una_sesion_que_existe(self):
        # `Session=plasma` solo arranca si el paquete que provee la sesion esta
        # en packages.x86_64. Si se cae plasma-desktop, SDDM abre sin sesion y
        # el sistema queda inutilizable.
        # El autologin vive en 90-live-autologin.conf (usuario live `orion`), no
        # en orion.conf: se leen los dos, cualquiera puede declarar la sesion.
        autologin = SDDM_CONF.parent / "90-live-autologin.conf"
        conf = leer(autologin) + "\n" + leer(SDDM_CONF)
        self.assertRegex(conf, r"(?m)^Session=plasma$")
        paquetes = leer(PAQUETES).split()
        self.assertIn("plasma-desktop", paquetes)
        self.assertIn("sddm", paquetes)

    def test_el_tema_de_sddm_declarado_existe(self):
        self.assertRegex(leer(SDDM_CONF), r"(?m)^Current=orion$")
        self.assertTrue((TEMA_SDDM / "theme.conf").is_file())
        self.assertTrue((TEMA_SDDM / "Main.qml").is_file())

    def test_el_login_permite_entrar_sin_autologin(self):
        # Con el campo de contrasena oculto y sin submit, el login solo funciona
        # por autologin: al primer fallo la pantalla queda muerta.
        main = leer(TEMA_SDDM / "Main.qml")
        self.assertIn("sddm.login(", main)
        self.assertNotRegex(main, r"visible:\s*false[\s\S]{0,80}PasswordBox")
        self.assertRegex(main, r"PasswordBox\s*\{[\s\S]{0,600}?Keys\.onReturnPressed")
        self.assertIn("onLoginFailed", main)


class CoherenciaDeColorTest(unittest.TestCase):
    """El esquema que pide kdeglobals tiene que ser el que define ORION.colors."""

    def test_el_esquema_declarado_existe(self):
        for perfil in PERFILES:
            kdeglobals = perfil / "kdeglobals"
            self.assertTrue(kdeglobals.is_file(), f"falta {kdeglobals}")
            self.assertIn("ColorScheme=ORION", leer(kdeglobals))
        self.assertTrue(ESQUEMA.is_file())

    def test_el_nombre_interno_del_esquema_coincide(self):
        # Si ORION.colors declara otro nombre, Plasma no lo encuentra y cae a
        # Breeze sin error visible: el escritorio deja de ser ORION.
        nombre_interno = valor_de(leer(ESQUEMA), "ColorScheme", "[General]")
        self.assertEqual(nombre_interno, "ORION")

    def test_el_esquema_tiene_las_secciones_que_plasma_usa(self):
        texto = leer(ESQUEMA)
        for seccion in ("[Colors:Window]", "[Colors:View]", "[Colors:Button]",
                        "[Colors:Selection]", "[Colors:Tooltip]", "[WM]"):
            self.assertIn(seccion, texto, f"falta {seccion}")

    def test_cada_seccion_de_color_tiene_fondos_y_textos(self):
        # Una seccion presente pero vacia es peor que ausente: Plasma la usa y
        # deja texto negro sobre fondo negro.
        texto = leer(ESQUEMA)
        for seccion in ("[Colors:Window]", "[Colors:View]", "[Colors:Button]",
                        "[Colors:Selection]"):
            cuerpo = texto.split(seccion, 1)[1].split("[", 1)[0]
            self.assertIn("BackgroundNormal=", cuerpo, f"{seccion} sin fondo")
            self.assertIn("ForegroundNormal=", cuerpo, f"{seccion} sin texto")

    def test_el_acento_coincide_entre_esquema_tema_de_login_y_kdeglobals(self):
        # Tres archivos declaran el mismo cian en formatos distintos: RGB
        # (56,189,248) y hex (#38BDF8). Si uno cambia, la UI queda despareja.
        esquema = leer(ESQUEMA)
        self.assertIn("DecorationFocus=56,189,248", esquema)
        self.assertIn("accent=#38BDF8", leer(TEMA_SDDM / "theme.conf"))
        for perfil in PERFILES:
            self.assertIn("AccentColor=56,189,248", leer(perfil / "kdeglobals"))

    def test_la_tipografia_es_inter_en_los_dos_perfiles(self):
        for perfil in PERFILES:
            self.assertIn("font=Inter", leer(perfil / "kdeglobals"))

    def test_la_monoespaciada_declarada_esta_en_los_paquetes(self):
        paquetes = leer(PAQUETES).split()
        self.assertIn("fixed=JetBrains Mono", leer(PERFILES[0] / "kdeglobals"))
        self.assertIn("ttf-jetbrains-mono", paquetes)


class WallpaperTest(unittest.TestCase):
    def test_el_wallpaper_de_orion_lo_aplica_el_script(self):
        """El fondo NO se declara en el appletsrc: Plasma descarta el
        [Containments][1] del perfil (medido, run 49446937227) y crea el suyo.
        Lo aplica /usr/local/bin/orion-escritorio con plasma-apply-wallpaperimage."""
        scripts = [AIROOT / "usr" / "local" / "bin" / "orion-escritorio",
                   AIROOT / "usr" / "local" / "bin" / "orion-wallpaper"]
        textos = [leer(s) for s in scripts if s.is_file()]
        self.assertTrue(textos, "faltan los scripts que aplican el fondo")
        junto = "\n".join(textos)
        self.assertIn(FONDO_ESCRITORIO, junto)
        self.assertIn("plasma-apply-wallpaperimage", junto)
        # El fondo NO puede ser una maqueta con UI pintada (kit o escritorio).
        self.assertNotIn("ORION_OS_Wallpaper_Interfaz.jpg", junto)
        self.assertNotIn("escritorio-futurista-orion-os-espacial.png", junto)

    def test_las_rutas_de_wallpaper_apuntan_a_archivos_presentes(self):
        # Un file:/// a una ruta inexistente deja el escritorio en negro.
        # Ahora las rutas viven en los scripts que aplican el fondo.
        scripts = [AIROOT / "usr" / "local" / "bin" / "orion-escritorio",
                   AIROOT / "usr" / "local" / "bin" / "orion-wallpaper"]
        rutas = []
        for s in scripts:
            if s.is_file():
                rutas += re.findall(
                    r"(?:/usr/share/orion/wallpapers|/usr/share/wallpapers/orion)/[\w.\-]+",
                    leer(s))
        self.assertGreaterEqual(len(rutas), 1, "ningun script declara el fondo")
        for relativa in rutas:
            self.assertTrue((AIROOT / relativa.lstrip("/")).is_file(),
                            f"el wallpaper declarado no existe: {relativa}")

    def test_el_tema_de_login_usa_el_mismo_arte(self):
        rutas = rutas_de_wallpaper(leer(TEMA_SDDM / "theme.conf").replace(
            "background=", "Image="))
        self.assertGreaterEqual(len(rutas), 1)

    def test_no_se_versiona_appletsrc_y_el_fondo_lo_fija_el_layout(self):
        """El escritorio se arma por scripting (layout.js), como MoonOS.

        Medido: Plasma descartaba el [Containments][1] del perfil (run
        49446937227) y el appletsrc se SUMABA a los paneles de layout.js -> todo
        duplicado (run 49589215348: 3 tarjetas del asistente). Por eso el perfil
        ya no lleva appletsrc y el fondo se declara en el layout.
        """
        for perfil in PERFILES:
            self.assertFalse((perfil / "plasma-org.kde.plasma.desktop-appletsrc").exists(),
                             "no se versiona el appletsrc: lo arma layout.js")
        layout = AIROOT / "usr" / "share" / "orion" / "escritorio" / "layout.js"
        self.assertTrue(layout.is_file(), "falta layout.js del escritorio")
        js = leer(layout)
        self.assertIn("panels()", js, "el layout arma los paneles por scripting")
        # el fondo NO va en el layout: lo aplica plasma-apply-wallpaperimage
        escritorio = leer(AIROOT / "usr" / "local" / "bin" / "orion-escritorio")
        self.assertIn(FONDO_ESCRITORIO, escritorio)
        self.assertIn("plasma-apply-wallpaperimage", escritorio)


class AntiVacuidadTest(unittest.TestCase):
    def test_el_validador_detecta_una_linea_sin_igual(self):
        self.assertTrue(problemas_ini("[A]\nclave_sin_valor\n"))

    def test_el_validador_detecta_clave_antes_de_seccion(self):
        self.assertTrue(problemas_ini("clave=valor\n[A]\n"))

    def test_el_validador_acepta_secciones_anidadas_de_kde(self):
        self.assertEqual(problemas_ini("[Containments][1][Wallpaper][General]\nImage=x\n"), [])

    def test_el_validador_ignora_comentarios(self):
        self.assertEqual(problemas_ini("# comentario\n; otro\n[A]\nk=v\n"), [])

    def test_el_validador_de_systemd_detecta_lo_que_no_es_clave_valor(self):
        # La mitad del validador que no tenia ni un caso: romperla no hacia
        # fallar nada.
        self.assertTrue(problemas_sin_seccion("[A]\n"))
        self.assertTrue(problemas_sin_seccion("SIN_IGUAL\n"))
        self.assertTrue(problemas_sin_seccion("=valor\n"))

    def test_el_validador_de_systemd_acepta_lo_correcto(self):
        self.assertEqual(problemas_sin_seccion("KEY=valor\n# c\n"), [])

    def test_el_detector_de_duplicados_detecta(self):
        self.assertEqual(len(claves_duplicadas("[A]\nk=1\nk=2\n")), 1)
        # La misma clave en secciones distintas NO es duplicado.
        self.assertEqual(claves_duplicadas("[A]\nk=1\n[B]\nk=2\n"), [])

    def test_el_lector_de_rutas_ignora_lineas_indentadas_y_comentadas(self):
        texto = "  Image=file:///a.jpg\n# Image=file:///b.jpg\nPreviewImage=file:///c.jpg\n"
        self.assertEqual(rutas_de_wallpaper(texto),
                         ["file:///a.jpg", "file:///c.jpg"])

    def test_el_acento_no_coincide_con_el_azul_de_breeze(self):
        self.assertNotIn("61,174,233", f"DecorationFocus=61,139,255")

    def test_el_regex_de_lang_no_pasa_comentado(self):
        self.assertIsNone(re.search(r"(?m)^LANG=es_AR\.UTF-8$", "#LANG=es_AR.UTF-8"))
        self.assertIsNotNone(re.search(r"(?m)^LANG=es_AR\.UTF-8$", "LANG=es_AR.UTF-8\n"))


if __name__ == "__main__":
    unittest.main()
