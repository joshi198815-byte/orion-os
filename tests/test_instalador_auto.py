"""Contrato del instalador desatendido y de la verificacion de instalacion (FASE 3).

Hasta FASE 3 el CI solo verificaba el LIVE: nadie habia comprobado que ORION se
instale en un disco y que ese disco arranque solo. Lo que fija este archivo:

- `orion-instalar --auto` despacha a `orion-instalar-auto` (sin TUI).
- El instalador particiona GPT con BIOS-BOOT + ESP + root (arranca en BIOS y UEFI),
  usa pacstrap con la lista del live, instala grub, crea el usuario y aplica
  `orion-identidad`, y solo imprime INSTALADO=OK si el disco quedo bien.
- La lista de paquetes del instalado se copia al airootfs en preparar.sh.
- `tools/ci/verificar-instalacion.py` maneja fase A (instalar) y fase B (medir
  el escritorio del disco instalado) y emite INSTALACION=OK / INSTALACION=FAIL.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
INSTALAR = AIROOT / "usr" / "local" / "bin" / "orion-instalar"
AUTO = AIROOT / "usr" / "local" / "bin" / "orion-instalar-auto"
PREPARAR = REPO / "orion-profile" / "preparar.sh"
VERIF = REPO / "tools" / "ci" / "verificar-instalacion.py"
WORKFLOW = REPO / ".github" / "workflows" / "instalacion-vm-test.yml"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_instalar_despacha_el_modo_auto():
    txt = leer(INSTALAR)
    assert "--auto)" in txt, "orion-instalar no atiende --auto"
    assert "exec /usr/local/bin/orion-instalar-auto" in txt
    # el despacho va ANTES del chequeo de archinstall: el modo auto no usa la TUI
    assert txt.index("--auto)") < txt.index("falta_archinstall")


def test_auto_existe_y_tiene_contrato_de_salida():
    txt = leer(AUTO)
    assert txt.startswith("#!/usr/bin/env bash")
    assert "set -uo pipefail" in txt
    assert "INSTALADO=OK" in txt and "INSTALADO=FAIL motivo=" in txt
    assert txt.rstrip().endswith("exit 0")


def test_auto_particiona_para_bios_y_uefi():
    txt = leer(AUTO)
    assert "sgdisk" in txt
    assert "ef02" in txt, "falta la particion BIOS-BOOT (grub por BIOS en GPT)"
    assert "ef00" in txt, "falta la ESP (arranque UEFI)"
    assert "--target=x86_64-efi" in txt and "--target=i386-pc" in txt
    assert "grub-mkconfig" in txt


def test_auto_instala_con_pacstrap_y_configura_el_sistema():
    txt = leer(AUTO)
    for paso in ("pacstrap", "genfstab", "arch-chroot", "locale-gen", "useradd",
                 "passwd", "systemctl enable NetworkManager", "systemctl enable sddm"):
        assert paso in txt, "el instalador no hace: %s" % paso
    assert "/usr/share/orion/instalar/paquetes-base.txt" in txt


def test_auto_diagnostica_pacstrap_antes_de_rendirse():
    """Un pacstrap fallido tiene que decir POR QUE, no solo que fallo.

    Run 49661880666 (UEFI): `INSTALADO=FAIL motivo=pacstrap_fallo` con un unico
    renglon en el log ("==> ERROR: Failed to install packages to new root")
    porque se volcaba solo `tail -20`. Ahora hay preflight de red y sync, y del
    log de pacstrap se imprimen las lineas con error.
    """
    txt = leer(AUTO)
    assert "ip route show default" in txt, "no chequea default route antes de pacstrap"
    assert "fallar sin_red" in txt
    assert "pacman -Sy --noconfirm" in txt, "no hace sync aparte del pacstrap"
    assert "fallar sync_fallo" in txt
    assert "pacstrap! " in txt, "no imprime las lineas con error del log de pacstrap"
    assert "tail -20 /tmp/pacstrap.log" not in txt, "sigue volcando solo el final"
    # el preflight va antes del pacstrap
    assert txt.index("ip route show default") < txt.index('pacstrap "${PACSTRAP_OPTS[@]}" "$MNT"')
    assert txt.index("pacman -Sy --noconfirm") < txt.index('pacstrap "${PACSTRAP_OPTS[@]}" "$MNT"')
    # ... y ANTES de borrar el disco: un fallo de red no puede costar el disco
    # (el literal del comando, no la mencion en el comentario)
    assert txt.index("ip route show default") < txt.index('sgdisk --zap-all "$DISCO"')
    assert txt.index("pacman -Sy --noconfirm") < txt.index('sgdisk --zap-all "$DISCO"')
    # las barras de progreso de pacman usan \r: hay que normalizar antes de volcar
    assert "tr '\\r' '\\n' < /tmp/pacstrap.log > /tmp/pacstrap.txt" in txt
    assert "wc -l < /tmp/pacstrap.txt" in txt
    # --sin-red tiene que hacer algo (antes era una opcion muerta)
    assert "--sin-red) SIN_RED=1" in txt
    assert 'PACSTRAP_OPTS+=(-c)' in txt
    # ip/lsblk/partprobe se usan: tienen que estar en la guarda de herramientas
    guarda = txt.split("for b in", 1)[1].split("; do", 1)[0]
    for herramienta in ("ip", "lsblk", "partprobe"):
        assert herramienta in guarda.split(), "falta %s en la guarda" % herramienta


def test_auto_aplica_identidad_y_verifica_antes_de_decir_ok():
    txt = leer(AUTO)
    assert "orion-identidad --destino" in txt
    # las tres comprobaciones previas al OK tienen que estar ANTES del INSTALADO=OK
    pos_ok = txt.index('echo "INSTALADO=OK')
    for comprobacion in ("sin_fstab", "sin_usuario", "sin_grub_cfg"):
        assert comprobacion in txt, "no verifica %s antes del OK" % comprobacion
        assert txt.index(comprobacion) < pos_ok, "%s se comprueba despues del OK" % comprobacion


def test_preparar_copia_la_lista_al_airootfs():
    txt = leer(PREPARAR)
    assert "usr/share/orion/instalar/paquetes-base.txt" in txt
    # los paquetes que solo tienen sentido en el ISO no van al disco instalado
    filtro = [l for l in txt.splitlines() if "grep -v -E" in l]
    assert filtro, "no hay filtro de paquetes solo-live"
    for solo_live in ("archiso", "memtest86", "syslinux", "mkinitcpio-archiso"):
        assert solo_live in filtro[0], "%s no se filtra de la lista del instalado" % solo_live


def test_verificador_detecta_el_prompt_aunque_el_kernel_escriba_encima():
    """Run 49880513569: el shell de root existia pero los mensajes de audit
    se intercalaron en la linea y `'#' not in buf[-200:]` dio sin_shell_root."""
    txt = leer(VERIF)
    assert '"#" not in buf[-200:]' not in txt
    assert "def hay_prompt" in txt
    assert "sin_shell_root" in txt
    assert "orion|root)[^\\n]{0,3}[#$]" in txt


def test_verificador_hace_las_dos_fases():
    txt = leer(VERIF)
    assert "def fase_a" in txt and "def fase_b" in txt
    assert "INSTALACION=OK" in txt and "INSTALACION=FAIL motivo=" in txt
    assert "INSTALADO=OK" in txt and "INSTALADO=FAIL" in txt
    assert "medir-captura.py" in txt
    assert "orion-instalar --auto --disco /dev/vda" in txt
    # arranca del disco con OVMF cuando le piden uefi
    assert "OVMF_CODE" in txt and '"-bios"' in txt


def test_workflow_es_yaml_valido():
    """Un nombre con `:` sin comillas invalida el workflow entero: GitHub lo
    rechaza en el push y el run muere sin jobs (paso real 2026-12-15)."""
    try:
        import yaml
    except ImportError:  # pragma: no cover
        import pytest
        pytest.skip("PyYAML no instalado")
    datos = yaml.safe_load(leer(WORKFLOW))
    disparadores = datos.get(True) or datos.get("on")
    assert "workflow_dispatch" in disparadores
    assert datos["jobs"]["instalacion"]["steps"]


def test_workflow_manual_con_matrix_de_firmware():
    txt = leer(WORKFLOW)
    assert "workflow_dispatch" in txt, "el workflow de instalacion no puede correr en cada push"
    assert "verificar-instalacion.py" in txt
    assert "INSTALACION=OK" in txt
    assert "\"bios\"" in txt and "\"uefi\"" in txt
    assert "upload-artifact" in txt


def test_verificador_corre_el_instalador_en_primer_plano_y_deja_evidencia():
    """Run 49743181384: el shell del guest dejo de responder a los `tail -2`
    cada 20 s y el proceso murio a los ~32 min sin una linea de motivo (el log
    del job da 404). El contrato nuevo evita ese punto unico de fallo:

    - el instalador corre en PRIMER PLANO por la consola serie (no se le manda
      `tail` a un shell que puede quedar esperando una linea corrupta);
    - TODO lo leido se vuelca a `instalacion-serial.log`, que es artefacto;
    - un QEMU que termina y una excepcion de Python tienen motivo propio;
    - el timeout deja `df`, `lsblk`, `pacstrap.log` y `dmesg` en el artefacto.
    """
    txt = leer(VERIF)
    assert "INSTALADO=FAIL motivo=" in txt
    assert "instalacion-serial.log" in txt
    # primer plano y con stderr (la version rota terminaba en `2>&1 &`)
    assert "orion-instalar --auto --disco /dev/vda%s 2>&1" in txt
    assert '2>&1 &"' not in txt
    # salud del proceso y de la excepcion, con motivo propio
    assert "qemu.poll()" in txt
    assert "qemu_termino_rc_" in txt
    assert "excepcion_" in txt
    # progreso y diagnostico de timeout quedan en el log del job / artefacto
    assert "PROGRESO t=%ds bytes=%d" in txt
    assert "__DIAG_INSTALADOR__" in txt
