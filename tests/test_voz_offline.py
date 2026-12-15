"""Contrato de la voz offline (FASE 2): las piezas que el asistente promete.

Antes de esta fase `orion-asistente` solo activaba `modo=voz` si existian
`vosk` + `piper` + `~/.local/share/piper/es_AR.onnx`, y ninguna de las tres se
empaquetaba (son AUR): la ISO arrancaba siempre en texto.

Lo que fija este archivo:
- `tools/ci/descargar-voz.sh` baja las 4 piezas y publica `VOZ=OK` / `VOZ=FAIL`.
- `preparar.sh` lo llama: sin voz el build se corta, no se publica una ISO muda.
- `orion-asistente` busca piper/vosk en las rutas que deja el descargador.
- Los paquetes python que `import vosk` necesita estan en packages.x86_64.
- La sonda in-guest comprueba los archivos reales de la voz.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DESCARGADOR = REPO / "tools" / "ci" / "descargar-voz.sh"
PREPARAR = REPO / "orion-profile" / "preparar.sh"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
ASISTENTE = REPO / "orion-profile" / "airootfs" / "usr" / "local" / "bin" / "orion-asistente"
SONDA = REPO / "tools" / "ci" / "diagnosticar-arranque.py"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_descargador_existe_y_es_estricto():
    txt = leer(DESCARGADOR)
    assert txt.startswith("#!/usr/bin/env bash")
    assert "set -uo pipefail" in txt
    # falla si algo no baja: no imprime OK sin verificar los archivos
    assert "VOZ=FAIL" in txt and "VOZ=OK" in txt
    assert "sha256sum -c" in txt, "la rueda de vosk debe validarse por sha256"


def test_descargador_baja_las_cuatro_piezas():
    txt = leer(DESCARGADOR)
    # 1) ruleta oficial de PyPI (vosk)  2) modelo es  3) piper  4) voces
    assert "files.pythonhosted.org" in txt and "vosk" in txt
    assert "alphacephei.com/vosk/models/vosk-model-small-es" in txt
    assert "rhasspy/piper/releases/download" in txt
    assert "rhasspy/piper-voices" in txt
    # rutas que despues usa el asistente
    for ruta in ("usr/lib/orion-voz", "usr/share/orion/voz/modelo", "usr/share/orion/voz/voces"):
        assert ruta in txt, "falta %s en el descargador" % ruta


def test_descargador_valida_el_veredicto_con_archivos_reales():
    txt = leer(DESCARGADOR)
    # las variables apuntan a las rutas reales de la ISO
    assert 'LIB="$ROOT/usr/lib/orion-voz"' in txt
    assert 'PKGDIR="$LIB/python"' in txt
    assert 'DAT="$ROOT/usr/share/orion/voz"' in txt
    for archivo in ("vosk/libvosk.so", "modelo/am/final.mdl", "piper/piper", ".onnx"):
        assert archivo in txt, "el veredicto no comprueba %s" % archivo
    assert txt.rstrip().endswith("exit 1")


def test_preparar_llama_al_descargador_y_corta_el_build():
    txt = leer(PREPARAR)
    assert "descargar-voz.sh" in txt
    assert "exit 5" in txt, "si la voz falla, preparar tiene que cortar el build"


def test_asistente_busca_las_piezas_de_la_iso():
    txt = leer(ASISTENTE)
    assert 'os.environ.get("ORION_VOZ_DIR", "/usr/lib/orion-voz")' in txt
    assert 'ORION_PIPER_BIN = os.path.join(ORION_VOZ_DIR, "piper", "piper")' in txt
    assert 'ORION_VOCES_DIR = os.environ.get("ORION_VOCES_DIR", "/usr/share/orion/voz/voces")' in txt
    assert "es_AR-daniela-high.onnx" in txt
    # el binario que se ejecuta es el resuelto, no el literal
    assert "[_piper_binario(), \"--model\", PIPER_MODELO" in txt


def test_dependencias_python_de_vosk_en_la_imagen():
    paquetes = {
        l.strip() for l in leer(PAQUETES).splitlines()
        if l.strip() and not l.strip().startswith("#")
    }
    # medido: vosk/__init__.py importa requests, tqdm, srt y vosk_cffi usa cffi
    for dep in ("python-requests", "python-tqdm", "python-srt", "python-cffi"):
        assert dep in paquetes, "falta %s: `import vosk` falla y el asistente queda en texto" % dep


def test_sonda_comprueba_la_voz_real():
    txt = leer(SONDA)
    assert "CHK_ok=voz" in txt
    assert "/usr/lib/orion-voz/python/vosk/libvosk.so" in txt
    assert "/usr/share/orion/voz/modelo/am/final.mdl" in txt
    assert "/usr/lib/orion-voz/piper/piper" in txt
    assert "CHK_ok=vosk_import" in txt


def test_ningun_url_muerta_ni_http_plano():
    txt = leer(DESCARGADOR)
    urls = re.findall(r"https?://[^\s\"']+", txt)
    assert urls, "el descargador no tiene URLs"
    assert all(u.startswith("https://") for u in urls), [u for u in urls if not u.startswith("https://")]


def test_build_verifica_la_voz_dentro_de_la_iso():
    """El perfil de trabajo puede tener la voz y la ISO no (run 49616217378).
    El build tiene que mirar DENTRO del airootfs.sfs y cortar si falta."""
    txt = (REPO / "tools" / "ci" / "construir-iso.sh").read_text(encoding="utf-8")
    assert "airootfs.sfs" in txt
    assert "unsquashfs -ll" in txt, "no lista el contenido del sfs"
    assert "ISO_CONTENIDO=OK" in txt
    assert "ISO=FAIL motivo=contenido_incompleto" in txt
    for pieza in ("usr/lib/orion-voz/python/vosk/libvosk.so",
                  "usr/share/orion/voz/modelo/am/final.mdl",
                  "usr/lib/orion-voz/piper/piper",
                  "etc/orion/version"):
        assert pieza in txt, "el build no verifica %s en la ISO" % pieza
