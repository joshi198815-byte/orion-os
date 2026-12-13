"""El fondo tiene que pedir un frame nuevo cuando la imagen queda lista.

Causa medida el 2026-12-13, leyendo `shell-stderr.log` del guest:

```
qml: orion-shell: wallpaper source=file:///.../ORION_OS_Wallpaper_1920x1080.jpg status=2 size=0x0
qml: orion-shell: wallpaper source=file:///.../ORION_OS_Wallpaper_1920x1080.jpg status=1 size=1920x1080
orion-shell:   win=0x... visible=1 expuesta=1 geo=1280x800+0+0 pantalla=Virtual-1 titulo=ORION Desktop
```

El `Image` arranca en `Loading` con `size=0x0`, el compositor compone la
superficie con ese buffer vacío y después la imagen queda `Ready` (1920x1080):
KWin ya no pide otro frame y el escritorio queda sin wallpaper aunque el archivo
esté cargado y la ventana expuesta.

La corrección: al pasar a `Ready`, pedir explícitamente un frame nuevo
(`desktopWindow.requestUpdate()` + `wallpaperImage.update()`).

Estos casos fijan el contrato y, de paso, que no queden referencias a Items
inexistentes: una edición a medias dejó `parent: wallpaperReady ?
wallpaperHost : wallpaperStaging` sin declarar esas propiedades, y eso rompe el
QML en runtime sin fallar el build.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN_QML = ROOT / "desktop" / "shell" / "orion-shell" / "Main.qml"


class RepintadoDelFondoTest(unittest.TestCase):
    def setUp(self):
        self.src = MAIN_QML.read_text(encoding="utf-8")

    def _handler(self) -> str:
        """Bloque onStatusChanged del wallpaper."""
        i = self.src.index("onStatusChanged:", self.src.index("id: wallpaperImage"))
        return self.src[i : i + 1400]

    def test_pide_frame_nuevo_al_quedar_ready(self):
        h = self._handler()
        self.assertIn("Image.Ready", h)
        self.assertIn("desktopWindow.requestUpdate()", h)
        self.assertIn("wallpaperImage.update()", h)

    def test_el_repintado_queda_en_el_log(self):
        # Sin rastro no se puede afirmar que el camino se ejecutó en el guest.
        self.assertIn("wallpaper listo, repintado pedido", self.src)

    def test_la_causa_queda_documentada_junto_al_codigo(self):
        h = self._handler()
        self.assertIn("status=2 size=0x0", h)
        self.assertRegex(h, r"(?i)buffer vacio|buffer vacío")

    def test_sigue_cayendo_al_base_si_hay_error(self):
        h = self._handler()
        self.assertIn("Image.Error", h)
        self.assertIn("Theme.wallpaperFallback", h)

    def test_no_hay_referencias_a_items_inexistentes(self):
        """Una edición a medias dejó `wallpaperHost`/`wallpaperStaging` sin declarar."""
        for nombre in ("wallpaperHost", "wallpaperStaging"):
            self.assertNotIn(
                nombre, self.src,
                f"{nombre} se usa sin declararse: el QML rompería en runtime",
            )

    def test_el_fondo_no_es_asincrono(self):
        i = self.src.index("id: wallpaperImage")
        bloque = self.src[i : i + 900]
        self.assertIn("asynchronous: false", bloque)


class ContratoDeLogTest(unittest.TestCase):
    def test_el_log_incluye_source_status_y_size(self):
        src = MAIN_QML.read_text(encoding="utf-8")
        self.assertRegex(
            src,
            r'"orion-shell: wallpaper source=" \+ source\s*\n?\s*\+ " status="',
        )
        self.assertIn('"x" + sourceSize.height', src)


if __name__ == "__main__":
    unittest.main()
