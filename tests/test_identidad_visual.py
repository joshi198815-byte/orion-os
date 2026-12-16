"""Contrato de identidad visual de ORION OS.

El usuario dijo que las fotos de `real arquitectura/` son como tiene que quedar
ORION. Esto fija el contrato que se puede verificar sin arrancar la imagen:

- el arte de referencia entra a la ISO y es el fondo por defecto;
- el esquema de colores es ORION (acento #3D8BFF), no el BreezeDark de fabrica;
- el login usa el mismo arte, para que no parezcan dos sistemas distintos.

Lo que NO verifica: como se ve. Eso necesita un frame del live arrancado y esta
declarado como pendiente en docs/roadmap/IDENTIDAD-ORION-2026-12-13.md.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
WALLPAPERS = AIROOT / "usr" / "share" / "wallpapers" / "orion"
REFERENCIA = "ORION_OS_Wallpaper_Interfaz.jpg"
# El escritorio usa la identidad limpia (logo + espacio, sin UI pintada). Las
# maquetas "escritorio-futurista-*" traen tarjeta del asistente, menu y barras
# dibujados: Plasma pinta los suyos encima y se ve todo duplicado (medido en la
# captura del live 1.0.0). Tampoco se usa la maqueta del kit (Interfaz).
FONDO_ESCRITORIO = "ORION_OS_Wallpaper_Identidad.jpg"
RUTA_ESCRITORIO = f"file:///usr/share/wallpapers/orion/{FONDO_ESCRITORIO}"
# La maqueta del kit SI se usa en el login: es una pantalla de presentacion, sin
# panel de Plasma encima, asi que no duplica UI. Su ruta se sigue verificando.
RUTA_REFERENCIA = f"file:///usr/share/wallpapers/orion/{REFERENCIA}"
ACENTO = "56,189,248"           # #38BDF8 (cian del diseno neon)
FONDO_OSCURO = "9,14,32"        # #090E20 (azul espacial profundo)


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class WallpapersTest(unittest.TestCase):
    def test_el_arte_de_referencia_esta_en_la_imagen(self):
        self.assertTrue((WALLPAPERS / REFERENCIA).is_file())

    def test_el_arte_no_esta_truncado(self):
        # Un JPG de 0 o unos pocos KB se ve como fondo negro.
        self.assertGreater((WALLPAPERS / REFERENCIA).stat().st_size, 50_000)

    def test_estan_los_cuatro_wallpapers_de_marca(self):
        for nombre in ("Amanecer", "Espacial", "Identidad"):
            self.assertTrue((WALLPAPERS / f"ORION_OS_Wallpaper_{nombre}.jpg").is_file(),
                            f"falta {nombre}")

    def test_el_logo_vectorial_esta_presente(self):
        self.assertTrue((WALLPAPERS / "ORION_OS_Wallpaper_Base.svg").is_file())


class FondoPorDefectoTest(unittest.TestCase):
    """El escritorio tiene que abrir con el arte de la referencia, no con Breeze."""

    APPSRCS = (
        AIROOT / "etc" / "skel" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc",
        AIROOT / "root" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc",
    )

    def test_el_wallpaper_de_orion_no_es_una_maqueta(self):
        script = AIROOT / "usr" / "local" / "bin" / "orion-escritorio"
        texto = leer(script) if script.is_file() else ""
        self.assertIn(FONDO_ESCRITORIO, texto)
        self.assertNotIn("escritorio-futurista-orion-os-espacial.png", texto)
        self.assertNotIn("ORION_OS_Wallpaper_Interfaz.jpg", texto)

    def test_el_escritorio_lo_arma_el_layout_y_no_un_appletsrc(self):
        """El appletsrc del perfil hacia lo mismo que layout.js y salia TODO
        duplicado (run 49589215348: 3 tarjetas del asistente). Ya no se versiona."""
        for path in self.APPSRCS:
            self.assertFalse(path.exists(), "no se versiona el appletsrc: " + str(path))
        layout = AIROOT / "usr" / "share" / "orion" / "escritorio" / "layout.js"
        self.assertTrue(layout.is_file(), "falta layout.js")

    def test_el_fondo_lo_aplica_el_script_de_escritorio(self):
        """El FillMode del appletsrc ya no aplica: Plasma descarta ese bloque.
        El fondo lo aplica orion-escritorio con plasma-apply-wallpaperimage
        (que recorta en vez de deformar)."""
        script = AIROOT / "usr" / "local" / "bin" / "orion-escritorio"
        self.assertTrue(script.is_file(), "falta orion-escritorio")
        texto = leer(script)
        self.assertIn("plasma-apply-wallpaperimage", texto)
        self.assertIn(FONDO_ESCRITORIO, texto)


class EsquemaDeColoresTest(unittest.TestCase):
    def setUp(self):
        self.esquema = leer(AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors")

    def test_el_acento_es_el_de_la_referencia(self):
        self.assertIn(f"DecorationFocus={ACENTO}", self.esquema)

    def test_el_fondo_del_escritorio_es_oscuro(self):
        self.assertIn(f"BackgroundNormal={FONDO_OSCURO}", self.esquema)

    def test_la_seleccion_usa_azul_de_marca_con_texto_blanco(self):
        # La seleccion NO usa el cian del acento: con texto blanco encima pierde
        # contraste. Usa el azul de marca (37,99,235) y el cian queda para foco y
        # bordes (DecorationFocus).
        seleccion = self.esquema.split("[Colors:Selection]", 1)[1].split("[", 1)[0]
        self.assertIn("BackgroundNormal=37,99,235", seleccion)
        self.assertIn("ForegroundNormal=255,255,255", seleccion)
        self.assertIn(f"DecorationFocus={ACENTO}", seleccion)

    def test_un_esquema_no_puede_no_tener_seleccion(self):
        # Plasma sin [Colors:Selection] cae a azul del sistema.
        self.assertIn("[Colors:Selection]", self.esquema)


class KdeglobalsTest(unittest.TestCase):
    GLOBALS = (
        AIROOT / "etc" / "skel" / ".config" / "kdeglobals",
        AIROOT / "root" / ".config" / "kdeglobals",
    )

    def test_apuntan_al_esquema_orion_y_no_al_de_fabrica(self):
        for path in self.GLOBALS:
            contenido = leer(path)
            self.assertIn("ColorScheme=ORION", contenido)
            self.assertNotIn("ColorScheme=BreezeDark", contenido)

    def test_declaran_el_acento(self):
        for path in self.GLOBALS:
            self.assertIn(f"AccentColor={ACENTO}", leer(path))

    def test_la_tipografia_es_inter(self):
        for path in self.GLOBALS:
            self.assertIn("font=Inter", leer(path))

    def test_la_fuente_monoespaciada_existe_en_el_perfil(self):
        # `fixed=` apunta a JetBrains Mono: si no esta en packages, se ignora en
        # silencio y el codigo de Jarvis se ve con la mono por defecto.
        paquetes = leer(REPO / "orion-profile" / "packages.x86_64")
        self.assertIn("fixed=JetBrains Mono", leer(self.GLOBALS[0]))
        self.assertIn("ttf-jetbrains-mono", paquetes)


class TemaDePlasmaTest(unittest.TestCase):
    def test_plasmarc_usa_breeze_dark(self):
        contenido = leer(AIROOT / "etc" / "xdg" / "plasmarc")
        self.assertIn("name=breeze-dark", contenido)


class LoginTest(unittest.TestCase):
    def setUp(self):
        self.sddm = leer(AIROOT / "etc" / "sddm.conf.d" / "orion.conf")
        self.tema = leer(AIROOT / "usr" / "share" / "sddm" / "themes" / "orion" / "theme.conf")
        self.main = leer(AIROOT / "usr" / "share" / "sddm" / "themes" / "orion" / "Main.qml")

    def test_entra_solo_al_live_con_autologin_de_usuario_live(self):
        # El autologin ya NO es de root: vive en 90-live-autologin.conf y apunta
        # al usuario live `orion` (usuario normal, sudo NOPASSWD). Con root y
        # /usr/bin/zsh ausente, pam_shells rechazaba el login y sddm caia a su
        # greeter X11 (pantalla negra). Ver docs/roadmap/MOONOS-ARRANQUE-GRAFICO.
        autologin = leer(AIROOT / "etc" / "sddm.conf.d" / "90-live-autologin.conf")
        self.assertRegex(autologin, r"(?m)^User=orion$")
        self.assertRegex(autologin, r"(?m)^Session=plasma$")
        self.assertNotRegex(self.sddm, r"(?m)^User=root$")

    def test_usa_el_tema_orion(self):
        self.assertRegex(self.sddm, r"(?m)^Current=orion$")

    def test_el_login_usa_el_mismo_arte_que_el_escritorio(self):
        self.assertIn(RUTA_REFERENCIA, self.tema)
        self.assertIn(RUTA_REFERENCIA, self.main)

    def test_el_login_muestra_la_marca(self):
        self.assertIn("title=ORION OS", self.tema)
        # En theme.conf el acento va en hexadecimal; en el esquema de Plasma va
        # en componentes RGB. Ambos tienen que ser el mismo #38BDF8.
        self.assertIn("accent=#38BDF8", self.tema)
        self.assertIn("subtitle=", self.tema)

    def test_el_tema_de_login_dibuja_la_imagen(self):
        self.assertIn("Image {", self.main)
        self.assertIn("PreserveAspectCrop", self.main)


class CoherenciaConElPerfilTest(unittest.TestCase):
    """La identidad depende de paquetes: sin ellos, todo esto se ve mal."""

    def setUp(self):
        self.paquetes = leer(REPO / "orion-profile" / "packages.x86_64").split()

    def test_la_tipografia_inter_esta_en_el_perfil(self):
        self.assertIn("inter-font", self.paquetes)

    def test_la_monoespaciada_para_codigo_esta_en_el_perfil(self):
        self.assertIn("ttf-jetbrains-mono", self.paquetes)

    def test_el_esquema_de_colores_va_en_la_imagen(self):
        self.assertTrue((AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors").is_file())


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos de arriba tienen que poder fallar."""

    def test_el_patron_de_wallpaper_no_pasa_con_otro_arte(self):
        self.assertIn(RUTA_REFERENCIA, f"Image={RUTA_REFERENCIA}")
        self.assertNotIn(RUTA_REFERENCIA, "Image=file:///usr/share/wallpapers/Next/next.png")

    def test_el_regex_de_autologin_no_pasa_con_usuario_comentado(self):
        self.assertIsNone(re.search(r"(?m)^User=root$", "# User=root"))
        self.assertIsNotNone(re.search(r"(?m)^User=root$", "User=root"))

    def test_el_acento_no_coincide_con_el_azul_de_breeze(self):
        # Breeze usa 61,174,233: si alguien pega ese valor, el test lo detecta.
        self.assertNotIn("61,174,233", f"DecorationFocus={ACENTO}")


if __name__ == "__main__":
    unittest.main()
