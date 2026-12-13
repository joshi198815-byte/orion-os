"""El escritorio se COMPONE: medido con un compositor wlroots real, sin QEMU.

Hallazgo del 2026-12-13. El frame in-guest salía negro con el wallpaper en
`status=Ready 1920x1080`, y no se podía distinguir "el QML no pinta" de "el
compositor no compone la capa Background". La respuesta se obtuvo en ~15 s con
sway headless en vez de otra corrida de 13 min:

    orion-shell: win=... expuesta=1 geo=1280x800 titulo=ORION Desktop
    orion-shell: win=... expuesta=1 geo=1280x34  titulo=ORION Top Bar
    orion-shell: win=... expuesta=1 geo=1280x72  titulo=ORION Dock
    qml: wallpaper source=.../ORION_OS_Wallpaper_1920x1080.jpg status=1
    GRIM=OK 229922 B

Y el frame compuesto mide `lum=0.0591 color=17.4 bordes=0.0597`: el wallpaper
espacial, la barra con la hora y el dock con sus iconos. Un frame negro pesa ~5 KB
y mide `lum≈0.0006`; ese pesa 225 KB.

Conclusión: **el shell, el QML y los assets están bien**. En KWin la capa
`Background` de wlr-layer-shell no llega al scanout; en wlroots sí. Eso convierte
el problema en uno de compositor, no de shell — y es lo que este test fija.

El runner vive en WSL (sway, grim y el binario están ahí), así que la clase de
integración lo invoca por `wsl`; si falta algo, se SALTA con motivo en vez de
inventar un resultado.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "lab" / "check-composicion-sway.sh"
FRAME = ROOT / ".jarvis" / "render" / "sway-desktop.png"


def _vd():
    spec = importlib.util.spec_from_file_location(
        "visual_diff", ROOT / "tools" / "graphical" / "visual-diff.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _correr_en_wsl() -> tuple[int, str] | None:
    if shutil.which("wsl") is None:
        return None
    cmd = [
        "wsl", "-e", "bash", "-lc",
        "cd /mnt/c/'ORION OS' && bash tools/lab/check-composicion-sway.sh",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class ContratoDelRunnerTest(unittest.TestCase):
    """El runner no puede degradar a 'tomar una captura y creerle'."""

    def setUp(self):
        self.src = SCRIPT.read_text(encoding="utf-8")

    def test_exige_sway_y_grim_antes_de_correr(self):
        self.assertIn("command -v sway", self.src)
        self.assertIn("command -v grim", self.src)

    def test_shell_y_compositor_bajo_el_mismo_uid(self):
        # Mezclar root con 65534 deja el socket wayland inaccesible
        # ("Failed to create display", medido 2026-12-13).
        self.assertIn("RUNAS=", self.src)
        idx = self.src.index("WLR_BACKENDS=headless")
        contexto = self.src[max(0, idx - 300):idx]
        self.assertIn("RUNAS", contexto, "sway se lanza sin bajar de privilegios")

    def test_grim_recibe_runtime_y_display(self):
        idx = self.src.index('grim "$OUT"')
        contexto = self.src[max(0, idx - 220):idx]
        self.assertIn("XDG_RUNTIME_DIR", contexto)
        self.assertIn("WAYLAND_DISPLAY", contexto)

    def test_el_shell_no_corre_como_root(self):
        # El binario aborta con "orion-shell: no se ejecuta como root".
        self.assertIn("setpriv", self.src)

    def test_no_promueve_frame_sin_medirlo(self):
        # El veredicto NO puede salir de "tomé una captura": lo calcula
        # measure-frame.py (sin dependencias) sobre los píxeles. Antes lo hacía
        # visual-diff.py, que necesita Pillow y en WSL no está: el frame se
        # generaba y el script moría sin imprimir COMPUESTO=.
        self.assertIn("measure-frame.py", self.src)
        # Se mira la INVOCACIÓN, no las menciones en comentarios.
        invocaciones = [
            ln.strip() for ln in self.src.splitlines()
            if "visual-diff.py" in ln and not ln.strip().startswith("#")
        ]
        self.assertEqual(invocaciones, [],
                         f"el runner sigue invocando visual-diff.py: {invocaciones}")


class ComposicionRealTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corrida = _correr_en_wsl()
        if cls.corrida is None:
            raise unittest.SkipTest("requiere WSL con sway, grim y el binario")
        _rc, salida = cls.corrida
        if "FALLA sin binario" in salida or "FALLA sin sway" in salida:
            raise unittest.SkipTest(salida.strip().splitlines()[0])

    def test_el_escritorio_se_compone(self):
        """Sin esto el frame negro del guest no se puede atribuir a nadie."""
        _rc, salida = self.corrida
        self.assertIn("COMPUESTO=SI", salida,
                      "el escritorio no se compuso:\n" + salida[-1500:])

    def test_las_tres_superficies_quedan_expuestas(self):
        _rc, salida = self.corrida
        for titulo in ("ORION Desktop", "ORION Top Bar", "ORION Dock"):
            self.assertIn(titulo, salida, f"falta {titulo}")
        # `expuesta=1` en el Desktop es la prueba de que el compositor la mapeó.
        idx = salida.find("titulo=ORION Desktop")
        self.assertGreater(idx, 0, "sin linea del Desktop")
        linea = salida[salida.rfind("\n", 0, idx) + 1: idx]
        self.assertIn("expuesta=1", linea, f"el Desktop no quedó expuesto: {linea}")

    def test_el_wallpaper_del_kit_es_el_que_se_pinta(self):
        _rc, salida = self.corrida
        self.assertIn("ORION_OS_Wallpaper_1920x1080.jpg", salida)
        self.assertIn("status=1", salida)

    def test_el_frame_tiene_contenido_real(self):
        self.assertTrue(FRAME.is_file(), "no se generó el frame de sway")
        # Un frame negro de 1280x800 pesa ~5 KB; con wallpaper, >150 KB.
        self.assertGreater(FRAME.stat().st_size, 100_000,
                           f"frame sospechosamente chico: {FRAME.stat().st_size} B")
        m = _vd().metrics(FRAME)
        self.assertGreater(m["luminancia"], 0.02, f"lum={m['luminancia']}")
        self.assertGreater(m["colorfulness"], 5.0,
                           f"colorfulness={m['colorfulness']}")


if __name__ == "__main__":
    unittest.main()
