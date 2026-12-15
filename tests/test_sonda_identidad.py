"""Contrato de la sonda de identidad dentro del live.

Los tests miran el REPO y el CI mira la captura del escritorio, pero nada
comprobaba que la ISO CONSTRUIDA lleve de verdad la identidad ORION: un archivo
que existe en `orion-profile/` podria no estar en la ISO (permission, typo en
profiledef, un paquete que no se copio). La sonda entra al guest por consola
serie (SSH no entra en el live) y hace los chequeos DENTRO de la imagen.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DIAG = REPO / "tools" / "ci" / "diagnosticar-arranque.py"
WORKFLOW = REPO / ".github" / "workflows" / "iso-vm-test.yml"


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def lista(texto: str, nombre: str) -> list:
    m = re.search(r"(?ms)^%s = \[\n(.*?)^\]" % nombre, texto)
    if not m:
        return []
    return re.findall(r'^\s+"(.*)",\s*$', m.group(1), re.M)


class SondaIdentidadTest(unittest.TestCase):
    def setUp(self):
        self.texto = leer(DIAG)
        self.sonda = lista(self.texto, "ORDENES_SONDA")
        self.wf = leer(WORKFLOW)

    def test_la_sonda_tiene_chequeos(self):
        self.assertGreaterEqual(len(self.sonda), 10, "la sonda es demasiado corta")

    def test_la_sonda_chequea_lo_que_es_orion(self):
        junto = "\n".join(self.sonda)
        for clave in ("os-release", "orion-instalar", "orion-bienvenida",
                      "00-keyboard.conf", "plasmoids", "America/Argentina"):
            self.assertIn(clave, junto, f"la sonda no comprueba {clave}")

    def test_la_sonda_termina_con_una_marca(self):
        """Sin marca final no se distingue 'termino' de 'se corto'."""
        self.assertTrue(any("SONDA_FIN" in c for c in self.sonda))

    def test_cada_chequeo_imprime_ok_o_falla(self):
        """El veredicto sale de contar CHK_ok / CHK_FAIL: todos deben imprimir uno."""
        for c in self.sonda:
            if "SONDA_FIN" in c:
                continue
            self.assertTrue("CHK_ok=" in c and "CHK_FAIL=" in c,
                            "chequeo sin ambos caminos: %s" % c[:70])

    def test_el_veredicto_exige_el_minimo_de_checks(self):
        self.assertIn("SONDA_IDENTIDAD=OK", self.texto)
        self.assertIn("SONDA_IDENTIDAD=FAIL", self.texto)
        self.assertRegex(self.texto, r"oks >= \d+")

    def test_la_sonda_distingue_no_termino_de_fallo(self):
        self.assertIn("sonda_no_termino", self.texto)
        self.assertIn("SONDA_FALLA=", self.texto)

    def test_el_workflow_corre_la_sonda_y_exige_ok(self):
        self.assertIn("diagnosticar-arranque.py --sonda", self.wf)
        self.assertIn("SONDA_IDENTIDAD=OK", self.wf)

    def test_los_flags_no_se_confunden_con_la_ruta_del_iso(self):
        """`iso = sys.argv[1]` tomaba `--sonda` como ruta (run 49480490727:
        DIAG=FAIL motivo=no_se_pudo_extraer_kernel_o_initramfs). La ruta tiene
        que salir del primer argumento que NO empieza con "--"."""
        self.assertNotIn("    iso = sys.argv[1]\n", self.texto)
        self.assertIn('args = [a for a in sys.argv[1:] if not a.startswith("--")]',
                      self.texto)
        self.assertIn("    iso = args[0]", self.texto)

    def test_sin_iso_falla_con_motivo_claro(self):
        self.assertIn("DIAG=FAIL motivo=falta_iso", self.texto)

    def test_la_sonda_corre_antes_de_arrancar_y_su_log_se_sube(self):
        self.assertLess(self.wf.index("Sonda de identidad"), 
                        self.wf.index("Arrancar la ISO y medir el escritorio"))
        self.assertIn("sonda.log", self.wf)


    def test_el_veredicto_lee_la_consola_completa(self):
        """El veredicto sale de consola.log: tiene que ser la sesion entera.

        Medido en el run 49482362928: los 11 CHK_ok y SONDA_FIN se imprimieron,
        pero el veredicto dio sonda_no_termino porque consola.log se escribia con
        `consola.buf`, que guion() resetea despues de cada comando (quedaba solo
        el tail). Ahora hay un acumulador que no se resetea y consola.log se
        escribe con el.
        """
        self.assertIn("self.todo = \"\"", self.texto)
        self.assertIn("self.todo += trozo", self.texto)
        self.assertIn('write_text(consola.todo,', self.texto)
        # el veredicto lee consola.log (escrito con todo), no solo buf
        self.assertIn("consola.log", self.texto)

if __name__ == "__main__":
    unittest.main()
