"""Contrato de tools/lab/close-pendientes.sh.

El script corre los 5 closers que necesitan guest grafico. Lo que se verifica aca
es justamente lo que no se puede ver sin guest: que cada closer apunte a archivos
que existen, que se ejecute por interprete y no por el bit de ejecucion (varios
.py del repo estan en git como 100644: invocarlos como `./x.py` daria Permission
denied) y que el plan sea consistente con docs/roadmap/pendientes.json.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "lab" / "close-pendientes.sh"
LEDGER = ROOT / "docs" / "roadmap" / "pendientes.json"


@pytest.fixture(scope="module")
def texto_script() -> str:
    assert SCRIPT.is_file(), "falta tools/lab/close-pendientes.sh"
    return SCRIPT.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def ledger() -> dict:
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def _closers_del_script(texto: str) -> dict[str, str]:
    return dict(re.findall(r'\[(p\d+)\]="([^"]*)"\s*\n', texto.split("declare -A RESULT")[0]))


def test_el_script_cubre_los_bloqueados_del_ledger(texto_script, ledger):
    closers = _closers_del_script(texto_script)
    bloqueados = {i["id"]: i for i in ledger["items"] if i["status"] == "blocked"}
    assert set(closers) == set(bloqueados), "el script tiene que cubrir exactamente los bloqueados"
    for ident, item in bloqueados.items():
        for rel in item["closer"]:
            assert rel in closers[ident], f"{ident}: el ledger cita {rel} y el script no"


def test_todos_los_scripts_citados_existen(texto_script):
    citados = re.findall(r"tools/[A-Za-z0-9_./-]+\.(?:sh|py)", texto_script)
    assert citados, "el script no cita ningun closer"
    for rel in sorted(set(citados)):
        assert (ROOT / rel).is_file(), f"closer inexistente: {rel}"


def test_no_depende_del_bit_de_ejecucion(texto_script):
    assert '*.py) "$PY" "$step"' in texto_script
    assert '*.sh) bash "$step"' in texto_script
    # ni `./script` ni `sudo` a ciegas: el closer se invoca por interprete
    assert not re.search(r"^\s*\./", texto_script, re.MULTILINE)


def test_los_closers_van_separados_por_espacio_no_por_and(texto_script):
    closers = _closers_del_script(texto_script)
    for ident, valor in closers.items():
        assert "&&" not in valor, f"{ident}: run_chain separa por espacio, no por &&"


def test_dry_run_no_cierra_ni_escribe_evidencia(texto_script):
    # el modo dry-run sale antes de mkdir/ingest: el orden real (ignorando
    # comentarios y la cabecera) lo prueba
    codigo = [l for l in texto_script.splitlines() if not l.lstrip().startswith("#")]
    cuerpo = "\n".join(codigo)
    assert cuerpo.index('if [ "$DRY_RUN" = "1" ]; then') < cuerpo.index("--ingest")


def test_preflight_declara_los_tres_requisitos(texto_script):
    for requisito in ("qemu-system-x86_64", "OVMF", "imagen base"):
        assert requisito in texto_script, f"el preflight no chequea {requisito}"


def test_falla_con_argumento_desconocido(texto_script):
    assert "argumento desconocido" in texto_script


@pytest.mark.skipif(not shutil.which("bash"), reason="sin bash en el PATH (Windows usa WSL)")
def test_sintaxis_bash():
    # ruta relativa con separador POSIX: git-bash no resuelve rutas con letra de unidad
    rel = SCRIPT.relative_to(ROOT).as_posix()
    resultado = subprocess.run(["bash", "-n", rel], cwd=str(ROOT), capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr
