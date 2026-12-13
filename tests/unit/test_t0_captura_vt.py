"""La captura in-guest tiene que saber qué VT mira antes de capturar.

Fallo medido el 2026-12-13: `screendump` devolvía `lum=0.0 color=0.0 bordes=0.0`
(negro/gris de consola) mientras el shell reportaba `ORION Desktop expuesta=1` con
el wallpaper en `status=1 size=1920x1080`. La diferencia con las capturas buenas
del hito (selector p8, dock p9) es la **VT activa**: esas se tomaron tras
`send-key ctrl alt f1` sobre un guest en la VT del compositor.

`tools/lab/t0-vt-shot.sh` resuelve eso en orden: sonda que reporta la VT activa
por ttyS0 → conmutación a ESA VT → captura → medición → publicación sólo si el
frame está compuesto.

Estos casos fijan lo que puede romperse en silencio:

* que el runner pregunte la VT en vez de asumir `tty1`;
* que convierta el número de VT en la tecla correcta (`f<N>`);
* que no promueva un frame sin medirlo;
* que limpie el drop-in de las pruebas de capa (si no, mide otra cosa).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tools" / "lab" / "t0-vt-shot.sh"
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"


class RunnerDeCapturaTest(unittest.TestCase):
    def setUp(self):
        self.src = RUNNER.read_text(encoding="utf-8")

    def test_sintaxis(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible")
        with RUNNER.open("rb") as fh:
            r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_pregunta_la_vt_en_vez_de_asumirla(self):
        # Asumir tty1 fue exactamente el error que produjo frames negros.
        self.assertIn("VT_PROBE active=", self.src)
        self.assertIn("/sys/class/tty/tty0/active", self.src)

    def test_usa_el_numero_reportado_para_la_tecla(self):
        self.assertRegex(self.src, r'key ctrl alt "f\$VT_NUM"')
        self.assertIn("VT_NUM=", self.src)

    def test_no_promueve_sin_medir(self):
        self.assertIn("COMPUESTO=SI", self.src)
        self.assertIn("COMPUESTO=no", self.src)
        # La evidencia se publica desde un PNG que SÓLO se crea cuando la
        # medición dijo COMPUESTO=SI: no hay camino "capturo y publico igual".
        i_if = self.src.index("grep -q 'COMPUESTO=SI'")
        i_copy = self.src.index('cp -f "$png" "$SHOTS/escritorio-final.png"')
        self.assertLess(i_if, i_copy, "copia el frame sin comprobar la medición")
        # Y el fallo se registra cuando no compuso.
        self.assertRegex(self.src, r'COMPUESTO" != si')

    def test_limpia_el_drop_in_de_las_pruebas_de_capa(self):
        # Un ORION_DESKTOP_LAYER viejo hace medir otra configuración. El runner
        # acepta una capa como argumento: con `default` borra el drop-in, con una
        # capa explícita lo escribe (así se responde "¿KWin ignora Bottom?").
        self.assertIn("layer.conf", self.src)
        self.assertRegex(self.src, r'rm -f "\$CONF"')
        self.assertIn("ORION_DESKTOP_LAYER", self.src)

    def test_reporta_expuesta_del_log_del_shell(self):
        self.assertIn("expuesta=1", self.src)
        self.assertIn("shell-stderr.log", self.src)

    def test_apaga_el_guest_antes_de_leer_la_imagen(self):
        # Montar en rw con qemu vivo corrompe la copia.
        pos_powerdown = self.src.index("qmp-powerdown.py")
        pos_mount = self.src.index('mount -o loop,ro')
        self.assertLess(pos_powerdown, pos_mount)

    def test_no_toca_el_artefacto_de_release(self):
        objetos = [
            ln.strip() for ln in self.src.splitlines()
            if "build/out" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(objetos, [], f"el runner apunta al release: {objetos}")

    def test_publica_conteo_de_intentos(self):
        # Sin el número por intento no se distingue "tardó" de "nunca compuso".
        self.assertRegex(self.src, r'intento \$_try')


class MedidorTest(unittest.TestCase):
    def test_el_medidor_es_sin_dependencias(self):
        src = MEASURE.read_text(encoding="utf-8")
        # `png-to-p6` es el decoder propio: si vuelve a PIL, el veredicto no
        # imprime en WSL (pasó el 2026-12-13).
        self.assertIn("png-to-p6", src)
        self.assertNotIn("from PIL", src)

    def test_el_medidor_marca_compuesto(self):
        self.assertIn("COMPUESTO=SI", MEASURE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
