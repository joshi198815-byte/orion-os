"""Contrato de limpieza y permisos del perfil archiso.

Dos cosas que fallan en silencio si nadie las mira:

1. Un binario en `airootfs/usr/local/bin/` que no figure en `profiledef.sh` se
   copia a la ISO SIN permiso de ejecucion: `orion-instalar` existe pero al
   hacer click da "permiso denegado". Se verifica que TODO binario tenga su
   `["/usr/local/bin/<x>"]="0:0:755"`.
2. Basura que no debe llegar a la imagen: `__pycache__` (habia uno dentro de
   usr/local/bin), `*.pyc`, `*.orig`, `*.rej`, `*.bak`, `*~`.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
BIN = AIROOT / "usr" / "local" / "bin"
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"

BASURA = ("__pycache__", ".pyc", ".orig", ".rej", ".bak", "~")


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class PermisosDeBinariosTest(unittest.TestCase):
    def setUp(self):
        self.profiledef = leer(PROFILEDEF)
        self.binarios = sorted(p.name for p in BIN.iterdir() if p.is_file()) \
            if BIN.is_dir() else []

    def test_hay_binarios_propios(self):
        self.assertGreaterEqual(len(self.binarios), 6, self.binarios)

    def test_cada_binario_tiene_755_en_profiledef(self):
        faltan = []
        for nombre in self.binarios:
            entrada = '["/usr/local/bin/%s"]="0:0:755"' % nombre
            if entrada not in self.profiledef:
                faltan.append(nombre)
        self.assertEqual(faltan, [],
                         "binarios sin permiso 755 en profiledef.sh: %s" % faltan)

    def test_profiledef_no_declara_binarios_que_no_existen(self):
        declarados = set(re.findall(r'\["/usr/local/bin/([\w.\-]+)"\]', self.profiledef))
        fantasma = sorted(declarados - set(self.binarios))
        self.assertEqual(fantasma, [], "profiledef declara binarios inexistentes")


class PerfilLimpioTest(unittest.TestCase):
    def _basura(self):
        malos = []
        for p in AIROOT.rglob("*"):
            if p.is_dir() and p.name == "__pycache__":
                malos.append(str(p.relative_to(AIROOT)))
            elif p.is_file() and any(p.name.endswith(s) for s in BASURA):
                malos.append(str(p.relative_to(AIROOT)))
            elif p.is_file() and p.suffix == ".pyc":
                malos.append(str(p.relative_to(AIROOT)))
        return malos

    def test_no_hay_basura_en_el_perfil(self):
        """Basura como __pycache__ se copia a la ISO tal cual."""
        self.assertEqual(self._basura(), [])

    def test_no_hay_archivos_del_sistema_dentro_del_perfil(self):
        """Nada de /proc, sockets, blocklists ni similares."""
        raros = [str(p.relative_to(AIROOT)) for p in AIROOT.rglob("*")
                 if p.name in ("blocklist", "blocklist.rsc")]
        self.assertEqual(raros, [])


PREPARAR = REPO / "orion-profile" / "preparar.sh"


class MarcaDelArranqueTest(unittest.TestCase):
    """El menu de arranque no puede decir "Arch Linux\".

    El perfil NO versiona isolinux/ ni efiboot/: build.sh copia la base releng y
    sus .cfg dicen "Arch Linux install medium". preparar.sh (que corre sobre el
    perfil ya copiado, lo llaman build.sh y tools/ci/construir-iso.sh) reescribe
    el TITULO en los .cfg/.conf de arranque.
    """

    def setUp(self):
        self.texto = leer(PREPARAR)

    def test_preparar_reescribe_la_marca_de_arch(self):
        self.assertIn("Arch Linux", self.texto)
        self.assertIn("ORION OS", self.texto)
        self.assertRegex(self.texto, r"sed -i[^\n]*s/Arch Linux")

    def test_toca_los_cuatro_caminos_de_arranque(self):
        for camino in ("isolinux/*.cfg", "syslinux/*.cfg", "grub/*.cfg",
                       "efiboot/loader/entries/*.conf"):
            self.assertIn(camino, self.texto, f"no reescribe {camino}")

    def test_avisa_si_no_hay_nada_que_cambiar_sin_romper_el_build(self):
        """Si archiso cambia la redaccion: aviso, no exit != 0."""
        self.assertIn("ARRANQUE_MARCA=AVISO", self.texto)
        self.assertNotRegex(self.texto, r"ARRANQUE_MARCA=AVISO[^\n]*\nexit")

    def test_dice_cuantos_archivos_cambio(self):
        self.assertIn("ARRANQUE_MARCA=OK archivos=", self.texto)


class FinesDeLineaTest(unittest.TestCase):
    """Ningun .sh del perfil puede llevar CRLF: bash lo rechaza.

    Medido en este turno: editar preparar.sh desde Windows con Path.write_text
    (modo texto) le puso CRLF y `bash -n` fallo con
    "syntax error near unexpected token `$'{\r''".
    """

    def test_los_scripts_del_perfil_son_lf(self):
        malos = []
        for p in sorted(AIROOT.rglob("*.sh")):
            if b"\r\n" in p.read_bytes():
                malos.append(str(p.relative_to(AIROOT)))
        self.assertEqual(malos, [], "scripts con CRLF: %s" % malos)

    def test_los_build_sh_del_repo_son_lf(self):
        for p in (REPO / "orion-profile" / "build.sh",
                  REPO / "orion-profile" / "preparar.sh",
                  REPO / "tools" / "ci" / "construir-iso.sh"):
            if p.is_file():
                self.assertNotIn(b"\r\n", p.read_bytes(), str(p))

    def test_los_binarios_de_orion_son_lf(self):
        bin_dir = AIROOT / "usr" / "local" / "bin"
        if not bin_dir.is_dir():
            self.skipTest("sin usr/local/bin")
        malos = [p.name for p in bin_dir.iterdir()
                 if p.is_file() and b"\r\n" in p.read_bytes()]
        self.assertEqual(malos, [], "binarios con CRLF: %s" % malos)


if __name__ == "__main__":
    unittest.main()
