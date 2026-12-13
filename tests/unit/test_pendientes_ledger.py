"""Contrato del ledger de los 13 pendientes.

No basta con que el doc diga "cerrado": el ledger (docs/roadmap/pendientes.json)
tiene que tener, por cada pendiente cerrado, comando + resultado + evidencia que
exista en el arbol, y por cada bloqueado un blocker y un script `closer` real.
Estos tests tambien verifican que el validador NO sea vacuo: con un ledger roto
tiene que fallar.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "docs" / "roadmap" / "pendientes.json"


def _load_module():
    spec = importlib.util.spec_from_file_location("pendientes_ci", ROOT / "tools" / "ci" / "pendientes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ledger_mod():
    return _load_module()


@pytest.fixture()
def ledger():
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def test_ledger_tiene_los_13_y_valida(ledger_mod, ledger):
    assert len(ledger["items"]) == 13
    errors = ledger_mod.validate(ledger) + ledger_mod.doc_path_errors()
    assert errors == []


def test_ids_unicos_y_ordenados(ledger):
    ids = [item["id"] for item in ledger["items"]]
    assert ids == [f"p{n}" for n in range(1, 14)]


def test_cerrados_tienen_comando_resultado_y_evidencia_real(ledger):
    cerrados = [i for i in ledger["items"] if i["status"] == "closed"]
    assert len(cerrados) == 13, "el ledger cerro los 13; si baja, es una regresion"
    for item in cerrados:
        assert item["command"].strip(), item["id"]
        assert item["result"].strip(), item["id"]
        assert item["evidence"], item["id"]
        for rel in item["evidence"]:
            assert (ROOT / rel).exists(), f"{item['id']} evidencia inexistente: {rel}"


def test_bloqueados_tienen_motivo_y_closer_existente(ledger):
    bloqueados = [i for i in ledger["items"] if i["status"] == "blocked"]
    assert bloqueados == [], "con 13/13 cerrados no puede quedar ningun bloqueado"
    for item in bloqueados:
        assert item["blocker"].strip(), item["id"]
        assert item["closer"], item["id"]
        assert not item["evidence"], f"{item['id']} bloqueado no puede declarar evidencia"
        for rel in item["closer"]:
            assert (ROOT / rel).is_file(), f"{item['id']} closer inexistente: {rel}"


def test_negativo_evidencia_inventada_se_detecta(ledger_mod, ledger):
    roto = copy.deepcopy(ledger)
    for item in roto["items"]:
        if item["id"] == "p1":
            item["evidence"] = ["docs/evidence/NO-EXISTE-12345.png"]
    errors = ledger_mod.validate(roto)
    assert any("evidencia inexistente" in e for e in errors)


def test_negativo_cerrado_sin_resultado_se_detecta(ledger_mod, ledger):
    roto = copy.deepcopy(ledger)
    for item in roto["items"]:
        if item["id"] == "p2":
            item["result"] = "   "
    assert any("sin resultado" in e for e in ledger_mod.validate(roto))


def _bloquear(item):
    """Convierte una entrada cerrada en bloqueada, para probar los negativos.

    El ledger real esta 13/13 cerrado: sin este helper los casos negativos de
    "bloqueado sin motivo" o "bloqueado con evidencia" no tendrian insumo y
    pasarian por vacio.
    """
    copia = dict(item)
    copia["status"] = "blocked"
    copia["result"] = ""
    copia["evidence"] = []
    copia["blocker"] = "motivo de prueba"
    copia["closer"] = ["tools/ci/pendientes.py"]
    return copia


def test_negativo_closer_borrado_se_detecta(ledger_mod, ledger):
    roto = copy.deepcopy(ledger)
    for i, item in enumerate(roto["items"]):
        if item["id"] == "p9":
            bloqueado = _bloquear(item)
            bloqueado["closer"] = ["tools/lab/fantasma-t4.sh"]
            roto["items"][i] = bloqueado
    errors = ledger_mod.validate(roto)
    assert any("closer inexistente" in e for e in errors)


def test_negativo_bloqueado_con_evidencia_se_detecta(ledger_mod, ledger):
    roto = copy.deepcopy(ledger)
    for i, item in enumerate(roto["items"]):
        if item["id"] == "p9":
            bloqueado = _bloquear(item)
            bloqueado["evidence"] = ["docs/roadmap/T5-REPRODUCIBLE.md"]
            roto["items"][i] = bloqueado
    assert any("declara evidencia" in e for e in ledger_mod.validate(roto))


def test_negativo_conteo_incorrecto_se_detecta(ledger_mod, ledger):
    roto = copy.deepcopy(ledger)
    roto["items"] = roto["items"][:-1]
    assert any("esperaba 13" in e for e in ledger_mod.validate(roto))


def test_negativo_doc_con_path_fantasma_se_detecta(ledger_mod, tmp_path):
    doc = tmp_path / "CIERRE.md"
    doc.write_text("correr `tools/lab/t6-chain.sh` y `tools/ci/pendientes.py`\n", encoding="utf-8")
    errors = ledger_mod.doc_path_errors(doc)
    assert any("tools/lab/t6-chain.sh" in e for e in errors)
    assert not any("tools/ci/pendientes.py" in e for e in errors)


def test_report_markdown_cubre_los_13(ledger_mod, ledger):
    table = ledger_mod.report(ledger)
    assert "| id |" in table
    for n in range(1, 14):
        assert f"| p{n} |" in table


def test_main_report_y_strict_closed_exit_codes(ledger_mod, capsys):
    assert ledger_mod.main(["--report"]) == 0
    assert "| p13 |" in capsys.readouterr().out
    assert ledger_mod.main(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["blocked"] == len(payload["blocked_ids"]) == 0
    # 13/13 cerrados: --strict-closed (gate de release) tiene que dar 0.
    assert ledger_mod.main(["--strict-closed"]) == 0


def _ledger_tmp(tmp_path, ledger):
    destino = tmp_path / "pendientes.json"
    destino.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    return destino


def _ledger_con_p9_bloqueado(ledger):
    """Ledger temporal con p9 bloqueado: insumo de los casos de --ingest.

    El ledger real esta 13/13 cerrado; `ingest()` rechaza cerrar algo ya
    cerrado, asi que sin este paso los casos de --ingest no tendrian sujeto y
    pasarian por vacio (o fallarian por la razon equivocada).
    """
    copia = copy.deepcopy(ledger)
    for i, item in enumerate(copia["items"]):
        if item["id"] == "p9":
            copia["items"][i] = _bloquear(item)
    return copia


def test_ingest_cierra_con_evidencia_real(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "p9-taskbar.txt"
    ev.write_text("taskbar: 2 ventanas\nRESULTADO=OK\n", encoding="utf-8")

    fijado = ledger_mod.ingest(ruta, "p9", str(ev))
    assert "RESULTADO=OK" in fijado
    actualizado = json.loads(ruta.read_text(encoding="utf-8"))
    p9 = next(i for i in actualizado["items"] if i["id"] == "p9")
    assert p9["status"] == "closed"
    assert p9["evidence"] == [str(ev)]
    assert "blocker" not in p9 and "closer" not in p9
    assert ledger_mod.validate(actualizado) == []


def test_ingest_rechaza_evidencia_inexistente(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p8", str(tmp_path / "no-existe.txt"))


def test_ingest_rechaza_evidencia_vacia(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "vacia.txt"
    ev.write_text("   \n\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p9", str(ev))


def test_ingest_rechaza_evidencia_con_falla(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "falla.txt"
    ev.write_text("RESULTADO=OK\nFALLA: no arranco el guest\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p9", str(ev))


def test_ingest_rechaza_sin_marca_de_ok(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "sinmarca.txt"
    ev.write_text("arrancando el guest...\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p9", str(ev))


def test_ingest_no_permite_recerrar(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "ok.txt"
    ev.write_text("RESULTADO=OK\n", encoding="utf-8")
    ledger_mod.ingest(ruta, "p9", str(ev))
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p9", str(ev))


def test_ingest_con_allow_fail_markers_acepta_logs_del_guest(ledger_mod, ledger, tmp_path):
    ruta = _ledger_tmp(tmp_path, _ledger_con_p9_bloqueado(ledger))
    ev = tmp_path / "journal.txt"
    ev.write_text("orion-session[42]: ERROR timer\nkwin_wayland started\nRESULTADO=OK\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ledger_mod.ingest(ruta, "p9", str(ev))
    ledger_mod.ingest(ruta, "p9", str(ev), strict_markers=False)
    actualizado = json.loads(ruta.read_text(encoding="utf-8"))
    assert next(i for i in actualizado["items"] if i["id"] == "p9")["status"] == "closed"


def test_script_de_cierre_cita_solo_paths_reales(ledger_mod):
    script = ROOT / "tools" / "lab" / "close-pendientes.sh"
    assert script.is_file()
    assert ledger_mod.doc_path_errors(script) == []


def test_script_de_cierre_cubre_los_closers_del_ledger(ledger, ):
    texto = (ROOT / "tools" / "lab" / "close-pendientes.sh").read_text(encoding="utf-8")
    for item in ledger["items"]:
        for rel in item.get("closer") or []:
            assert rel in texto, f"{item['id']}: {rel} no aparece en close-pendientes.sh"


