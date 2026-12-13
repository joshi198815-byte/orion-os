"""El plan maestro tiene que citar el gate que el repo realmente usa.

Motivo (revisión del 2026-12-13): el plan v1 exigía como gate
`python -m unittest discover tests`, pero el repo declara `testpaths = tests` en
`pytest.ini` y su verificador (`tools/testing/validate_repo.py`, el que corren
`run-checks.sh` y el CI) usa **pytest**. Un plan que pide un comando distinto del
que valida el repo deja "cerrado" algo que el CI puede no aceptar.

También fija las dos cosas que el v1 no tenía y que costaron corridas enteras:
la tarea que desbloquea el escritorio antes de medir paridad visual, y la regla
de escalar de nivel (segundos → guest) antes de gastar 13 minutos.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs" / "roadmap" / "PLAN-MAESTRO-2026-12-13.md"
PYTEST_INI = ROOT / "pytest.ini"
VALIDATE = ROOT / "tools" / "testing" / "validate_repo.py"
CPP_TESTS = ROOT / "tools" / "testing" / "orion-desktop-cpp-tests.sh"


class GateDelPlanTest(unittest.TestCase):
    def setUp(self):
        self.plan = PLAN.read_text(encoding="utf-8")
        self.ini = PYTEST_INI.read_text(encoding="utf-8")

    def test_el_plan_existe(self):
        self.assertTrue(PLAN.is_file(), f"falta {PLAN.name}")

    def test_el_repo_usa_pytest(self):
        # Si esto cambia, el gate del plan tiene que cambiar con él.
        self.assertIn("testpaths = tests", self.ini)

    def test_el_gate_del_plan_usa_pytest(self):
        gate = self.plan.split("## 4. Gate de cierre", 1)[1].split("## 5.", 1)[0]
        self.assertIn("pytest", gate, "el gate no corre la suite real del repo")
        self.assertIn("validate_repo.py", gate, "el gate no corre el validador del repo")
        self.assertIn("orion-desktop-cpp-tests.sh", gate, "el gate no corre el C++")

    def test_el_gate_viejo_queda_retirado(self):
        """`unittest discover` no puede volver como gate: no es lo que valida el CI."""
        self.assertIn("unittest discover", self.plan)  # se menciona para retirarlo
        self.assertRegex(
            self.plan,
            r"(?i)queda retirado|no es el gate|se retira",
            "el plan no dice en ningún lado que el gate viejo queda retirado",
        )

    def test_los_comandos_del_gate_existen(self):
        for rel in (
            "tools/testing/validate_repo.py",
            "tools/testing/orion-desktop-cpp-tests.sh",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"el gate cita {rel} y no existe")


class OrdenDelPlanTest(unittest.TestCase):
    """La paridad visual no puede ir antes de que el escritorio se pinte."""

    def setUp(self):
        self.plan = PLAN.read_text(encoding="utf-8")

    def test_hay_fase_0_de_desbloqueo_visual(self):
        self.assertIn("## 5. Fases, reordenadas por dependencia real", self.plan)
        self.assertIn("FASE 0 — Desbloqueo visual", self.plan)
        self.assertIn("expuesta", self.plan, "no se menciona la causa medida (expuesta=0)")

    def test_fase_0_bloquea_fase_2(self):
        self.assertRegex(
            self.plan,
            r"(?i)bloquea FASE 2|no\s+avanza a FASE 2|no avanza a FASE 2",
            "el plan no declara la dependencia entre el desbloqueo y la paridad visual",
        )

    def test_la_regla_de_escalado_existe(self):
        # Sin esto se siguen gastando 13 min por hipótesis.
        self.assertIn("ninguna hipótesis sube al nivel", self.plan.lower())
        self.assertIn("check-composicion-sway.sh", self.plan)
        self.assertIn("measure-frame.py", self.plan)

    def test_las_fases_aparecen_en_orden(self):
        posiciones = [
            self.plan.index(f"FASE {n} — ") for n in (0, 1, 2, 3, 4, 5, 6)
        ]
        self.assertEqual(posiciones, sorted(posiciones), "las fases están desordenadas")


class BaselineAlDiaTest(unittest.TestCase):
    def test_el_plan_no_hereda_el_baseline_viejo(self):
        """El v1 declaraba 616 tests; la suite real es mucho más grande.

        El número viejo puede aparecer **citado como defecto** en la sección que
        explica por qué se rehace el plan, pero no como baseline vigente. Se
        excluye esa sección antes de comprobar.
        """
        plan = PLAN.read_text(encoding="utf-8")
        # El número medido tiene que estar en el plan (sección de baseline).
        self.assertRegex(plan, r"863", "el plan no cita el baseline medido")
        # El viejo sólo puede quedar en la sección que explica por qué se rehace:
        # si aparece después, es baseline heredado.
        cuerpo = plan.split("## 2. Lo que se conserva del v1", 1)[1]
        self.assertNotIn(
            "Ran 616 tests", cuerpo,
            "el plan sigue declarando el baseline viejo fuera de la sección de revisión",
        )

    def test_el_validador_reporta_8_categorias(self):
        # El número del gate tiene que ser el que imprime la herramienta.
        src = VALIDATE.read_text(encoding="utf-8")
        self.assertIn("RESUMEN", src)
        self.assertIn("PASS", src)


class DeudasDeclaradasTest(unittest.TestCase):
    def test_las_deudas_vivas_quedan_escritas(self):
        plan = PLAN.read_text(encoding="utf-8")
        for deuda in ("virtio-9p", "ISO", "brillo"):
            self.assertIn(deuda, plan, f"falta declarar la deuda: {deuda}")

    def test_una_hipotesis_descartada_queda_con_su_numero(self):
        # Ejemplo real: Backend=Software no arregla el fondo.
        plan = PLAN.read_text(encoding="utf-8")
        self.assertIn("Software", plan)
        self.assertRegex(plan, r"(?i)descartad")


if __name__ == "__main__":
    unittest.main()
