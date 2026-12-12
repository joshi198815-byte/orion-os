#!/usr/bin/env python3
"""Anclaje de la sonda T2 (ventana de sesión) al target que sí se activa.

Fallo medido 2026-12-11 04:49Z en el closer p10: la corrida arranca con
`systemd.unit=orion-graphical.target` y ese target nunca alcanza
`multi-user.target`, así que un unit `WantedBy=multi-user.target` no entra en la
transacción. Resultado: el serial mostraba `orion login:` y CERO líneas de
`orion-t2-probe`, y `t2-run-journal.sh` esperaba 420 s un marcador que no podía
aparecer. El script ahora cuelga la sonda de `orion-graphical.target` con la
sesión como precondición ordenada.

Estos casos fijan el contrato del unit inyectado, sin arrancar QEMU.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tools" / "lab" / "t2-run-journal.sh"
GUEST = ROOT / "tools" / "lab" / "guest-t2-journal.sh"


def _unit_block(src: str) -> str:
    m = re.search(r"cat >\"\$MNT/etc/systemd/system/orion-t2-probe\.service\" <<'UNIT'\n(.*?)\nUNIT\n", src, re.S)
    if not m:
        raise AssertionError("no se encontró el heredoc del unit orion-t2-probe")
    return m.group(1)


class ProbeAnchorTests(unittest.TestCase):
    def setUp(self):
        self.src = RUNNER.read_text(encoding="utf-8")
        self.unit = _unit_block(self.src)

    def test_wanted_by_target_que_se_activa(self):
        install = self.unit.split("[Install]", 1)[1]
        self.assertIn("WantedBy=orion-graphical.target", install)
        self.assertNotIn(
            "WantedBy=multi-user.target",
            install,
            "la sonda volvió a un target que la corrida no activa",
        )

    def test_sin_ciclo_con_multi_user(self):
        self.assertNotIn("After=multi-user.target", self.unit)
        self.assertNotIn("Wants=multi-user.target", self.unit)

    def test_ordenada_despues_de_la_sesion(self):
        self.assertIn("After=orion-session@orion.service", self.unit)
        self.assertNotIn("After=orion-graphical.target", self.unit)

    def test_enlace_en_el_target_grafico_y_limpieza_del_viejo(self):
        self.assertIn("orion-graphical.target.wants/orion-t2-probe.service", self.src)
        self.assertIn("rm -f \"$MNT/etc/systemd/system/multi-user.target.wants/orion-t2-probe.service\"", self.src)

    def test_la_sonda_no_bloquea_el_arranque(self):
        self.assertIn("SuccessExitStatus=", self.unit)
        self.assertIn("TimeoutStartSec=420", self.unit)

    def test_sintaxis_valida(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash no disponible en este host")
        for path in (RUNNER, GUEST):
            with path.open("rb") as fh:
                r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{path.name}: {r.stderr}")


if __name__ == "__main__":
    unittest.main()
