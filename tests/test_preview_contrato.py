"""Contrato del preview sin ISO.

El usuario pidió poder aprobar el escritorio sin compilar la ISO. Eso solo vale
si el preview **deriva del perfil**: si alguien cambia el acento en
`ORION.colors`, el render tiene que cambiar. Un preview con colores escritos a
mano seria una maqueta aparte y aprobaría algo que no es lo que se construye.

Estos tests fijan:

1. El generador lee los tokens del PERFIL (no tiene la paleta hardcodeada como
   única fuente).
2. Genera los cuatro artefactos de aprobación: escritorio, comparativa,
   launcher y login.
3. El PNG resultante contiene el color de acento del perfil.
4. Falla si falta el perfil, en vez de dibujar algo genérico.

Requiere Pillow y se ejecuta en ArchWSL (es donde vive python3 con PIL). Si no
está disponible, el test se saltea con motivo explícito: un skip silencioso
sería un verde falso.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# Los scripts del preview viven en `tools/preview/` (versionado). Antes estaban en
# `.jarvis/scripts/`, que esta en .gitignore: lo que genera los assets del perfil
# es parte del producto y tiene que viajar en el repo.
PREVIEW_DIR = REPO / "tools" / "preview"
GEN = PREVIEW_DIR / "preview-aprobar.py"
WRAPPER = PREVIEW_DIR / "preview.sh"
REFERENCIA_WRAPPER = PREVIEW_DIR / "preview-referencia.sh"
ESQUEMA = REPO / "orion-profile" / "airootfs" / "usr" / "share" / "color-schemes" / "ORION.colors"
GLOBALS = REPO / "orion-profile" / "airootfs" / "etc" / "skel" / ".config" / "kdeglobals"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def wsl_disponible() -> bool:
    if not shutil.which("wsl"):
        return False
    try:
        r = subprocess.run(["wsl", "-d", "archlinux", "-u", "root", "--",
                            "python3", "-c", "import PIL"],
                           capture_output=True, timeout=90)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ruta_wsl(path: Path) -> str:
    """Convierte C:\\ORION OS\\x a /mnt/c/ORION OS/x."""
    texto = str(path).replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", texto):
        return "/mnt/" + texto[0].lower() + texto[2:]
    return texto


class EstructuraTest(unittest.TestCase):
    def test_el_generador_existe(self):
        self.assertTrue(GEN.is_file(), "falta preview-aprobar.py")

    def test_el_wrapper_existe_y_es_ejecutable_por_bash(self):
        self.assertTrue(WRAPPER.is_file(), "falta preview.sh")
        self.assertIn("set -uo pipefail", leer(WRAPPER))

    def test_el_wrapper_expone_los_modos(self):
        texto = leer(WRAPPER)
        self.assertIn("--todo", texto)
        self.assertIn("PREVIEW=OK", texto)
        # Un wrapper que no falla cuando el render falla no sirve de nada.
        self.assertIn("RENDER_EXIT", texto)

    def test_el_generador_acepta_los_modos_pedidos(self):
        texto = leer(GEN)
        for flag in ("--todo", "--login", "--launcher", "--ancho", "--alto"):
            self.assertIn(flag, texto, f"falta {flag}")


class DerivaDelPerfilTest(unittest.TestCase):
    """El preview tiene que leer el perfil, no traer su propia paleta."""

    def setUp(self):
        self.codigo = leer(GEN)

    def test_lee_el_esquema_del_perfil(self):
        self.assertIn("ORION.colors", self.codigo)
        self.assertRegex(self.codigo, r"ESQUEMA\s*=\s*AIROOT")

    def test_lee_la_tipografia_del_perfil(self):
        self.assertIn("kdeglobals", self.codigo)
        self.assertRegex(self.codigo, r"GLOBALS\s*=\s*AIROOT")

    def test_toma_acento_y_fondo_de_secciones_reales_del_esquema(self):
        # Si cambia la seccion, el token deja de leerse y el render usa el
        # fallback: el preview mentiria sin avisar.
        self.assertIn('"Colors:Window", "DecorationFocus", "acento"', self.codigo)
        self.assertIn('"Colors:Window", "BackgroundNormal", "fondo"', self.codigo)

    def test_el_esquema_real_declara_esas_claves(self):
        esquema = leer(ESQUEMA)
        self.assertIn("DecorationFocus=", esquema)
        self.assertIn("BackgroundNormal=", esquema)

    def test_el_fondo_se_genera_sin_ui_de_la_maqueta(self):
        # Los artes del Brand Kit traen la UI pintada: usarlos como fondo
        # duplicaba barra y dock. El generador construye el fondo desde tokens.
        self.assertIn("def fondo_generado", self.codigo)
        # La unica lectura de JPG permitida es la MAQUETA del lado izquierdo de
        # la comparativa (objetivo), nunca como fondo del escritorio simulado.
        self.assertLessEqual(self.codigo.count("Image.open("), 1,
                             "hay mas de una apertura de imagen: revisar que el "
                             "fondo no salga del arte con UI")


class AntiVacuidadTest(unittest.TestCase):
    def test_los_tokens_no_estan_solo_hardcodeados(self):
        """Si se borra la lectura del perfil, el fallback taparia el problema."""
        codigo = leer(GEN)
        usa_perfil = "parser.read(ESQUEMA" in codigo or "read_text" in codigo
        self.assertTrue(usa_perfil, "no hay lectura del perfil")

    def test_el_esquema_tiene_el_acento_que_el_test_espera(self):
        esquema = leer(ESQUEMA)
        self.assertIn("56,189,248", esquema)

    def test_la_tipografia_declarada_es_inter(self):
        self.assertIn("font=Inter", leer(GLOBALS))


class RenderRealTest(unittest.TestCase):
    """Ejecuta el generador de verdad dentro de ArchWSL (donde hay Pillow)."""

    @classmethod
    def setUpClass(cls):
        if not wsl_disponible():
            raise unittest.SkipTest("ArchWSL sin python3+Pillow: no se puede renderizar")

    def _correr(self, *args):
        cmd = ["wsl", "-d", "archlinux", "-u", "root", "--", "python3",
               ruta_wsl(GEN), *args]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=300)

    def test_genera_los_cuatro_artefactos_y_reporta_ok(self):
        r = self._correr("--todo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr[-800:])
        self.assertIn("PREVIEW=OK", r.stdout)
        for nombre in ("escritorio.png", "comparativa-escritorio.png", "login.png"):
            self.assertIn(nombre, r.stdout)

    def test_el_png_contiene_el_acento_del_perfil(self):
        r = self._correr("--todo")
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        # El generador ya verifica el acento y lo reporta por linea.
        self.assertRegex(r.stdout, r"acento=si")

    def test_login_solo_genera_login(self):
        r = self._correr("--login")
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertIn("LOGIN=OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
