"""Ejecuta orion-identidad de verdad, con --origen y --destino en /tmp.

Los otros tests de identidad leen el script y fijan el contrato; ninguno lo
EJECUTA. Este lo corre con bash sobre un arbol de origen falso (--origen) y un
destino minimo, y verifica el efecto:

  - copia las rutas de identidad y dice IDENTIDAD=OK copiadas=N faltan=0;
  - crea etc/sddm.conf.d/10-orion-theme.conf con el tema copiado;
  - reescribe el titulo "Arch Linux" del bootloader del DESTINO;
  - deja la config en el home del usuario que ya existia (--usuario);
  - NUNCA copia etc/shadow ni otros archivos del live, aunque esten en el origen
    y la lista los nombren (la guarda es en runtime).
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-identidad"

BASH = shutil.which("bash")


def rutas_de_la_lista() -> list:
    """Las rutas de IDENTIDAD que el script declara copiar."""
    import re
    texto = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r'(?ms)^IDENTIDAD=\(\n(.*?)^\)', texto)
    if not m:
        return []
    return re.findall(r'"([^"]+)"', m.group(1))


@unittest.skipUnless(BASH, "hace falta bash para ejecutar el script")
class IdentidadFuncionalTest(unittest.TestCase):
    """Solo corre donde bash es un bash de verdad (Linux/WSL/CI).

    En Windows `shutil.which("bash")` devuelve C:\\Windows\\system32\\bash.EXE
    (el lanzador de WSL): ese bash no entiende las rutas `C:\\...` que da
    tempfile y el script no se puede ni abrir. Se skipea en Windows; la suite
    completa se corre en WSL y en ubuntu-latest (CI).
    """

    def setUp(self):
        if os.name == "nt":
            self.skipTest("bash de Windows es el lanzador de WSL: no entiende rutas C:\\\\")
        self.tmp = Path(tempfile.mkdtemp(prefix="orion-identidad-"))
        self.origen = self.tmp / "origen"
        self.destino = self.tmp / "destino"
        self.origen.mkdir()
        self.destino.mkdir()

        # arbol de origen falso con TODAS las rutas de la lista
        for ruta in rutas_de_la_lista():
            p = self.origen / ruta
            if ruta.endswith("etc/skel/Desktop") or ruta.endswith("etc/skel/.config"):
                p.mkdir(parents=True, exist_ok=True)
                (p / "archivo-de-prueba.txt").write_text("orion\n", encoding="utf-8")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("orion\n", encoding="utf-8")
        # el tema de sddm es un DIRECTORIO (se busca por nombre en la lista)
        tema = self.origen / "usr/share/sddm/themes/orion"
        if tema.is_file():
            tema.unlink()
        tema.mkdir(parents=True, exist_ok=True)
        (tema / "theme.conf").write_text("[General]\n", encoding="utf-8")

        # trampa: archivos del live que NO se pueden copiar
        for prohibido in ("etc/shadow", "etc/passwd"):
            p = self.origen / prohibido
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("ROOT:x:0:0::/root:/bin/bash\n", encoding="utf-8")

        # destino: sistema minimo con un usuario normal (uid 1000)
        (self.destino / "usr").mkdir(parents=True, exist_ok=True)
        (self.destino / "etc").mkdir(parents=True, exist_ok=True)
        (self.destino / "etc" / "passwd").write_text(
            "root:x:0:0::/root:/bin/bash\n"
            "orion:x:1000:1000::/home/orion:/bin/bash\n"
            "nobody:x:65534:65534::/:/usr/bin/nologin\n", encoding="utf-8")
        (self.destino / "home" / "orion" / ".config").mkdir(parents=True)
        (self.destino / "home" / "orion" / "Desktop").mkdir(parents=True)
        # bootloader con el titulo de archinstall
        entradas = self.destino / "boot" / "loader" / "entries"
        entradas.mkdir(parents=True)
        (entradas / "arch.conf").write_text(
            "title Arch Linux\nlinux /vmlinuz-linux\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _correr(self, *args):
        return subprocess.run(
            [BASH, str(SCRIPT), "--destino", str(self.destino),
             "--origen", str(self.origen), *args],
            capture_output=True, text=True, timeout=120)

    def test_copia_la_identidad_y_lo_dice(self):
        r = self._correr()
        self.assertIn("IDENTIDAD=OK", r.stdout, r.stdout + r.stderr)
        self.assertIn("faltan=0", r.stdout, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"copiadas=[1-9]\d*")

    def test_los_archivos_de_identidad_llegan_al_destino(self):
        self._correr()
        for ruta in ("usr/share/plasma/plasmoids/org.orion.menu",
                     "usr/share/color-schemes/ORION.colors",
                     "usr/local/bin/orion-instalar",
                     "etc/skel/.config/archivo-de-prueba.txt"):
            self.assertTrue((self.destino / ruta).exists(),
                            "no copio " + ruta)

    def test_nunca_copia_archivos_del_live_aunque_esten_en_el_origen(self):
        self._correr()
        self.assertFalse((self.destino / "etc" / "shadow").exists(),
                         "copio etc/shadow (es del live)")
        # el passwd del destino sigue siendo el de archinstall, no el del origen
        self.assertIn("orion:x:1000:1000", (self.destino / "etc" / "passwd").read_text())

    def test_crea_el_sddm_theme_conf_con_el_tema_copiado(self):
        r = self._correr()
        conf = self.destino / "etc" / "sddm.conf.d" / "10-orion-theme.conf"
        self.assertTrue(conf.is_file(), r.stdout + r.stderr)
        self.assertIn("[Theme]", conf.read_text())
        self.assertIn("Current=orion", conf.read_text())
        self.assertIn("IDENTIDAD_TEMA=orion", r.stdout)

    def test_reescribe_el_titulo_del_bootloader_instalado(self):
        r = self._correr()
        conf = self.destino / "boot" / "loader" / "entries" / "arch.conf"
        texto = conf.read_text()
        self.assertIn("title ORION OS", texto)
        self.assertNotIn("Arch Linux", texto)
        self.assertIn("IDENTIDAD_ARRANQUE=OK archivos=1", r.stdout)

    def test_lleva_la_config_al_home_del_usuario_existente(self):
        r = self._correr("--usuario", "orion")
        self.assertIn("IDENTIDAD_USUARIO=orion", r.stdout)
        self.assertTrue(
            (self.destino / "home" / "orion" / ".config" / "archivo-de-prueba.txt").is_file())

    def test_configura_autologin_del_instalado(self):
        r = self._correr("--usuario", "orion")
        self.assertIn("IDENTIDAD_AUTOLOGIN=OK usuario=orion", r.stdout,
                      r.stdout + r.stderr)
        raiz = self.destino / "etc" / "systemd" / "system"
        dropin = raiz / "getty@tty1.service.d" / "autologin.conf"
        self.assertTrue(dropin.is_file(), r.stdout + r.stderr)
        texto = dropin.read_text()
        self.assertIn("--autologin orion", texto)
        self.assertIn("--noclear %I $TERM", texto)
        sddm = raiz / "sddm.service"
        self.assertTrue(sddm.is_symlink(), "sddm.service debe quedar enmascarado")
        self.assertEqual(os.readlink(sddm), "/dev/null")
        self.assertFalse((raiz / "display-manager.service").exists())
        perfil = (self.destino / "home" / "orion" / ".bash_profile").read_text()
        self.assertIn("startplasma-wayland", perfil)
        self.assertIn("XDG_VTNR", perfil)

    def test_sin_usuario_no_configura_autologin(self):
        r = self._correr()
        self.assertNotIn("IDENTIDAD_AUTOLOGIN=", r.stdout)
        self.assertFalse(
            (self.destino / "etc" / "systemd" / "system" /
             "getty@tty1.service.d" / "autologin.conf").exists())

    def test_sin_usuario_no_toca_homes(self):
        r = self._correr()
        self.assertNotIn("IDENTIDAD_USUARIO=", r.stdout)

    def test_destino_inexistente_sale_sin_copiar(self):
        r = subprocess.run([BASH, str(SCRIPT), "--destino", str(self.tmp / "no-existe"),
                            "--origen", str(self.origen)],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("destino_inexistente", r.stdout + r.stderr)

    def test_destino_que_no_es_un_sistema_sale_sin_copiar(self):
        vacio = self.tmp / "cualquier-carpeta"
        vacio.mkdir()
        r = subprocess.run([BASH, str(SCRIPT), "--destino", str(vacio),
                            "--origen", str(self.origen)],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("destino_no_parece_sistema", r.stdout + r.stderr)

    def test_sin_destino_dice_el_uso(self):
        r = subprocess.run([BASH, str(SCRIPT)], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("IDENTIDAD=FAIL motivo=uso", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
