"""Contrato de la paridad de sistema (FASE 5): snapshots, drivers, firewall.

Lo que la auditoria midio como faltante y MoonOS si tiene:
- copias: `snapper` + `snap-pac` + `grub-btrfs` (hoy no habia vuelta atras de un update)
- drivers: `dkms` + `nvidia-open-dkms` + `linux-zen-headers` y la deteccion de GPU
- firewall: `ufw` instalado pero SIN activar (instalado != activo)
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
BIN = REPO / "orion-profile" / "airootfs" / "usr" / "local" / "bin"
DRIVERS = BIN / "orion-drivers"
FIREWALL = BIN / "orion-firewall"
COPIAS = BIN / "orion-copias"
SONDA = REPO / "tools" / "ci" / "diagnosticar-arranque.py"
PERMISOS = REPO / "orion-profile" / "profiledef.sh"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def paquetes() -> set:
    return {l.strip() for l in leer(PAQUETES).splitlines()
            if l.strip() and not l.strip().startswith("#")}


def test_paquetes_de_snapshots_y_drivers():
    p = paquetes()
    for dep in ("snapper", "snap-pac", "grub-btrfs", "dkms", "linux-zen-headers",
                "nvidia-open-dkms", "nvidia-utils", "nvidia-settings",
                "lib32-nvidia-utils", "mesa-utils", "vulkan-tools", "btop", "util-linux"):
        assert dep in p, "falta el paquete %s" % dep


def test_kernel_zen_en_paquetes_y_arranque():
    """La ISO usa linux-zen (mejor latencia/escritorio) y los nombres fijos de
    releng (`linux`, `linux-headers`, `vmlinuz-linux`) no pueden quedar: el
    paquete `linux` pisaba el zen y la cabecera de drivers no coincidia."""
    p = paquetes()
    assert "linux-zen" in p and "linux-zen-headers" in p
    assert "linux" not in p and "linux-headers" not in p
    # no-duplicados: la cabecera aparece una sola vez
    lineas = [l.strip() for l in leer(PAQUETES).splitlines()
              if l.strip() and not l.strip().startswith("#")]
    assert lineas.count("linux-zen-headers") == 1
    prep = leer(REPO / "orion-profile" / "preparar.sh")
    assert "vmlinuz-linux-zen" in prep and "initramfs-linux-zen.img" in prep
    assert "ARRANQUE_KERNEL=OK" in prep
    assert "linux-zen-headers" in leer(DRIVERS)
    for ci in ("diagnosticar-arranque.py", "verificar-instalacion.py"):
        txt = leer(REPO / "tools" / "ci" / ci)
        assert "arch/boot/x86_64" in txt, "%s no extrae el arbol de arranque" % ci
        assert '"arch/boot/x86_64/vmlinuz-linux"' not in txt, \
            "%s sigue con el nombre fijo de releng" % ci
    sonda = leer(SONDA)
    assert "CHK_ok=kernel_zen" in sonda
    assert "linux-zen-headers" in sonda


def test_drivers_detecta_por_gpu_real():
    txt = leer(DRIVERS)
    assert txt.startswith("#!/usr/bin/env bash")
    assert "lspci" in txt, "no mira el hardware: adivina"
    for gpu in ("nvidia", "amd", "intel"):
        assert gpu in txt, "no contempla GPU %s" % gpu
    assert "DRIVERS=OK gpu=" in txt and "DRIVERS=FAIL motivo=" in txt


def test_drivers_no_instala_en_el_live():
    txt = leer(DRIVERS)
    assert "es_live" in txt
    assert "es_live (los drivers se instalan en el sistema instalado)" in txt
    # y comprueba lo instalado antes de decir OK
    assert "pacman -Q" in txt and "no_quedo_instalado" in txt


def test_firewall_activa_y_verifica():
    txt = leer(FIREWALL)
    assert "ufw default deny incoming" in txt
    assert "ufw --force enable" in txt, "ufw instalado pero apagado no protege"
    assert "no_quedo_activo" in txt
    assert "FIREWALL=OK activo=" in txt and "FIREWALL=FAIL motivo=" in txt


def test_firewall_distingue_activo_de_inactivo():
    """`Status: inactive` contiene 'active': hay que chequear al reves primero."""
    txt = leer(FIREWALL)
    assert "inactive" in txt
    assert 'grep -qi inactive; then echo no' in txt


def test_copias_prepara_snapper_y_exige_btrfs():
    txt = leer(COPIAS)
    assert "create-config /" in txt, "no crea el config de snapper sobre la raiz"
    assert "btrfs" in txt, "snapper solo sirve sobre btrfs: hay que chequear el fs"
    assert "raiz_no_es_btrfs" in txt
    assert "snapper-timeline.timer" in txt and "grub-btrfsd" in txt
    assert "COPIAS=OK config=" in txt and "COPIAS=FAIL motivo=" in txt


def test_binarios_con_permisos_y_en_la_sonda():
    txt = leer(PERMISOS)
    for b in ("orion-drivers", "orion-firewall", "orion-copias"):
        assert '["/usr/local/bin/%s"]="0:0:755"' % b in txt, "%s sin permisos" % b
    sonda = leer(SONDA)
    for chk in ("CHK_ok=snapshots", "CHK_ok=drivers_herramientas", "CHK_ok=binarios_sistema"):
        assert chk in sonda, "la sonda no verifica %s" % chk


def test_identidad_lleva_los_binarios_nuevos_al_instalado():
    txt = leer(BIN / "orion-identidad")
    for b in ("orion-drivers", "orion-firewall", "orion-copias", "orion-actualizar"):
        assert b in txt, "orion-identidad no copia %s al sistema instalado" % b
