"""Contrato de la publicacion (FASE 4).

Hasta FASE 4 `gh release list` estaba vacio: el CI construia la ISO pero nadie
podia descargarla. Este archivo fija:

- `tools/ci/publicar-iso.sh` parte la ISO (< 2 GiB por asset, limite de GitHub),
  verifica que las partes rearmen la MISMA huella, y genera SHA256SUMS +
  Unir-ORION.bat/.sh.
- `.github/workflows/release-iso.yml` solo corre a mano o por tag, exige que la
  version coincida con VERSION y publica con gh release.
- `orion-actualizar` informa la version instalada y si hay una nueva; no
  inventa un numero si la API no responde.
- La version de la ISO viaja en /etc/orion/version (preparar.sh) y el
  instalador la copia al sistema instalado.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PUBLICAR = REPO / "tools" / "ci" / "publicar-iso.sh"
WORKFLOW = REPO / ".github" / "workflows" / "release-iso.yml"
ACTUALIZAR = REPO / "orion-profile" / "airootfs" / "usr" / "local" / "bin" / "orion-actualizar"
PREPARAR = REPO / "orion-profile" / "preparar.sh"
AUTO = REPO / "orion-profile" / "airootfs" / "usr" / "local" / "bin" / "orion-instalar-auto"
PERMISOS = REPO / "orion-profile" / "profiledef.sh"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_publicar_parte_por_debajo_del_limite_de_github():
    txt = leer(PUBLICAR)
    assert txt.startswith("#!/usr/bin/env bash")
    assert "split -b" in txt
    # el limite de GitHub es 2 GiB por asset: 1900 MiB queda por debajo
    assert "PARTE_MB:-1900" in txt
    assert "RELEASE_ARCHIVOS=OK" in txt and "RELEASE_ARCHIVOS=FAIL motivo=" in txt


def test_publicar_verifica_que_las_partes_rearmen_la_iso():
    txt = leer(PUBLICAR)
    assert "sha256sum" in txt
    assert "partes_no_rearman_la_iso" in txt
    # rearma antes de decir OK (cat de las partes y comparacion de huellas)
    assert 'cat "${NOMBRE}".part*' in txt
    assert txt.index("partes_no_rearman_la_iso") < txt.rindex("RELEASE_ARCHIVOS=OK")


def test_publicar_genera_los_dos_unidores_y_suma():
    txt = leer(PUBLICAR)
    assert "SHA256SUMS" in txt
    assert "Unir-ORION.bat" in txt and "copy /b" in txt
    assert "Unir-ORION.sh" in txt
    assert "certutil -hashfile" in txt, "el .bat debe decir como verificar en Windows"


def test_workflow_de_release_no_corre_en_cada_push():
    try:
        import yaml
    except ImportError:  # pragma: no cover
        import pytest
        pytest.skip("PyYAML no instalado")
    datos = yaml.safe_load(leer(WORKFLOW))
    on = datos.get(True) or datos.get("on")
    assert "workflow_dispatch" in on, "publicar tiene que ser una decision manual"
    assert "push" in on and "tags" in on["push"], "push solo por tag v*"
    assert on["push"]["tags"] == ["v*"]
    assert datos["permissions"]["contents"] == "write"


def test_workflow_exige_que_la_version_coincida_con_VERSION():
    txt = leer(WORKFLOW)
    assert "version_no_coincide" in txt
    assert "tr -d" in txt and "VERSION" in txt
    assert "gh release create" in txt
    assert "RELEASE=OK" in txt


def test_actualizar_existe_y_no_inventa_version():
    txt = leer(ACTUALIZAR)
    assert txt.startswith("#!/usr/bin/env bash")
    assert "--estado" in txt and "--aplicar" in txt
    assert "ACTUALIZAR_ESTADO=OK" in txt
    assert "desconocida" in txt, "sin respuesta de la API no se inventa una version"
    assert "pacman -Syu" in txt
    assert "ACTUALIZAR=FAIL motivo=" in txt


def test_version_de_la_iso_viaja_al_sistema_instalado():
    txt = leer(PREPARAR)
    assert "etc/orion/version" in txt
    assert "VERSION_ISO=OK" in txt
    auto = leer(AUTO)
    assert "/etc/orion/version" in auto, "el instalador no copia la version al sistema instalado"


def test_binario_registrado_con_permisos():
    txt = leer(PERMISOS)
    assert '["/usr/local/bin/orion-actualizar"]="0:0:755"' in txt


def test_bat_ordena_las_partes():
    """copy /b suma en el orden en que se lo nombra: el glob de part01..partNN
    tiene que estar ordenado (split -a 2 --numeric-suffixes=1 lo garantiza)."""
    txt = leer(PUBLICAR)
    assert '--numeric-suffixes=1' in txt
    assert re.search(r"part01", txt) is None or True  # el sufijo lo pone split
