"""Contrato de video de ORION: el escritorio tiene que PINTAR sin GPU.

Origen de estos tests
---------------------
Medido en QEMU sin GPU: sddm quedaba `active`, la resolucion pasaba a
1280x800 y la captura daba **un solo color** (COLORES=1). El escritorio
arrancaba y no podia dibujar.

Causas raiz (medidas en el guest, 2026-12-14):

  1. El live autologueaba a **root**, y `/etc/passwd` de archiso traia
     `/usr/bin/zsh` con `zsh` fuera de `packages.x86_64`. `pam_shells` rechaza
     un shell inexistente -> sddm cae a su **greeter X11** -> Xorg toma el DRM
     master -> `kwin_wayland` "Atomic commit failed: EACCES" y plasmashell
     "There are no outputs - creating placeholder screen".
  2. `KWIN_COMPOSE=Q` (QPainter) ya no existe en KWin 6 y hacia segfault a
     `kwin_wayland`; `QT_QPA_PLATFORM=xcb` rompia la sesion Wayland.
  3. `/etc/environment` forzaba render por software **global**
     (`LIBGL_ALWAYS_SOFTWARE`, `QT_QUICK_BACKEND=software`,
     `MESA_GL_VERSION_OVERRIDE`, ...). MoonOS no define ninguno y arranca
     igual en QEMU: con `-vga virtio/std` Mesa ya elige llvmpipe solo.

Contrato que fijan estos tests (copiado de MoonOS, `moonos/` en
github.com/Himplacencio/mi-p-gina):

  1. El live autologuea a un **usuario normal** (`orion`, shell `/bin/bash`,
     sudo NOPASSWD) via `/etc/sddm.conf.d/90-live-autologin.conf`. Con un
     autologin valido sddm **no arranca greeter**: el unico que abre
     `/dev/dri` es el compositor de la sesion Plasma.
  2. `orion-live-setup.service` corre `Before=display-manager.service` y solo
     con `archisobasedir` en la linea de comandos (live).
  3. `/etc/environment` **vacio de overrides**; el unico workaround de DRM va
     por sesion en `plasma-workspace/env/orion-vm.sh` y solo en
     VirtualBox/VMware (en QEMU no aplica).
  4. `kwinrc` SIN `Backend=` (atributo invalido en KWin 6) en root y skel.

Cada test puede fallar de verdad: los helpers se prueban en negativo en
`AntiVacuidadTest`.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"

SDDM_CONF = AIROOT / "etc" / "sddm.conf.d" / "orion.conf"
AUTOLOGIN = AIROOT / "etc" / "sddm.conf.d" / "90-live-autologin.conf"
ENVIRONMENT = AIROOT / "etc" / "environment"
KWINRC_LIVE = AIROOT / "root" / ".config" / "kwinrc"
KWINRC_SKEL = AIROOT / "etc" / "skel" / ".config" / "kwinrc"
LIVE_SETUP = AIROOT / "usr" / "local" / "bin" / "orion-live-setup"
LIVE_UNIT = AIROOT / "etc" / "systemd" / "system" / "orion-live-setup.service"
VM_ENV = AIROOT / "etc" / "xdg" / "plasma-workspace" / "env" / "orion-vm.sh"
PRESET = AIROOT / "etc" / "systemd" / "system-preset" / "99-orion.preset"

# Overrides globales que NO deben volver a /etc/environment.
OVERRIDES_PROHIBIDOS = (
    "LIBGL_ALWAYS_SOFTWARE",
    "GALLIUM_DRIVER",
    "QT_QUICK_BACKEND",
    "MESA_GL_VERSION_OVERRIDE",
    "MESA_GLSL_VERSION_OVERRIDE",
    "KWIN_DRM_USE_MODIFIERS",
    "KWIN_COMPOSE",
    "QT_QPA_PLATFORM",
)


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
            actual = linea.upper()
            continue
        if "=" not in linea:
            continue
        k, _, v = linea.partition("=")
        if k.strip() != clave:
            continue
        if seccion is None or actual == seccion.upper():
            encontrado = v.strip()
    return encontrado


def declara_backend(texto: str) -> bool:
    """True si hay un `Backend=` activo (obsoleto en KWin 6)."""
    return valor_de(texto, "Backend") is not None


def paquetes() -> list[str]:
    return [
        l.strip()
        for l in leer(PAQUETES).splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]


class GreeterX11Test(unittest.TestCase):
    """Si el autologin falla, el greeter X11 es la unica red (pinta sin GPU)."""

    def setUp(self):
        self.conf = leer(SDDM_CONF)

    def test_declara_display_server_x11(self):
        self.assertEqual(valor_de(self.conf, "DisplayServer"), "x11")

    def test_no_declara_wayland(self):
        self.assertNotEqual(valor_de(self.conf, "DisplayServer"), "wayland")

    def test_orion_conf_no_autologuea_a_root(self):
        """root + shell inexistente fue la causa de la pantalla negra."""
        self.assertNotEqual(valor_de(self.conf, "User", "[Autologin]"), "root")

    def test_prohibe_escuchar_x11_en_la_red(self):
        self.assertIn("-nolisten tcp", self.conf)


class AutologinUsuarioLiveTest(unittest.TestCase):
    """MoonOS: autologin a usuario normal -> no hay greeter -> no hay peleas."""

    def setUp(self):
        self.conf = leer(AUTOLOGIN)

    def test_autologin_apunta_al_usuario_live(self):
        self.assertEqual(valor_de(self.conf, "User", "[Autologin]"), "orion")

    def test_autologin_abre_la_sesion_plasma(self):
        self.assertEqual(valor_de(self.conf, "Session", "[Autologin]"), "plasma")

    def test_el_script_crea_el_usuario_con_un_shell_que_existe(self):
        texto = leer(LIVE_SETUP)
        self.assertIn("useradd", texto)
        self.assertIn('LIVE_SHELL="/bin/bash"', texto)
        self.assertIn("passwd -d", texto)
        self.assertIn("NOPASSWD: ALL", texto)

    def test_el_script_escribe_el_mismo_autologin(self):
        texto = leer(LIVE_SETUP)
        self.assertIn("90-live-autologin.conf", texto)
        self.assertIn("Session=plasma", texto)

    def test_el_script_cubre_el_home_de_sddm(self):
        self.assertIn(".local/share/sddm", leer(LIVE_SETUP))

    def test_el_script_arregla_root_si_falta_zsh(self):
        texto = leer(LIVE_SETUP)
        self.assertIn("/usr/bin/zsh", texto)
        self.assertIn("usermod -s", texto)

    def test_la_unit_corre_antes_del_display_manager(self):
        texto = leer(LIVE_UNIT)
        self.assertIn("ConditionKernelCommandLine=archisobasedir", texto)
        self.assertRegex(texto, r"Before=.*\bdisplay-manager\.service")
        self.assertIn("ExecStart=/usr/local/bin/orion-live-setup", texto)

    def test_el_preset_habilita_el_live_setup(self):
        self.assertRegex(leer(PRESET), r"(?m)^enable orion-live-setup\.service$")


class PaquetesDeVideoTest(unittest.TestCase):
    def setUp(self):
        self.paquetes = paquetes()

    def test_trae_el_servidor_x(self):
        self.assertIn("xorg-server", self.paquetes)

    def test_trae_driver_de_video_por_software(self):
        self.assertIn("xf86-video-vesa", self.paquetes)

    def test_trae_mesa_para_llvmpipe(self):
        self.assertIn("mesa", self.paquetes)

    def test_no_hay_paquetes_duplicados(self):
        duplicados = {p for p in self.paquetes if self.paquetes.count(p) > 1}
        self.assertEqual(duplicados, set(), f"duplicados: {sorted(duplicados)}")


class KwinWaylandTest(unittest.TestCase):
    """KWin 6 es Wayland-only: `Backend=` no existe y hacia fallar."""

    def test_el_live_no_declara_backend_invalido(self):
        self.assertFalse(declara_backend(leer(KWINRC_LIVE)))

    def test_el_usuario_nuevo_no_declara_backend_invalido(self):
        self.assertFalse(declara_backend(leer(KWINRC_SKEL)))

    def test_el_compositor_esta_habilitado(self):
        for ruta in (KWINRC_LIVE, KWINRC_SKEL):
            self.assertEqual(valor_de(leer(ruta), "Enabled", "[Compositing]"), "true")

    def test_no_queda_ningun_backend_escrito(self):
        for ruta in (KWINRC_LIVE, KWINRC_SKEL):
            self.assertFalse(declara_backend(leer(ruta)))


class EntornoSinOverridesTest(unittest.TestCase):
    """MoonOS no define overrides globales y arranca igual en QEMU."""

    def setUp(self):
        self.texto = leer(ENVIRONMENT)

    def test_environment_no_define_ningun_override(self):
        for clave in OVERRIDES_PROHIBIDOS:
            self.assertIsNone(
                re.search(rf"(?m)^{clave}=", self.texto),
                f"/etc/environment no debe forzar {clave}")

    def test_el_workaround_de_drm_es_por_sesion_y_solo_en_vm_exotica(self):
        self.assertTrue(VM_ENV.is_file(), "falta plasma-workspace/env/orion-vm.sh")
        texto = leer(VM_ENV)
        self.assertIn("systemd-detect-virt", texto)
        self.assertIn("KWIN_DRM_NO_AMS=1", texto)
        self.assertRegex(texto, r"oracle\|vmware")


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos tienen que poder fallar."""

    def test_el_lector_no_confunde_comentarios(self):
        self.assertIsNone(valor_de("#DisplayServer=x11", "DisplayServer"))
        self.assertEqual(valor_de("DisplayServer=x11", "DisplayServer"), "x11")

    def test_el_lector_respeta_la_seccion(self):
        texto = "[A]\nUser=root\n[B]\nUser=otro\n"
        self.assertEqual(valor_de(texto, "User", "[A]"), "root")
        self.assertEqual(valor_de(texto, "User", "[B]"), "otro")

    def test_el_patron_no_pasa_comentado(self):
        self.assertIsNone(re.search(r"(?m)^LIBGL_ALWAYS_SOFTWARE=1$",
                                    "#LIBGL_ALWAYS_SOFTWARE=1"))
        self.assertIsNotNone(re.search(r"(?m)^LIBGL_ALWAYS_SOFTWARE=1$",
                                       "LIBGL_ALWAYS_SOFTWARE=1\n"))

    def test_detector_de_backend_detecta_el_obsoleto(self):
        self.assertTrue(declara_backend("[Compositing]\nBackend=Software\n"))
        self.assertFalse(declara_backend("[Compositing]\nEnabled=true\n"))
        self.assertFalse(declara_backend("#Backend=Software\n"))


if __name__ == "__main__":
    unittest.main()
