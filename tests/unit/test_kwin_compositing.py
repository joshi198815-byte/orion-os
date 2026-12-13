"""El compositor: qué se probó y por qué el default NO se cambió.

Fallo medido el 2026-12-13 con el MISMO binario y los mismos assets:

| Compositor | Renderer | Frame del escritorio |
|---|---|---|
| sway (wlroots) | pixman | **compuesto**: lum=0.0574, color=12.7, 225 KB, wallpaper + barra + dock |
| KWin en el guest | OpenGL/LLVMpipe | negro: lum≈0.0006, Dock visible, sin wallpaper ni barra |
| KWin con `Backend=Software` | pixman | **sigue negro** (mismo frame, 5.6 KB) |

O sea: se probó la hipótesis "el scene graph GL es la causa" y **quedó
descartada**. Por eso el default vuelve a `OpenGL`: cambiar un default sin mejora
medida sólo agrega riesgo, y el repo no debe llevar decisiones no respaldadas.

Consecuencia útil: la causa está acotada al compositor, no al shell. Las dos
hipótesis que quedan vivas (ninguna es el renderer):

1. KWin no lleva la capa `background` de wlr-layer-shell al scanout.
2. `ORION Desktop` se mapea antes de que KWin cree el output y se descarta.

Para las dos, `tools/lab/check-composicion-sway.sh` descarta el shell en 15 s.

Estos casos fijan el contrato del kwinrc: las claves de composición están, el
compositor está habilitado, y la decisión de backend queda documentada con su
medición para que nadie la "optimice" en ninguno de los dos sentidos.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KWINRC = ROOT / "desktop" / "compositor" / "kwin" / "kwinrc"
INSTALL = ROOT / "tools" / "graphical" / "install-graphical.sh"


def _seccion(texto: str, nombre: str) -> str:
    m = re.search(rf"^\[{nombre}\][ \t]*$(.*?)(?=^\[|\Z)", texto, re.S | re.M)
    return m.group(1) if m else ""


class KwinrcCompositingTest(unittest.TestCase):
    def setUp(self):
        self.src = KWINRC.read_text(encoding="utf-8")
        self.comp = _seccion(self.src, "Compositing")

    def test_compositing_habilitado(self):
        self.assertRegex(self.comp, r"(?m)^Enabled=true[ \t]*$",
                         "sin Enabled=true el compositor no compone nada")

    def test_backend_declarado(self):
        m = re.search(r"(?m)^Backend=(\w+)[ \t]*$", self.comp)
        self.assertIsNotNone(m, "falta Backend en [Compositing]")
        self.assertIn(m.group(1), ("OpenGL", "Software"))

    def test_la_medicion_de_software_queda_documentada(self):
        """Sin el dato, alguien vuelve a probar Software y gasta otra corrida."""
        self.assertIn("Software", self.src)
        self.assertRegex(
            self.src,
            r"(?i)(no lo fue|sigue negro)",
            "falta la conclusión medida de la prueba con Backend=Software",
        )
        self.assertIn("pixman", self.src.lower())

    def test_claves_de_composicion_presentes(self):
        for clave in ("OpenGLIsUnsafe", "LatencyPolicy", "AllowTearing"):
            self.assertIn(clave, self.comp, f"falta {clave} en [Compositing]")

    def test_siguen_los_4_escritorios(self):
        desktops = _seccion(self.src, "Desktops")
        self.assertIn("Number=4", desktops)
        for n in range(1, 5):
            self.assertIn(f"Name_{n}=", desktops)

    def test_el_kwinrc_no_deshabilita_el_publicador(self):
        self.assertNotIn("orion-windowsEnabled=false", self.src)


class InstalacionDelKwinrcTest(unittest.TestCase):
    def setUp(self):
        self.install = INSTALL.read_text(encoding="utf-8")

    def test_el_kwinrc_llega_al_rootfs(self):
        self.assertRegex(
            self.install,
            r"install -m 0644 \"\$COMPOSITOR_SRC/kwinrc\" \"\$R/etc/xdg/kwinrc\"",
            "el kwinrc del repo no se copia a /etc/xdg/kwinrc",
        )

    def test_el_instalador_no_fuerza_un_backend(self):
        # El backend se decide en el kwinrc del repo, con su medición al lado.
        self.assertNotRegex(self.install, r"Backend=(OpenGL|Software)")


if __name__ == "__main__":
    unittest.main()
