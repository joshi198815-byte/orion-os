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

    def test_la_sonda_verifica_las_herramientas_de_kde(self):
        """Los scripts propios usan kdialog/kwriteconfig (bienvenida),
        plasma-apply-wallpaperimage (fondo) y qdbus6|dbus-send (escritorio). Si
        faltan, no hacen nada y no hay error visible: la sonda los comprueba."""
        junto = "\n".join(self.sonda)
        for clave in ("kdialog", "kwriteconfig6", "plasma-apply-wallpaperimage",
                      "qdbus6", "dbus-send"):
            self.assertIn(clave, junto, "la sonda no comprueba " + clave)

    def test_la_sonda_cubre_el_instalador_y_el_asistente(self):
        """Chequeos que se agregaron: archinstall en la ISO, el binario del
        asistente, aplay/espeak-ng (la voz) y la marca del menu de arranque."""
        junto = "\n".join(self.sonda)
        for clave in ("archinstall", "orion-asistente", "aplay", "espeak-ng",
                      "marca_arranque"):
            self.assertIn(clave, junto, "la sonda no comprueba " + clave)

    def test_el_umbral_se_deriva_de_la_lista(self):
        """chequeos_esperados() cuenta las lineas con ambos caminos."""
        mod = _modulo_diag()
        self.assertEqual(mod.chequeos_esperados(), len(
            [c for c in self.sonda if "CHK_ok=" in c and "CHK_FAIL=" in c]))

    def test_el_veredicto_exige_el_minimo_de_checks(self):
        """El umbral se DERIVA de la lista de chequeos, no es un numero fijo.

        Con los chequeos que hoy tiene ORDENES_SONDA (22), un umbral fijo viejo deja
        mitad sin correr. Ahora es `chequeos_esperados() - 1` (el -1 tolera una
        linea perdida por la consola serie; los fallos reales ya salen por
        `fallos`, que se evalua antes).
        """
        self.assertIn("SONDA_IDENTIDAD=OK", self.texto)
        self.assertIn("SONDA_IDENTIDAD=FAIL", self.texto)
        self.assertIn("def chequeos_esperados", self.texto)
        self.assertIn("chequeos_esperados() - 1", self.texto)
        self.assertNotRegex(self.texto, r"oks >= \d+$")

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

def _modulo_diag():
    """Carga el script de diagnostico (tiene guiones en el nombre: por path)."""
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("orion_diag_mod", str(DIAG))
    modulo = importlib.util.module_from_spec(spec)
    anterior = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(modulo)
    finally:
        sys.dont_write_bytecode = anterior
    return modulo


def _evaluar_sonda():
    return _modulo_diag().evaluar_sonda


class EvaluarSondaTest(unittest.TestCase):
    """El veredicto de la sonda, sin QEMU.

    Dos bugs reales que vivieron aca:
      - contar `CHK_FAIL=` por substring: la consola ECOSA la linea de comando y
        esa linea trae `echo CHK_FAIL=...` (run 49484331485: motivo con 8
        nombres falsos);
      - leer solo el tail de la consola (run 49482362928: sonda_no_termino con
        los 11 CHK_ok ya impresos).
    """

    def setUp(self):
        self.mod = _modulo_diag()
        self.evaluar = self.mod.evaluar_sonda
        self.n = self.mod.chequeos_esperados()

    def _ok(self, cuantos=None):
        cuantos = self.n if cuantos is None else cuantos
        return ["CHK_ok=c%d" % i for i in range(cuantos)]

    def test_todos_ok_con_fin_da_ok(self):
        texto = "\n".join(self._ok() + ["SONDA_FIN"])
        veredicto, motivo, oks, fallos = self.evaluar(texto)
        self.assertEqual(veredicto, "OK")
        self.assertEqual(motivo, "")
        self.assertEqual(oks, self.n)
        self.assertEqual(fallos, [])

    def test_un_fallo_real_da_fail_con_el_nombre(self):
        texto = "\n".join(["CHK_ok=a", "CHK_ok=b", "CHK_FAIL=teclado",
                            "CHK_ok=c", "CHK_ok=d", "CHK_ok=e", "CHK_ok=f",
                            "CHK_ok=g", "CHK_ok=h", "CHK_ok=i", "SONDA_FIN"])
        veredicto, motivo, oks, fallos = self.evaluar(texto)
        self.assertEqual(veredicto, "FAIL")
        self.assertEqual(motivo, "teclado")
        self.assertIn("teclado", fallos)

    def test_el_eco_del_comando_no_cuenta_como_fallo(self):
        """La consola reimprime el comando, que contiene 'echo CHK_FAIL=...'."""
        texto = ("$ grep -q x /algo && echo CHK_ok=osrelease || echo CHK_FAIL=osrelease\n"
                 "CHK_ok=osrelease\n"
                 + "\n".join(self._ok(self.n - 1)) + "\nSONDA_FIN\n")
        veredicto, motivo, oks, fallos = self.evaluar(texto)
        self.assertEqual(veredicto, "OK", "el eco del comando se conto como fallo")
        self.assertEqual(fallos, [])
        self.assertEqual(oks, self.n)

    def test_sin_la_marca_final_no_es_ok(self):
        veredicto, motivo, _, _ = self.evaluar("\n".join("CHK_ok=%d" % i for i in range(11)))
        self.assertEqual(veredicto, "FAIL")
        self.assertEqual(motivo, "sonda_no_termino")

    def test_pocos_checks_no_es_ok(self):
        veredicto, motivo, oks, _ = self.evaluar("CHK_ok=a\nCHK_ok=b\nSONDA_FIN\n")
        self.assertEqual(veredicto, "FAIL")
        self.assertIn("pocos_checks", motivo)
        self.assertEqual(oks, 2)

    def test_consola_vacia_no_es_ok(self):
        veredicto, motivo, oks, _ = self.evaluar("")
        self.assertEqual(veredicto, "FAIL")
        self.assertEqual(oks, 0)
        self.assertEqual(motivo, "sonda_no_termino")


if __name__ == "__main__":
    unittest.main()
