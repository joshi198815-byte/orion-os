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
    for ruta in ('LIB="$ROOT/usr/share/orion/voz"', 'DAT="$ROOT/usr/share/orion/voz"',
                 "$DAT/modelo", "$DAT/voces", '"$LIB/piper"'):
        assert ruta in txt, "falta %s en el descargador" % ruta


def test_descargador_valida_el_veredicto_con_archivos_reales():
    txt = leer(DESCARGADOR)
    # las variables apuntan a las rutas reales de la ISO
    assert 'LIB="$ROOT/usr/share/orion/voz"' in txt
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
    assert 'os.environ.get("ORION_VOZ_DIR", "/usr/share/orion/voz")' in txt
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
    assert "/usr/share/orion/voz/python/vosk/libvosk.so" in txt
    assert "/usr/share/orion/voz/modelo/am/final.mdl" in txt
    assert "/usr/share/orion/voz/piper/piper" in txt
    assert "CHK_ok=vosk_import" in txt


def test_sonda_y_asistente_prueban_la_voz_de_punta_a_punta():
    """Antes solo se comprobaba que las piezas existieran y que `import vosk`
    anduviera; nunca se habia hablado/oido dentro del guest. `--voz-prueba`
    sintetiza con piper, remuestrea con ffmpeg y reconoce con vosk, sin
    microfono (QEMU no tiene), y la sonda exige VOZ_PRUEBA=OK."""
    txt = leer(ASISTENTE)
    assert "--voz-prueba" in txt
    assert "VOZ_PRUEBA=OK" in txt and "VOZ_PRUEBA=FAIL motivo=" in txt
    assert "def prueba_voz" in txt and "def reconocer_wav" in txt
    assert "def _tasa_piper" in txt
    assert "ORION_VOSK_MODELO" in txt
    sonda = leer(SONDA)
    assert "CHK_ok=asistente_modo_voz" in sonda
    assert "CHK_ok=voz_punta_a_punta" in sonda
    assert "orion-asistente --voz-prueba" in sonda
    assert "'^VOZ_PRUEBA=OK'" in sonda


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
    for pieza in ("usr/share/orion/voz/python/vosk/libvosk.so",
                  "usr/share/orion/voz/modelo/am/final.mdl",
                  "usr/share/orion/voz/piper/piper",
                  "usr/share/orion/instalar/paquetes-base.txt"):
        assert pieza in txt, "el build no verifica %s en la ISO" % pieza


def test_binarios_de_voz_en_file_permissions():
    """El registro que archiso aplica de verdad es profiledef.sh -> file_permissions.

    Medido en el run 49641168232: `preparar.sh` imprimio `VOZ_BIN=OK piper modo=755`
    y el guest igual dio `CHK_FAIL=voz` / `VOZ_FALTA=:piper`, con
    `/usr/share/orion/voz/piper/espeak-ng` en `-rw-r--r--`. Los permisos del perfil
    no viajan al airootfs; los de la lista `file_permissions` si (es lo que hace que
    `orion-drivers`, `orion-firewall`, etc. pasen `CHK_ok=binarios_sistema`).
    """
    txt = leer(REPO / "orion-profile" / "profiledef.sh")
    bloque = txt.split("file_permissions=(", 1)[1].split(")", 1)[0]
    for ruta in ("/usr/share/orion/voz/piper/piper",
                 "/usr/share/orion/voz/piper/espeak-ng"):
        assert '["%s"]="0:0:755"' % ruta in bloque, \
            "%s no esta en file_permissions: el live lo ve sin bit de ejecucion" % ruta


def test_el_build_corta_si_piper_no_es_ejecutable():
    """La comprobacion del modo dentro del sfs tiene que ser un FAIL, no un aviso, y
    tiene que leer la MISMA lista que el chequeo de contenido.

    Dos corridas perdidas por esto: el ancla `$` sin normalizar dio
    `SFS_PIPER_MODO=ausente` en 49641168232, y en 49646425874 se volvio a correr
    `unsquashfs` despues de `rm -rf "$TMP_CHK"` (el sfs ya no existia), con lo que
    el build se corto por un fallo falso teniendo el archivo con la x.
    """
    txt = leer(REPO / "tools" / "ci" / "construir-iso.sh")
    assert "SFS_PIPER_MODO=" in txt
    assert "ISO=FAIL motivo=piper_sin_bit_x" in txt
    assert "LISTA_CRUDA=" in txt
    assert "sub(/^squashfs-root\\//" in txt
    # el modo se calcula ANTES de borrar el directorio temporal
    i_lista = txt.index("LISTA_CRUDA=")
    i_rm = txt.index("rm -rf \"$TMP_CHK\"", i_lista)
    assert i_lista < i_rm
    # y no se vuelve a invocar unsquashfs despues del borrado
    despues = txt[i_rm + len("rm -rf \"$TMP_CHK\""):]
    assert "unsquashfs" not in despues


def test_perfil_de_python_para_import_vosk():
    """El .pth en site-packages no se puede escribir en preparar (python todavia
    no esta instalado): va por /etc/profile.d con PYTHONPATH."""
    txt = (REPO / "tools" / "ci" / "descargar-voz.sh").read_text(encoding="utf-8")
    assert "etc/profile.d/orion-voz.sh" in txt
    assert "PYTHONPATH" in txt and "/usr/share/orion/voz/python" in txt
    sonda = (REPO / "tools" / "ci" / "diagnosticar-arranque.py").read_text(encoding="utf-8")
    assert "PYTHONPATH=/usr/share/orion/voz/python python3 -c" in sonda, \
        "la sonda tiene que importar vosk con el mismo PYTHONPATH que el perfil.d"


def test_el_build_vuelca_lo_que_hay_en_el_sfs():
    """Sin el volcado ya se perdio una corrida adivinando (run 49622575682)."""
    txt = (REPO / "tools" / "ci" / "construir-iso.sh").read_text(encoding="utf-8")
    assert "ISO_TIENE=" in txt
    assert "ISO_FALTA=" in txt


def test_el_listado_del_sfs_normaliza_el_prefijo():
    """unsquashfs -ll imprime la ruta con el prefijo squashfs-root/: sin
    normalizar, el chequeo del build daba TODO por faltante aunque los
    archivos estaban (run 49627831904)."""
    txt = (REPO / "tools" / "ci" / "construir-iso.sh").read_text(encoding="utf-8")
    assert "squashfs-root/" in txt
    assert "s|^squashfs-root/||" in txt, "el listado del sfs no se normaliza"
