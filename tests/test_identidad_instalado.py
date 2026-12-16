"""Contrato de la identidad ORION en el sistema instalado.

Hueco declarado (docs/roadmap/PENDIENTE-IDENTIDAD-INSTALADO-2026-12-15.md):
archinstall instala Arch desde los repos y usa el /etc/skel del paquete
`filesystem`, no el nuestro. El sistema recien instalado arranca con Plasma de
fabrica: sin menu ORION, sin asistente, sin wallpaper ni esquema.

`orion-identidad` cierra eso con una lista EXPLICITA de rutas. Estos tests fijan
esa lista: que lo que dice copiar exista, y que NUNCA copie lo que es del live
(etc/shadow, etc/passwd, orion-live-setup, etc/sddm.conf.d).
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-identidad"
INSTALAR = AIROOT / "usr" / "local" / "bin" / "orion-instalar"

PROHIBIDAS = (
    "etc/shadow", "etc/gshadow", "etc/passwd", "etc/group", "etc/sudoers",
    "etc/sddm.conf.d", "usr/local/bin/orion-live-setup",
    "etc/systemd/system/orion-live-setup.service",
)


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def lista(texto: str, nombre: str) -> list:
    """Extrae un array bash `NOMBRE=( "a" "b" )`."""
    m = re.search(r"(?ms)^%s=\(\n(.*?)^\)" % nombre, texto)
    if not m:
        return []
    return re.findall(r'"([^"]+)"', m.group(1))


class IdentidadInstaladoTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(SCRIPT)
        self.identidad = lista(self.texto, "IDENTIDAD")
        self.prohibidas = lista(self.texto, "PROHIBIDAS")

    def test_el_script_existe_y_es_ejecutable(self):
        self.assertTrue(SCRIPT.is_file(), "falta /usr/local/bin/orion-identidad")
        profiledef = leer(REPO / "orion-profile" / "profiledef.sh")
        self.assertIn('["/usr/local/bin/orion-identidad"]="0:0:755"', profiledef)

    def test_la_lista_no_esta_vacia(self):
        self.assertGreaterEqual(len(self.identidad), 10,
                                "la lista de identidad es demasiado corta")

    def test_todo_lo_que_dice_copiar_existe_en_el_perfil(self):
        faltan = [r for r in self.identidad if not (AIROOT / r).exists()]
        self.assertEqual(faltan, [], f"la lista nombra rutas que no existen: {faltan}")

    def test_la_identidad_es_la_que_es(self):
        """Las piezas que hoy existen y que el instalado se comeria sin esto."""
        for esperado in (
            "usr/share/plasma/plasmoids/org.orion.menu",
            "usr/share/plasma/plasmoids/org.orion.asistente",
            "usr/share/color-schemes/ORION.colors",
            "usr/share/orion",
            "usr/local/bin/orion-instalar",
            "usr/local/bin/orion-bienvenida",
            "etc/skel/.config",
        ):
            self.assertIn(esperado, self.identidad)

    def test_la_lista_de_prohibidas_no_esta_vacia(self):
        self.assertGreaterEqual(len(self.prohibidas), 5)

    def test_la_identidad_no_incluye_nada_del_live(self):
        """Copiar etc/shadow o el live-setup rompe o ensucia el instalado."""
        for ruta in self.identidad:
            for mala in PROHIBIDAS:
                self.assertNotEqual(ruta, mala, f"{ruta} es del live y no se copia")
                self.assertFalse(ruta.startswith(mala + "/"),
                                 f"{ruta} cuelga de {mala}, que es del live")

    def test_el_script_verifica_la_lista_antes_de_copiar(self):
        """No confia en que la lista este bien: la contrasta en runtime."""
        self.assertIn("lista_incluye_prohibida", self.texto)

    def test_exige_destino(self):
        self.assertIn("--destino", self.texto)
        self.assertIn("motivo=uso", self.texto)

    def test_verifica_que_el_destino_sea_un_sistema(self):
        self.assertIn("destino_inexistente", self.texto)
        self.assertIn("destino_no_parece_sistema", self.texto)

    def test_se_niega_contra_el_live(self):
        self.assertIn("archisobasedir", self.texto)
        self.assertIn("destino_es_el_live", self.texto)

    def test_puede_aplicar_la_config_al_usuario_ya_creado(self):
        """archinstall crea el usuario con el skel de Arch: hay que llevarle el
        nuestro a su home o arranca con Plasma de fabrica."""
        self.assertIn("--usuario", self.texto)
        self.assertIn("IDENTIDAD_USUARIO", self.texto)
        self.assertIn("etc/passwd", self.texto)

    def test_reescribe_la_marca_del_bootloader_instalado(self):
        """El live arregla su menu en preparar.sh; el disco instalado lo deja
        archinstall con "Arch Linux". orion-identidad reescribe las entradas del
        DESTINO (systemd-boot y grub) y avisa cuantas."""
        self.assertIn("IDENTIDAD_ARRANQUE=OK archivos=", self.texto)
        self.assertIn("IDENTIDAD_ARRANQUE=AVISO", self.texto)
        self.assertRegex(self.texto, r"sed -i[^\n]*s/Arch Linux/ORION OS/g")
        for camino in ("boot/loader/entries/*.conf", "efi/loader/entries/*.conf",
                       "boot/grub/grub.cfg"):
            self.assertIn(camino, self.texto, "no toca " + camino)

    def test_el_branding_del_bootloader_solo_mira_el_destino(self):
        """Nunca el sistema que esta corriendo: cada ruta del bloque cuelga de
        $DESTINO."""
        ini = self.texto.index("# --- Branding del bootloader")
        fin = self.texto.index("IDENTIDAD_ARRANQUE=AVISO", ini)
        bloque = self.texto[ini:fin]
        for linea in bloque.splitlines():
            limpia = linea.strip()
            if not limpia or limpia.startswith("#"):
                continue  # los comentarios nombran rutas como ejemplo
            if "loader/entries" in limpia or "grub.cfg" in limpia:
                self.assertIn("$DESTINO", limpia,
                              "ruta sin $DESTINO: " + limpia)

    def test_activa_el_tema_de_login_en_el_instalado(self):
        """El tema se copia a usr/share/sddm/themes/ pero nada lo seleccionaba:
        /etc/sddm.conf.d del live NO se copia (ahi esta el autologin a orion).
        orion-identidad genera 10-orion-theme.conf con la carpeta copiada."""
        self.assertIn("10-orion-theme.conf", self.texto)
        self.assertIn("Current=$TEMA", self.texto)
        self.assertIn("IDENTIDAD_TEMA", self.texto)
        self.assertIn("sddm/themes/", self.texto)

    def test_configura_el_autologin_del_instalado_sin_copiar_el_del_live(self):
        """El disco instalado arranca directo al escritorio: sddm queda fuera
        (enmascarado y sin display-manager.service), getty@tty1 autologuea al
        usuario y su .bash_profile lanza Plasma Wayland en la consola 1 (mismo
        mecanismo medido en el live). Se GENERA en el destino; el
        getty@tty1.service.d del live sigue en PROHIBIDAS."""
        self.assertIn("IDENTIDAD_AUTOLOGIN=OK", self.texto)
        self.assertIn("getty@tty1.service.d", self.texto)
        self.assertIn("--autologin $USUARIO", self.texto)
        self.assertIn("startplasma-wayland", self.texto)
        self.assertIn("display-manager.service", self.texto)
        self.assertIn("/dev/null", self.texto)
        self.assertIn('"etc/systemd/system/getty@tty1.service.d"', self.texto)

    def test_copia_idioma_y_teclado_de_consola(self):
        """Sin locale.conf/vconsole.conf el instalado arranca en ingles y con la
        consola en `us` (archinstall los deja por defecto)."""
        for ruta in ("etc/locale.conf", "etc/vconsole.conf", "etc/locale.gen"):
            # self.identidad ya viene SIN comillas (lista() extrae el valor)
            self.assertIn(ruta, self.identidad, "no copia " + ruta)

    def test_genera_el_locale_en_el_destino(self):
        """Copiar locale.gen no alcanza: sin locale-gen el locale cae a C."""
        self.assertIn("IDENTIDAD_LOCALE=OK", self.texto)
        self.assertIn("locale-gen", self.texto)
        self.assertIn("chroot", self.texto)
        self.assertIn("IDENTIDAD_LOCALE=AVISO", self.texto)

    def test_no_pisa_el_hostname_que_eligio_el_usuario(self):
        """archinstall PIDE el hostname: copiar el del live (`orion`) se lo pisa.

        machine-info si se copia (PRETTY_HOSTNAME es cosmetico). hostname y
        machine-id NO: el machine-id tiene que ser unico por instalacion.
        """
        self.assertNotIn("etc/hostname", self.identidad)
        self.assertNotIn("etc/machine-id", self.identidad)
        self.assertIn("etc/machine-info", self.identidad)

    def test_dice_que_copio(self):
        self.assertRegex(self.texto, r'IDENTIDAD=OK copiadas=')

    def test_el_instalador_avisa_como_conservar_la_identidad(self):
        """Terminar archinstall y no decir nada deja el hueco a la vista."""
        texto = leer(INSTALAR)
        self.assertIn("orion-identidad", texto)
        self.assertIn("--destino", texto)


class IdentidadAutomaticaTest(unittest.TestCase):
    """orion-instalar aplica la identidad sola al terminar (si encuentra el
    destino montado). Antes solo avisaba el comando a mano y el hueco quedaba."""

    def setUp(self):
        self.texto = leer(INSTALAR)

    def test_detecta_el_punto_de_montaje_del_instalado(self):
        self.assertIn("detectar_destino", self.texto)
        for cand in ("/mnt/archinstall", "/mnt", "/target"):
            self.assertIn(cand, self.texto, f"no contempla {cand}")
        self.assertIn("etc/passwd", self.texto)

    def test_detecta_el_usuario_que_creo_archinstall(self):
        self.assertIn("detectar_usuario", self.texto)
        self.assertRegex(self.texto, r"\$3 >= 1000")
        self.assertIn("nobody", self.texto, "hay que excluir a nobody")

    def test_llama_a_orion_identidad_con_usuario(self):
        self.assertRegex(self.texto, r"orion-identidad --destino \"\$DESTINO\" --usuario \"\$USR\"")
        self.assertRegex(self.texto, r"orion-identidad --destino \"\$DESTINO\"\s")

    def test_se_puede_desactivar(self):
        self.assertIn("ORION_AUTO_IDENTIDAD", self.texto)

    def test_avisa_si_no_encontro_el_destino(self):
        """archinstall puede desmontar: tiene que decir el comando a mano."""
        self.assertIn("sudo orion-identidad --destino /mnt", self.texto)

    def test_no_corre_si_archinstall_falla(self):
        print("")
        self.assertRegex(self.texto, r'if \[ "\$RC" -eq 0 \]')


if __name__ == "__main__":
    unittest.main()
