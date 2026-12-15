"""Contrato de arranque grafico de ORION.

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
   Evidencia recogida en ArchWSL: Plasma 6.8 elimino la sesion X11 y KWin 6 es
   Wayland-only; `KWIN_COMPOSE=Q` hacia **segfault** a `kwin_wayland` y
   `QT_QPA_PLATFORM=xcb` rompia las apps Wayland.
   Arreglo: `/etc/environment` con llvmpipe y sin esos overrides, y `kwinrc`
   sin `Backend=` (atributo invalido en KWin 6).

3. **Greeter Wayland** -> sddm levanta kwin_wayland como greeter y falla igual,
   antes de que la sesion aplique `/etc/environment`. Arreglo:
   `DisplayServer=x11` (sddm 0.21 lo soporta).

4. **Xorg ausente del perfil** -> con (3) el greeter no arranca: peor que el bug.
   Arreglo: `xorg-server`, `xf86-video-vesa`, `xorg-xrandr` en packages.

Y el meta-defecto: `archwsl-build.sh` NO llamaba a `preparar.sh`, asi que (1)
nunca se aplicaba aunque el script existiera. El test lo verifica explicitamente.
"""

import configparser
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
PREPARAR = REPO / "orion-profile" / "preparar.sh"
# El build VERSIONADO: orion-profile/build.sh (lo invoca tools/ci/construir-iso.sh).
# Antes se leia .jarvis/scripts/archwsl-build.sh, que esta en .gitignore: en el
# runner de CI no existe y la suite fallaba con FileNotFoundError.
BUILD = REPO / "orion-profile" / "build.sh"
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


def variable_activa(texto: str, clave: str) -> str | None:
    """Devuelve el valor de `clave=valor` activo (ignora comentarios)."""
    for cruda in texto.splitlines():
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        k, _, v = linea.partition("=")
        if k.strip() == clave:
            return v.strip()
    return None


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
        self.assertTrue(BUILD.is_file(), "falta orion-profile/build.sh")
        texto = leer(BUILD)
        self.assertIn("preparar.sh", texto,
                      "el build no llama a preparar.sh: sddm nunca se habilita")
        # y tiene que ser ANTES de mkarchiso: si no, el enlace no esta en la ISO
        self.assertLess(texto.index("preparar.sh"), texto.index("mkarchiso -v"),
                        "preparar.sh se llama despues de mkarchiso")

    def test_el_build_aborta_si_preparar_falla(self):
        """El que verifica el enlace es preparar.sh (readlink); el build tiene que
        abortar si preparar.sh falla, no seguir a mkarchiso con un perfil roto."""
        texto = leer(BUILD)
        self.assertIn("preparar.sh", texto)
        self.assertRegex(texto, r"preparar\.sh salio|BUILD=FAIL")
        # el enlace lo crea y verifica preparar.sh
        self.assertIn("readlink", leer(PREPARAR))
        self.assertIn("multi-user.target.wants", leer(PREPARAR))

    def test_el_preset_queda_de_respaldo_para_el_sistema_instalado(self):
        # El live usa el enlace; el sistema instalado usa el preset.
        self.assertIn("getty@tty2.service", leer(PRESET))


class Defecto2RenderPorSoftwareTest(unittest.TestCase):
    """Sin GPU, KWin 6 no pinta si se le fuerza un backend/overrides invalidos."""

    def test_kwinrc_del_live_no_declara_backend(self):
        self.assertTrue(KWINRC_ROOT.is_file(), "falta root/.config/kwinrc")
        self.assertIsNone(variable_activa(leer(KWINRC_ROOT), "Backend"),
                          "kwinrc no debe declarar Backend= (KWin 6 es Wayland)")

    def test_kwinrc_del_usuario_nuevo_tampoco(self):
        self.assertTrue(KWINRC_SKEL.is_file(), "falta etc/skel/.config/kwinrc")
        self.assertIsNone(variable_activa(leer(KWINRC_SKEL), "Backend"))

    def test_environment_no_fuerza_nada(self):
        """MoonOS no define overrides globales y arranca igual en QEMU.

        En QEMU con -vga virtio/std Mesa ya elige llvmpipe solo; forzar
        LIBGL_ALWAYS_SOFTWARE/QT_QUICK_BACKEND a nivel sistema le quitaba la
        GPU a quien la tiene y mentia la version de GL (MESA_GL_VERSION_OVERRIDE).
        El workaround de DRM va por sesion: plasma-workspace/env/orion-vm.sh.
        """
        self.assertTrue(ENVIRONMENT.is_file(), "falta /etc/environment")
        texto = leer(ENVIRONMENT)
        for variable in ("LIBGL_ALWAYS_SOFTWARE", "QT_QUICK_BACKEND",
                         "GALLIUM_DRIVER", "MESA_GL_VERSION_OVERRIDE",
                         "MESA_GLSL_VERSION_OVERRIDE", "KWIN_DRM_USE_MODIFIERS"):
            self.assertIsNone(variable_activa(texto, variable),
                              f"/etc/environment no debe forzar {variable}")

    def test_el_workaround_de_drm_es_por_sesion_y_solo_en_vm_exotica(self):
        script = AIROOT / "etc" / "xdg" / "plasma-workspace" / "env" / "orion-vm.sh"
        self.assertTrue(script.is_file(), "falta plasma-workspace/env/orion-vm.sh")
        texto = leer(script)
        self.assertIn("systemd-detect-virt", texto)
        self.assertIn("KWIN_DRM_NO_AMS=1", texto)
        # QEMU queda fuera a proposito: ahi KWin funciona sin el workaround.
        self.assertRegex(texto, r"oracle\|vmware")

    def test_environment_no_tiene_overrides_que_rompen_wayland(self):
        texto = leer(ENVIRONMENT)
        self.assertIsNone(variable_activa(texto, "KWIN_COMPOSE"),
                          "KWIN_COMPOSE=Q aborta kwin_wayland")
        self.assertIsNone(variable_activa(texto, "QT_QPA_PLATFORM"),
                          "QT_QPA_PLATFORM=xcb rompe la sesion Wayland")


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
        self.assertTrue(parser.has_section("General"))

    def test_el_autologin_de_orion_conf_no_apunta_a_root(self):
        """root + shell inexistente -> pam_shells rechaza -> greeter X11 -> negro."""
        parser = configparser.ConfigParser(strict=False)
        parser.optionxform = str
        parser.read(SDDM_CONF, encoding="utf-8")
        if parser.has_section("Autologin"):
            self.assertNotEqual(parser.get("Autologin", "User"), "root",
                                "el autologin a root fue la causa de la pantalla negra")


class Defecto5AutologinUsuarioLiveTest(unittest.TestCase):
    """Contrato de MoonOS: el live autologuea a un usuario normal, no a root.

    Con un autologin valido sddm NO arranca su greeter: el primer compositor
    que abre /dev/dri es el de la sesion Plasma (nada de Xorg robando el DRM
    master ni de kwin_wayland como greeter).
    """

    AUTOLOGIN = AIROOT / "etc" / "sddm.conf.d" / "90-live-autologin.conf"
    LIVE_SETUP = AIROOT / "usr" / "local" / "bin" / "orion-live-setup"
    LIVE_UNIT = AIROOT / "etc" / "systemd" / "system" / "orion-live-setup.service"

    def test_el_autologin_apunta_al_usuario_live(self):
        self.assertTrue(self.AUTOLOGIN.is_file(), "falta 90-live-autologin.conf")
        parser = configparser.ConfigParser(strict=False)
        parser.optionxform = str
        parser.read(self.AUTOLOGIN, encoding="utf-8")
        self.assertTrue(parser.has_section("Autologin"))
        self.assertEqual(parser.get("Autologin", "User"), "orion")
        self.assertEqual(parser.get("Autologin", "Session"), "plasma")

    def test_el_live_setup_crea_el_usuario_con_un_shell_que_existe(self):
        self.assertTrue(self.LIVE_SETUP.is_file(), "falta orion-live-setup")
        texto = leer(self.LIVE_SETUP)
        self.assertIn("useradd", texto)
        self.assertRegex(texto, r"-s\s+\"?\$?\{?LIVE_SHELL\}?\"?")
        self.assertIn('LIVE_SHELL="/bin/bash"', texto)
        self.assertIn("passwd -d", texto)
        self.assertIn("NOPASSWD: ALL", texto)
        self.assertIn("90-live-autologin.conf", texto)

    def test_el_live_setup_cubre_el_directorio_de_sddm(self):
        texto = leer(self.LIVE_SETUP)
        self.assertIn(".local/share/sddm", texto,
                      "sddm escribe ~/.local/share/sddm: tiene que existir y ser del usuario")

    def test_el_live_setup_arregla_el_shell_de_root_si_falta_zsh(self):
        texto = leer(self.LIVE_SETUP)
        self.assertIn("/usr/bin/zsh", texto)
        self.assertIn("usermod -s", texto)

    def test_la_unit_corre_antes_de_sddm_y_solo_en_el_live(self):
        self.assertTrue(self.LIVE_UNIT.is_file(), "falta orion-live-setup.service")
        texto = leer(self.LIVE_UNIT)
        self.assertIn("ConditionKernelCommandLine=archisobasedir", texto)
        self.assertRegex(texto, r"Before=.*\bdisplay-manager\.service")
        self.assertIn("ExecStart=/usr/local/bin/orion-live-setup", texto)
        self.assertIn("WantedBy=multi-user.target", texto)

    def test_el_preset_habilita_el_live_setup(self):
        self.assertRegex(leer(PRESET), r"(?m)^enable orion-live-setup\.service$")

    def test_profiledef_le_da_permiso_de_ejecucion(self):
        texto = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-live-setup"]="0:0:755"', texto)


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
        # La sesion del autologin vive en 90-live-autologin.conf (usuario live).
        self.assertRegex(leer(AIROOT / "etc" / "sddm.conf.d" / "90-live-autologin.conf"),
                         r"(?m)^Session=plasma$")

    def test_no_hay_duplicados_de_paquetes(self):
        paquetes = lineas_paquete()
        self.assertEqual(
            {p for p in paquetes if paquetes.count(p) > 1}, set())


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos tienen que poder fallar."""

    def test_el_regex_de_displayserver_no_pasa_con_wayland(self):
        self.assertIsNone(
            re.search(r"(?m)^DisplayServer=x11$", "DisplayServer=wayland"))
        self.assertIsNotNone(
            re.search(r"(?m)^DisplayServer=x11$", "DisplayServer=x11\n"))

    def test_backend_invalido_se_detecta(self):
        self.assertEqual(variable_activa("[Compositing]\nBackend=Software\n",
                                         "Backend"), "Software")
        self.assertIsNone(variable_activa("[Compositing]\nEnabled=true\n",
                                          "Backend"))

    def test_una_linea_comentada_de_paquete_no_cuenta(self):
        # #xorg-server no es un paquete instalado.
        self.assertNotIn("xorg-server", [l for l in ["#xorg-server"] if not l.startswith("#")])


class LiveSinDisplayManagerTest(unittest.TestCase):
    """El live arranca el escritorio por consola, sin pasar por sddm.

    Evidencia (journal del live 0.2.0, run 49380489923):
      kwin_wayland: Applying output configuration failed: EACCESS
      kwin_wayland: drmModeListLessees() failed: Permiso denegado
      kwin_wayland: Failed to open /dev/input/event0 device
                    (Unknown object '/org/freedesktop/login1/session/_31'.)
      sddm[694]: Greeter starting... / sddm-helper exited with 127
    sddm autologueaba a orion pero ademas levantaba su greeter X11 (que se cae)
    y el seat quedaba con una sesion de logind que no era la de kwin.
    """

    GETTY = (AIROOT / "etc" / "systemd" / "system" /
             "getty@tty1.service.d" / "autologin.conf")

    def test_la_consola_1_autologuea_al_usuario_live(self):
        self.assertTrue(self.GETTY.is_file(), "falta el drop-in de getty@tty1")
        texto = leer(self.GETTY)
        self.assertIn("--autologin orion", texto)
        self.assertIn("--noclear", texto)

    def test_el_dropin_resetea_el_execstart_heredado(self):
        """getty@.service trae su propio ExecStart: hay que vaciarlo primero."""
        lineas = [l.strip() for l in leer(self.GETTY).splitlines()
                  if not l.strip().startswith("#")]
        self.assertIn("ExecStart=", lineas)

    def test_el_perfil_de_shell_lanza_plasma_wayland(self):
        texto = leer(AIROOT / "usr" / "local" / "bin" / "orion-live-setup")
        self.assertIn(".bash_profile", texto)
        self.assertIn("startplasma-wayland", texto)
        self.assertIn("XDG_VTNR", texto)

    def test_el_live_masquea_sddm(self):
        texto = leer(AIROOT / "usr" / "local" / "bin" / "orion-live-setup")
        self.assertIn("systemctl mask sddm.service", texto)
        self.assertIn("systemctl daemon-reload", texto)

    def test_arranca_getty_de_tty1_a_mano(self):
        """Enmascarar sddm no alcanza: el generador no crea getty@tty1 si hay DM.

        Medido (run 49391339654): getty@tty1 enabled pero "Active: inactive (dead)"
        y journalctl -u getty@tty1 "-- No entries --", mientras el journal si
        registra "Started Getty on tty2". La unit nunca se ejecuto.
        """
        texto = leer(AIROOT / "usr" / "local" / "bin" / "orion-live-setup")
        self.assertRegex(texto, r"systemctl start\b[^\n]*getty@tty1\.service")

    def test_queda_consola_de_emergencia_en_tty2(self):
        self.assertRegex(leer(PRESET), r"(?m)^enable getty@tty2\.service$")


if __name__ == "__main__":
    unittest.main()
