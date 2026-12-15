"""Contrato de la voz del asistente: los binarios que usa deben estar en la ISO.

Medido al revisar F3: `orion-asistente` reproduce el PCM de piper con `aplay`,
pero `alsa-utils` (que provee `aplay`) NO estaba en packages.x86_64. Como piper
viene de AUR (y por eso el modo voz solo se declara si esta), el camino sin
aplay se descartaba en silencio. espeak-ng (repo oficial) si estaba.

Regla que fija este archivo: si el asistente nombra un binario, el paquete que
lo provee tiene que estar en la lista de la imagen. No se exige AUR.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
ASISTENTE = AIROOT / "usr" / "local" / "bin" / "orion-asistente"

# binario -> paquete del repo oficial que lo provee
PROVEEDOR = {
    "aplay": "alsa-utils",
    "espeak-ng": "espeak-ng",
    "ffmpeg": "ffmpeg",
    "wtf": "wtf",  # centinela, no se usa
}


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class VozDelAsistenteTest(unittest.TestCase):
    def setUp(self):
        self.asistente = leer(ASISTENTE)
        self.paquetes = {
            l.strip()
            for l in leer(PAQUETES).splitlines()
            if l.strip() and not l.strip().startswith("#")
        }

    def test_el_asistente_reproduce_pcm_con_aplay(self):
        self.assertIn("aplay", self.asistente)

    def test_aplay_viene_en_packages(self):
        """Sin alsa-utils el camino de piper no puede reproducir el audio."""
        self.assertIn("alsa-utils", self.paquetes,
                      "falta alsa-utils: aplay no existe y la voz de piper no suena")

    def test_espeak_ng_esta_en_packages(self):
        self.assertIn("espeak-ng", self.paquetes)

    def test_todo_binario_de_audio_que_usa_el_asistente_tiene_paquete(self):
        problemas = []
        for binario, paquete in PROVEEDOR.items():
            if binario == "wtf":
                continue
            if not re.search(r'["\']%s["\']' % re.escape(binario), self.asistente):
                continue
            if paquete not in self.paquetes:
                problemas.append("%s lo usa el asistente y falta %s" % (binario, paquete))
        self.assertEqual(problemas, [], "; ".join(problemas))

    def test_el_modo_voz_no_se_declara_sin_las_piezas(self):
        """voz solo con vosk + piper + modelo; si no, es texto y no finge."""
        self.assertIn('return "voz" if (_tiene_vosk() and _piper_listo()) else "texto"',
                      self.asistente)

    def test_si_piper_falla_cae_a_espeak(self):
        self.assertRegex(self.asistente, r"espeak-ng")
        self.assertIn("shutil.which(\"espeak-ng\")", self.asistente)


if __name__ == "__main__":
    unittest.main()
