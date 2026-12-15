"""Contrato de orion-lanzar: el lanzador de apps del menu ORION.

Por que existe: el menu usaba `Qt.openUrlExternally("applications:<app>.desktop")`
y ese esquema lo usa Kicker como identificador de ACTIVIDAD
(kicker/appentry.cpp: notifyAccessed(QUrl("applications:" + storageId))), no como
lanzador garantizado. Ahora el menu llama a este script por el dataengine
"executable", y el script resuelve el .desktop y ejecuta su Exec=.

Se prueba FUNCIONALMENTE con ORION_APPS_DIR (carpeta de .desktop de prueba): el
script escribe el efe‌cto (un archivo marcador) y no depende de apps reales.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
LANZAR = AIROOT / "usr" / "local" / "bin" / "orion-lanzar"
MENU = (AIROOT / "usr" / "share" / "plasma" / "plasmoids" /
        "org.orion.menu" / "contents" / "ui" / "main.qml")
PROFILEDEF = REPO / "orion-profile" / "profiledef.sh"
IDENTIDAD = AIROOT / "usr" / "local" / "bin" / "orion-identidad"
BASH = shutil.which("bash")


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class LanzarContratoTest(unittest.TestCase):
    def test_existe_con_755_y_llega_al_instalado(self):
        self.assertTrue(LANZAR.is_file(), "falta /usr/local/bin/orion-lanzar")
        self.assertIn('["/usr/local/bin/orion-lanzar"]="0:0:755"', leer(PROFILEDEF))
        self.assertIn('"usr/local/bin/orion-lanzar"', leer(IDENTIDAD))

    def test_el_menu_lanza_por_orion_lanzar(self):
        qml = leer(MENU)
        self.assertIn('engine: "executable"', qml)
        self.assertIn("/usr/local/bin/orion-lanzar", qml)
        self.assertIn("connectSource", qml)

    def test_el_menu_conserva_el_respaldo_del_esquema(self):
        """Si el dataengine executable no esta, cae al esquema applications:."""
        qml = leer(MENU)
        self.assertIn('Qt.openUrlExternally("applications:" + app)', qml)
        self.assertRegex(qml, r"catch\s*\(e\)")

    def test_las_llaves_del_qml_estan_balanceadas(self):
        qml = leer(MENU)
        self.assertEqual(qml.count("{"), qml.count("}"),
                         "llaves desbalanceadas en main.qml")

    def test_limpia_los_codigos_de_campo_del_exec(self):
        """%U %f %i son de freedesktop: pasarlos al shell rompe el comando."""
        texto = leer(LANZAR)
        self.assertIn("sed -E", texto)
        self.assertRegex(texto, r"\[fFuUidDnkNcmv\]")

    def test_usa_setsid_para_no_morir_con_el_menu(self):
        self.assertIn("setsid", leer(LANZAR))


@unittest.skipUnless(BASH, "hace falta bash")
class LanzarFuncionalTest(unittest.TestCase):
    def setUp(self):
        if os.name == "nt":
            self.skipTest("el bash de Windows es el lanzador de WSL")
        self.tmp = Path(tempfile.mkdtemp(prefix="orion-lanzar-"))
        self.apps = self.tmp / "apps"
        self.apps.mkdir()
        self.marca = self.tmp / "marca.txt"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _desktop(self, nombre, exec_line, tipo="Application"):
        (self.apps / nombre).write_text(
            "[Desktop Entry]\nType=%s\nName=Prueba\nExec=%s\n" % (tipo, exec_line),
            encoding="utf-8")

    def _correr(self, *args):
        env = dict(os.environ, ORION_APPS_DIR=str(self.apps))
        return subprocess.run([BASH, str(LANZAR), *args], capture_output=True,
                              text=True, timeout=60, env=env)

    def test_lanza_el_exec_del_desktop(self):
        self._desktop("prueba.desktop", "/bin/sh -c 'echo hola > %s'" % self.marca)
        r = self._correr("prueba.desktop")
        self.assertIn("ORION_LANZAR=OK", r.stdout + r.stderr)
        # setsid lo deja en segundo plano: se espera un poco al efecto
        import time
        for _ in range(40):
            if self.marca.exists():
                break
            time.sleep(0.05)
        self.assertTrue(self.marca.exists(), "el Exec no se ejecuto")

    def test_quita_los_codigos_de_campo(self):
        """Exec con %U: si no se limpia, el %U llega como argumento literal."""
        self._desktop("con_campos.desktop",
                      "/bin/sh -c 'echo ok > %s' %%U" % self.marca)
        r = self._correr("con_campos.desktop")
        self.assertIn("ORION_LANZAR=OK", r.stdout + r.stderr)
        self.assertNotIn("%U", r.stdout)

    def test_app_inexistente_falla_con_motivo(self):
        r = self._correr("no-existe.desktop")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no_existe", r.stdout + r.stderr)

    def test_no_lanza_un_type_link(self):
        (self.apps / "link.desktop").write_text(
            "[Desktop Entry]\nType=Link\nName=Link\nURL=file:///tmp/\n",
            encoding="utf-8")
        r = self._correr("link.desktop")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("es_link", r.stdout + r.stderr)

    def test_sin_exec_falla(self):
        (self.apps / "vacio.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Vacio\n", encoding="utf-8")
        r = self._correr("vacio.desktop")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sin_exec", r.stdout + r.stderr)

    def test_sin_argumento_dice_el_motivo(self):
        r = self._correr()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("falta_app", r.stdout + r.stderr)

    def test_los_desktop_del_menu_existen_en_la_imagen(self):
        """Todo app: del menu tiene que resolver a un .desktop real del perfil o
        de un paquete que esta en packages.x86_64."""
        qml = leer(MENU)
        apps = set(re.findall(r'app:\s*"([\w.\-]+\.desktop)"', qml))
        self.assertGreaterEqual(len(apps), 4)
        paquetes = {
            l.strip()
            for l in (REPO / "orion-profile" / "packages.x86_64").read_text(
                encoding="utf-8").splitlines()
            if l.strip() and not l.strip().startswith("#")
        }
        proveedor = {
            "firefox.desktop": "firefox",
            "org.kde.discover.desktop": "discover",
            "org.kde.konsole.desktop": "konsole",
            "org.kde.dolphin.desktop": "dolphin",
            "systemsettings.desktop": "plasma-desktop",
        }
        faltan = []
        for app in sorted(apps):
            if (AIROOT / "usr" / "share" / "applications" / app).is_file():
                continue
            prov = proveedor.get(app)
            if prov is None or prov not in paquetes:
                faltan.append(app)
        self.assertEqual(faltan, [], "apps del menu sin .desktop ni paquete: %s" % faltan)


if __name__ == "__main__":
    unittest.main()
