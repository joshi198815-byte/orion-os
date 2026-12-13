"""Contrato del verificador de respaldo.

El script existe por un riesgo concreto: el usuario va a borrar Windows y su unica
copia de los documentos va a ser un celular Android copiado a mano. Un "ya lo pase"
del explorador de archivos no prueba nada.

Estos tests fijan que el verificador:
- detecta un archivo que falta,
- detecta un archivo cortado a mitad (mismo nombre, distinto tamano),
- detecta contenido cambiado cuando se uso --hash,
- no dice OK con un manifiesto vacio, corrupto o de otra version,
- no pierde archivos por un filtro de exclusion demasiado amplio,
- no pisa dos origenes con el mismo nombre de carpeta.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "verificar-respaldo.py"

sys.path.insert(0, str(REPO / "tools"))
import importlib.util

_spec = importlib.util.spec_from_file_location("verificar_respaldo", SCRIPT)
vr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vr)


def escribir(path: Path, contenido: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contenido, encoding="utf-8")
    return path


class GenerarManifiestoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.origen = self.tmp / "Documentos"
        escribir(self.origen / "carta.txt", "hola")
        escribir(self.origen / "sub" / "notas.md", "mas texto")

    def test_registra_todos_los_archivos(self):
        datos = vr.generar([self.origen], con_hash=False)
        self.assertEqual(datos["total_archivos"], 2)
        self.assertIn("Documentos/carta.txt", datos["archivos"])
        self.assertIn("Documentos/sub/notas.md", datos["archivos"])

    def test_registra_el_tamano_correcto(self):
        datos = vr.generar([self.origen], con_hash=False)
        self.assertEqual(datos["archivos"]["Documentos/carta.txt"]["size"], 4)

    def test_guarda_la_ruta_para_poder_ubicarla_en_el_destino(self):
        datos = vr.generar([self.origen], con_hash=False)
        info = datos["archivos"]["Documentos/sub/notas.md"]
        self.assertEqual(info["path"], "sub/notas.md")
        self.assertEqual(info["origin"], "Documentos")

    def test_ignora_node_modules_y_git(self):
        escribir(self.origen / "node_modules" / "pesado.js", "x" * 100)
        escribir(self.origen / ".git" / "config", "x" * 100)
        datos = vr.generar([self.origen], con_hash=False)
        self.assertEqual(datos["total_archivos"], 2)
        self.assertIn("node_modules", datos["excluidos"])
        self.assertIn(".git", datos["excluidos"])

    def test_no_excluye_archivos_que_solo_empiezan_parecido(self):
        # Defecto real: con `frag in ruta`, ".git" excluia ".gitignore" y
        # "node_modules" excluia "node_modules_viejos". El archivo desaparecia
        # del respaldo sin aviso.
        escribir(self.origen / ".gitignore", "*.log")
        escribir(self.origen / "node_modules_viejos" / "dato.txt", "importante")
        escribir(self.origen / "notas" / ".gitlab-ci.yml", "ci")
        datos = vr.generar([self.origen], con_hash=False)
        self.assertIn("Documentos/.gitignore", datos["archivos"])
        self.assertIn("Documentos/node_modules_viejos/dato.txt", datos["archivos"])
        self.assertIn("Documentos/notas/.gitlab-ci.yml", datos["archivos"])
        self.assertEqual(datos["total_archivos"], 5)

    def test_reporta_cuantos_archivos_excluyo(self):
        # Si no se reporta, el usuario no sabe que una carpeta quedo afuera.
        for i in range(3):
            escribir(self.origen / "node_modules" / f"x{i}.js", "x")
        datos = vr.generar([self.origen], con_hash=False)
        self.assertEqual(datos["excluidos"]["node_modules"], 3)

    def test_con_hash_calcula_sha256(self):
        datos = vr.generar([self.origen], con_hash=True)
        info = datos["archivos"]["Documentos/carta.txt"]
        self.assertIn("sha256", info)
        self.assertEqual(len(info["sha256"]), 64)

    def test_falla_con_origen_inexistente(self):
        with self.assertRaises(SystemExit):
            vr.generar([self.tmp / "no-existe"], con_hash=False)

    def test_no_pisa_dos_origenes_con_el_mismo_nombre(self):
        # C:\Fotos y D:\Fotos generaban la misma clave: el segundo borraba al
        # primero del manifiesto y `verificar` daba OK sobre un subconjunto.
        a = self.tmp / "a" / "Fotos"
        b = self.tmp / "b" / "Fotos"
        escribir(a / "uno.jpg", "aaa")
        escribir(b / "dos.jpg", "bbb")
        datos = vr.generar([a, b], con_hash=False)
        self.assertEqual(datos["total_archivos"], 2)
        self.assertIn("Fotos#1/uno.jpg", datos["archivos"])
        self.assertIn("Fotos#2/dos.jpg", datos["archivos"])

    def test_no_incluye_su_propio_manifiesto(self):
        # Si --salida cae dentro de un origen, la segunda corrida lo metia en el
        # manifiesto y despues `verificar` fallaba por un archivo que nunca se
        # copio al celular.
        salida = self.origen / "respaldo.json"
        datos = vr.generar([self.origen], con_hash=False,
                           excluir_abs=(salida.resolve(),))
        self.assertNotIn("Documentos/respaldo.json", datos["archivos"])

    def test_un_archivo_ilegible_no_aborta_el_manifiesto(self):
        # En AppData/Roaming hay archivos bloqueados (PST de Outlook, DB de apps
        # abiertas). Antes un OSError mataba la corrida entera.
        bloqueado = self.origen / "bloqueado.pst"
        escribir(bloqueado, "x")
        original = vr.sha256

        def falla(path, *a, **kw):
            if Path(path).name == "bloqueado.pst":
                raise PermissionError("bloqueado por otra app")
            return original(path, *a, **kw)

        vr.sha256 = falla
        try:
            datos = vr.generar([self.origen], con_hash=True)
        finally:
            vr.sha256 = original

        self.assertEqual(len(datos["ilegibles"]), 1)
        self.assertIn("bloqueado.pst", datos["ilegibles"][0])
        self.assertNotIn("Documentos/bloqueado.pst", datos["archivos"])
        self.assertEqual(datos["total_archivos"], 2)


class VerificarRespaldoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.origen = self.tmp / "Documentos"
        escribir(self.origen / "carta.txt", "hola")
        escribir(self.origen / "sub" / "notas.md", "mas texto")
        self.manifiesto = vr.generar([self.origen], con_hash=False)

        self.destino = self.tmp / "celular"
        escribir(self.destino / "Documentos" / "carta.txt", "hola")
        escribir(self.destino / "Documentos" / "sub" / "notas.md", "mas texto")

    def test_copia_identica_pasa(self):
        ok, problemas = vr.verificar(self.manifiesto, self.destino)
        self.assertTrue(ok, problemas)
        self.assertEqual(problemas, [])

    def test_detecta_archivo_faltante(self):
        (self.destino / "Documentos" / "sub" / "notas.md").unlink()
        ok, problemas = vr.verificar(self.manifiesto, self.destino)
        self.assertFalse(ok)
        self.assertTrue(any("FALTA" in p and "notas.md" in p for p in problemas))

    def test_detecta_archivo_cortado(self):
        # El caso real: el explorador corta la copia y deja el archivo a medias.
        escribir(self.destino / "Documentos" / "carta.txt", "ho")
        ok, problemas = vr.verificar(self.manifiesto, self.destino)
        self.assertFalse(ok)
        self.assertTrue(any("TAMANO" in p for p in problemas))

    def test_con_hash_detecta_contenido_distinto_del_mismo_tamano(self):
        datos = vr.generar([self.origen], con_hash=True)
        escribir(self.destino / "Documentos" / "carta.txt", "HOLA")
        ok, problemas = vr.verificar(datos, self.destino)
        self.assertFalse(ok)
        self.assertTrue(any("HASH" in p for p in problemas))

    def test_sin_hash_no_pretende_detectar_contenido(self):
        # Honestidad del contrato: sin --hash solo se compara tamano.
        escribir(self.destino / "Documentos" / "carta.txt", "HOLA")
        ok, _ = vr.verificar(self.manifiesto, self.destino)
        self.assertTrue(ok)

    def test_destino_inexistente_falla(self):
        ok, problemas = vr.verificar(self.manifiesto, self.tmp / "nada")
        self.assertFalse(ok)
        self.assertTrue(any("no existe el destino" in p for p in problemas))

    def test_manifiesto_vacio_no_pasa(self):
        # Un manifiesto vacio daria "0 problemas" y un falso RESPALDO=OK.
        ok, problemas = vr.verificar({"archivos": {}}, self.destino)
        self.assertFalse(ok)
        self.assertTrue(any("vacio" in p for p in problemas))

    def test_tolera_copia_sin_la_carpeta_de_origen(self):
        # Copiar el contenido y no la carpeta es habitual en el celular.
        plano = self.tmp / "plano"
        escribir(plano / "carta.txt", "hola")
        escribir(plano / "sub" / "notas.md", "mas texto")
        ok, problemas = vr.verificar(self.manifiesto, plano)
        self.assertTrue(ok, problemas)

    def test_verifica_los_dos_origenes_homonimos(self):
        a = self.tmp / "a" / "Fotos"
        b = self.tmp / "b" / "Fotos"
        escribir(a / "uno.jpg", "aaa")
        escribir(b / "dos.jpg", "bbb")
        datos = vr.generar([a, b], con_hash=False)
        destino = self.tmp / "cel"
        escribir(destino / "uno.jpg", "aaa")
        escribir(destino / "dos.jpg", "bbb")
        ok, problemas = vr.verificar(datos, destino)
        self.assertTrue(ok, problemas)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.origen = self.tmp / "Documentos"
        escribir(self.origen / "a.txt", "contenido")
        self.manifiesto = self.tmp / "respaldo.json"

    def _run(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args],
                              capture_output=True, text=True, timeout=120)

    def test_generar_escribe_el_manifiesto_y_dice_ok(self):
        r = self._run("generar", "--origen", str(self.origen),
                      "--salida", str(self.manifiesto))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MANIFIESTO=OK", r.stdout)
        self.assertTrue(self.manifiesto.is_file())
        json.loads(self.manifiesto.read_text(encoding="utf-8"))

    def test_generar_reporta_lo_excluido(self):
        escribir(self.origen / "node_modules" / "x.js", "x")
        r = self._run("generar", "--origen", str(self.origen),
                      "--salida", str(self.manifiesto))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("NO_RESPALDADO=1", r.stdout)

    def test_verificar_copia_buena_sale_cero(self):
        self._run("generar", "--origen", str(self.origen), "--salida", str(self.manifiesto))
        destino = self.tmp / "celular"
        escribir(destino / "Documentos" / "a.txt", "contenido")
        r = self._run("verificar", "--manifiesto", str(self.manifiesto),
                      "--destino", str(destino))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RESPALDO=OK", r.stdout)

    def test_verificar_copia_mala_sale_uno_y_avisa(self):
        self._run("generar", "--origen", str(self.origen), "--salida", str(self.manifiesto))
        destino = self.tmp / "celular"
        destino.mkdir(parents=True, exist_ok=True)
        r = self._run("verificar", "--manifiesto", str(self.manifiesto),
                      "--destino", str(destino))
        self.assertEqual(r.returncode, 1)
        self.assertIn("RESPALDO=FALLA", r.stdout)
        self.assertIn("NO borres Windows", r.stdout)

    def test_manifiesto_corrupto_no_es_traceback(self):
        # Defecto real: json.loads sin try escupia JSONDecodeError.
        self.manifiesto.write_text('{"version": 2, "archivos": {', encoding="utf-8")
        r = self._run("verificar", "--manifiesto", str(self.manifiesto),
                      "--destino", str(self.tmp))
        self.assertEqual(r.returncode, 2)
        self.assertIn("RESPALDO=FALLA", r.stdout)
        self.assertIn("JSON", r.stdout)
        self.assertNotIn("Traceback", r.stderr)

    def test_manifiesto_de_otra_version_se_rechaza(self):
        self.manifiesto.write_text(json.dumps({"version": 1, "archivos": {}}),
                                   encoding="utf-8")
        r = self._run("verificar", "--manifiesto", str(self.manifiesto),
                      "--destino", str(self.tmp))
        self.assertEqual(r.returncode, 2)
        self.assertIn("regeneralo", r.stdout)

    def test_manifiesto_inexistente_no_es_traceback(self):
        r = self._run("verificar", "--manifiesto", str(self.tmp / "nada.json"),
                      "--destino", str(self.tmp))
        self.assertEqual(r.returncode, 2)
        self.assertIn("RESPALDO=FALLA", r.stdout)


class AntiVacuidadTest(unittest.TestCase):
    def test_el_detector_de_exclusion_no_excluye_todo(self):
        self.assertIsNotNone(vr.motivo_exclusion("node_modules/x.js"))
        self.assertIsNotNone(vr.motivo_exclusion("AppData/Local/Temp/a.tmp"))
        self.assertIsNone(vr.motivo_exclusion("Documents/carta.txt"))

    def test_la_exclusion_por_segmento_no_confunde_prefijos(self):
        # Si esto cambia a `frag in ruta`, estos dos casos se rompen.
        self.assertIsNone(vr.motivo_exclusion(".gitignore"))
        self.assertIsNone(vr.motivo_exclusion("node_modules_viejos/dato.txt"))
        self.assertIsNotNone(vr.motivo_exclusion("sub/.git/config"))

    def test_la_exclusion_de_temp_no_alcanza_a_temporal(self):
        self.assertIsNotNone(vr.motivo_exclusion("AppData/Local/Temp/x"))
        self.assertIsNone(vr.motivo_exclusion("Documents/Temporal/nota.txt"))

    def test_el_manifiesto_vacio_seria_ok_sin_la_guarda(self):
        # Sin el chequeo explicito, "not problemas" para 0 archivos es True.
        self.assertNotIn("archivos", {})
        self.assertTrue(all([]))  # la lista vacia de problemas es "verdadera" en espiritu


if __name__ == "__main__":
    unittest.main()
