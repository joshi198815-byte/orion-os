"""Contrato de los paquetes de paridad con MoonOS (auditoria 2026-12-15).

Fija por nombre lo que la auditoria midio como faltante en ORION y presente en
MoonOS con la misma base Arch. Si alguien saca uno de estos paquetes, este test
lo dice antes de esperar 12 minutos de mkarchiso.

No requiere red ni Arch instalado: lee orion-profile/packages.x86_64 y la sonda.
"""

import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PERFIL = RAIZ / "orion-profile"
LISTA = PERFIL / "packages.x86_64"
SONDA = RAIZ / "tools" / "ci" / "diagnosticar-arranque.py"

# Escritorio KDE: sin estos no hay monitores, energia, polkit, dialogos Wayland ni Bluetooth.
KDE_ESCRITORIO = {
    "kscreen",
    "powerdevil",
    "polkit-kde-agent",
    "xdg-desktop-portal-kde",
    "bluedevil",
    "bluez",
    "kwallet-pam",
    "kdeplasma-addons",
    "breeze",
    "kde-gtk-config",
}

SISTEMA_Y_RED = {"ufw", "flatpak", "curl", "wget", "htop", "fastfetch", "inxi",
                 "pciutils", "usbutils", "playerctl", "power-profiles-daemon",
                 "qemu-guest-agent", "spice-vdagent"}

IDIOMA_Y_FUENTES = {"noto-fonts-emoji", "ttf-dejavu", "ttf-liberation",
                    "firefox-i18n-es-mx", "firefox-i18n-es-es", "firefox-ublock-origin"}

GAMING_Y_MULTIMEDIA = {"lutris", "mangohud", "lib32-mangohud", "gamescope",
                       "lib32-gamemode", "lib32-mesa", "lib32-vulkan-radeon",
                       "lib32-vulkan-intel", "vulkan-icd-loader",
                       "intel-media-driver", "ffmpeg", "haruna", "poppler"}

# Nombres que NO existen en los repos oficiales de Arch (medido con la API):
# kwrite lo provee kate (ya en la lista) y ckbcomp no existe en Arch.
NO_EXISTEN_EN_REPO = {"kwrite", "ckbcomp"}

# AUR puro: mkarchiso aborta si aparece uno en la lista.
PROHIBIDOS_AUR = {"calamares", "candy-icons", "beautyline"}


def leer_paquetes():
    paquetes = []
    for cruda in LISTA.read_text(encoding="utf-8").splitlines():
        linea = cruda.strip()
        if not linea or linea.startswith("#"):
            continue
        paquetes.append(linea)
    return paquetes


def test_lista_sin_duplicados_ni_basura():
    paquetes = leer_paquetes()
    repetidos = sorted({p for p in paquetes if paquetes.count(p) > 1})
    assert not repetidos, "paquetes duplicados en packages.x86_64: %s" % repetidos
    raros = [p for p in paquetes if re.search(r"\s", p) or p != p.lower()]
    assert not raros, "nombres invalidos en packages.x86_64: %s" % raros


def test_no_hay_paquetes_aur_ni_inexistentes():
    presentes = set(leer_paquetes())
    assert not (presentes & PROHIBIDOS_AUR), presentes & PROHIBIDOS_AUR
    assert not (presentes & NO_EXISTEN_EN_REPO), presentes & NO_EXISTEN_EN_REPO


def test_escritorio_kde_completo():
    faltan = KDE_ESCRITORIO - set(leer_paquetes())
    assert not faltan, "faltan paquetes KDE de escritorio: %s" % sorted(faltan)


def test_sistema_red_idioma_gaming():
    presentes = set(leer_paquetes())
    for grupo, nombre in ((SISTEMA_Y_RED, "sistema y red"),
                          (IDIOMA_Y_FUENTES, "idioma y fuentes"),
                          (GAMING_Y_MULTIMEDIA, "gaming y multimedia")):
        faltan = grupo - presentes
        assert not faltan, "faltan paquetes de %s: %s" % (nombre, sorted(faltan))


def test_multilib_habilitado_porque_hay_lib32():
    presentes = set(leer_paquetes())
    hay_lib32 = any(p.startswith("lib32-") for p in presentes)
    assert hay_lib32, "se esperaban paquetes lib32- en la lista"
    conf = (PERFIL / "pacman.conf").read_text(encoding="utf-8")
    assert "[multilib]" in conf, "packages.x86_64 tiene lib32- pero pacman.conf no habilita [multilib]"


def test_sonda_verifica_los_paquetes_en_la_iso():
    texto = SONDA.read_text(encoding="utf-8")
    for chk in ("kde_escritorio", "red_seguridad", "utilidades", "gaming", "multimedia"):
        assert "CHK_ok=%s" % chk in texto, "la sonda no verifica %s" % chk
    # los 10 del grupo KDE tienen que estar en el mismo `pacman -Q` de la sonda
    linea = [l for l in texto.splitlines() if "CHK_ok=kde_escritorio" in l]
    assert linea, "no se encontro la linea de kde_escritorio en la sonda"
    for paquete in KDE_ESCRITORIO:
        assert paquete in linea[0], "kde_escritorio no chequea %s" % paquete
