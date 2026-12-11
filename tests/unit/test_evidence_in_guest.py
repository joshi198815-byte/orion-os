"""ORION OS — guarda de la evidencia in-guest versionada (P4/P6 y Configuración).

La evidencia del Desktop MVP se produce corriendo QEMU en el lab
(`tools/lab/*.sh`) y se versiona en `docs/evidence/`. Ya pasó una vez que una
corrida **fallida** pisó la evidencia buena: `NO_SESSION` reemplazó el PNG del
panel de Configuración y los textos del 2026-12-09 por una captura de consola
de 18 KB (ver `docs/roadmap/SETTINGS-EVIDENCE-2026-12-10.md`).

Este test es la guarda del lado del repo: si alguien commitea una corrida sin
veredicto, o reemplaza la captura por un framebuffer de consola, la suite falla
en vez de dejar pasar evidencia que no prueba nada.

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVIDENCE = REPO / "docs" / "evidence" / "desktop-mvp"
P6 = EVIDENCE / "p6-dock"
SETTINGS = EVIDENCE / "settings" / "in-guest"

# Un frame de consola del lab (640x480 sin sesión) pesa ~18 KB. La captura de
# un escritorio real con panel pintado superó los 40 KB en las corridas válidas.
MIN_PNG_BYTES = 25_000


def read(path):
    return path.read_text(encoding="utf-8", errors="replace")


class TestDockEvidence(unittest.TestCase):
    """P4/P6: el Dock tiene que estar medido con el gate duro, no a ojo."""

    def test_verdict_presenta_el_gate(self):
        path = P6 / "dock-frame-verdict.txt"
        self.assertTrue(path.exists(), f"falta {path.relative_to(REPO)}")
        text = read(path)
        self.assertRegex(text, r"(?m)^DESKTOP=PASS$", "el frame del Dock no da PASS")
        for key in ("SIZE=", "NOISE=", "TOPBAR=", "DOCK=", "MID="):
            self.assertIn(key, text, f"el veredicto no mide {key}")

    def test_dock_medido_en_la_banda_inferior(self):
        text = read(P6 / "dock-frame-verdict.txt")
        size = re.search(r"(?m)^SIZE=\d+x(\d+)$", text)
        dock = re.search(r"(?m)^DOCK=(\d+)y\.\.(\d+)y", text)
        self.assertIsNotNone(size, "el veredicto no declara SIZE=ANCHOxALTO")
        self.assertIsNotNone(dock, "el veredicto no declara la banda DOCK=iniy..finy")
        height = int(size.group(1))
        top, bottom = int(dock.group(1)), int(dock.group(2))
        # La banda del Dock muere en el borde inferior del frame.
        self.assertLessEqual(bottom, height, "la banda del Dock excede el frame")
        self.assertGreaterEqual(top, height * 0.7, "la banda del Dock no está abajo")

    def test_captura_con_ventanas_reales(self):
        png = P6 / "dock-ventanas.png"
        self.assertTrue(png.exists(), f"falta {png.relative_to(REPO)}")
        self.assertGreaterEqual(
            png.stat().st_size, MIN_PNG_BYTES,
            "dock-ventanas.png parece un framebuffer de consola, no un escritorio",
        )

    def test_serial_marca_ventanas_trackeadas(self):
        serial = P6 / "in-guest" / "serial-marks-final.txt"
        self.assertTrue(serial.exists(), f"falta {serial.relative_to(REPO)}")
        text = read(serial)
        self.assertIn("P6MARK windows_tracked", text,
                      "el serial no registra el tracker de ventanas del Dock")

    def test_readme_declara_que_prueba_el_frame(self):
        readme = read(P6 / "README.md")
        self.assertIn("DESKTOP=PASS", readme,
                      "el README del Dock no cita el veredicto que lo respalda")


class TestSettingsEvidence(unittest.TestCase):
    """Componente #10: panel de Configuración abierto en el guest de verdad."""

    def verdict(self):
        return read(SETTINGS / "verdict.txt")

    def test_veredicto_es_panel_abierto(self):
        text = self.verdict()
        self.assertIn("SETTINGS_VERDICT=PANEL_ABIERTO", text,
                      "la evidencia del panel no tiene PANEL_ABIERTO")
        self.assertNotIn("NO_SESSION", text,
                         "la evidencia vigente es una corrida sin sesión gráfica")

    def test_colecta_cerro_ok(self):
        # El COLLECT se emite por stdout del runner; en el repo la prueba del
        # cierre es la coherencia del estado del overlay en el log de la sonda.
        logs = [SETTINGS / "guest-settings.txt", SETTINGS / "serial-settings.txt"]
        presentes = [p for p in logs if p.exists()]
        self.assertTrue(presentes, "no hay log de la sonda de Configuración")
        texto = "\n".join(read(p) for p in presentes)
        self.assertIn("OVERLAY_VISIBLE=1", texto,
                      "el overlay no quedó visible en el guest")
        self.assertIn("PANEL_OPEN=1", texto, "el panel no quedó abierto")
        self.assertNotIn("SETTINGS_COLLECT=FAILED", texto,
                         "la evidencia vigente cierra con COLLECT=FAILED")

    def test_veredicto_apunta_a_archivos_existentes(self):
        for line in self.verdict().splitlines():
            for key in ("frame=", "guest_log="):
                if line.startswith(key):
                    target = Path(line.split("=", 1)[1].strip())
                    self.assertTrue(
                        target.name and (SETTINGS / target.name).exists(),
                        f"{key} apunta a un archivo que no está en la evidencia",
                    )

    def test_captura_no_es_un_framebuffer_de_consola(self):
        png = SETTINGS / "frame-settings.png"
        self.assertTrue(png.exists(), f"falta {png.relative_to(REPO)}")
        self.assertGreaterEqual(
            png.stat().st_size, MIN_PNG_BYTES,
            "frame-settings.png es demasiado chico: parece consola sin sesión",
        )

    def test_valores_pintados_coinciden_con_lo_leido_en_el_guest(self):
        guest = read(SETTINGS / "guest-settings.txt")
        # La sonda lee del sistema real (hostnamectl/timedatectl/zone.tab) y
        # publica las mismas claves que el panel pinta.
        self.assertRegex(guest, r"(?m)^HOSTNAME_STATIC=\S+",
                         "el log no registra el nombre del equipo")
        self.assertRegex(guest, r"(?m)^TIMEZONE=\S+",
                         "el log no registra la zona horaria")
        self.assertRegex(guest, r"(?m)^NTP=\S+", "el log no registra NTP")
        self.assertRegex(guest, r"(?m)^ZONETAB=\d+",
                         "el log no registra el catálogo de zonas")
        self.assertIn("VERDICT=PANEL_ABIERTO", guest,
                      "la sonda no cerró declarando el panel abierto")

    def test_guarda_documentada(self):
        doc = REPO / "docs" / "roadmap" / "SETTINGS-EVIDENCE-2026-12-10.md"
        self.assertTrue(doc.exists(), f"falta {doc.relative_to(REPO)}")
        self.assertIn("NO_SESSION", read(doc),
                      "el doc de la guarda no documenta la corrida que pisó la evidencia")


if __name__ == "__main__":
    unittest.main()
