"""Contrato de video de ORION: el escritorio tiene que PINTAR sin GPU.

Origen de estos tests
---------------------
Medido en QEMU con `-vga std` y sin GPU: sddm quedaba `active`, la resolucion
pasaba a 1280x800 y la captura daba **un solo color** (COLORES=1). El escritorio
arrancaba y no podia dibujar.

Causa raiz: sddm en Plasma 6 levanta `kwin_wayland` como greeter, y KWin no logra
inicializar OpenGL por hardware. `LIBGL_ALWAYS_SOFTWARE` en `/etc/environment` no
alcanza porque el compositor del greeter se inicializa antes de que la sesion
aplique ese entorno.

Las cuatro correcciones que se fijan aca:
  1. `sddm` con `DisplayServer=x11` (greeter Xorg + llvmpipe, que si pinta).
  2. `xorg-server` y `xf86-video-vesa` en el perfil (sin ellos no hay greeter X11).
  3. `kwinrc` con `Backend=Software` en `/root` Y en `/etc/skel`.
  4. `/etc/environment` con las variables de software GL.

Cada test puede fallar de verdad: los patrones se prueban negativos en
`AntiVacuidadTest`.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"

SDDM_CONF = AIROOT / "etc" / "sddm.conf.d" / "orion.conf"
ENVIRONMENT = AIROOT / "etc" / "environment"
KWINRC_LIVE = AIROOT / "root" / ".config" / "kwinrc"
KWINRC_SKEL = AIROOT / "etc" / "skel" / ".config" / "kwinrc"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def valor_de(texto: str, clave: str, seccion: str | None = None) -> str | None:
    """Lee `clave=valor`, opcionalmente dentro de una seccion INI."""
    actual = None
    encontrado = None
    for cruda in texto.splitlines():
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            actual = linea
            continue
        if seccion is not None and actual != seccion:
            continue
        k, _, v = linea.partition("=")
        if k.strip() == clave:
            encontrado = v.strip()
    return encontrado


class GreeterX11Test(unittest.TestCase):
    """El greeter tiene que ser X11: Wayland no pinta sin GPU."""

    def setUp(self):
        self.conf = leer(SDDM_CONF)

    def test_declara_display_server_x11(self):
        # Sin esto sddm usa kwin_wayland como greeter y la pantalla queda negra.
        self.assertEqual(valor_de(self.conf, "DisplayServer"), "x11")

    def test_no_declara_wayland(self):
        self.assertNotEqual(valor_de(self.conf, "DisplayServer"), "wayland")

    def test_mantiene_autologin_de_root_en_el_live(self):
        # El live no tiene usuario creado y root no tiene contrasena: sin
        # autologin la pantalla de login es un muro.
        self.assertEqual(valor_de(self.conf, "User", "[Autologin]"), "root")
        self.assertEqual(valor_de(self.conf, "Session", "[Autologin]"), "plasma")

    def test_prohibe_escuchar_x11_en_la_red(self):
        # `-nolisten tcp` evita exponer Xorg al exterior en una distro live.
        self.assertIn("-nolisten tcp", self.conf)


class PaquetesDeVideoTest(unittest.TestCase):
    def setUp(self):
        self.paquetes = [
            linea.strip()
            for linea in leer(PAQUETES).splitlines()
            if linea.strip() and not linea.strip().startswith("#")
        ]

    def test_trae_el_servidor_x(self):
        # Sin xorg-server el greeter X11 no arranca: el sistema quedaria SIN
        # login, que es peor que el bug que se esta arreglando.
        self.assertIn("xorg-server", self.paquetes)

    def test_trae_driver_de_video_por_software(self):
        self.assertIn("xf86-video-vesa", self.paquetes)

    def test_trae_mesa_para_llvmpipe(self):
        self.assertIn("mesa", self.paquetes)

    def test_no_hay_paquetes_duplicados(self):
        # Un duplicado hace fallar la resolucion de pacman en el chroot.
        duplicados = {p for p in self.paquetes if self.paquetes.count(p) > 1}
        self.assertEqual(duplicados, set(), f"duplicados: {sorted(duplicados)}")


class KwinSoftwareTest(unittest.TestCase):
    """El compositor tiene que usar software en AMBOS perfiles."""

    def test_el_live_usa_backend_software(self):
        # El live entra como root: sin este archivo la sesion viva intenta
        # OpenGL por hardware y queda en negro.
        self.assertEqual(valor_de(leer(KWINRC_LIVE), "Backend", "[Compositing]"),
                         "Software")

    def test_el_usuario_nuevo_usa_backend_software(self):
        self.assertEqual(valor_de(leer(KWINRC_SKEL), "Backend", "[Compositing]"),
                         "Software")

    def test_el_compositor_esta_habilitado(self):
        # Backend=Software con compositing apagado no dibuja nada.
        for ruta in (KWINRC_LIVE, KWINRC_SKEL):
            self.assertEqual(valor_de(leer(ruta), "Enabled", "[Compositing]"), "true",
                             f"{ruta.name} sin Enabled=true")

    def test_no_queda_el_backend_por_hardware(self):
        for ruta in (KWINRC_LIVE, KWINRC_SKEL):
            self.assertNotEqual(valor_de(leer(ruta), "Backend", "[Compositing]"),
                                "OpenGL", f"{ruta.name} sigue en OpenGL")


class EntornoSoftwareTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(ENVIRONMENT)

    def test_fuerza_software_gl(self):
        self.assertRegex(self.texto, r"(?m)^LIBGL_ALWAYS_SOFTWARE=1$")

    def test_usa_llvmpipe(self):
        self.assertRegex(self.texto, r"(?m)^GALLIUM_DRIVER=llvmpipe$")

    def test_backend_de_qt_por_software(self):
        self.assertRegex(self.texto, r"(?m)^QT_QUICK_BACKEND=software$")

    def test_ninguna_variable_queda_comentada(self):
        # Un `#LIBGL_ALWAYS_SOFTWARE=1` se veria igual al ojo y no haria nada.
        for clave in ("LIBGL_ALWAYS_SOFTWARE", "GALLIUM_DRIVER", "QT_QUICK_BACKEND"):
            self.assertIsNotNone(valor_de(self.texto, clave),
                                 f"{clave} no esta activa")


class CoherenciaTest(unittest.TestCase):
    """Las piezas tienen que encajar: X11 + Xorg + software, o nada funciona."""

    def test_si_el_greeter_es_x11_el_perfil_trae_xorg(self):
        paquetes = leer(PAQUETES)
        if valor_de(leer(SDDM_CONF), "DisplayServer") == "x11":
            self.assertIn("xorg-server", paquetes,
                          "greeter X11 sin xorg-server: quedaria sin login")

    def test_los_dos_perfiles_tienen_la_misma_configuracion_de_compositor(self):
        live = valor_de(leer(KWINRC_LIVE), "Backend", "[Compositing]")
        skel = valor_de(leer(KWINRC_SKEL), "Backend", "[Compositing]")
        self.assertEqual(live, skel, "live y usuario nuevo verian distinto")


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos tienen que poder fallar."""

    def test_el_lector_no_confunde_una_clave_comentada(self):
        self.assertIsNone(valor_de("#DisplayServer=x11", "DisplayServer"))
        self.assertEqual(valor_de("DisplayServer=x11", "DisplayServer"), "x11")

    def test_el_lector_respeta_la_seccion(self):
        texto = "[A]\nUser=root\n[B]\nUser=otro\n"
        self.assertEqual(valor_de(texto, "User", "[A]"), "root")
        self.assertEqual(valor_de(texto, "User", "[B]"), "otro")

    def test_el_patron_de_environment_no_pasa_comentado(self):
        self.assertIsNone(re.search(r"(?m)^LIBGL_ALWAYS_SOFTWARE=1$",
                                    "#LIBGL_ALWAYS_SOFTWARE=1"))
        self.assertIsNotNone(re.search(r"(?m)^LIBGL_ALWAYS_SOFTWARE=1$",
                                       "LIBGL_ALWAYS_SOFTWARE=1\n"))

    def test_backend_software_es_distinto_de_opengl(self):
        self.assertNotEqual("Software", "OpenGL")


if __name__ == "__main__":
    unittest.main()
