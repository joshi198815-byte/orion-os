#!/usr/bin/env python3
"""Que un arreglo chico no cueste media hora de CI.

Costo medido de `iso-vm-test.yml`: ~25-30 min (mkarchiso + QEMU BIOS + UEFI).
Hasta hoy disparaba por `tests/**` y por todo `tools/ci/**`, asi que arreglar un
test o un medidor gastaba un build completo igual. Estos chequeos fijan el reparto:

  - `pruebas.yml`      -> ~1 min, corre ante tests/, tools/ y orion-profile/.
  - `iso-vm-test.yml`  -> solo si cambia el contenido de la ISO o como se mide.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WF = REPO / ".github" / "workflows"
ISO = WF / "iso-vm-test.yml"
RAPIDO = WF / "pruebas.yml"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def datos(p: Path) -> dict:
    # Sin import de pytest a nivel modulo: en el CI el paso de contrato corre con
    # `unittest discover` y sin pytest instalado (run 49654327563: el loader
    # exploto con ModuleNotFoundError y tumbo 489 tests que ya pasaban).
    import yaml

    return yaml.safe_load(leer(p))


def paths_de_push(archivo: Path) -> list:
    d = datos(archivo)
    on = d.get(True) or d.get("on")
    assert "push" in on, f"{archivo.name}: sin trigger push"
    return list(on["push"].get("paths", []))


def paths_de_pr(archivo: Path) -> list:
    d = datos(archivo)
    on = d.get(True) or d.get("on")
    return list((on.get("pull_request") or {}).get("paths", []))


def test_existe_el_workflow_rapido_con_pytest():
    assert RAPIDO.exists(), "falta .github/workflows/pruebas.yml"
    txt = leer(RAPIDO)
    assert "python3 -m pytest" in txt
    assert "pip install --quiet pytest" in txt
    assert "workflow_dispatch" in txt


def test_el_resumen_no_dice_OK_si_el_job_fallo():
    """Un run rojo no puede dejar PRUEBAS_CONTRATO=OK en el step summary.

    `if: always()` con un OK fijo escribia el OK tambien cuando fallaba pytest o
    el pip install: el mismo falso positivo del splash de Plasma y del
    SFS_PIPER_MODO medido sobre el sfs ya borrado.
    """
    txt = leer(RAPIDO)
    assert 'echo "PRUEBAS_CONTRATO=OK"' in txt
    antes_del_ok = txt[: txt.index('echo "PRUEBAS_CONTRATO=OK"')]
    assert "RESULTADO" in antes_del_ok
    assert 'if [ "$RESULTADO" = "success" ]' in antes_del_ok
    assert "PRUEBAS_CONTRATO=FAIL" in txt


def test_el_pull_request_cubre_el_propio_workflow():
    assert ".github/workflows/pruebas.yml" in paths_de_pr(RAPIDO)


def test_la_suite_no_duplica_el_q_de_pytest_ini():
    txt = leer(RAPIDO)
    assert "python3 -m pytest -q" not in txt, "pytest.ini ya trae addopts = -q"
    assert "python3 -m pytest" in txt


def test_el_rapido_cubre_tests_y_tools():
    paths = paths_de_push(RAPIDO)
    for patron in ("tests/**", "tools/**", "orion-profile/**"):
        assert patron in paths, f"pruebas.yml no dispara con {patron}"


def test_el_rapido_no_construye_la_iso():
    # Sin comentarios: el encabezado explica por que existe y nombra QEMU/archiso.
    codigo = "\n".join(
        l for l in leer(RAPIDO).splitlines() if not l.lstrip().startswith("#")
    ).lower()
    assert "construir-iso.sh" not in codigo
    assert "qemu" not in codigo
    assert "archiso" not in codigo


def test_la_iso_no_se_dispara_por_un_test_ni_por_todo_tools():
    paths = paths_de_push(ISO)
    assert "tests/**" not in paths, "un test no puede costar un build de ISO"
    assert "tools/ci/**" not in paths, "un medidor no puede costar un build de ISO"


def test_la_iso_si_se_dispara_por_lo_que_cambia_el_contenido():
    paths = paths_de_push(ISO)
    for patron in (
        "orion-profile/**",
        "tools/ci/construir-iso.sh",
        "tools/ci/diagnosticar-arranque.py",
        "tools/ci/verificar-escritorio.py",
        "tools/ci/medir-captura.py",
        "tools/ci/descargar-voz.sh",
        ".github/workflows/iso-vm-test.yml",
    ):
        assert patron in paths, f"iso-vm-test.yml tendria que disparar con {patron}"


def test_la_iso_sigue_siendo_disparable_a_mano():
    d = datos(ISO)
    on = d.get(True) or d.get("on")
    assert "workflow_dispatch" in on
    # sigue corriendo la suite antes de gastar 7 min en la ISO
    assert "unittest discover -s tests" in leer(ISO)


def test_el_rapido_cancela_el_anterior():
    txt = leer(RAPIDO)
    assert "cancel-in-progress: true" in txt
