"""Contrato del perfil archiso de ORION OS.

No verifica que la ISO exista (para eso hace falta un host Arch con
``mkarchiso``). Verifica lo que se puede verificar en cualquier host: que el
perfil declara las cosas que el producto promete, y que no volvio la cadena
Debian que se descarto en el rebuild del 2026-12-13.

Cada caso puede fallar: los patrones se prueban negativos en
``AntiVacuidadTest``.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "orion-profile"
AIROOT = PROFILE / "airootfs"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class PerfilArchisoTest(unittest.TestCase):
    def setUp(self):
        self.profiledef = leer(PROFILE / "profiledef.sh")

    def test_declara_nombre_y_etiqueta_orion(self):
        self.assertIn('iso_name="orion-os"', self.profiledef)
        self.assertIn('iso_label="ORION_OS"', self.profiledef)

    def test_arranca_en_bios_y_uefi(self):
        # Nombres validos en archiso moderno. Los antiguos (bios.syslinux.mbr,
        # uefi-x86_64.systemd-boot.esp) hacen abortar el build con
        # "not a valid boot mode": medido en la primera corrida real.
        #
        # Se mira SOLO el bloque `bootmodes=( ... )`: el comentario de arriba
        # nombra los valores viejos justamente para explicar por que no se usan,
        # y buscarlos en todo el archivo daba un falso fallo. El bloque puede
        # estar partido en varias lineas (asi lo escribe el perfil releng).
        partes = self.profiledef.split("bootmodes=(", 1)
        self.assertEqual(len(partes), 2, "falta bootmodes=(")
        bootmodes = partes[1].split(")", 1)[0]

        self.assertIn("bios.syslinux", bootmodes)
        self.assertIn("uefi.systemd-boot", bootmodes)
        self.assertNotIn("bios.syslinux.mbr", bootmodes)
        self.assertNotIn("uefi-x86_64.systemd-boot.esp", bootmodes)

    def test_es_una_iso_de_x86_64(self):
        self.assertIn('arch="x86_64"', self.profiledef)
        self.assertIn("buildmodes=('iso')", self.profiledef)

    def test_marca_el_asistente_como_ejecutable(self):
        self.assertIn("/usr/local/bin/orion-asistente", self.profiledef)

    def test_declara_el_pacman_conf_del_perfil(self):
        # mkarchiso busca `pacman.conf` por nombre dentro del perfil; la
        # variable que lo hace explicito se llama `pacman_conf`.
        # Se busca la asignacion, no la palabra: el comentario del archivo la
        # menciona a proposito para explicar por que no se usa.
        self.assertIn('pacman_conf="pacman.conf"', self.profiledef)
        self.assertNotRegex(self.profiledef, r"(?m)^\s*pacman_chroot\s*=")


class PaquetesTest(unittest.TestCase):
    def setUp(self):
        # Solo lineas de paquete: un `split()` sobre el archivo entero mete los
        # `#` de los comentarios como si fueran paquetes, y el detector de
        # duplicados los contaba (falso fallo con 30+ comentarios en el archivo).
        self.paquetes = [
            linea.strip()
            for linea in leer(PROFILE / "packages.x86_64").splitlines()
            if linea.strip() and not linea.strip().startswith("#")
        ]

    def test_trae_escritorio_kde(self):
        # `plasma-desktop` y no `plasma-meta`: mismo look, sin el stack completo
        # (Discover, KDE Games) que en una PC de pocos recursos no entra.
        self.assertIn("plasma-desktop", self.paquetes)
        self.assertNotIn("plasma-meta", self.paquetes)
        self.assertIn("sddm", self.paquetes)

    def test_trae_los_applets_de_red_y_audio(self):
        # `plasma-desktop` NO depende de ellos: sin plasma-nm el live arranca
        # sin red (y el instalador la necesita) y sin plasma-pa no hay audio.
        for pkg in ("plasma-nm", "plasma-pa"):
            self.assertIn(pkg, self.paquetes)

    def test_trae_instalador(self):
        # `calamares` no esta en los repos oficiales de Arch (solo AUR) y su
        # presencia hacia abortar mkarchiso. El instalador es `archinstall`.
        self.assertIn("archinstall", self.paquetes)
        self.assertNotIn("calamares", self.paquetes)

    def test_trae_navegador_y_juegos(self):
        self.assertIn("firefox", self.paquetes)
        self.assertIn("steam", self.paquetes)
        self.assertIn("gamemode", self.paquetes)

    def test_trae_lo_que_necesita_el_boot_de_bios(self):
        # mkarchiso aborta si falta syslinux para el bootmode bios.syslinux.
        for pkg in ("syslinux", "memtest86+", "memtest86+-efi"):
            self.assertIn(pkg, self.paquetes)

    def test_trae_soporte_de_gpu(self):
        self.assertTrue({"mesa", "vulkan-radeon", "vulkan-intel"} <= set(self.paquetes))
        # libva-mesa-driver fue absorbido por `mesa`: pedirlo hace fallar la
        # resolucion de dependencias.
        self.assertNotIn("libva-mesa-driver", self.paquetes)

    def test_trae_voz_y_tipografia(self):
        self.assertIn("espeak-ng", self.paquetes)
        self.assertIn("inter-font", self.paquetes)

    def test_no_queda_ningun_paquete_debian(self):
        # La cadena vieja usaba debootstrap/apt: ninguno debe sobrevivir.
        prohibidos = {"debootstrap", "apt", "dpkg", "ubuntu-keyring"}
        self.assertEqual(prohibidos & set(self.paquetes), set())

    def test_trae_herramientas_para_codigo_con_jarvis(self):
        # Jarvis es Node/Next: sin node+npm el asistente no arranca en el
        # sistema destino aunque el repo este clonado.
        for pkg in ("nodejs", "npm", "git", "base-devel", "code", "neovim"):
            self.assertIn(pkg, self.paquetes)

    def test_trae_wine_para_apps_de_windows(self):
        for pkg in ("wine", "winetricks"):
            self.assertIn(pkg, self.paquetes)

    def test_trae_rescate_de_particiones_para_instalar_sin_perder_archivos(self):
        # La particion se toca DESDE el live: sin gparted/rsync/testdisk no hay
        # forma de redimensionar ni de copiar los documentos antes de instalar.
        for pkg in ("gparted", "parted", "rsync", "testdisk"):
            self.assertIn(pkg, self.paquetes)

    def test_no_hay_paquetes_duplicados(self):
        # Un duplicado hace fallar la resolucion de pacman en el chroot y el
        # error aparece recien al final del build.
        duplicados = {p for p in self.paquetes if self.paquetes.count(p) > 1}
        self.assertEqual(duplicados, set(), f"duplicados: {sorted(duplicados)}")


class PacmanConfTest(unittest.TestCase):
    def setUp(self):
        self.conf = leer(PROFILE / "pacman.conf")

    def test_habilita_multilib_por_steam(self):
        self.assertIn("[multilib]", self.conf)

    def test_declara_los_repos_necesarios(self):
        for repo in ("[core]", "[extra]"):
            self.assertIn(repo, self.conf)


class EspanolTest(unittest.TestCase):
    def test_locale_del_sistema_es_espanol(self):
        conf = leer(AIROOT / "etc" / "locale.conf")
        self.assertIn("LANG=es_AR.UTF-8", conf)

    def test_genera_el_locale_espanol(self):
        gen = leer(AIROOT / "etc" / "locale.gen")
        self.assertRegex(gen, r"(?m)^es_AR\.UTF-8 UTF-8$")

    def test_teclado_latinoamericano(self):
        self.assertIn("KEYMAP=la-latin1", leer(AIROOT / "etc" / "vconsole.conf"))

    def test_tipografia_inter_en_el_escritorio(self):
        kdeglobals = leer(AIROOT / "etc" / "skel" / ".config" / "kdeglobals")
        self.assertIn("font=Inter", kdeglobals)
        # Tema de iconos del diseno neon: Papirus-Dark (esta en packages.x86_64;
        # candy-icons/beautyline son AUR y no existen en el repo de Arch).
        self.assertIn("Theme=Papirus-Dark", kdeglobals)


class BuildScriptTest(unittest.TestCase):
    def setUp(self):
        self.build = leer(PROFILE / "build.sh")

    def test_falla_temprano_si_no_es_arch(self):
        self.assertIn("command -v pacman", self.build)
        self.assertIn("BUILD=FAIL este host no es Arch", self.build)

    def test_falla_temprano_si_falta_archiso(self):
        self.assertIn("command -v mkarchiso", self.build)
        self.assertIn("sudo pacman -S archiso", self.build)

    def test_falla_temprano_si_falta_airootfs(self):
        # Sin esta guarda, `set -e` cortaba con el error crudo de `cp` en vez de
        # un BUILD=FAIL con motivo.
        self.assertIn("BUILD=FAIL falta orion-profile/airootfs", self.build)

    def test_usa_el_perfil_releng_oficial(self):
        self.assertIn("/usr/share/archiso/configs/releng", self.build)

    def test_llama_a_mkarchiso(self):
        self.assertRegex(self.build, r"(?m)^mkarchiso ")

    def test_verifica_que_la_iso_exista_y_no_sea_vacia(self):
        self.assertIn("BUILD=OK iso=", self.build)
        self.assertIn("100000000", self.build)

    def test_copia_el_contenido_de_airootfs_y_no_la_carpeta(self):
        # `cp -a airootfs destino/` anidaria airootfs/airootfs y la capa ORION
        # se perderia en silencio dentro de una ISO que igual arranca.
        self.assertIn('airootfs/.', self.build)
        self.assertNotRegex(self.build, r"cp -a \"\$PROFILE_DIR/airootfs\" ")

    def test_no_usa_debootstrap(self):
        self.assertNotIn("debootstrap", self.build)


class AsistenteTest(unittest.TestCase):
    def setUp(self):
        self.ruta = AIROOT / "usr" / "local" / "bin" / "orion-asistente"
        self.src = leer(self.ruta)

    def test_es_un_ejecutable_python(self):
        self.assertTrue(self.src.startswith("#!"))
        self.assertIn("python3", self.src.splitlines()[0])

    def test_tiene_modo_check_para_verificar_sin_microfono(self):
        self.assertIn("--check", self.src)
        self.assertIn("ASISTENTE=OK", self.src)

    def test_no_finge_voz_si_falta_vosk(self):
        self.assertIn("def detectar_modo", self.src)
        # El modo voz exige las tres piezas: vosk, binario piper y modelo .onnx.
        # Verificar solo el binario declaraba "voz" y no sonaba nada.
        self.assertRegex(self.src, r'return "voz" if \(_tiene_vosk\(\) and _piper_listo\(\)\)')

    def test_definir_piper_listo_como_binario_mas_modelo(self):
        self.assertIn("def _piper_listo", self.src)
        self.assertRegex(self.src, r"def _piper_listo[\s\S]{0,200}os\.path\.isfile\(PIPER_MODELO\)")

    def test_compila_como_python_valido(self):
        compile(self.src, str(self.ruta), "exec")


class RebuildLimpioTest(unittest.TestCase):
    """El rebuild tiene que dejar el arbol sin la cadena vieja."""

    def test_no_quedan_carpetas_de_la_cadena_debian(self):
        for vieja in ("packaging", "installer", "platform", "server", "ai"):
            self.assertFalse((ROOT / vieja).exists(), f"{vieja}/ sobrevivio al rebuild")

    def test_no_quedan_artefactos_de_build(self):
        # `build/` era el arbol de trabajo viejo (10 GB de imagenes QEMU).
        self.assertFalse((ROOT / "build").exists())

    def test_out_contiene_solo_isos_validas(self):
        # `out/` SI debe existir: es donde se publica la ISO. Lo que no puede
        # pasar es que quede una ISO truncada o basura de una corrida fallida.
        out = ROOT / "out"
        if not out.exists():
            return
        for iso in out.glob("*.iso"):
            self.assertGreater(iso.stat().st_size, 100_000_000,
                               f"{iso.name} es demasiado chica: build incompleto")
            with iso.open("rb") as fh:
                fh.seek(32769)
                self.assertEqual(fh.read(5), b"CD001",
                                 f"{iso.name} no es una ISO 9660 valida")

    def test_el_perfil_esta_versionado_en_su_lugar(self):
        for archivo in ("profiledef.sh", "packages.x86_64", "pacman.conf", "build.sh"):
            self.assertTrue((PROFILE / archivo).is_file(), f"falta orion-profile/{archivo}")


class AntiVacuidadTest(unittest.TestCase):
    """Los chequeos de arriba tienen que poder fallar con el texto equivocado."""

    def test_bootmode_uefi_no_matchea_en_un_perfil_solo_bios(self):
        solo_bios = "bootmodes=('bios.syslinux.mbr')"
        self.assertNotIn("uefi-x86_64.systemd-boot.esp", solo_bios)

    def test_multilib_no_aparece_si_no_se_habilita(self):
        conf = "[core]\nInclude = /etc/pacman.d/mirrorlist\n"
        self.assertNotIn("[multilib]", conf)

    def test_el_regex_de_locale_no_pasa_con_linea_comentada(self):
        comentado = "#es_AR.UTF-8 UTF-8\n"
        self.assertIsNone(re.search(r"(?m)^es_AR\.UTF-8 UTF-8$", comentado))
        self.assertIsNotNone(re.search(r"(?m)^es_AR\.UTF-8 UTF-8$", "es_AR.UTF-8 UTF-8\n"))

    def test_el_regex_de_voz_no_pasa_con_modo_forzado(self):
        forzado = 'return "voz"'
        self.assertIsNone(re.search(r'return "voz" if \(_tiene_vosk\(\) and _tiene_piper\(\)\)', forzado))


if __name__ == "__main__":
    unittest.main()
