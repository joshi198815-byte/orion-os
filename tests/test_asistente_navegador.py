"""Contrato del asistente y del navegador de ORION OS (F3).

El asistente es la pieza donde es mas facil mentir: se puede escribir un menu que
diga "asistente inteligente" y no haga nada. Estos tests fijan lo que hace de
verdad:

- resuelve comandos locales y dice claramente cuando no sabe;
- no finge voz si falta vosk/piper;
- no promete un modelo de lenguaje que no esta;
- avisa si una app no esta instalada en vez de fallar en silencio.

El navegador es Firefox con politicas: se verifica que el `policies.json` sea
JSON valido y que apague lo que consume recursos y manda datos.
"""

import importlib.util
import json
import subprocess
import sys
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
ASISTENTE = AIROOT / "usr" / "local" / "bin" / "orion-asistente"
DESKTOP = AIROOT / "usr" / "share" / "applications" / "orion-asistente.desktop"
POLICIES = AIROOT / "usr" / "lib" / "firefox" / "distribution" / "policies.json"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"


def _cargar():
    """Importa el asistente, que no tiene extension .py.

    OJO: con el bytecode activado, Python deja un `__pycache__` DENTRO de
    `airootfs/usr/local/bin/` y esa basura se copia a la ISO. Se desactiva la
    escritura de .pyc mientras dura la carga.
    """
    anterior = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = SourceFileLoader("orion_asistente_under_test", str(ASISTENTE))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        modulo = importlib.util.module_from_spec(spec)
        loader.exec_module(modulo)
        return modulo
    finally:
        sys.dont_write_bytecode = anterior


class AsistenteComandosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = _cargar()

    def test_estado_responde_con_la_version_y_el_modo(self):
        salida = self.a.responder("estado")
        self.assertIn("ORION OS", salida)
        self.assertIn("modo", salida)

    def test_salir_es_una_sentencia_y_no_texto(self):
        for palabra in ("salir", "exit", "quit", " SALIR "):
            self.assertEqual(self.a.responder(palabra), "__SALIR__")

    def test_ayuda_lista_los_comandos_reales(self):
        salida = self.a.responder("ayuda")
        for comando in ("estado", "abrir", "jarvis", "salir"):
            self.assertIn(comando, salida)

    def test_lo_que_no_sabe_lo_dice_sin_inventar(self):
        salida = self.a.responder("cual es el sentido de la vida")
        self.assertIn("no tengo una accion", salida.lower())
        self.assertIn("ayuda", salida.lower())

    def test_entrada_vacia_no_rompe(self):
        self.assertIn("No escuche nada", self.a.responder(""))
        self.assertIn("No escuche nada", self.a.responder("   "))

    def test_abrir_una_app_desconocida_lo_dice(self):
        salida = self.a.abrir_app("photoshop")
        self.assertIn("No conozco", salida)

    def test_abrir_una_app_no_instalada_lo_dice(self):
        # shutil.which devuelve None: el asistente no puede lanzarla y lo avisa.
        original = self.a.shutil.which
        self.a.shutil.which = lambda _x: None
        try:
            salida = self.a.abrir_app("terminal")
        finally:
            self.a.shutil.which = original
        self.assertIn("no esta instalado", salida)

    def test_abrir_quita_el_articulo(self):
        # "abrir el navegador" y "abrir navegador" tienen que dar lo mismo.
        # Popen parcheado: sin esto el test abre Firefox de verdad durante la
        # suite (y en el host de desarrollo lanza una app real).
        lanzados = []
        original_popen = self.a.subprocess.Popen
        original_which = self.a.shutil.which
        self.a.subprocess.Popen = lambda cmd, **kw: lanzados.append(cmd)
        self.a.shutil.which = lambda nombre: f"/usr/bin/{nombre}"
        try:
            con_articulo = self.a.responder("abrir el navegador")
            sin_articulo = self.a.responder("abrir navegador")
        finally:
            self.a.subprocess.Popen = original_popen
            self.a.shutil.which = original_which
        self.assertEqual(con_articulo, sin_articulo)
        self.assertEqual(len(lanzados), 2)
        self.assertTrue(all("firefox" in cmd[0] for cmd in lanzados))

    def test_abrir_una_app_real_lanza_el_ejecutable(self):
        lanzados = []
        original_popen = self.a.subprocess.Popen
        original_which = self.a.shutil.which
        self.a.subprocess.Popen = lambda cmd, **kw: lanzados.append(cmd)
        self.a.shutil.which = lambda nombre: f"/usr/bin/{nombre}"
        try:
            salida = self.a.abrir_app("terminal")
        finally:
            self.a.subprocess.Popen = original_popen
            self.a.shutil.which = original_which
        self.assertIn("Abriendo konsole", salida)
        self.assertEqual(lanzados, [["/usr/bin/konsole"]])

    def test_jarvis_sin_repo_dice_donde_lo_espera(self):
        # isfile parcheado: sin esto, si el host tuviera ~/jarvis, el test
        # arrancaria `npm run dev` de verdad.
        original = self.a.os.path.isfile
        self.a.os.path.isfile = lambda _p: False
        try:
            salida = self.a.abrir_jarvis()
        finally:
            self.a.os.path.isfile = original
        self.assertIn("Jarvis no esta en", salida)
        self.assertIn(self.a.JARVIS_DIR, salida)

    def test_jarvis_con_repo_pero_sin_npm_lo_dice(self):
        original_isfile = self.a.os.path.isfile
        original_which = self.a.shutil.which
        self.a.os.path.isfile = lambda _p: True
        self.a.shutil.which = lambda _x: None
        try:
            salida = self.a.abrir_jarvis()
        finally:
            self.a.os.path.isfile = original_isfile
            self.a.shutil.which = original_which
        self.assertIn("Falta npm", salida)


class AsistenteNoMienteTest(unittest.TestCase):
    """Lo que el asistente NO hace tiene que estar declarado en el codigo."""

    @classmethod
    def setUpClass(cls):
        cls.a = _cargar()
        cls.src = ASISTENTE.read_text(encoding="utf-8")

    def test_sin_vosk_y_piper_el_modo_es_texto(self):
        original_vosk, original_piper = self.a._tiene_vosk, self.a._piper_listo
        self.a._tiene_vosk = lambda: False
        self.a._piper_listo = lambda: False
        try:
            self.assertEqual(self.a.detectar_modo(), "texto")
        finally:
            self.a._tiene_vosk, self.a._piper_listo = original_vosk, original_piper

    def test_detecta_voz_solo_con_las_tres_piezas(self):
        # vosk (escucha) + piper (binario) + modelo (voz real). Falta una, es
        # texto: declarar "voz" sin modelo es prometer audio que no suena.
        original_vosk, original_piper = self.a._tiene_vosk, self.a._piper_listo
        try:
            self.a._tiene_vosk = lambda: True
            self.a._piper_listo = lambda: False
            self.assertEqual(self.a.detectar_modo(), "texto")
            self.a._tiene_vosk = lambda: False
            self.a._piper_listo = lambda: True
            self.assertEqual(self.a.detectar_modo(), "texto")
            self.a._tiene_vosk = lambda: True
            self.assertEqual(self.a.detectar_modo(), "voz")
        finally:
            self.a._tiene_vosk, self.a._piper_listo = original_vosk, original_piper

    def test_piper_sin_modelo_no_se_declara_listo(self):
        original_piper = self.a._tiene_piper
        original_isfile = self.a.os.path.isfile
        self.a._tiene_piper = lambda: True
        self.a.os.path.isfile = lambda _p: False
        try:
            self.assertFalse(self.a._piper_listo())
        finally:
            self.a._tiene_piper = original_piper
            self.a.os.path.isfile = original_isfile

    def test_hablar_pasa_el_modelo_y_reproduce_el_pcm(self):
        # Defecto original: piper se llamaba sin --model y su PCM iba a
        # /dev/null, asi que el modo "voz" nunca sonaba.
        original_piper = self.a._piper_listo
        original_which = self.a.shutil.which
        llamadas = []

        def falso_run(cmd, **kw):
            llamadas.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"PCM")

        original_run = self.a.subprocess.run
        self.a._piper_listo = lambda: True
        self.a.shutil.which = lambda nombre: f"/usr/bin/{nombre}"
        self.a.subprocess.run = falso_run
        try:
            self.a.hablar("hola")
        finally:
            self.a._piper_listo = original_piper
            self.a.shutil.which = original_which
            self.a.subprocess.run = original_run

        self.assertEqual(llamadas[0][0], "piper")
        self.assertIn("--model", llamadas[0])
        self.assertIn(self.a.PIPER_MODELO, llamadas[0])
        self.assertEqual(llamadas[1][0], "aplay")

    def test_hablar_cae_a_espeak_si_piper_falla(self):
        original_piper = self.a._piper_listo
        original_which = self.a.shutil.which
        llamadas = []

        def falso_run(cmd, **kw):
            llamadas.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, stdout=b"")

        original_run = self.a.subprocess.run
        self.a._piper_listo = lambda: True
        self.a.shutil.which = lambda nombre: f"/usr/bin/{nombre}"
        self.a.subprocess.run = falso_run
        try:
            self.a.hablar("hola")
        finally:
            self.a._piper_listo = original_piper
            self.a.shutil.which = original_which
            self.a.subprocess.run = original_run

        self.assertEqual(llamadas[0][0], "piper")
        self.assertEqual(llamadas[-1][0], "espeak-ng")

    def test_no_importa_ningun_sdk_de_modelo_de_lenguaje(self):
        # Si algun dia se integra uno, este test obliga a declararlo.
        for prohibido in ("import openai", "import anthropic", "from openai",
                          "from anthropic", "import transformers"):
            self.assertNotIn(prohibido, self.src)

    def test_el_docstring_declara_que_no_hay_modelo(self):
        self.assertIn("No hay modelo de lenguaje incluido", self.src)


class AsistenteCliTest(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, str(ASISTENTE), *args],
                              capture_output=True, text=True, timeout=60)

    def test_check_sale_cero_y_dice_ok(self):
        r = self._run("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ASISTENTE=OK", r.stdout)

    def test_check_json_es_json_valido_con_las_claves_esperadas(self):
        r = self._run("--check", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        datos = json.loads(r.stdout)
        for clave in ("version", "modo", "vosk", "piper", "ram_total_mb"):
            self.assertIn(clave, datos)
        self.assertIn(datos["modo"], ("texto", "voz"))

    def test_texto_responde_una_frase(self):
        r = self._run("--texto", "estado")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ORION OS", r.stdout)

    def test_texto_desconocido_no_falla(self):
        r = self._run("--texto", "haceme un cafe")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ayuda", r.stdout.lower())

    def test_voz_prueba_falla_con_motivo_si_no_estan_las_piezas(self):
        """`--voz-prueba` no puede fingir OK sin piper/vosk/ffmpeg.

        En una maquina con la voz instalada (modo=voz) esta prueba no aplica:
        ahi el camino OK lo verifica la sonda dentro del live.
        """
        if "modo=voz" in self._run("--check").stdout:
            self.skipTest("esta maquina tiene la voz completa instalada")
        r = self._run("--voz-prueba")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("VOZ_PRUEBA=FAIL motivo=", r.stdout)
        self.assertNotIn("VOZ_PRUEBA=OK", r.stdout)


class LanzadorTest(unittest.TestCase):
    def setUp(self):
        self.desktop = DESKTOP.read_text(encoding="utf-8")

    def test_es_un_lanzador_de_aplicacion(self):
        self.assertIn("Type=Application", self.desktop)

    def test_ejecuta_el_asistente(self):
        self.assertRegex(self.desktop, r"(?m)^Exec=.*orion-asistente")

    def test_tiene_nombre_en_espanol(self):
        self.assertIn("Name[es]=Asistente ORION", self.desktop)

    def test_el_lanzador_no_envuelve_una_terminal_en_otra(self):
        # Exec ya usa `konsole --hold -e`: con Terminal=true se abririan dos.
        self.assertRegex(self.desktop, r"(?m)^Terminal=false$")
        self.assertIn("konsole --hold -e orion-asistente", self.desktop)


class PoliticasDeFirefoxTest(unittest.TestCase):
    """Firefox es el navegador; el `policies.json` es lo que lo vuelve ORION."""

    @classmethod
    def setUpClass(cls):
        cls.datos = json.loads(POLICIES.read_text(encoding="utf-8"))
        cls.politicas = cls.datos["policies"]

    def test_el_archivo_es_json_valido_y_tiene_policies(self):
        self.assertIn("policies", self.datos)
        self.assertIsInstance(self.politicas, dict)

    def test_apaga_la_telemetria(self):
        self.assertTrue(self.politicas["DisableTelemetry"])

    def test_no_ofrece_guardar_contrasenas(self):
        # Un live que guarda contrasenas sin cifrado maestro es un riesgo real.
        self.assertFalse(self.politicas["OfferToSaveLogins"])
        self.assertFalse(self.politicas["PasswordManagerEnabled"])

    def test_la_home_esta_fijada(self):
        home = self.politicas["Homepage"]
        self.assertTrue(home["Locked"])
        self.assertEqual(home["StartPage"], "homepage")

    def test_sin_pocket_ni_sponsoreados(self):
        self.assertTrue(self.politicas["DisablePocket"])
        home = self.politicas["FirefoxHome"]
        self.assertFalse(home["SponsoredTopSites"])
        self.assertFalse(home["SponsoredPocket"])

    def test_sin_sugerencias_de_busqueda_ni_precarga(self):
        self.assertFalse(self.politicas["SearchSuggestEnabled"])
        self.assertFalse(self.politicas["NetworkPrediction"])

    def test_habilita_aceleracion_por_video_para_no_gastar_cpu(self):
        prefs = self.politicas["Preferences"]
        self.assertTrue(prefs["media.ffmpeg.vaapi.enabled"]["Value"])

    def test_no_instala_extensiones_por_politica(self):
        # Instalar extensiones a la fuerza desde el ISO es una decision de
        # producto que nadie pidio.
        self.assertNotIn("ExtensionSettings", self.politicas)

    def test_no_hay_bookmarks_a_rutas_inexistentes(self):
        # Un bookmark a file:///usr/share/doc/orion/ moria en toda ISO porque
        # ese directorio no se empaqueta: 404 garantizado en el navegador.
        airoot = REPO / "orion-profile" / "airootfs"
        for entrada in self.politicas.get("Bookmarks", []):
            url = entrada["URL"]
            if url.startswith("file:///"):
                self.assertTrue((airoot / url[len("file:///"):]).exists(),
                                f"bookmark a ruta inexistente: {url}")

    def test_la_barra_muestra_los_bookmarks_si_se_declaran(self):
        # "never" con bookmarks en Placement=toolbar los dejaba invisibles.
        if self.politicas.get("Bookmarks"):
            self.assertNotEqual(self.politicas["DisplayBookmarksToolbar"], "never")

    def test_la_politica_de_motores_de_busqueda_frena_instalaciones(self):
        # Contradecia el resto del archivo: todo lo demas frena servicios
        # externos (telemetria, Pocket, guardar contrasenas).
        self.assertTrue(self.politicas["SearchEngines"]["PreventInstalls"])


class CoherenciaConElPerfilTest(unittest.TestCase):
    def setUp(self):
        self.paquetes = PAQUETES.read_text(encoding="utf-8").split()

    def test_firefox_esta_en_los_paquetes(self):
        self.assertIn("firefox", self.paquetes)

    def test_konsole_esta_porque_el_lanzador_lo_usa(self):
        # El lanzador ejecuta `konsole --hold -e orion-asistente`: sin konsole
        # el .desktop existe y no abre nada.
        self.assertIn("Exec=konsole", DESKTOP.read_text(encoding="utf-8"))
        self.assertIn("konsole", self.paquetes)

    def test_el_asistente_es_ejecutable_en_la_imagen(self):
        # profiledef.sh le da permisos 0755; un espacio o un modo invalido hace
        # abortar mkarchiso (install -m) al final del build.
        profiledef = (REPO / "orion-profile" / "profiledef.sh").read_text(encoding="utf-8")
        self.assertIn('/usr/local/bin/orion-asistente"]="0:0:755"', profiledef)

    def test_los_permisos_del_perfil_son_modo_octal_valido(self):
        import re
        profiledef = (REPO / "orion-profile" / "profiledef.sh").read_text(encoding="utf-8")
        bloque = profiledef.split("file_permissions=(", 1)[1].split(")", 1)[0]
        modos = re.findall(r'\]="([^"\n]+)"', bloque)
        self.assertGreaterEqual(len(modos), 1)
        for modo in modos:
            usuario, grupo, permisos = modo.split(":")
            self.assertRegex(usuario, r"^\d+$", modo)
            self.assertRegex(grupo, r"^\d+$", modo)
            self.assertRegex(permisos, r"^[0-7]{3,4}$", f"modo invalido: {modo!r}")


class AntiVacuidadTest(unittest.TestCase):
    def test_el_detector_de_apps_no_devuelve_none_para_una_app_real(self):
        a = _cargar()
        self.assertIsNotNone(a.APPS["terminal"][1])

    def test_el_check_de_telemetria_fallaria_con_el_valor_opuesto(self):
        self.assertNotEqual(json.loads(POLICIES.read_text(encoding="utf-8"))
                            ["policies"]["DisableTelemetry"], False)

    def test_el_regex_del_exec_no_matchea_un_lanzador_ajeno(self):
        import re
        self.assertIsNone(re.search(r"(?m)^Exec=.*orion-asistente$",
                                    "Exec=firefox %u"))
        self.assertIsNotNone(re.search(r"(?m)^Exec=.*orion-asistente$",
                                       "Exec=konsole --hold -e orion-asistente"))


if __name__ == "__main__":
    unittest.main()
