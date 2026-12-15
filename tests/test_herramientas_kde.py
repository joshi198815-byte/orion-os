"""Cada herramienta de KDE que usan los scripts de ORION tiene que estar en la ISO.

Hueco medido (run 49574584787): la sonda de 22 chequeos dio CHK_FAIL=kdialog
con los otros 21 OK. `kdialog` lo provee `kde-cli-tools`, que NO es dependencia
de `plasma-desktop`: la bienvenida (`orion-bienvenida`) y el Apagar/Reiniciar
(`orion-energia`) abrian un dialogo que no existia. Se agrego el paquete.

Dos categorias (la diferencia importa, la sonda del guest es la que manda):

  - EXPLICITOS: el paquete tiene que figurar en `packages.x86_64`. Es el caso de
    `kde-cli-tools`, que no viene por transitividad: si se saca de la lista, la
    bienvenida y el boton de apagar dejan de funcionar.
  - TRANSITIVOS: los trae la base (plasma-desktop / systemd / sudo). No se piden
    en packages.x86_64 porque duplicarlos no aporta nada; la sonda los verifica
    DENTRO del guest (CHK_ok=kwriteconfig, wallpaper_cli, dbus_cli, ...).

Regla que fija este archivo (misma idea que tests/test_voz_asistente.py): si un
script del perfil llama a un binario, ese binario tiene que estar cubierto por
una de las dos categorias, y nunca quedar sin explicacion.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
PAQUETES = REPO / "orion-profile" / "packages.x86_64"
BIN = AIROOT / "usr" / "local" / "bin"

# Paquete que DEBE estar escrito en packages.x86_64 (no viene por transitividad).
EXPLICITOS = {
    # En Arch actual kdialog es paquete PROPIO (kdialog 26.12.0, extra): salio
    # de kde-cli-tools. Medido: con solo kde-cli-tools la sonda del guest seguia
    # en CHK_FAIL=kdialog (run 49576315393).
    "kdialog": "kdialog",
}

# Paquete que llega por la base; lo valida la sonda dentro del guest.
TRANSITIVOS = {
    "kwriteconfig6": ("kconfig", "plasma-desktop"),
    "kreadconfig6": ("kconfig", "plasma-desktop"),
    "plasma-apply-wallpaperimage": ("plasma-workspace", "plasma-desktop"),
    "qdbus6": ("qt6-tools", "plasma-desktop"),
    "dbus-send": ("dbus", "base"),
    "timedatectl": ("systemd", "base"),
    "systemctl": ("systemd", "base"),
    "sudo": ("sudo", "explicito"),
    # FASE 5: binarios del sistema usados por orion-drivers / -firewall /
    # -copias / -actualizar. Todos vienen por paquetes explicitos de la lista.
    "lspci": ("pciutils", "explicito"),
    "pacman": ("pacman", "base"),
    "snapper": ("snapper", "explicito"),
    "ufw": ("ufw", "explicito"),
}


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def paquetes() -> set:
    return {
        l.strip()
        for l in leer(PAQUETES).splitlines()
        if l.strip() and not l.strip().startswith("#")
    }


def scripts() -> dict:
    return {p.name: leer(p) for p in sorted(BIN.iterdir()) if p.is_file()}


def usado(binario: str, textos) -> bool:
    return any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(binario), t) for t in textos)


class HerramientasKdeTest(unittest.TestCase):
    def setUp(self):
        self.paq = paquetes()
        self.scripts = scripts()
        self.textos = list(self.scripts.values())

    def test_kdialog_tiene_su_paquete_explicito(self):
        """En Arch actual kdialog es un paquete PROPIO (kdialog 26.12.0).

        Medido: run 49574584787 -> CHK_FAIL=kdialog sin el paquete;
        run 49576315393 -> seguia fallando con SOLO kde-cli-tools (kdialog salio
        de ese paquete; kde-cli-tools trae kioclient6/kdesu).
        """
        self.assertIn("kdialog", self.paq,
                      "falta el paquete kdialog: la bienvenida y Apagar/Reiniciar no abren")
        self.assertIn("kde-cli-tools", self.paq,
                      "kde-cli-tools se mantiene (kioclient6/kdesu)")
        self.assertIn("kdialog", self.scripts.get("orion-bienvenida", ""))
        self.assertIn("kdialog", self.scripts.get("orion-energia", ""))

    def test_las_transitivas_estan_documentadas(self):
        """Cada binario del mapa transitivo declara de donde sale."""
        for binario, (paquete, origen) in TRANSITIVOS.items():
            self.assertTrue(paquete, binario)
            self.assertIn(origen, ("plasma-desktop", "base", "explicito"), binario)

    def test_cada_binario_usado_esta_cubierto(self):
        """Si un script llama a un binario del mapa, tiene que estar cubierto:
        explicito en packages.x86_64, o declarado como transitivo."""
        sin_cubrir = []
        for binario in list(EXPLICITOS) + list(TRANSITIVOS):
            if not usado(binario, self.textos):
                continue
            paquete = EXPLICITOS.get(binario) or TRANSITIVOS[binario][0]
            explicito_ok = paquete in self.paq
            transitivo_ok = binario in TRANSITIVOS
            if not (explicito_ok or transitivo_ok):
                sin_cubrir.append("%s (de %s) no esta en packages x86_64" % (binario, paquete))
        self.assertEqual(sin_cubrir, [], "; ".join(sin_cubrir))

    def test_ningun_binario_usado_queda_fuera_del_mapa(self):
        """Detecta un binario nuevo en los scripts que nadie declaro.

        Se buscan comandos "de sistema" que los scripts invocan y que no estan
        ni en EXPLICITOS ni en TRANSITIVOS; los de coreutils/posix se ignoran.
        """
        del_sistema = {
            "grep", "sed", "awk", "cut", "find", "xargs", "sh", "bash", "cat",
            "mkdir", "cp", "mv", "rm", "chmod", "chown", "install", "ln",
            "printf", "echo", "date", "sleep", "id", "whoami", "pwd", "env",
            "sort", "head", "tail", "tr", "test", "basename", "dirname",
            "systemctl", "timedatectl", "ip", "pgrep", "pkill", "chroot",
            "command", "read", "exit", "return", "local", "declare", "shift",
            "unset", "set", "for", "while", "if", "case", "esac", "do", "done",
            "then", "else", "elif", "fi", "function", "exec", "trap", "qdbus",
            "kioclient6", "xdg-open", "setsid", "kwriteconfig5", "kreadconfig5",
            "usermod", "useradd", "passwd", "getent", "install", "plasma-apply-",
            "espeak-ng", "aplay", "archinstall", "python3", "curl", "wget",
        }
        conocidos = set(EXPLICITOS) | set(TRANSITIVOS) | del_sistema
        nuevos = set()
        for nombre, texto in self.scripts.items():
            for m in re.finditer(r"command -v ([a-zA-Z][\w.-]+)", texto):
                binario = m.group(1)
                if binario in conocidos or binario.startswith("orion-"):
                    continue  # orion-* son binarios propios, van en profiledef
                nuevos.add("%s (%s)" % (binario, nombre))
        self.assertEqual(sorted(nuevos), [],
                         "binarios usados sin declarar en el mapa: %s" % sorted(nuevos))


if __name__ == "__main__":
    unittest.main()
