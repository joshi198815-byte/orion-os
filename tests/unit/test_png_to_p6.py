"""Contrato de `tools/lab/png-to-p6.py`: el insumo del medidor de taskbar.

Fallo real que originó este archivo (cierre p9, 2026-12-12): `screendump` de QMP
escribe **PNG** aunque el destino se llame `.ppm`, y `taskbar-activity.py` solo
acepta P6 binario. El rechazo se veía como `TASKBAR_CHIPS=0`, o sea "no hay
chips en el dock", cuando en realidad el frame mostraba el dock con chips. Un
paso de evidencia que falla por formato y se interpreta como fallo del producto
es justo lo que hay que blindar.

Los casos cubren los color types que produce QEMU (2/6/0/3) y los filtros PNG,
sin Pillow: el CI no la tiene y un test que se saltea por dependencia no
verifica nada.
"""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "lab" / "png-to-p6.py"
ACTIVITY = ROOT / "tools" / "lab" / "taskbar-activity.py"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _chunk(tipo: bytes, cuerpo: bytes) -> bytes:
    return (
        struct.pack(">I", len(cuerpo))
        + tipo
        + cuerpo
        + struct.pack(">I", zlib.crc32(tipo + cuerpo) & 0xFFFFFFFF)
    )


def _png(ancho: int, alto: int, color_type: int, filas_crudas: bytes,
         paleta: bytes | None = None) -> bytes:
    partes = [
        PNG_MAGIC,
        _chunk(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, color_type, 0, 0, 0)),
    ]
    if paleta is not None:
        partes.append(_chunk(b"PLTE", paleta))
    partes.append(_chunk(b"IDAT", zlib.compress(filas_crudas)))
    partes.append(_chunk(b"IEND", b""))
    return b"".join(partes)


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
    )


class ConversionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _convertir(self, png: bytes) -> bytes:
        src = self.dir / "in.png"
        dst = self.dir / "out.ppm"
        src.write_bytes(png)
        r = run(str(src), str(dst))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return dst.read_bytes()

    def test_rgb_produce_cabecera_p6(self):
        pixeles = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 0])
        filas = b"".join(b"\x00" + pixeles for _ in range(2))
        ppm = self._convertir(_png(4, 2, 2, filas))
        self.assertTrue(ppm.startswith(b"P6\n4 2\n255\n"), ppm[:16])
        self.assertEqual(ppm[-len(pixeles) * 2:], pixeles * 2)

    def test_rgba_compone_alfa_sobre_negro(self):
        # pixel opaco azul y pixel transparente: el segundo debe quedar negro
        fila = b"\x00" + bytes([0, 0, 255, 255, 10, 20, 30, 0])
        ppm = self._convertir(_png(2, 1, 6, fila))
        self.assertEqual(ppm[-6:], bytes([0, 0, 255, 0, 0, 0]))

    def test_gris_se_expande_a_rgb(self):
        fila = b"\x00" + bytes([17, 200])
        ppm = self._convertir(_png(2, 1, 0, fila))
        self.assertEqual(ppm[-6:], bytes([17, 17, 17, 200, 200, 200]))

    def test_paleta_se_resuelve(self):
        paleta = bytes([255, 0, 0, 0, 255, 0])
        fila = b"\x00" + bytes([0, 1, 1])
        ppm = self._convertir(_png(3, 1, 3, fila, paleta))
        self.assertEqual(ppm[-9:], bytes([255, 0, 0, 0, 255, 0, 0, 255, 0]))

    def test_filtro_up_se_reconstruye(self):
        # fila 0 = rojo; fila 1 con filtro Up y deltas 0 => tambien rojo
        fila0 = b"\x00" + bytes([255, 0, 0])
        fila1 = b"\x02" + bytes([0, 0, 0])
        ppm = self._convertir(_png(1, 2, 2, fila0 + fila1))
        self.assertEqual(ppm[-6:], bytes([255, 0, 0, 255, 0, 0]))

    def test_filtro_sub_se_reconstruye(self):
        fila = b"\x01" + bytes([10, 20, 30, 10, 20, 30])
        ppm = self._convertir(_png(2, 1, 2, fila))
        self.assertEqual(ppm[-6:], bytes([10, 20, 30, 20, 40, 60]))

    def test_rechaza_un_png_que_no_lo_es(self):
        src = self.dir / "x.png"
        src.write_bytes(b"no soy un png")
        r = run(str(src), str(self.dir / "x.ppm"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("no es PNG", r.stderr)

    def test_rechaza_interlazado(self):
        partes = [
            PNG_MAGIC,
            _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 1)),
            _chunk(b"IDAT", zlib.compress(b"\x00\x01\x02\x03")),
            _chunk(b"IEND", b""),
        ]
        src = self.dir / "i.png"
        src.write_bytes(b"".join(partes))
        r = run(str(src), str(self.dir / "i.ppm"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("entrelazado", r.stderr)

    def test_autotest_del_modulo(self):
        r = run("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("AUTOTEST_FALLOS=0", r.stdout)


class IntegracionConElMedidorTest(unittest.TestCase):
    """El PPM convertido tiene que ser aceptado por taskbar-activity.py."""

    def test_el_medidor_acepta_la_salida_del_conversor(self):
        if not ACTIVITY.is_file():
            self.skipTest("falta taskbar-activity.py")
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ancho, alto = 8, 4
            pixeles = bytes([5, 11, 24]) * ancho
            filas = b"".join(b"\x00" + pixeles for _ in range(alto))
            src = d / "in.png"
            src.write_bytes(_png(ancho, alto, 2, filas))
            ppm = d / "out.ppm"
            r = run(str(src), str(ppm))
            self.assertEqual(r.returncode, 0, r.stderr)
            med = subprocess.run(
                [sys.executable, str(ACTIVITY), str(ppm)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
            )
            self.assertEqual(med.returncode, 0, med.stdout + med.stderr)
            self.assertNotIn("solo P6", med.stdout + med.stderr)
            self.assertIn("FRAME=8x4", med.stdout)


if __name__ == "__main__":
    unittest.main()
