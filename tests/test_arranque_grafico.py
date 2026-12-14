"""Contrato de arranque grafico de ORION (las 4 correcciones de video).

Cada caso corresponde a un defecto REAL medido en QEMU, no a una precaucion
teorica. Si alguno se rompe, la ISO arranca en consola de texto o muestra una
pantalla negra, y eso se descubriria recien despues de un build de 40 minutos.

Los defectos y su evidencia:

1. **sddm sin habilitar** -> arranca en `archiso login:`.
   Medido con `unsquashfs -l` sobre el squashfs: `usr/bin/sddm` y
   `99-orion.preset` presentes, `multi-user.target.wants/sddm.service` AUSENTE.
   Como los symlinks no se pueden versionar desde Windows (git: "Function not
   implemented"), el enlace lo crea `preparar.sh` en Linux y el build lo exige.

2. **Pantalla negra con sddm "activo"** -> captura de 1280x800 con 1 solo color.
   KWin intenta OpenGL por hardware, no lo consigue sin GPU y no pinta.
   Arreglo: `Backend=Software` en kwinrc (root y skel) + `/etc/environment`.

3. **Greeter Wayland** -> sddm levanta kwin_wayland como greeter y falla igual,
   antes de que la sesion aplique `/etc/environment`. Arreglo:
   `DisplayServer=x11` (sddm 0.21 lo soporta).

4. **Xorg ausente del perfil** -> con (3) el greeter no arranca: peor que el bug.
   Arreglo: `xorg-server`, `xf86-video-vesa`, `xorg-xrandr` en packages.

Y el meta-defecto: `archwsl-build.sh` NO llamaba a `preparar.sh`, asi que (1)
nunca se aplicaba aunque el script existiera. El test lo verifica explicitamente.
"""

import configparser
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
PREPARAR = REPO / "orion-profile" / "preparar.sh"
BUILD = REPO / ".jarvis" / "scripts" / "archwsl-build.sh"
SDDM_CONF = AIROOT / "etc" / "sddm.conf.d" / "orion.conf"
PRESET = AIROOT / "etc" / "systemd" / "system-preset" / "99-orion.preset"
ENVIRONMENT = AIROOT / "etc" / "environment"
KWINRC_ROOT = AIROOT / "root" / ".config" / "kwinrc"
KWINRC_SKEL = AIROOT / "etc" / "skel" / ".config" / "kwinrc"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def lineas_paquete() -> list[str]:
    """Solo lineas de paquete: los comentarios no son paquetes."""
    return [
        linea.strip()
        for linea in leer(PAQUETES).splitlines()
        if linea.strip() and not linea.strip().startswith("#")
    ]


class Defecto1SddmHabilitadoTest(unittest.TestCase):
    """sddm tiene que arrancar solo: sin esto no hay escritorio."""

    def test_el_preset_habilita_sddm(self):
        self.assertTrue(PRESET.is_file(), "falta el preset 99-orion.preset")
        self.assertRegex(leer(PRESET), r"(?m)^enable sddm\.service$")

    def test_preparar_crea_el_enlace_de_sddm(self):
        texto = leer(PREPARAR)
        self.assertIn("multi-user.target.wants", texto)
        self.assertIn("sddm.service", texto)
        # Tiene que verificar que el enlace quedo creado, no solo intentarlo.
        self.assertIn("readlink", texto)

    def test_el_build_LLAMA_a_preparar(self):
        """El meta-defecto: preparar.sh existia pero nunca se ejecutaba."""
        self.assertTrue(BUILD.is_file(), "falta archwsl-build.sh")
        texto = leer(BUILD)
        self.assertIn("preparar.sh", texto,
                      "el build no llama a preparar.sh: sddm nunca se habilita")

    def test_el_build_verifica_el_enlace_antes_de_construir(self):
        texto = leer(BUILD)
        # Buscar el enlace antes de gastar 40 minutos evita un build inutil.
        self.assertRegex(texto, r"multi-user\.target\.wants/sddm\.service")
        self.assertIn("SDDM_ENLACE", texto)

    def test_el_preset_queda_de_respaldo_para_el_sistema_instalado(self):
        # El live usa el enlace; el sistema instalado usa el preset.
        self.assertIn("getty@tty2.service", leer(PRESET))


class Defecto2RenderPorSoftwareTest(unittest.TestCase):
    """Sin GPU, KWin no pinta: la captura daba 1 solo color."""

    def test_kwinrc_del_live_usa_backend_software(self):
        self.assertTrue(KWINRC_ROOT.is_file(), "falta root/.config/kwinrc")
        texto = leer(KWINRC_ROOT)
        self.assertIn("Backend=Software", texto)
        self.assertIn("[Compositing]", texto)

    def test_kwinrc_del_usuario_nuevo_tambien(self):
        self.assertTrue(KWINRC_SKEL.is_file(), "falta etc/skel/.config/kwinrc")
        self.assertIn("Backend=Software", leer(KWINRC_SKEL))

    def test_environment_fuerza_render_por_software(self):
        self.assertTrue(ENVIRONMENT.is_file(), "falta /etc/environment")
        texto = leer(ENVIRONMENT)
        for variable in ("LIBGL_ALWAYS_SOFTWARE=1", "QT_QUICK_BACKEND=software",
                         "GALLIUM_DRIVER=llvmpipe"):
            self.assertIn(variable, texto, f"falta {variable}")


class Defecto3GreeterX11Test(unittest.TestCase):
    """kwin_wayland como greeter falla antes de leer /etc/environment."""

    def test_sddm_pide_display_x11(self):
        self.assertTrue(SDDM_CONF.is_file(), "falta orion.conf de sddm")
        self.assertRegex(leer(SDDM_CONF), r"(?m)^DisplayServer=x11$")

    def test_el_conf_sigue_siendo_ini_valido(self):
        parser = configparser.ConfigParser(strict=False)
        parser.optionxform = str
        try:
            parser.read(SDDM_CONF, encoding="utf-8")
        except configparser.Error as exc:
            self.fail(f"orion.conf invalido: {exc}")
        self.assertTrue(parser.has_section("Autologin"))
        self.assertEqual(parser.get("Autologin", "User"), "root")


class Defecto4XorgEnElPerfilTest(unittest.TestCase):
    """Con DisplayServer=x11, sin Xorg no hay login: peor que el bug."""

    def test_los_paquetes_de_x11_estan_en_el_perfil(self):
        paquetes = lineas_paquete()
        for pkg in ("xorg-server", "xf86-video-vesa", "xorg-xrandr"):
            self.assertIn(pkg, paquetes, f"falta {pkg}: el greeter X11 no arranca")

    def test_mesa_sigue_presente_para_el_render_por_software(self):
        self.assertIn("mesa", lineas_paquete())


class CoherenciaTest(unittest.TestCase):
    """Las piezas tienen que seguir existiendo juntas."""

    def test_el_escritorio_tiene_su_sesion(self):
        paquetes = lineas_paquete()
        self.assertIn("plasma-desktop", paquetes)
        self.assertIn("sddm", paquetes)
        self.assertRegex(leer(SDDM_CONF), r"(?m)^Session=plasma$")

    def test_no_hay_duplicados_de_paquetes(self):
        paquetes = lineas_paquete()
        self.assertEqual(
            {p for p in paquetes if paquetes.count(p) > 1}, set())


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos tienen que poder fallar."""

    def test_el_regex_de_displayserver_no_pasa_con_wayland(self):
        self.assertIsNone(
            __import__("re").search(r"(?m)^DisplayServer=x11$", "DisplayServer=wayland"))
        self.assertIsNotNone(
            __import__("re").search(r"(?m)^DisplayServer=x11$", "DisplayServer=x11\n"))

    def test_backend_hardware_no_cumple_el_contrato(self):
        self.assertNotIn("Backend=Software", "[Compositing]\nBackend=OpenGL\n")

    def test_una_linea_comentada_de_paquete_no_cuenta(self):
        # #xorg-server no es un paquete instalado.
        self.assertNotIn("xorg-server", [l for l in ["#xorg-server"] if not l.startswith("#")])


if __name__ == "__main__":
    unittest.main()
